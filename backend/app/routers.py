"""V0.1 HTTP 路由入口；库存计算统一委托给领域服务。"""
import uuid
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Confidence, EventType, Household, Ingredient, IngredientAlias, IngredientBatch, InventoryEvent, InventoryLot, StorageLocation
from app.schemas import BatchCreate, HouseholdCreate, IngredientCreate, InventoryChange, LocationCreate
from app.services.inventory import apply_change

api_router = APIRouter()


@api_router.post("/households", status_code=201)
def create_household(payload: HouseholdCreate, db: Session = Depends(get_db)):
    """创建家庭空间。V0.1 暂未接入用户认证。"""
    item = Household(name=payload.name)
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "name": item.name, "created_at": item.created_at}


@api_router.get("/households")
def list_households(db: Session = Depends(get_db)):
    """列出家庭；认证和成员授权完成前仅供本地开发使用。"""
    return db.scalars(select(Household).order_by(Household.created_at.desc())).all()


@api_router.get("/households/default")
def get_or_create_default_household(db: Session = Depends(get_db)):
    """获取或创建单人开发用默认家庭。

    该接口仅用于 V0.1 本地单人体验，不能作为正式多用户认证方案。
    正式上线前必须替换为登录态与家庭成员授权。
    """
    household = db.scalar(select(Household).order_by(Household.created_at.asc()))
    if household is None:
        household = Household(name="我的厨房")
        db.add(household)
        db.commit()
        db.refresh(household)
    return {"id": household.id, "name": household.name, "created_at": household.created_at}


@api_router.post("/ingredients", status_code=201)
def create_ingredient(payload: IngredientCreate, db: Session = Depends(get_db)):
    """新增标准食材词典条目。"""
    existing = db.scalar(select(Ingredient).where(Ingredient.canonical_name == payload.canonical_name))
    if existing:
        raise HTTPException(409, "该标准食材已存在（Ingredient already exists）")
    item = Ingredient(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@api_router.get("/ingredients")
def list_ingredients(q: str | None = None, db: Session = Depends(get_db)):
    """按标准名称搜索食材词典。"""
    stmt = select(Ingredient).distinct().order_by(Ingredient.canonical_name)
    if q:
        # 同时搜索标准名称和别名，例如输入“番茄”也能找到“西红柿”。
        stmt = stmt.outerjoin(IngredientAlias, IngredientAlias.ingredient_id == Ingredient.id).where(
            or_(
                Ingredient.canonical_name.ilike(f"%{q}%"),
                IngredientAlias.alias.ilike(f"%{q}%"),
            )
        )
    return db.scalars(stmt.limit(100)).all()


@api_router.post("/storage/locations", status_code=201)
def create_location(payload: LocationCreate, db: Session = Depends(get_db)):
    """创建家庭储存位置，并校验父级位置属于同一家庭。"""
    if not db.get(Household, payload.household_id):
        raise HTTPException(404, "未找到家庭（Household not found）")
    if payload.parent_id:
        parent = db.get(StorageLocation, payload.parent_id)
        if not parent or parent.household_id != payload.household_id:
            raise HTTPException(400, "父级位置必须属于同一家庭（Parent location must belong to the same household）")
    item = StorageLocation(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@api_router.get("/storage/locations")
def list_locations(household_id: uuid.UUID, db: Session = Depends(get_db)):
    """列出家庭的储存位置。"""
    return db.scalars(select(StorageLocation).where(StorageLocation.household_id == household_id)).all()


@api_router.post("/inventory/batches", status_code=201)
def create_batch(payload: BatchCreate, db: Session = Depends(get_db)):
    """创建独立采购批次，并初始化对应库存单元及购入事件。"""
    if not db.get(Household, payload.household_id):
        raise HTTPException(404, "Household not found")
    if not db.get(Ingredient, payload.ingredient_id):
        raise HTTPException(404, "未找到食材（Ingredient not found）")
    if payload.storage_location_id:
        location = db.get(StorageLocation, payload.storage_location_id)
        if not location or location.household_id != payload.household_id:
            raise HTTPException(400, "储存位置必须属于同一家庭（Storage location must belong to the same household）")

    batch = IngredientBatch(
        household_id=payload.household_id, ingredient_id=payload.ingredient_id,
        purchased_at=payload.purchased_at, source_type=payload.source_type,
        initial_weight_g=payload.initial_weight_g, initial_count=payload.initial_count,
        quantity_unit=payload.quantity_unit,
        weight_confidence=payload.weight_confidence or Confidence.estimated,
        count_confidence=payload.count_confidence or Confidence.estimated,
    )
    db.add(batch)
    db.flush()
    lot = InventoryLot(
        batch_id=batch.id, storage_location_id=payload.storage_location_id,
        current_weight_g=payload.initial_weight_g, current_count=payload.initial_count,
        quantity_unit=payload.quantity_unit,
    )
    db.add(lot)
    db.flush()
    db.add(InventoryEvent(
        household_id=payload.household_id, batch_id=batch.id, inventory_lot_id=lot.id,
        event_type=EventType.purchase, weight_delta_g=payload.initial_weight_g,
        count_delta=payload.initial_count, quantity_unit=payload.quantity_unit,
        source_type=payload.source_type,
        confidence=Confidence.imported if payload.source_type != "manual" else Confidence.user_confirmed,
        note="Initial stock for batch",
    ))
    db.commit()
    db.refresh(batch)
    return {
        "id": batch.id, "household_id": batch.household_id,
        "ingredient_id": batch.ingredient_id, "purchased_at": batch.purchased_at,
        "source_type": batch.source_type, "initial_weight_g": batch.initial_weight_g,
        "initial_count": batch.initial_count,
        "lots": [{"id": lot.id, "current_weight_g": lot.current_weight_g,
                  "current_count": lot.current_count, "storage_location_id": lot.storage_location_id}],
    }


@api_router.get("/inventory/batches")
def list_batches(household_id: uuid.UUID, ingredient_id: uuid.UUID | None = None, db: Session = Depends(get_db)):
    """查询家庭库存批次，可选按食材 ID 筛选。"""
    stmt = select(IngredientBatch).where(IngredientBatch.household_id == household_id).order_by(IngredientBatch.purchased_at)
    if ingredient_id:
        stmt = stmt.where(IngredientBatch.ingredient_id == ingredient_id)
    result = []
    for batch in db.scalars(stmt).all():
        lots = db.scalars(select(InventoryLot).where(InventoryLot.batch_id == batch.id)).all()
        result.append({
            "id": batch.id, "household_id": batch.household_id, "ingredient_id": batch.ingredient_id,
            "purchased_at": batch.purchased_at, "initial_weight_g": batch.initial_weight_g,
            "initial_count": batch.initial_count,
            "lots": [{"id": lot.id, "storage_location_id": lot.storage_location_id,
                      "current_weight_g": lot.current_weight_g, "current_count": lot.current_count,
                      "quantity_unit": lot.quantity_unit, "version": lot.version} for lot in lots],
        })
    return result


@api_router.post("/inventory/lots/{lot_id}/events", status_code=201)
def create_inventory_event(
    lot_id: uuid.UUID, payload: InventoryChange, db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """创建库存变更事件；Idempotency-Key 用于避免网络重试重复扣减。"""
    try:
        event = apply_change(
            db, lot_id, event_type=payload.event_type,
            weight_delta_g=payload.weight_delta_g, count_delta=payload.count_delta,
            quantity_unit=payload.quantity_unit, source_type=payload.source_type,
            confidence=payload.confidence, note=payload.note, idempotency_key=idempotency_key,
        )
        db.commit()
        db.refresh(event)
        return event
    except Exception:
        db.rollback()
        raise


@api_router.post("/inventory/events/{event_id}/reverse", status_code=201)
def reverse_event(event_id: uuid.UUID, db: Session = Depends(get_db)):
    """冲正一条库存事件，保留原事件并追加反向事件。"""
    original = db.scalar(select(InventoryEvent).where(InventoryEvent.id == event_id).with_for_update())
    if not original:
        raise HTTPException(404, "未找到库存事件（Inventory event not found）")
    if db.scalar(select(InventoryEvent).where(InventoryEvent.reversed_event_id == event_id)):
        raise HTTPException(409, "该事件已经冲正（Event already reversed）")
    lot = db.scalar(select(InventoryLot).where(InventoryLot.id == original.inventory_lot_id).with_for_update())
    if not lot:
        raise HTTPException(404, "未找到库存单元（Inventory lot not found）")
    wd = -float(original.weight_delta_g) if original.weight_delta_g is not None else None
    cd = -float(original.count_delta) if original.count_delta is not None else None
    if wd is not None and lot.current_weight_g is not None and float(lot.current_weight_g) + wd < 0:
        raise HTTPException(409, "后续库存变化导致无法冲正（Cannot reverse after subsequent stock changes）")
    if cd is not None and lot.current_count is not None and float(lot.current_count) + cd < 0:
        raise HTTPException(409, "Cannot reverse: subsequent stock changes make this invalid")
    if wd is not None:
        lot.current_weight_g = float(lot.current_weight_g or 0) + wd
    if cd is not None:
        lot.current_count = float(lot.current_count or 0) + cd
    lot.version += 1
    reversal = InventoryEvent(
        household_id=original.household_id, batch_id=original.batch_id,
        inventory_lot_id=lot.id, event_type=EventType.reverse,
        weight_delta_g=wd, count_delta=cd, quantity_unit=original.quantity_unit,
        source_type="reversal", confidence=Confidence.user_confirmed,
        reversed_event_id=original.id, note=f"Reversal of event {original.id}",
    )
    db.add(reversal)
    db.commit()
    db.refresh(reversal)
    return reversal


@api_router.get("/inventory/events")
def list_events(household_id: uuid.UUID, limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    """按时间倒序查询家庭库存事件。"""
    return db.scalars(select(InventoryEvent).where(InventoryEvent.household_id == household_id).order_by(InventoryEvent.created_at.desc()).limit(limit)).all()
