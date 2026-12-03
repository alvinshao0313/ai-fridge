"""新鲜度和整餐实际消耗 API；HTTP 模式专用，沿用单人测试鉴权。"""
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from app.core.cloudbase_http import CloudBaseClient, get_cloudbase_client, require_test_access

router = APIRouter(tags=['新鲜度与烹饪 / Freshness and cooking'], dependencies=[Depends(require_test_access)])
Client = Annotated[CloudBaseClient, Depends(get_cloudbase_client)]
Key = Annotated[str, Header(alias='Idempotency-Key', min_length=1, max_length=100)]
Quantity = Annotated[Decimal, Field(ge=0, le=Decimal('999999999.999'), multiple_of=Decimal('.001'), allow_inf_nan=False)]

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

class FreshnessUpdate(StrictModel):
    household_id: UUID
    expected_version: int = Field(ge=0)
    state: Literal['unknown','normal','use_soon','do_not_use']
    reference_until: AwareDatetime | None = None
    source: Literal['user','package_label'] = 'user'
    condition: Literal['unknown','intact','opened','cut','thawed','cooked'] = 'unknown'
    note: str = Field('', max_length=500)

class CookingItem(StrictModel):
    lot_id: UUID
    expected_version: int = Field(ge=1)
    expected_freshness_version: int = Field(ge=0)
    count_used: Quantity | None = None
    weight_used_g: Quantity | None = None
    quantity_unit: str | None = Field(None,min_length=1,max_length=24)
    confidence: Literal['user_confirmed','measured','estimated'] = 'user_confirmed'

    @model_validator(mode='after')
    def check_amounts(self):
        if not ((self.count_used or 0)>0 or (self.weight_used_g or 0)>0):
            raise ValueError('至少一项实际使用量大于零')
        if self.count_used is not None and not self.quantity_unit:
            raise ValueError('填写使用数量时必须保留库存的计数单位')
        return self

class CookingConfirm(StrictModel):
    household_id: UUID
    recipe_id: str | None = Field(None,min_length=1,max_length=120)
    catalogue_version: str | None = Field(None,min_length=1,max_length=80)
    note: str = Field('',max_length=500)
    items: list[CookingItem] = Field(min_length=1,max_length=50)

    @model_validator(mode='after')
    def unique_items(self):
        if len({i.lot_id for i in self.items}) != len(self.items):
            raise ValueError('同一库存单元应合并成一行实际用量')
        self.items.sort(key=lambda i: str(i.lot_id))
        return self

class CookingReverse(StrictModel):
    household_id: UUID


def write(client: CloudBaseClient, action: str, payload: dict, key: str):
    if not key.strip():
        raise HTTPException(422,'防重复标识不能为空白')
    return client.rpc_v2(action,payload,key)

@router.get('/inventory/snapshot')
def snapshot(household_id: UUID, client: Client):
    """一次读快照；不触发默认厨房创建或任何库存变更。"""
    return client.rpc_v2('snapshot',{'household_id':str(household_id)})

@router.put('/inventory/lots/{lot_id}/freshness')
def save_freshness(lot_id: UUID, payload: FreshnessUpdate, client: Client, key: Key):
    """完整替换该库存单元的参考记录；expected_version 是新鲜度版本，不是库存版本。"""
    return write(client,'set_freshness',{**payload.model_dump(mode='json'),'lot_id':str(lot_id)},key)

@router.post('/cooking-sessions/confirm',status_code=201)
def confirm(payload: CookingConfirm,client: Client,key: Key):
    """只提交用户确认的实际用量，不自动采用菜谱推荐量。"""
    if payload.recipe_id and not payload.catalogue_version:
        raise HTTPException(422,'使用菜谱时请保留推荐响应中的 catalogue_version，便于追溯')
    return write(client,'confirm_cooking',payload.model_dump(mode='json'),key)

@router.get('/cooking-sessions')
def sessions(household_id: UUID,client: Client):
    return client.rpc_v2('list_cooking',{'household_id':str(household_id)})

@router.post('/cooking-sessions/{session_id}/reverse',status_code=201)
def reverse(session_id: UUID,payload: CookingReverse,client: Client,key: Key):
    return write(client,'reverse_cooking',{**payload.model_dump(mode='json'),'session_id':str(session_id)},key)
