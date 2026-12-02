"""只读规则推荐：精确食材匹配、独立批次分配和显式新鲜度来源。

不调用大模型、不访问网络、不写库存。用户参考日期不是食品安全保证。
No implicit grams/count conversion; no inventory reservation or consumption.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import json
from pathlib import Path


@lru_cache(maxsize=1)
def catalogue() -> dict:
    return json.loads(Path(__file__).with_name("catalogue.json").read_text(encoding="utf-8"))


def day(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def amount(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
        return result if result.is_finite() and result >= 0 else None
    except InvalidOperation:
        return None


def numeric(value: Decimal):
    return float(value.quantize(Decimal("0.001")))


def same_count_unit(name, actual, required):
    """禽蛋的个/枚是同一计数写法；不把盒、袋或克当作同一单位。"""
    return actual == required or name in {"鸡蛋", "鸭蛋"} and actual in {"个", "枚"} and required in {"个", "枚"}


def freshness(lot: dict, today: date) -> dict:
    quality = lot.get("freshness") or {}
    due, purchased = day(quality.get("use_by")), day(lot.get("purchased_at"))
    age = max(0, (today - purchased).days) if purchased else 0
    info = {"status": "unknown", "priority": 0, "age": age, "source": "unknown",
            "reason": "未设置新鲜度；仅在其他条件相同时参考购入时间"}
    if quality.get("state") == "do_not_use":
        info.update(status="excluded", reason="已标记不宜使用", source="user")
    elif due and due < today:
        info.update(status="excluded", reason="超过自行记录的使用日期，先检查，不参加推荐", source="user_date")
    elif quality.get("state") == "use_soon":
        info.update(status="use_soon", priority=3, reason="你标记了优先使用", source="user")
    elif due:
        days = (due - today).days
        info.update(status="use_soon" if days <= 2 else "dated", priority=3 if days <= 0 else 2 if days <= 2 else 0,
                    reason=f"参考使用日期 {due.isoformat()}", source="user_date")
    elif quality.get("state") == "normal":
        info.update(status="normal", reason="用户标记暂不优先；不代表安全保证", source="user")
    return info


def recommend(lots: list[dict], *, mode="auto", selected_lot_ids=(), selection_match="all",
              servings=2, limit=12, only_available=False, exclude_names=(), today=None,
              recipes=None) -> dict:
    """输入为服务端库存快照；不会修改传入的批次、版本或流水。"""
    if mode not in {"auto", "selected"} or selection_match not in {"all", "any"}:
        raise ValueError("推荐模式无效")
    if type(servings) is not int or not 1 <= servings <= 12 or type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("人数或结果数量超出范围")
    if len(lots) > 10000:
        raise ValueError("库存规模超过本版上限")
    today = today or datetime.now(timezone(timedelta(hours=8))).date()
    recipes = recipes if recipes is not None else catalogue()["recipes"]
    ids = {lot["id"]: lot for lot in lots}
    if len(ids) != len(lots):
        raise ValueError("库存单元ID重复")
    selected = set(map(str, selected_lot_ids))
    if selected - ids.keys():
        raise ValueError("所选库存已不存在或不属于当前厨房")
    warnings = []
    def result(items, excluded):
        return {"mode": mode, "selection_match": selection_match, "servings": servings,
                "items": items, "excluded_lots": excluded, "warnings": warnings,
                "read_only": True, "engine": "local_rules_v1", "catalogue_size": len(recipes),
                "scope": "每道菜分别匹配当前库存，不预留库存，不能把多道菜的用量同时视为已满足。"}
    if mode == "selected" and not selected:
        warnings.append("请先在库存中勾选至少一种食材。")
        return result([], [])
    enriched = [{**deepcopy(lot), "freshness_info": freshness(lot, today)} for lot in lots]
    def active(lot):
        return (amount(lot.get("current_weight_g")) or 0) > 0 or (amount(lot.get("current_count")) or 0) > 0
    excluded = [lot for lot in enriched if active(lot) and (lot["freshness_info"]["status"] == "excluded" or lot["ingredient_name"] in exclude_names)]
    excluded_ids = {lot["id"] for lot in excluded}
    usable = [lot for lot in enriched if active(lot) and lot["id"] not in excluded_ids]
    unusable_selected = selected - {lot["id"] for lot in usable}
    selected_names = {ids[key]["ingredient_name"] for key in selected}
    if any(active(lot) and lot["freshness_info"]["status"] == "unknown" for lot in enriched):
        warnings.append("部分批次没有参考使用日期或新鲜度标记，未虚构保鲜天数。")
    if unusable_selected:
        warnings.append("部分勾选批次已用完或被排除，不能用于本次推荐。")
    if not usable:
        warnings.append("没有可参与推荐的剩余库存。")
    items = []
    if not (mode == "selected" and unusable_selected):
        for recipe in recipes:
            required_names = {r["name"] for r in recipe["primary_ingredients"]}
            if required_names.intersection(exclude_names):
                continue
            matched_selected = selected_names & required_names
            if mode == "selected" and (matched_selected != selected_names if selection_match == "all" else not matched_selected):
                continue
            missing, unknown, matched, priority, oldness = 0, 0, 0, 0, 0
            requirements = []
            for need in recipe["primary_ingredients"]:
                target = Decimal(str(need["amount"])) * Decimal(servings) / Decimal(recipe["servings"])
                target = target.quantize(Decimal("0.001"))
                remaining = target
                pool = sorted((lot for lot in usable if lot["ingredient_name"] == need["name"]),
                              key=lambda lot: (-int(lot["id"] in selected), -lot["freshness_info"]["priority"],
                                               -lot["freshness_info"]["age"], lot["id"]))
                allocations, unmeasured = [], []
                for lot in pool:
                    available = amount(lot.get("current_weight_g")) if need["unit"] == "g" else amount(lot.get("current_count")) if same_count_unit(need["name"], lot.get("quantity_unit"), need["unit"]) else None
                    if available is None:
                        unmeasured.append({"lot_id": lot["id"], "batch_id": lot["batch_id"], "ingredient_name": lot["ingredient_name"],
                                           "storage_path": lot.get("storage_path") or "暂未分配", "reason": "未记录克重" if need["unit"] == "g" else "计数单位不同或未记录数量"})
                        continue
                    if remaining <= 0 or available <= 0:
                        continue
                    take = min(remaining, available)
                    remaining -= take
                    allocations.append({"lot_id": lot["id"], "batch_id": lot["batch_id"], "ingredient_name": lot["ingredient_name"],
                                        "amount": numeric(take), "unit": need["unit"], "storage_path": lot.get("storage_path") or "暂未分配",
                                        "purchased_at": lot.get("purchased_at"), "freshness": lot["freshness_info"]})
                    priority = max(priority, lot["freshness_info"]["priority"])
                    oldness = max(oldness, lot["freshness_info"]["age"])
                if remaining <= 0:
                    status = "enough"
                    matched += 1
                elif unmeasured:
                    status = "confirm_quantity"
                    unknown += 1
                    matched += 1
                    priority = max([priority] + [lot["freshness_info"]["priority"] for lot in pool])
                    oldness = max([oldness] + [lot["freshness_info"]["age"] for lot in pool])
                else:
                    status = "shortage" if allocations else "missing"
                    missing += 1
                    matched += int(bool(allocations))
                requirements.append({"name": need["name"], "required_amount": numeric(target), "unit": need["unit"], "status": status,
                                     "shortage_amount": None if status == "confirm_quantity" else numeric(remaining),
                                     "unmeasured": unmeasured, "allocations": allocations})
            if not matched or only_available and (missing or unknown):
                continue
            fit = "missing" if missing else "confirm_quantity" if unknown else "ready_main"
            reasons = []
            if mode == "selected":
                reasons.append("包含所选：" + "、".join(sorted(matched_selected)))
            if priority:
                reasons.append("优先使用你标记需要关注或临近参考日期的批次")
            reasons.append({"ready_main": "主料计量足够；调味另核", "confirm_quantity": "有相关库存，但需要确认克重或单位", "missing": "缺少部分主料或数量不足"}[fit])
            items.append({**deepcopy(recipe), "servings": servings, "requirements": requirements, "fit": fit, "reasons": reasons,
                          "priority_score": priority, "matched_primary": matched, "missing_primary": missing, "unknown_primary": unknown,
                          "matched_selected": sorted(matched_selected), "pantry_check": [{"name": name, "status": "present_amount_unchecked" if any(lot["ingredient_name"] == name for lot in usable) else "not_recorded"} for name in recipe["pantry"]],
                          "_sort": [2 if missing else 1 if unknown else 0, -priority, -matched / len(requirements), missing, -oldness, recipe["minutes"], recipe["id"]]})
    items.sort(key=lambda item: item["_sort"])
    if not items and usable and not unusable_selected:
        warnings.append("内置菜谱中没有符合当前所选组合的结果；不会偷偷放宽筛选。" if mode == "selected" else "内置菜谱暂不覆盖这组食材。")
    final = [{k: v for k, v in item.items() if k != "_sort"} for item in items[:limit]]
    excluded_response = [{"lot_id": lot["id"], "ingredient_name": lot["ingredient_name"], "reason": lot["freshness_info"]["reason"] if lot["freshness_info"]["status"] == "excluded" else "已在排除名单中"} for lot in excluded]
    return result(final, excluded_response)
