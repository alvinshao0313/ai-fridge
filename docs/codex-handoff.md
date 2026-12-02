# AI Fridge 项目交接说明（供 Codex 接手）

更新日期：2026-12-02

## 1. 用户希望的协作方式

用户希望继续开发 GitHub 仓库 `alvinshao0313/ai-fridge`，并希望将当前 ChatGPT 网页对话的项目工作交给 Codex。用户没有此前准备好的本地项目目录；Codex 应先确认当前工作区是否已连接 GitHub 仓库，必要时指导克隆或打开仓库。

中文优先：代码注释、Docstring、开发文档以简体中文为主，英文作为辅助；代码标识符、数据库字段、API 路径保持英文。

用户希望 AI 主动推进到可测试闭环，不必每个普通开发步骤都询问。但涉及腾讯云付费、账号授权、密钥、数据库密码、删除数据等必须暂停确认。

## 2. 项目目标与已确定决策

AI Fridge 是开源家庭食材库存管理项目，首发微信小程序和支付宝小程序。

- 开源：完全开源；仓库 README 声明 MIT License（注意第三方数据和图片需独立遵守授权）。
- 前端：uni-app + Vue 3 + TypeScript，共用微信/支付宝业务代码。
- 后端：Python + FastAPI + SQLAlchemy 2.x。
- 数据库：PostgreSQL；本地测试支持 SQLite。
- 迁移：Alembic。
- 云端目标：腾讯云 CloudBase，严格 0 元优先。
- 用户暂时同意把家庭账号、成员邀请系统后置，当前通过单人开发默认家庭完成原型。该默认家庭接口不具备多用户隔离，不能用于公开生产服务。
- UI：白色/极浅白背景，清爽手绘便签风，低饱和绿色，橙色提示，简体中文为主。详见 `docs/ui-design.md`。

## 3. 核心业务不变量

1. 同种食材不同采购批次不能自动合并。
2. 一个批次可以拆成多个库存单元，分别放在不同储存位置。
3. 数量和重量是独立计量维度；不可用估算克重冒充实测重量。
4. 库存变化写入事件流水；撤销通过冲正事件完成，不删除历史事件。
5. 幂等请求不能重复扣减。
6. 新鲜度是品质估计，不是食品安全判断。
7. 小票/订单识别结果应先进入待确认流程，用户确认后才形成库存批次。

## 4. 当前已有模块（以仓库代码为准）

- FastAPI 基础应用和 API 路由。
- 家庭、食材、别名、批次、库存单元、储存位置、库存事件、新鲜度规则、购物导入数据模型。
- 库存变更服务、冲正和幂等逻辑（需要测试审查）。
- uni-app 前端骨架：首页、库存列表、批次详情、添加食材、消耗记录页面。
- 单人开发模式默认家庭 API。
- 常见食材 JSON 种子数据（仓库文件称首批 69 种；请实际核对条目数）。
- CloudBase HTTP 云函数启动脚本和 GitHub Actions ZIP 构建工作流。
- 中文文档：架构、路线图、微信本地测试、CloudBase 部署、UI 设计。

## 5. CloudBase 当前云端状态（来自用户截图和对话）

用户已在腾讯云 CloudBase 控制台手动创建：
- 环境 ID：`anxious-grouse-d0gs5idzlb75aed0e`
- 地域：上海（控制台函数域名显示 ap-shanghai）
- 套餐：云开发体验版，创建时订单金额显示 0.00 元；体验环境有期限。
- PostgreSQL：运行中，版本 PostgreSQL 17.11，微型共享 CPU/内存实例。
- PostgreSQL 的 SQL 编辑器可以成功执行 SELECT，`public` schema 初始无业务表。
- SQL 查询返回的数据库名称：`postgres-lt5mjyn4`（务必以控制台查询原文为准；早先截图有字母数字易混淆）。
- SQL 查询返回的用户名：`cloudbase_postgres_postgres_lt5mjyn4`（同样以控制台原文为准）。
- SQL 查询 `inet_server_addr()` 返回 `28.16.173.114`，`inet_server_port()` 返回 `50389`。这只是数据库会话服务器地址，不保证是外部客户端连接入口；必须核对 CloudBase 官方提供的直连 Host/Port 和网络限制后再用。
- 用户已创建服务端 API Key，但不得索要或记录其内容。
- CloudBase HTTP 网关已开启，控制台展示默认域名。用户截图顶部提示 HTTP 网关未来有请求/出流量计费调整；严格 0 元要求下必须先确认当前免费额度覆盖情况。
- 用户创建 HTTP Python 云函数：名称 `ai-fridge-api`，函数 ID `lam-kifdc099`，运行时 Python 3.10，监听端口 9000，内存 256MB，初始化超时 65 秒，执行超时调整为 30 秒；公网访问开启，固定出口 IP 关闭，VPC 关闭，WebSocket 关闭，自定义静态并发关闭。
- 用户在函数环境变量页面填写了 `PG_HOST=28.16.173.114`、`PG_PORT=50389`、`PG_DATABASE=postgres-lt5mjyn4`、`PG_USER=cloudbase_postgres_postgres_lt5mjyn4`、`PG_SSLMODE=require`、`APP_ENV=production`，并自行填写了 `PG_PASSWORD`。密码没有提供给助手，绝不可索要。
- 用户上传 GitHub Actions 生成的部署 ZIP，并点击部署；当前没有足够证据确认该 ZIP 已成功发布或 FastAPI 已启动。在线开发页仍显示 Hello World 模板，不能据此判定 ZIP 上传失败，因为在线编辑和上传部署是不同入口。需要检查“版本及流量”和“日志”。
- 当前未确认云函数能否访问 PostgreSQL。不能运行迁移，不能把数据库当作已连接。

## 6. 非常重要：当前代码中已发现的部署风险

最新仓库代码需要先审查，不能直接继续要求用户部署：

- `backend/app/core/config.py` 已支持 `PG_HOST/PG_PORT/PG_DATABASE/PG_USER/PG_PASSWORD/PG_SSLMODE` 并通过 SQLAlchemy `URL.create` 构造 PostgreSQL URL。
- `backend/app/core/database.py` 曾有 `settings.database_url.startswith("sqlite")`，而 `database_url` 现在可为 None。该问题已在提交 `665fb5db0a9a0877082ebc8b3d85ff7e175bb2e8` 修正为先解析 URL 再判断 SQLite。请确认此提交在当前分支，并检查它之后是否重新触发 GitHub Actions 构建。
- 用户上传的 ZIP 很可能是较早的 artifact，早于 `config.py` 的 PG_* 支持和上述 database.py 修复。必须重新构建并上传最新 artifact，不要让用户继续使用旧 ZIP。
- `backend/scf_bootstrap` 使用固定解释器路径 `/var/lang/python3/bin/python3`，需要根据 CloudBase Python 3.10 HTTP 云函数官方运行时确认路径；不能假定兼容。
- `requirements-cloudbase.txt` 引入 `requirements.txt`，其中 `uvicorn[standard]`、`psycopg[binary]` 包含平台相关 wheel。GitHub Actions 构建在 ubuntu runner，运行时架构兼容性需检查。
- GitHub Actions 的当前 workflow 在 push backend/** 时自动构建 ZIP，Artifact 保留 7 天。当前工作流 action 有 Node 20 deprecation warning（非失败）。
- CloudBase 创建函数模板最初是 HTTP Python Hello World。用户后来通过“上传代码”选择了约 28.6MB 的 ZIP 并点击部署；但部署状态尚未从版本或日志中确认。
- CloudBase 的 HTTP 网关可能产生额外费用；创建函数显示 0 元不代表调用、响应出流量、PostgreSQL、存储等所有资源永远免费。每一步先核对价格和体验版额度。

## 7. 建议 Codex 接手后的首要工作

按顺序推进，不要立即要求用户继续点控制台：

1. 打开当前仓库和分支，确认工作区干净、最新 commit。
2. 阅读并审查 `backend/app/core/config.py`、`database.py`、`scf_bootstrap`、requirements 和 CloudBase build workflow。
3. 增加配置单元测试：SQLite 默认、本地 DATABASE_URL、PG_* 参数、特殊字符密码 URL 编码。
4. 运行 pytest、lint/typecheck（项目现有工具为准）。
5. 修复 CloudBase Python 3.10 启动入口和依赖打包，保证 ZIP 根目录结构正确。
6. 更新 GitHub Actions，成功后下载新 artifact；给出准确上传步骤。
7. 提供只读 DB connectivity probe（不要在函数冷启动自动执行 Alembic）。
8. 核实 CloudBase PostgreSQL 连接文档、外网/内网访问策略、Host/Port、TLS 证书要求；不要把 `inet_server_addr()` 当作客户端连接地址。
9. 只有在连接成功后，才由受控一次性迁移执行 Alembic 和食材 seed；先备份，禁止自动删表。
10. 最后验证 `/health`、数据库探针、`/api/v1/ingredients`，再接入小程序 HTTPS API。

## 8. 安全与用户交互

- 不索要密码、API Key、SecretId、SecretKey。
- 不把用户密钥写入 GitHub、部署 ZIP、前端包或文档。
- 不执行会造成收费的动作，不升级套餐。
- 不将开发默认家庭 API 暴露给公网真实用户；完成身份认证和家庭授权之前，仅做受控测试。
- 用户没有要求自动部署时，不可声称已部署；需要用户在腾讯云控制台上传、点击保存或部署时，给出明确一步一操作指引。
- 目前用户使用中文沟通，回复以简体中文为主。
