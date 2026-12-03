"""结构菜谱的确定性匹配：不调用 AI，不写库存，不把估算当实测。"""
from __future__ import annotations
from collections import Counter
from copy import deepcopy
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import json
from pathlib import Path


@lru_cache(maxsize=1)
def catalogue() -> dict:
    book = json.loads(Path(__file__).with_name('catalogue.json').read_text(encoding='utf-8'))
    meta = json.loads(Path(__file__).with_name('metadata.json').read_text(encoding='utf-8'))
    book.update({k: v for k, v in meta.items() if k != 'overrides'})
    for recipe in book['recipes']:
        recipe.update(version='1', review_status='project_template', optional_ingredients=[], substitutions=[])
        recipe['diversity_group'] = '-'.join(sorted(i['name'] for i in recipe['primary_ingredients']))
        for ingredient in recipe['primary_ingredients']:
            ingredient.update(ingredient_key=ingredient['name'], role='accent' if ingredient['name']=='香菜' else 'main')
        recipe.update(meta['overrides'].get(recipe['id'], {}))
    return book


def day(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def instant(value):
    try:
        value = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return value if value.tzinfo is not None else None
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
    return float(value.quantize(Decimal('0.001')))


def same_count_unit(name, actual, required):
    return actual == required or name in {'鸡蛋', '鸭蛋'} and actual in {'个', '枚'} and required in {'个', '枚'}


def freshness(lot: dict, today: date, now: datetime | None = None) -> dict:
    """来源可追溯；日期边界基于服务端时间，不把购入日期当保质期。"""
    quality = lot.get('freshness') or {}
    purchased = day(lot.get('purchased_at'))
    age = max(0, (today - purchased).days) if purchased else 0
    now = now or datetime.combine(today, datetime.min.time(), timezone(timedelta(hours=8)))
    deadline = instant(quality.get('reference_until'))
    # use_by 仅兼容纯计算/旧本机数据；新云端保存的是带时区的 reference_until。
    legacy_day = day(quality.get('use_by')) if not deadline else None
    info = {'status': 'unknown', 'priority': 0, 'age': age, 'source': quality.get('source', 'unknown'),
            'reason': '未设置新鲜度；仅在其他条件相同时参考购入时间',
            'version': quality.get('version', 0), 'reference_until': quality.get('reference_until'),
            'needs_review': bool(quality.get('storage_changed'))}
    if quality.get('state') == 'do_not_use':
        info.update(status='excluded', reason='已标记不宜使用')
    elif deadline and deadline <= now or legacy_day and legacy_day < today:
        info.update(status='excluded', reason='超过记录的参考日期，先检查，不参加推荐')
    elif quality.get('storage_changed'):
        info.update(status='unknown', reason='存放位置已变化，原参考条件需要复核')
    elif quality.get('state') == 'use_soon':
        info.update(status='use_soon', priority=3, reason='你标记了优先使用')
    elif deadline or legacy_day:
        remaining = (deadline - now).total_seconds()/86400 if deadline else (legacy_day - today).days
        info.update(status='use_soon' if remaining <= 2 else 'dated',
                    priority=3 if remaining <= 1 else 2 if remaining <= 2 else 0,
                    reason='参考使用日期 ' + str(quality.get('reference_until') or legacy_day))
    elif quality.get('state') == 'normal':
        info.update(status='normal', reason='用户标记暂不优先；不代表安全保证')
    return info


def recommend(lots: list[dict], *, mode='auto', selected_lot_ids=(), selected_ingredient_ids=(),
              selection_match='all', only_selected=False, servings=2, limit=12,
              only_available=False, exclude_names=(), max_minutes=None, today=None, now=None,
              recipes=None, ingredients=None) -> dict:
    """使用一个服务端快照。显式所选批次限定该食材的可分配范围，不偷偷补用其他批次。"""
    if mode not in {'auto', 'selected'} or selection_match not in {'all', 'any'}:
        raise ValueError('推荐模式无效')
    if type(servings) is not int or not 1 <= servings <= 12 or type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError('人数或结果数量超出范围')
    if len(lots) > 10000:
        raise ValueError('库存规模超过本版上限')
    if max_minutes is not None and (type(max_minutes) is not int or not 1 <= max_minutes <= 480):
        raise ValueError('时间筛选无效')
    now = now or (datetime.combine(today, datetime.min.time(), timezone(timedelta(hours=8))) if today else datetime.now(timezone(timedelta(hours=8))))
    today = today or now.astimezone(timezone(timedelta(hours=8))).date()
    recipes = recipes if recipes is not None else catalogue()['recipes']
    ids = {str(lot['id']): lot for lot in lots}
    if len(ids) != len(lots):
        raise ValueError('库存单元ID重复')
    selected = set(map(str, selected_lot_ids))
    food_selected = set(map(str, selected_ingredient_ids))
    if selected - ids.keys():
        raise ValueError('所选库存已不存在或不属于当前厨房')
    if mode == 'auto' and (selected or food_selected or only_selected):
        raise ValueError('自动模式不接受选料条件')
    warnings = []
    ingredient_rows = ingredients if ingredients is not None else [
        {'id': str(l.get('ingredient_id', l['ingredient_name'])), 'canonical_name': l['ingredient_name']} for l in lots
    ]
    by_name = {i['canonical_name']: str(i['id']) for i in ingredient_rows}
    name_by_id = {str(i['id']): i['canonical_name'] for i in ingredient_rows}
    alias_sets = {}
    for i in ingredient_rows:
        for alias in [i['canonical_name']] + i.get('aliases', []):
            alias_sets.setdefault(alias, set()).add(i['canonical_name'])
    excludes = {str(n).strip() for n in exclude_names}
    for name in list(excludes):
        # 有歧义的别名保守排除全部候选，不选一个猜测的映射。
        excludes.update(alias_sets.get(name, set()))
    def result(items, excluded):
        return {'mode': mode, 'selection_match': selection_match, 'only_selected': only_selected, 'servings': servings,
                'items': items, 'excluded_lots': excluded, 'warnings': warnings, 'read_only': True,
                'engine': 'local_rules_v2', 'catalogue_size': len(recipes),
                'catalogue_version': catalogue().get('version', catalogue()['schema']),
                'scope': '每道菜分别匹配当前库存，不预留库存，不能把多道菜的用量同时视为已满足。'}
    if mode == 'selected' and not selected and not food_selected:
        warnings.append('请在「吃什么」中勾选至少一种食材。')
        return result([], [])
    enriched = [{**deepcopy(lot), 'id': str(lot['id']),
                 'ingredient_id': str(lot.get('ingredient_id', lot['ingredient_name'])),
                 'freshness_info': freshness(lot, today, now)} for lot in lots]
    def active(lot):
        return (amount(lot.get('current_weight_g')) or 0) > 0 or (amount(lot.get('current_count')) or 0) > 0
    excluded = [l for l in enriched if active(l) and (l['freshness_info']['status'] == 'excluded' or l['freshness_info']['needs_review'] or l['ingredient_name'] in excludes)]
    excluded_ids = {l['id'] for l in excluded}
    usable = [l for l in enriched if active(l) and l['id'] not in excluded_ids]
    if food_selected - {l['ingredient_id'] for l in enriched}:
        raise ValueError('所选食材没有本厨房库存，请刷新')
    selected_foods = food_selected | {str(ids[k].get('ingredient_id', ids[k]['ingredient_name'])) for k in selected}
    pinned = {str(ids[k].get('ingredient_id', ids[k]['ingredient_name'])) for k in selected}
    unusable_selected = selected - {l['id'] for l in usable}
    unusable_foods = food_selected - {l['ingredient_id'] for l in usable}
    if any(active(l) and l['freshness_info']['status'] == 'unknown' for l in enriched):
        warnings.append('部分批次没有参考使用日期或新鲜度标记，未虚构保鲜天数。')
    if unusable_selected or unusable_foods:
        warnings.append('部分勾选批次或食材已用完或被排除，不能用于本次推荐。')
    if not usable:
        warnings.append('没有可参与推荐的剩余库存。')
    items = []
    if not (mode == 'selected' and (unusable_selected or unusable_foods)):
        for recipe in recipes:
            if max_minutes is not None and recipe['minutes'] > max_minutes:
                continue
            requirements_data = recipe['primary_ingredients']
            all_names = {r['name'] for r in requirements_data} | set(recipe['pantry']) | {r['name'] for r in recipe.get('optional_ingredients', [])}
            if all_names & excludes:
                continue
            required_ids = {by_name.get(r['name'], 'unmapped:' + r['name']) for r in requirements_data}
            matched_selected = selected_foods & required_ids
            if mode == 'selected':
                if (matched_selected != selected_foods if selection_match == 'all' else not matched_selected):
                    continue
                if only_selected and not required_ids <= selected_foods:
                    continue
            missing = unknown = matched = priority = oldness = 0
            utility = Decimal(0)
            requirements = []
            for need in requirements_data:
                food_id = by_name.get(need['name'])
                target = (Decimal(str(need['amount'])) * servings / Decimal(recipe['servings'])).quantize(Decimal('.001'))
                remaining = target
                pool = [l for l in usable if l['ingredient_id'] == food_id
                        and (food_id not in pinned or l['id'] in selected)]
                pool.sort(key=lambda l: (-l['freshness_info']['priority'], -l['freshness_info']['age'], l['id']))
                allocations, unmeasured = [], []
                def available_for(l):
                    if need['unit'] == 'g':
                        return amount(l.get('current_weight_g'))
                    return amount(l.get('current_count')) if same_count_unit(need['name'], l.get('quantity_unit'), need['unit']) else None
                available_total = sum((available_for(l) or Decimal(0) for l in pool), Decimal(0))
                for lot in pool:
                    available = available_for(lot)
                    if available is None:
                        unmeasured.append({'lot_id': lot['id'], 'batch_id': lot['batch_id'], 'ingredient_name': lot['ingredient_name'],
                                          'storage_path': lot.get('storage_path') or '暂未分配', 'reason': '未记录克重' if need['unit'] == 'g' else '计数单位不同或未记录数量'})
                        continue
                    if remaining <= 0 or available <= 0:
                        continue
                    take = min(remaining, available)
                    remaining -= take
                    allocations.append({'lot_id': lot['id'], 'batch_id': lot['batch_id'], 'ingredient_id': food_id,
                                        'ingredient_name': lot['ingredient_name'], 'amount': numeric(take), 'unit': need['unit'],
                                        'quantity_unit': lot.get('quantity_unit'), 'storage_path': lot.get('storage_path') or '暂未分配',
                                        'purchased_at': lot.get('purchased_at'), 'freshness': lot['freshness_info'],
                                        'expected_version': lot.get('version'),
                                        'expected_freshness_version': (lot.get('freshness') or {}).get('version', 0)})
                    priority = max(priority, lot['freshness_info']['priority'])
                    oldness = max(oldness, lot['freshness_info']['age'])
                    # 各计量维度内部计算比例，不把克与个相加；少量点缀不支配整个排序。
                    weight = Decimal('.15') if need.get('role') == 'accent' else Decimal(1)
                    utility += weight * Decimal(lot['freshness_info']['priority']) * take / max(available_total, target)
                if remaining <= 0:
                    status = 'enough'; matched += 1
                elif unmeasured:
                    status = 'confirm_quantity'; unknown += 1; matched += 1
                else:
                    status = 'shortage' if allocations else 'missing'; missing += 1; matched += int(bool(allocations))
                requirements.append({'name': need['name'], 'ingredient_id': food_id, 'required_amount': numeric(target),
                                     'unit': need['unit'], 'status': status,
                                     'shortage_amount': None if status == 'confirm_quantity' else numeric(remaining),
                                     'unmeasured': unmeasured, 'allocations': allocations})
            if not matched or only_available and (missing or unknown):
                continue
            fit = 'missing' if missing else 'confirm_quantity' if unknown else 'ready_main'
            reasons = []
            if mode == 'selected':
                reasons.append('包含所选：' + '、'.join(sorted(name_by_id.get(k, k) for k in matched_selected)))
            if priority:
                reasons.append('按实际建议用量，优先利用已标记关注或临近参考日期的批次')
            reasons.append({'ready_main': '主料计量足够；调味另核', 'confirm_quantity': '有相关库存，但需要确认克重或单位', 'missing': '缺少部分主料或数量不足'}[fit])
            items.append({**deepcopy(recipe), 'servings': servings, 'requirements': requirements, 'fit': fit, 'reasons': reasons,
                          'priority_score': priority, 'priority_utilization': numeric(utility),
                          'matched_primary': matched, 'missing_primary': missing, 'unknown_primary': unknown,
                          'matched_selected': sorted(name_by_id.get(k,k) for k in matched_selected),
                          'pantry_check': [{'name': n, 'status': 'present_amount_unchecked' if any(l['ingredient_name'] == n for l in usable) else 'not_recorded'} for n in recipe['pantry']],
                          '_sort': [2 if missing else 1 if unknown else 0, -float(utility), -matched/len(requirements), missing, -oldness, recipe['minutes'], recipe['id']]})
    items.sort(key=lambda item: item['_sort'])
    if not items and usable and not unusable_selected and not unusable_foods:
        warnings.append('内置菜谱没有符合当前组合的结果；不会自动放宽筛选。' if mode == 'selected' else '内置菜谱暂不覆盖这组食材。')
    # 自动推荐在同一可做等级内温和打散相同主料/做法；所选模式保留严格条件。
    if mode == 'auto':
        ordered, counts = [], Counter()
        while items:
            tier = items[0]['_sort'][0]
            candidates = [x for x in items if x['_sort'][0] == tier]
            def rerank(x):
                family = x.get('diversity_group', x['id'])
                key = list(x['_sort']); key[1] += counts[family] * 0.2
                return key
            chosen = min(candidates, key=rerank)
            ordered.append(chosen); counts[chosen.get('diversity_group',chosen['id'])] += 1
            items.remove(chosen)
        items = ordered
    final = [{k: v for k,v in item.items() if k != '_sort'} for item in items[:limit]]
    excluded_response = [{'lot_id': l['id'], 'ingredient_name': l['ingredient_name'], 'reason': l['freshness_info']['reason'] if l['freshness_info']['status']=='excluded' or l['freshness_info']['needs_review'] else '已在排除名单中'} for l in excluded]
    return result(final, excluded_response)
