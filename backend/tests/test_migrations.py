"""仅在临时 SQLite 文件中验证迁移，禁止访问云端资源。"""
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.core.config import settings


@pytest.mark.parametrize("explicit_url", [False, True])
def test_upgrade_on_empty_local_database(tmp_path, monkeypatch, explicit_url):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "pg_host", None)
    monkeypatch.setattr(settings, "database_url", "sqlite:///./migration-test.db" if explicit_url else None)
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "migrations"))
    command.upgrade(config, "head")
    # 重复升级应为空操作；不能重建已有表。
    command.upgrade(config, "head")
    engine = create_engine(settings.resolved_database_url)
    try:
        names = set(inspect(engine).get_table_names())
        assert {"households", "ingredients", "ingredient_batches", "inventory_lots", "inventory_events", "alembic_version"} <= names
    finally:
        engine.dispose()
