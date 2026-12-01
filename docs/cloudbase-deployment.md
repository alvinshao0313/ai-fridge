# 腾讯云 CloudBase 零预算部署指南

> English: Zero-budget deployment guide for Tencent CloudBase.

## 1. 部署架构

V0.1 继续使用 FastAPI + SQLAlchemy + PostgreSQL，不重写业务层。

- CloudBase PG 模式环境：提供 PostgreSQL。
- CloudBase HTTP 云函数：运行 FastAPI，监听 9000 端口。
- CloudBase 云存储：后续保存小票和食材照片。
- 微信 / 支付宝小程序：调用同一套 HTTPS API。

**重要：** 当前新建的 CloudBase PostgreSQL 模式环境不支持云托管，因此使用 HTTP 云函数，而不是容器云托管。CloudBase 官方云函数文档列出 FastAPI 为支持框架。

## 2. 免费额度与费用边界

官方免费体验版当前提供每月 3,000 资源点，每个云开发账号可创建一个免费体验环境，单次体验期限及续期规则以控制台为准。

免费环境不支持资源包加购和开启按量付费。资源点用尽后不能假设服务仍可持续运行。

部署前必须在控制台确认：
- 环境套餐显示免费体验版 / ¥0。
- PostgreSQL、HTTP 云函数和云存储在当前环境可用。
- 不启用任何付费套餐、资源包、预置并发或独立实例。
- 账单与资源点用量页面可查看。
- 如控制台提示升级或付费，停止操作，不要确认升级。

免费额度不是永久生产承诺。小程序发布上线可能触发免费环境到期规则，当前只将其用于开发测试。

## 3. 创建 CloudBase 环境

1. 注册并完成腾讯云账号实名认证。
2. 打开 https://tcb.cloud.tencent.com/ 进入 CloudBase 控制台。
3. 创建一个免费体验环境。
4. 数据库类型选择 PostgreSQL（新建环境当前默认 PG 模式）。
5. 选择离开发者和目标用户较近、且免费环境可用的地域。
6. 记录环境 ID、数据库连接信息和 HTTP 云函数入口信息。
7. 不要把数据库密码提交到 GitHub。

如果账号没有免费体验环境资格或控制台要求付费，先停止并反馈，不要自行购买。

## 4. 初始化 PostgreSQL

在 CloudBase PostgreSQL 控制台创建数据库用户和数据库，记录连接参数：
- DB_HOST
- DB_PORT
- DB_NAME
- DB_USER
- DB_PASSWORD
- DB_SSLMODE

将连接串作为 HTTP 云函数环境变量 DATABASE_URL 配置。建议使用 URL 编码后的密码，格式：

```text
postgresql+psycopg://USER:PASSWORD@HOST:PORT/DBNAME?sslmode=require
```

生产环境必须启用 TLS。不要在客户端小程序中放数据库连接串。

数据库初始化和迁移建议在可信的本地管理环境执行：

```bash
cd backend
export DATABASE_URL='postgresql+psycopg://...'
alembic upgrade head
python scripts/seed_ingredients.py
```

不要在每次 HTTP 云函数冷启动时执行 Alembic 迁移或种子导入。

## 5. 部署 FastAPI HTTP 云函数

本仓库已提供 `backend/scf_bootstrap`，用于启动 Uvicorn 并监听 CloudBase HTTP 云函数要求的 9000 端口。官方 FastAPI 指南要求依赖随部署包提供，或在控制台启用自动安装；本项目采用依赖随包的方式。

部署包根目录应包含：
- `scf_bootstrap`
- `app/`
- `migrations/`（如部署包需要迁移代码）
- Python 依赖

使用仓库脚本构建部署 ZIP：

```bash
bash backend/deploy/cloudbase/build.sh
```

生成文件：`backend/.cloudbase-build/ai-fridge-http-function.zip`。建议在 Linux / WSL2 中构建，以保证二进制依赖与云端运行环境兼容。上传 ZIP 时选择 Python 3.11 HTTP 云函数，启动脚本使用包内 `scf_bootstrap`。依赖已放入 `third_party/`，启动脚本会将其加入 `PYTHONPATH`。详细说明见 `backend/deploy/cloudbase/README.md`。

环境变量：
- `APP_ENV=production`
- `DATABASE_URL`：CloudBase PostgreSQL 连接串
- `CORS_ORIGINS`：实际 H5 管理端来源；小程序 API 不依赖浏览器 CORS
- `API_V1_PREFIX=/api/v1`

HTTP 云函数的 URL、访问服务配置、函数超时和内存设置按控制台当前免费体验版可选项设置。不要开启预置并发。

## 6. 微信小程序请求域名

1. 获取 HTTP 云函数或 HTTP 访问服务的 HTTPS 域名。
2. 在微信公众平台小程序后台的「开发管理 → 开发设置 → 服务器域名」配置 request 合法域名。
3. 真机测试必须使用 HTTPS 合法域名。
4. 小程序 `src/config/index.ts` 中将 API 地址设置为：

```text
https://你的云函数域名/api/v1
```

开发者工具中的「不校验合法域名」仅用于本地调试，不代表线上可使用 HTTP。

## 7. 本地与云端保持同一套代码

本地开发仍然使用 Docker Compose + PostgreSQL。云端只改变 `DATABASE_URL` 和 API Base URL，不改变库存业务逻辑。

本地测试：
```bash
docker compose up --build
```

云端测试：
- 调用 `/health`
- 调用 `/docs`
- 调用 `/api/v1/ingredients`
- 创建测试家庭和批次
- 执行消耗与冲正测试

## 8. 费用和安全检查清单

- [ ] CloudBase 环境确认是免费体验版，价格 ¥0。
- [ ] 未点击升级个人版或开启按量付费。
- [ ] 未购买云托管固定实例、预置并发或资源包。
- [ ] PostgreSQL 使用免费环境共享资源，不创建独立付费实例。
- [ ] 设置资源点用量检查提醒（如免费版支持）。
- [ ] 数据库密码只保存在云函数环境变量。
- [ ] API 尚未完成认证和家庭授权前，不存储真实个人数据，不公开分享测试 URL。
- [ ] 定期导出数据库备份；免费环境不等于具备长期备份保障。

## 9. 当前限制

V0.1 默认家庭接口仅为单人开发模式，不具备多用户隔离。即使 API 域名为 HTTPS，也不代表已经具备生产安全性。

小票 OCR、微信身份认证、家庭成员授权、云存储上传接口和支付宝正式域名配置均属于后续工作。

## 10. 官方资料

- CloudBase 产品与环境：https://cloud.tencent.com/document/product/876
- CloudBase 资源点价格：https://cloud.tencent.com/document/product/876/127357
- CloudBase PostgreSQL：https://cloud.tencent.com/document/product/876/140681
- CloudBase HTTP 云函数 Python 快速开始：https://docs.cloudbase.net/cloud-function/quickstart/httpfunc/python
- CloudBase FastAPI 部署指南：https://docs.cloudbase.net/cloud-function/frameworks-examples/fastapi
- CloudBase 云函数：https://cloud.tencent.com/document/product/876/46899
- SCF Web 函数：https://cloud.tencent.com/document/product/583/56124
