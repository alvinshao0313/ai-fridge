# CloudBase 部署指南

## 当前环境请使用 HTTPS 方案

AI Fridge 当前使用微型共享 PostgreSQL，参见 [CloudBase HTTPS 接入说明](cloudbase-http-setup.md)。
此前本文件介绍的 PG_HOST/PG_PORT TCP 直连流程不适用于当前接入方案，不再要求寻找或开启数据库公网。
SQL 编辑器返回的 inet_server_addr/inet_server_port 不是给应用使用的保证可达入口。

新版本保留 FastAPI，用服务端 API Key 调用 CloudBase 官方 PostgREST RPC；不需要升级数据库。
部署所需 ZIP 和初始化 SQL 都由 GitHub Actions 生成。用户不需要本地 Codex、Python 或 Docker。

首次顺序：执行初始化 SQL → 配置环境变量 → 上传通过测试的新 ZIP → 带测试请求头访问 /api/v1/ready。
密钥仅在云函数环境变量保存，不发聊天，不入 Git，不放前端。严格不购买资源，额度用尽时停止。

## 本地/独立数据库

原 SQLAlchemy + Alembic 路线仍用于本地开发或另外提供的可直连 PostgreSQL。
不要把不同迁移方式混用在同一个未核对的数据库上。

## English

Use the HTTPS guide for the current shared CloudBase database. The previous direct-TCP deployment instructions
are superseded for this environment. Local SQLAlchemy development remains available.
