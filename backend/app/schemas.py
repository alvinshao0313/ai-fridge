"""API 请求数据模型（Pydantic Schemas）。

字段名保持英文以兼容客户端；校验提示优先中文，并附英文关键词便于排查。
"""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.models import Confidence, EventType, StorageType


class HouseholdCreate(BaseModel):
    """创建家庭的请求。"""
    name: str = Field(min_length=1, max_length=120, description="家庭名称 / Household name")


class IngredientCreate(BaseModel):
    """创建标准食材词典条目。"""
    canonical_name: str = Field(min_length=1, max_length=120, description="食材标准名称 / Canonical ingredient name")
    category: str = "other"
    default_unit: str = "g"
    countable: bool = False
    density_g_per_unit: float | None = Field(default=None, gt=0, description="单个计数单位的估算克重，不是实测值")


class LocationCreate(BaseModel):
    """创建家庭储存位置。"""
    household_id: uuid.UUID
    parent_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=120)
    storage_type: StorageType = StorageType.fridge


class BatchCreate(BaseModel):
    """创建一次独立采购批次；至少提供数量或重量之一。"""
    household_id: uuid.UUID
    ingredient_id: uuid.UUID
    purchased_at: datetime
    source_type: str = "manual"
    initial_weight_g: float | None = Field(default=None, ge=0)
    initial_count: float | None = Field(default=None, ge=0)
    quantity_unit: str | None = None
    storage_location_id: uuid.UUID | None = None
    weight_confidence: Confidence | None = None
    count_confidence: Confidence | None = None

    @model_validator(mode="after")
    def require_measurement(self):
        """禁止创建没有任何初始计量信息的库存批次。"""
        if self.initial_weight_g is None and self.initial_count is None:
            raise ValueError("数量和重量至少填写一项（At least one initial measurement is required）")
        return self


class InventoryChange(BaseModel):
    """库存变更请求。正数表示增加，负数表示减少。"""
    weight_delta_g: float | None = None
    count_delta: float | None = None
    quantity_unit: str | None = None
    event_type: EventType = EventType.adjust
    source_type: str = "manual"
    confidence: Confidence = Confidence.user_confirmed
    note: str | None = None

    @model_validator(mode="after")
    def validate_change(self):
        """检查计量值、事件类型和增减方向是否匹配。"""
        if self.weight_delta_g is None and self.count_delta is None:
            raise ValueError("数量或重量至少填写一项（At least one stock delta is required）")
        if all(value is None or value == 0 for value in (self.weight_delta_g, self.count_delta)):
            raise ValueError("库存变化不能为零（Stock change cannot be zero）")
        # reverse 只能由专用冲正接口创建，避免客户端伪造审计关系。
        if self.event_type == EventType.reverse:
            raise ValueError("请使用专用冲正接口（Use the event reversal endpoint）")
        if self.event_type in {EventType.consume, EventType.discard, EventType.move_out}:
            if any(value is not None and value > 0 for value in (self.weight_delta_g, self.count_delta)):
                raise ValueError("消耗、丢弃和移出事件必须使用负数（Negative deltas required）")
        if self.event_type in {EventType.purchase, EventType.move_in}:
            if any(value is not None and value < 0 for value in (self.weight_delta_g, self.count_delta)):
                raise ValueError("购入和移入事件必须使用正数（Positive deltas required）")
        return self
