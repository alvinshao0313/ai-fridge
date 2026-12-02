"""CloudBase 菜谱只读接口。复用现有鉴权、HTTPS 客户端和已验收 RPC。

本轮不新增数据库表。freshness_hints 是本次请求提供的参考，明确不冒充云端持久化新鲜度。
"""
from copy import deepcopy
from datetime import date
from typing import Annotated, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.core.cloudbase_http import CloudBaseClient, get_cloudbase_client, require_test_access
from .engine import catalogue, recommend

router = APIRouter(tags=["菜谱 / Recipes"], dependencies=[Depends(require_test_access)])
Client = Annotated[CloudBaseClient, Depends(get_cloudbase_client)]


class FreshnessHint(BaseModel):
    """批次库存单元级参考值，不替用户证明安全可食用。"""
    model_config = ConfigDict(extra="forbid")
    lot_id: UUID
    state: Literal["unknown", "normal", "use_soon", "do_not_use"] = "unknown"
    use_by: date | None = None


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    household_id: UUID
    mode: Literal["auto", "selected"] = "auto"
    selected_lot_ids: list[UUID] = Field(default_factory=list, max_length=100)
    selection_match: Literal["all", "any"] = "all"
    servings: int = Field(2, ge=1, le=12)
    limit: int = Field(12, ge=1, le=50)
    only_available: bool = False
    exclude_names: list[str] = Field(default_factory=list, max_length=100)
    freshness_hints: list[FreshnessHint] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def unique_hints(self):
        if len({item.lot_id for item in self.freshness_hints}) != len(self.freshness_hints):
            raise ValueError("同一库存单元的新鲜度参考不能重复")
        if self.mode == "auto" and self.selected_lot_ids:
            raise ValueError("自动模式不接受勾选条件，请使用 selected 模式")
        if any(not name.strip() or len(name) > 120 for name in self.exclude_names):
            raise ValueError("排除食材名称无效")
        return self


def compute(payload: RecommendationRequest, client: CloudBaseClient) -> dict:
    """只读取词典与当前家庭批次，不读取用户密钥，不执行任何写 RPC。"""
    ingredients = client.rpc("list_ingredients", {"q": ""})
    batches = client.rpc("list_batches", {"household_id": str(payload.household_id), "ingredient_id": None})
    by_food = {str(item["id"]): item for item in ingredients}
    lots = []
    skipped = 0
    for batch in batches:
        if str(batch.get("household_id")) != str(payload.household_id):
            raise HTTPException(502, "上游库存范围不一致，已停止推荐")
        food = by_food.get(str(batch["ingredient_id"]))
        if food is None:
            skipped += 1
            continue
        for lot in batch.get("lots", []):
            lots.append({**deepcopy(lot), "batch_id": str(batch["id"]), "ingredient_id": str(batch["ingredient_id"]),
                         "ingredient_name": food["canonical_name"], "purchased_at": batch.get("purchased_at"),
                         "storage_path": lot.get("storage_name") or "暂未分配"})
    hints = {str(h.lot_id): h.model_dump(mode="json", exclude={"lot_id"}, exclude_none=True) for h in payload.freshness_hints}
    available_ids = {str(lot["id"]) for lot in lots}
    if set(hints) - available_ids or set(map(str, payload.selected_lot_ids)) - available_ids:
        raise HTTPException(422, "所选库存或新鲜度参考不属于当前库存快照，请刷新后重选")
    for lot in lots:
        lot["freshness"] = hints.get(str(lot["id"]), {})
    try:
        output = recommend(lots, **payload.model_dump(exclude={"household_id", "freshness_hints"}))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    output.update(household_id=str(payload.household_id), freshness_persisted=False,
                  freshness_source="request_hints" if hints else "not_available")
    if not hints:
        output["warnings"].append("当前云端批次未存储新鲜度，本次不会假设保鲜天数；购入时间只用于同分排序。")
    if skipped:
        output["warnings"].append(f"词典查询上限导致 {skipped} 个批次无法匹配名称，已跳过而不是猜测食材。")
    return output


@router.get("/recipes/recommendations")
def automatic(household_id: UUID, client: Client, servings: int = Query(2, ge=1, le=12),
              limit: int = Query(12, ge=1, le=50), only_available: bool = False):
    """打开页面时按当前剩余库存生成建议；没有每天常驻定时任务。"""
    return compute(RecommendationRequest(household_id=household_id, servings=servings, limit=limit, only_available=only_available), client)


@router.post("/recipes/recommendations")
def filtered(payload: RecommendationRequest, client: Client):
    """支持选择批次、全含/至少一项、人份和请求级新鲜度参考；POST 不写库存。"""
    return compute(payload, client)


@router.get("/recipes/{recipe_id}")
def detail(recipe_id: str):
    """返回项目自带教程和建议份量，不代表用户已经拥有全部食材。"""
    recipe = next((r for r in catalogue()["recipes"] if r["id"] == recipe_id), None)
    if recipe is None:
        raise HTTPException(404, "本地菜谱库暂未收录这道菜")
    return deepcopy(recipe)
