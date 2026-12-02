"""FastAPI 应用入口。数据库结构由 Alembic 管理，不在应用导入时自动建表。"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from app.core.db_errors import database_exception_handler
from app.core.config import settings
from app.routers import api_router

app = FastAPI(title=settings.app_name, version="0.1.0", description="家庭食材库存管理 API（Household food inventory API）")
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origin_list,
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)
# 通过固定错误码定位数据库问题，避免返回含凭证或 SQL 的原始异常。
app.add_exception_handler(SQLAlchemyError, database_exception_handler)
app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/health")
def health():
    """健康检查接口，供容器编排和监控探测使用。"""
    return {"status": "ok", "version": "0.1.0"}
