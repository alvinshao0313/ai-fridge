# AI Fridge｜智能家庭食材管理

**AI Fridge** 是一个面向家庭厨房的开源食材库存管理项目，计划支持微信小程序、支付宝小程序，并逐步扩展到 H5 与移动端。

> English: AI Fridge is an open-source household food inventory manager for WeChat and Alipay mini-programs.

## 项目目标

帮助家庭低成本地记录「买了什么、放在哪里、还剩多少、何时需要优先使用」，并为后续菜谱推荐和烹饪消耗记录提供可靠的数据基础。

## V0.1 当前范围

- 按购买批次管理食材，同种食材的不同批次不合并。
- 数量与重量分别记录，不将估算重量伪装成实测重量。
- 一个批次可以拆分到多个库存单元和储存位置。
- 库存变化通过事件记录，支持追溯和冲正。
- 支持幂等请求，降低网络重试造成重复扣减的风险。
- 新鲜度是品质估计，不等同于食品安全结论。

## 技术栈

- 前端规划：uni-app、Vue 3、TypeScript
- 后端：Python、FastAPI、SQLAlchemy
- 数据库：PostgreSQL（本地测试可使用 SQLite）
- 迁移：Alembic
- 部署：Docker Compose

## 快速开始（后端）

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=sqlite:///./ai_fridge.db
alembic upgrade head
uvicorn app.main:app --reload
```

接口文档： http://localhost:8000/docs

使用 Docker：在仓库根目录执行 `cp .env.example .env`，然后执行 `docker compose up --build`。

详细说明见 [后端开发指南](backend/README.md)。

## 文档导航

- [产品需求与实现设计（含前后端与 AI 分工）](docs/product-requirements.md)
- [Codex 项目交接说明](docs/codex-handoff.md)
- [AI Agent 协作规范](AGENTS.md)

- [系统架构](docs/architecture.md)
- [开发路线图](docs/roadmap.md)
- [贡献指南](CONTRIBUTING.md)
- [微信小程序本地测试指南](docs/wechat-local-testing.md)
- [腾讯云 CloudBase 零预算部署指南](docs/cloudbase-deployment.md)
- [CloudBase HTTP 云函数部署包构建](backend/deploy/cloudbase/README.md)

## 当前状态

当前仓库处于 V0.1 后端基础开发阶段。小程序前端、OCR 服务、平台登录与生产环境安全授权仍在开发计划中，尚不能视为已完成。

## 开源许可

源代码采用 MIT License。第三方食材数据、图片及食品储存指南应遵循各自的授权和署名要求，不因代码采用 MIT 而自动获得再分发许可。

---

## English

AI Fridge is an open-source household food inventory manager for WeChat and Alipay mini-programs.

V0.1 focuses on batch-based inventory, independent count/weight measurements, storage locations, auditable inventory events, and a reliable backend foundation.

See the Chinese documentation above for setup and project status. English documentation and API descriptions will be added alongside the Chinese version as the project evolves.

## 前端 v3 私有联调

[前端云端接线、图标与交付边界](docs/frontend-cloud-v3.md)。`feat/frontend-cloud-v3` 的 H5 / 微信 / 支付宝共享一个前端工程；默认演示，明确连接后才用真实 API。不要把前端 ZIP 上传到云函数。现有数据库无需为前端重跑初始化 SQL。
