"""跨数据库访问方式共享的领域枚举。"""
import enum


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
