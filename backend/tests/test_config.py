"""数据库配置回归测试；仅解析连接参数，不连接任何远端数据库。"""
import pytest
from sqlalchemy.engine import make_url

from app.core.config import Settings


@pytest.fixture(autouse=True)
def clean_database_environment(monkeypatch):
    """确保测试结果不受开发机或 CI 的真实凭证影响。"""
    for name in ("DATABASE_URL", "PG_HOST", "PG_PORT", "PG_DATABASE", "PG_USER", "PG_PASSWORD", "PG_SSLMODE"):
        monkeypatch.delenv(name, raising=False)


def test_local_default_is_sqlite():
    settings = Settings(_env_file=None)
    assert settings.resolved_database_url == "sqlite:///./ai_fridge.db"


def test_explicit_url_takes_precedence():
    settings = Settings(_env_file=None, database_url="sqlite://", pg_host="unused.invalid")
    assert settings.resolved_database_url == "sqlite://"


def test_pg_environment_and_special_password(monkeypatch):
    password = "test-only:@/#%?+"
    values = {
        "PG_HOST": "db.example.invalid", "PG_PORT": "5432",
        "PG_DATABASE": "test_inventory", "PG_USER": "test_user",
        "PG_PASSWORD": password, "PG_SSLMODE": "require",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    url = make_url(Settings(_env_file=None).resolved_database_url)
    assert url.drivername == "postgresql+psycopg"
    assert url.host == values["PG_HOST"]
    assert url.port == 5432
    assert url.database == values["PG_DATABASE"]
    assert url.username == values["PG_USER"]
    assert url.password == password
    assert url.query["sslmode"] == "require"
