import uuid
from datetime import datetime
from pydantic import BaseModel, Field, model_validator
from app.models import Confidence, EventType, StorageType


class HouseholdCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class IngredientCreate(BaseModel):
    canonical_name: str = Field(min_length=1, max_length=120)
    category: str = "other"
    default_unit: str = "g"
    countable: bool = False
    density_g_per_unit: float | None = Field(default=None, gt=0)


class LocationCreate(BaseModel):
    household_id: uuid.UUID
    parent_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=120)
    storage_type: StorageType = StorageType.fridge


class BatchCreate(BaseModel):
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
        if self.initial_weight_g is None and self.initial_count is None:
            raise ValueError("At least one initial measurement is required")
        return self


class InventoryChange(BaseModel):
    weight_delta_g: float | None = None
    count_delta: float | None = None
    quantity_unit: str | None = None
    event_type: EventType = EventType.adjust
    source_type: str = "manual"
    confidence: Confidence = Confidence.user_confirmed
    note: str | None = None

    @model_validator(mode="after")
    def validate_change(self):
        if self.weight_delta_g is None and self.count_delta is None:
            raise ValueError("At least one stock delta is required")
        if self.weight_delta_g == 0 and self.count_delta == 0:
            raise ValueError("Stock change cannot be zero")
        if self.event_type in {EventType.consume, EventType.discard, EventType.move_out}:
            if any(v is not None and v > 0 for v in (self.weight_delta_g, self.count_delta)):
                raise ValueError("This event requires negative deltas")
        if self.event_type in {EventType.purchase, EventType.move_in}:
            if any(v is not None and v < 0 for v in (self.weight_delta_g, self.count_delta)):
                raise ValueError("This event requires positive deltas")
        return self
