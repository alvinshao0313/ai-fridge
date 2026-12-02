"""应用配置；支持本地 SQLite、PostgreSQL 直连和 CloudBase HTTPS。"""
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    """应用配置；环境变量优先级高于默认值。"""
    app_name: str = "AI Fridge API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    # HTTP 模式完全忽略 PG_HOST/PG_PORT，不会偷偷回退到 SQLite。
    database_backend: Literal["sqlalchemy", "cloudbase_http"] = "sqlalchemy"
    cloudbase_env_id: str | None = None
    cloudbase_api_key: SecretStr | None = None
    ai_fridge_test_token: SecretStr | None = None
    cloudbase_http_timeout: float = Field(default=10, ge=1, le=20)
    database_url: str | None = None
    pg_host: str | None = None
    pg_port: int = 5432
    pg_database: str | None = None
    pg_user: str | None = None
    pg_password: str | None = None
    pg_sslmode: str = "require"
    cors_origins: str = "http://localhost:5173"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def resolved_database_url(self) -> str:
        """直连模式优先用 DATABASE_URL；否则安全拼接 PG_* 参数。"""
        if self.database_url:
            return self.database_url
        if self.pg_host and self.pg_database and self.pg_user and self.pg_password:
            url = URL.create(
                drivername="postgresql+psycopg", username=self.pg_user,
                password=self.pg_password, host=self.pg_host, port=self.pg_port,
                database=self.pg_database,
                query={"sslmode": self.pg_sslmode} if self.pg_sslmode else {},
            )
            return url.render_as_string(hide_password=False)
        return "sqlite:///./ai_fridge.db"

    @property
    def cors_origin_list(self) -> list[str]:
        """将逗号分隔的跨域来源转换为列表。"""
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


settings = Settings()
