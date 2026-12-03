"""FastAPI 入口；启动时不自动创建或迁移数据库。"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from app.core.db_errors import database_exception_handler
from app.core.config import settings

# 只有直连模式才导入 ORM；HTTP 模式不创建 TCP 数据库引擎。
if settings.database_backend == "cloudbase_http":
    from app.cloudbase_routes import router as api_router
else:
    from app.routers import api_router
from app.core.cloudbase_http import CloudBaseError, cloudbase_exception_handler

app = FastAPI(title=settings.app_name, version="0.1.0", description="家庭食材库存管理 API（Household food inventory API）")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list,
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.add_exception_handler(SQLAlchemyError, database_exception_handler)
app.add_exception_handler(CloudBaseError, cloudbase_exception_handler)
app.include_router(api_router, prefix=settings.api_v1_prefix)
if settings.database_backend == "cloudbase_http":
    from app.recipes.routes import router as recipe_router
    app.include_router(recipe_router, prefix=settings.api_v1_prefix)
    from app.cooking.routes import router as cooking_router
    app.include_router(cooking_router, prefix=settings.api_v1_prefix)


@app.get("/health")
def health():
    """存活检查，不检查数据库。"""
    return {"status": "ok", "version": "0.1.0"}


@app.get("/health/build")
def build_info():
    """只返回部署版本和访问方式，不泄露连接配置或密钥。"""
    import json
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "BUILD_INFO.json"
    commit = json.loads(path.read_text()).get("commit", "unknown") if path.exists() else "development"
    return {"commit": commit, "database_backend": settings.database_backend}
