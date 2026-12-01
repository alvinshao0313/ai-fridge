"""初始数据库结构（Initial AI Fridge schema）。

这是项目的基线迁移。后续结构变更请使用 Alembic 新建独立迁移，
不要修改已经发布并被部署环境使用的历史迁移。
"""
from alembic import op
from app.core.database import Base
from app import models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    """创建当前基线版本中的全部数据表。"""
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    """回滚初始版本；仅适用于尚未叠加后续迁移的空白开发数据库。"""
    Base.metadata.drop_all(bind=op.get_bind())
