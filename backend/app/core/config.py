"""应用配置；支持本地 SQLite、标准 PostgreSQL URL 和 CloudBase PG_* 连接参数。"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    """应用配置；环境变量优先级高于默认值。"""

    app_name: str = "AI Fridge API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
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
        """优先使用 DATABASE_URL；否则从 PG_* 环境变量安全构造连接串。

        使用 SQLAlchemy URL.create 处理密码中的特殊字符，避免手工拼接出错。
        """
        if self.database_url:
            return self.database_url

        if self.pg_host and self.pg_database and self.pg_user and self.pg_password:
            url = URL.create(
                drivername="postgresql+psycopg",
                username=self.pg_user,
                password=self.pg_password,
                host=self.pg_host,
                port=self.pg_port,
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
