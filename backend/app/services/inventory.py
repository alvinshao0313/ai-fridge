"""库存领域服务：集中处理库存变更，避免路由层直接修改库存数值。"""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Confidence, EventType, IngredientBatch, InventoryEvent, InventoryLot


def apply_change(
    db: Session,
    lot_id,
    *,
    event_type: EventType,
    weight_delta_g: float | None,
    count_delta: float | None,
    quantity_unit: str | None,
    source_type: str,
    confidence: Confidence,
    note: str | None = None,
    idempotency_key: str | None = None,
) -> InventoryEvent:
    """在单个数据库事务中更新库存并追加事件。

    数量和重量是独立计量维度：未启用某个维度的库存单元不能被该维度扣减。
    幂等键在同一家庭内唯一；重复请求返回原事件，不再次修改库存。
    """
    lot = db.scalar(select(InventoryLot).where(InventoryLot.id == lot_id).with_for_update())
    if lot is None:
        raise HTTPException(404, "未找到库存单元（Inventory lot not found）")

    batch = db.get(IngredientBatch, lot.batch_id)
    if batch is None:
        raise HTTPException(404, "未找到食材批次（Ingredient batch not found）")

    if idempotency_key:
        existing = db.scalar(select(InventoryEvent).where(
            InventoryEvent.household_id == batch.household_id,
            InventoryEvent.idempotency_key == idempotency_key,
        ))
        if existing:
            if existing.inventory_lot_id != lot_id:
                raise HTTPException(409, "该幂等键已用于其他库存单元（Idempotency key conflict）")
            return existing

    if weight_delta_g is not None and lot.current_weight_g is None:
        raise HTTPException(409, "该库存单元未启用重量计量（Weight tracking is disabled）")
    if count_delta is not None and lot.current_count is None:
        raise HTTPException(409, "该库存单元未启用数量计量（Count tracking is disabled）")

    new_weight = float(lot.current_weight_g) + weight_delta_g if weight_delta_g is not None else None
    new_count = float(lot.current_count) + count_delta if count_delta is not None else None

    if new_weight is not None and new_weight < 0:
        raise HTTPException(409, "库存重量不足（Insufficient inventory weight）")
    if new_count is not None and new_count < 0:
        raise HTTPException(409, "库存数量不足（Insufficient inventory count）")

    if weight_delta_g is not None:
        lot.current_weight_g = new_weight
    if count_delta is not None:
        lot.current_count = new_count
    lot.version += 1

    event = InventoryEvent(
        household_id=batch.household_id,
        batch_id=batch.id,
        inventory_lot_id=lot.id,
        event_type=event_type,
        weight_delta_g=weight_delta_g,
        count_delta=count_delta,
        quantity_unit=quantity_unit or lot.quantity_unit,
        source_type=source_type,
        confidence=confidence,
        idempotency_key=idempotency_key,
        note=note,
    )
    db.add(event)
    db.flush()
    return event
