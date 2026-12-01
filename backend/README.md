# AI Fridge 后端开发指南（Backend Guide）

后端采用 Python 3.11+、FastAPI、SQLAlchemy 2.x 和 Alembic。

> English: The backend is built with FastAPI, SQLAlchemy 2.x, Alembic, and PostgreSQL.

## 本地开发

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=sqlite:///./ai_fridge.db
alembic upgrade head
uvicorn app.main:app --reload
```

接口文档：http://localhost:8000/docs

## Docker 启动

在仓库根目录执行：

```bash
cp .env.example .env
docker compose up --build
```

## 核心模块

- `models.py`：数据库模型。
- `schemas.py`：请求与响应数据校验。
- `routers.py`：HTTP API 路由。
- `services/inventory.py`：库存变更领域逻辑。
- `migrations/`：数据库版本迁移。
- `tests/`：自动化测试。

## 安全提示

V0.1 当前尚未完成用户身份认证和家庭成员授权。请勿将该 API 直接暴露到公网，也不要在未完成授权隔离前存储真实家庭库存数据。

## English

Run the API locally with the commands above. Interactive API documentation is available at `/docs`. Authentication and household-level authorization are not yet complete; do not use this scaffold with sensitive production data.
