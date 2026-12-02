"""兼容现有前端 URL 的 CloudBase HTTP 路由；每个写操作只发送一次 RPC。"""
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.core.cloudbase_http import CloudBaseClient, get_cloudbase_client, require_test_access
from app.enums import EventType
from app.schemas import BatchCreate, HouseholdCreate, IngredientCreate, InventoryChange, LocationCreate

router = APIRouter(dependencies=[Depends(require_test_access)])
Client = Annotated[CloudBaseClient, Depends(get_cloudbase_client)]
Key = Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=100)]


class HttpIngredient(IngredientCreate):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid", str_strip_whitespace=True)
    category: str = Field(default="other", min_length=1, max_length=60)
    default_unit: str = Field(default="g", min_length=1, max_length=24)
    density_g_per_unit: float | None = Field(None, gt=0, le=999999999.999)


class HttpBatch(BatchCreate):
    """沿用现有字段，拒绝非有限值、零库存和超出数据库精度的输入。"""
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")
    initial_weight_g: float | None = Field(None, ge=0, le=999999999.999, multiple_of=0.001)
    initial_count: float | None = Field(None, ge=0, le=999999999.999, multiple_of=0.001)

    @model_validator(mode="after")
    def check_quantity(self):
        if not any(v is not None and v > 0 for v in (self.initial_count, self.initial_weight_g)):
            raise ValueError("初始数量或重量至少有一项大于零")
        if self.initial_count is not None and not (self.quantity_unit or "").strip():
            raise ValueError("记录数量时必须填写计数单位")
        return self


class HttpChange(InventoryChange):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")
    weight_delta_g: float | None = Field(None, ge=-999999999.999, le=999999999.999, multiple_of=0.001)
    count_delta: float | None = Field(None, ge=-999999999.999, le=999999999.999, multiple_of=0.001)
    note: str | None = Field(None, max_length=1000)

    @model_validator(mode="after")
    def check_event(self):
        if self.event_type not in {EventType.consume, EventType.discard, EventType.adjust}:
            raise ValueError("购入请创建新批次；移库及冲正必须走专用接口")
        return self


def data(model: BaseModel) -> dict:
    return model.model_dump(mode="json", exclude_none=True)


@router.get("/ready")
def ready(client: Client):
    """只读验证网关认证、RPC、业务表及词典；不会自动迁移。"""
    return client.rpc("probe")


@router.get("/households/default")
def default_household(client: Client):
    return client.rpc("default_household")


@router.post("/households", status_code=201)
def create_household(payload: HouseholdCreate, client: Client):
    return client.rpc("create_household", data(payload))


@router.get("/households")
def list_households(client: Client):
    return client.rpc("list_households")


@router.get("/ingredients")
def list_ingredients(client: Client, q: str | None = Query(None, max_length=120)):
    return client.rpc("list_ingredients", {"q": q or ""})


@router.post("/ingredients", status_code=201)
def create_ingredient(payload: HttpIngredient, client: Client):
    return client.rpc("create_ingredient", data(payload))


@router.get("/storage/locations")
def list_locations(household_id: UUID, client: Client):
    return client.rpc("list_locations", {"household_id": str(household_id)})


@router.post("/storage/locations", status_code=201)
def create_location(payload: LocationCreate, client: Client):
    return client.rpc("create_location", data(payload))


@router.get("/inventory/batches")
def list_batches(household_id: UUID, client: Client, ingredient_id: UUID | None = None):
    return client.rpc("list_batches", {"household_id": str(household_id), "ingredient_id": str(ingredient_id) if ingredient_id else None})


@router.post("/inventory/batches", status_code=201)
def create_batch(payload: HttpBatch, client: Client, key: Key = None):
    return client.rpc("create_batch", data(payload), key)


@router.post("/inventory/lots/{lot_id}/events", status_code=201)
def create_event(lot_id: UUID, payload: HttpChange, client: Client, key: Key = None):
    return client.rpc("change_inventory", {**data(payload), "lot_id": str(lot_id)}, key)


@router.post("/inventory/events/{event_id}/reverse", status_code=201)
def reverse_event(event_id: UUID, client: Client, key: Key = None):
    return client.rpc("reverse_event", {"event_id": str(event_id)}, key)


@router.get("/inventory/events")
def list_events(household_id: UUID, client: Client, limit: int = Query(100, ge=1, le=500)):
    return client.rpc("list_events", {"household_id": str(household_id), "limit": limit})
