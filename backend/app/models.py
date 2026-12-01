"""AI Fridge 核心数据模型。

数据库字段和枚举值使用英文，便于 API、跨端客户端及第三方集成。
业务注释以中文为主，首次出现的领域术语保留英文名称。
"""
import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.database import Base


def new_id() -> uuid.UUID:
    """生成 UUID 主键。"""
    return uuid.uuid4()


def utcnow() -> datetime:
    """返回带 UTC 时区信息的当前时间。"""
    return datetime.now(timezone.utc)


class StorageType(str, enum.Enum):
    """储存环境类型。"""
    fridge = "fridge"
    freezer = "freezer"
    pantry = "pantry"
    other = "other"


class EventType(str, enum.Enum):
    """库存事件类型；事件只追加，不直接覆盖历史。"""
    purchase = "purchase"
    consume = "consume"
    adjust = "adjust"
    move_in = "move_in"
    move_out = "move_out"
    discard = "discard"
    reverse = "reverse"


class Confidence(str, enum.Enum):
    """库存数据可信度来源。"""
    user_confirmed = "user_confirmed"
    measured = "measured"
    estimated = "estimated"
    imported = "imported"


class Household(Base):
    """家庭空间。库存及储存位置均归属于家庭。"""
    __tablename__ = "households"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Ingredient(Base):
    """标准食材词典；此表描述食材种类，不代表用户实际库存。"""
    __tablename__ = "ingredients"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    canonical_name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(60), default="other", nullable=False)
    default_unit: Mapped[str] = mapped_column(String(24), default="g", nullable=False)
    countable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # 单个计数单位的平均克重仅用于估算，不代表实际称重结果。
    density_g_per_unit: Mapped[float | None] = mapped_column(Numeric(12, 3))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class IngredientAlias(Base):
    """食材别名，用于将小票名称、俗称映射到标准食材。"""
    __tablename__ = "ingredient_aliases"
    __table_args__ = (UniqueConstraint("ingredient_id", "alias", name="uq_ingredient_alias"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    ingredient_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ingredients.id", ondelete="CASCADE"), nullable=False)
    alias: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(40), default="seed", nullable=False)


class StorageLocation(Base):
    """家庭自定义储存位置，parent_id 支持冰箱、隔层、收纳盒等树形结构。"""
    __tablename__ = "storage_locations"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    household_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("households.id", ondelete="CASCADE"), index=True, nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("storage_locations.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    storage_type: Mapped[StorageType] = mapped_column(Enum(StorageType), default=StorageType.fridge, nullable=False)
    temperature_min_c: Mapped[float | None] = mapped_column(Numeric(5, 2))
    temperature_max_c: Mapped[float | None] = mapped_column(Numeric(5, 2))
    parent = relationship("StorageLocation", remote_side="StorageLocation.id")


class IngredientBatch(Base):
    """一次购买或入库形成的独立批次；同种食材的不同批次不得合并。"""
    __tablename__ = "ingredient_batches"
    __table_args__ = (Index("ix_batch_household_ingredient_purchase", "household_id", "ingredient_id", "purchased_at"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    household_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("households.id", ondelete="CASCADE"), nullable=False)
    ingredient_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ingredients.id"), nullable=False)
    purchased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), default="manual", nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(255))
    initial_weight_g: Mapped[float | None] = mapped_column(Numeric(12, 3))
    initial_count: Mapped[float | None] = mapped_column(Numeric(12, 3))
    quantity_unit: Mapped[str | None] = mapped_column(String(24))
    weight_confidence: Mapped[Confidence | None] = mapped_column(Enum(Confidence))
    count_confidence: Mapped[Confidence | None] = mapped_column(Enum(Confidence))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    lots = relationship("InventoryLot", back_populates="batch")


class InventoryLot(Base):
    """批次的物理分装单元，例如不同冷冻袋或冰箱隔层。"""
    __tablename__ = "inventory_lots"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ingredient_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    storage_location_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("storage_locations.id", ondelete="SET NULL"))
    current_weight_g: Mapped[float | None] = mapped_column(Numeric(12, 3))
    current_count: Mapped[float | None] = mapped_column(Numeric(12, 3))
    quantity_unit: Mapped[str | None] = mapped_column(String(24))
    # 每次库存变更递增，可用于客户端乐观锁。
    version: Mapped[int] = mapped_column(default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    batch = relationship("IngredientBatch", back_populates="lots")


class InventoryEvent(Base):
    """库存变更流水。撤销通过新增反向事件完成，保留原始审计记录。"""
    __tablename__ = "inventory_events"
    __table_args__ = (
        Index("ix_event_household_created", "household_id", "created_at"),
        UniqueConstraint("household_id", "idempotency_key", name="uq_event_idempotency"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    household_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("households.id", ondelete="CASCADE"), nullable=False)
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ingredient_batches.id"), nullable=False)
    inventory_lot_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("inventory_lots.id"), nullable=False)
    event_type: Mapped[EventType] = mapped_column(Enum(EventType), nullable=False)
    weight_delta_g: Mapped[float | None] = mapped_column(Numeric(12, 3))
    count_delta: Mapped[float | None] = mapped_column(Numeric(12, 3))
    quantity_unit: Mapped[str | None] = mapped_column(String(24))
    source_type: Mapped[str] = mapped_column(String(40), default="manual", nullable=False)
    confidence: Mapped[Confidence] = mapped_column(Enum(Confidence), default=Confidence.user_confirmed, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(100))
    reversed_event_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("inventory_events.id"))
    note: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class FreshnessProfile(Base):
    """食材在特定储存环境和条件下的建议保存规则。"""
    __tablename__ = "freshness_profiles"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    ingredient_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("ingredients.id", ondelete="CASCADE"), nullable=False)
    storage_type: Mapped[StorageType] = mapped_column(Enum(StorageType), nullable=False)
    condition: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    recommended_days_min: Mapped[int | None] = mapped_column()
    recommended_days_max: Mapped[int | None] = mapped_column()
    source_reference: Mapped[str | None] = mapped_column(Text)
    version: Mapped[str] = mapped_column(String(32), default="1", nullable=False)


class ShoppingImport(Base):
    """购物小票或订单的导入任务，确认前不直接增加库存。"""
    __tablename__ = "shopping_imports"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    household_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("households.id", ondelete="CASCADE"), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    platform: Mapped[str | None] = mapped_column(String(60))
    image_reference: Mapped[str | None] = mapped_column(Text)
    raw_ocr_text: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ShoppingImportItem(Base):
    """导入任务中的单条商品识别结果。"""
    __tablename__ = "shopping_import_items"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    import_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("shopping_imports.id", ondelete="CASCADE"), nullable=False, index=True)
    raw_name: Mapped[str] = mapped_column(String(200), nullable=False)
    ingredient_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("ingredients.id"))
    quantity: Mapped[float | None] = mapped_column(Numeric(12, 3))
    unit: Mapped[str | None] = mapped_column(String(24))
    weight_g: Mapped[float | None] = mapped_column(Numeric(12, 3))
    price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
