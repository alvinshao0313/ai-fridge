# CloudBase 微型 PostgreSQL：HTTPS 接入

中文为主 / English summary below。当前为受控单人测试版，不是正式多用户服务。

## 架构及兼容性

设置 `DATABASE_BACKEND=cloudbase_http` 后，FastAPI 通过 HTTPS 访问
`https://<环境ID>.api.tcloudbasegateway.com/v1/rdb/rest/rpc/ai_fridge_v1`。
不会创建 SQLAlchemy 引擎，不使用 PG_HOST/PG_PORT，也不回退到 SQLite。
原本地开发和直连模式保留，默认 `sqlalchemy`。

现有 API 路径继续可用。批次创建、库存变更、冲正各在一次 RPC 事务中完成。
使用 NUMERIC 计算库存；按家庭作用域检查幂等键，相同键不同请求返回 409。
暂不开放通用 purchase/move_in/move_out 事件；新购必须创建批次，移库需专门事务接口。

## 浏览器部署：三步

### 1. 初始化数据库

打开构建产物中的 `ai-fridge-cloudbase-http-init.sql`，复制全部内容到
CloudBase → PostgreSQL → SQL 编辑器，以管理员身份执行。

脚本创建业务表、RPC、RLS 权限和 69 种内置食材，不包含密码，不操作云资源规格。
首次成功应返回 `schema_version=cloudbase_http_v1`、`ingredient_count=69`。
重复执行不会重置库存或重复种子；已有自定义食材时数量可能超过 69。

如果发现由其他迁移创建的同名表，脚本会拒绝继续，不删除、不覆盖。
不要通过删表规避检查，不要在此库运行旧 Alembic downgrade。
HTTP 模式使用版本化 SQL 管理迁移；原 Alembic 仍用于独立本地/直连数据库，不伪造迁移版本。

### 2. 保存云函数环境变量

| Key | Value |
|---|---|
| APP_ENV | production |
| DATABASE_BACKEND | cloudbase_http |
| CLOUDBASE_ENV_ID | anxious-grouse-d0gs5idzlb75aed0e |
| CLOUDBASE_API_KEY | 之前创建的服务端 API Key，仅在控制台填写 |
| AI_FRIDGE_TEST_TOKEN | 自行生成的至少 32 位随机测试口令，与数据库密码/API Key 不同 |

旧 PG_* 和 PGCONNECT_TIMEOUT 可以暂时保留，HTTP 模式不使用它们。
不要调整公网数据库、VPC、SSL、实例规格或套餐。

测试口令仅在控制台测试请求里使用，不写入小程序、URL、Git 或聊天。
API Key 对应 service_role，可绕过 RLS，只能保存在后端。
这不是完整用户认证：持有测试口令者可访问整个测试厨房，正式多用户必须另外实现授权。

### 3. 上传新 ZIP，带请求头测试

上传成功构建对应的内部 `ai-fridge-cloudbase-http.zip`，不是 GitHub 外层 Artifact ZIP。
函数保持 Python 3.10、9000 端口、30 秒执行超时。不要部署旧 Hello World 在线编辑草稿。

先 GET `/health/build`：应看到新 commit 及 `database_backend=cloudbase_http`。
再 GET `/api/v1/ready`，在测试面板的请求 Headers 添加：

```
X-AI-Fridge-Test-Token: 你在云函数里设置的测试口令
```

预期返回：

```json
{"status":"ok","database":"postgresql","backend":"cloudbase_http","schema_version":"cloudbase_http_v1","mode":"single_user_test","ingredient_count":69}
```

随后 GET `/api/v1/ingredients?q=番茄`，携带相同测试请求头。
`/health` 本身不访问数据库；`/api/v1/ready` 才验证实际 HTTPS/RPC 连接。

## 库存闭环验收

所有 `/api/v1/*` 请求都必须带测试请求头。

1. GET `/api/v1/households/default` 获取家庭 ID。
2. GET `/api/v1/ingredients?q=番茄` 获取食材 ID。
3. POST `/api/v1/inventory/batches`：分别创建 5 个/750g 和 3 个/450g 两批。
4. POST `/api/v1/inventory/lots/{lot_id}/events`：第一批 consume，count_delta=-2、weight_delta_g=-300。
5. GET 批次清单：第一批剩 3 个/450g，第二批仍 3 个/450g，两个批次 ID 不同。
6. 使用相同 Idempotency-Key 重发同一个扣减请求：不重复扣减。
7. POST `/api/v1/inventory/events/{event_id}/reverse`：只恢复第一批，保留原始流水。

创建批次 JSON（替换两个 ID）：

```json
{"household_id":"家庭ID","ingredient_id":"食材ID","purchased_at":"2026-12-02T00:00:00Z","initial_count":5,"initial_weight_g":750,"quantity_unit":"个","source_type":"manual"}
```

可能重试的库存写入应提供并保留 Idempotency-Key。网络超时后结果可能未知，不能换新键重试。
旧小程序尚未接入正式身份认证及可靠重试，本次不能宣称前端已上线。

## 错误定位

- TEST_ACCESS_NOT_CONFIGURED：函数缺少至少 32 位测试口令。
- TEST_ACCESS_DENIED：请求头缺少或不匹配。
- CLOUDBASE_CONFIG_MISSING：环境 ID 或服务端 API Key 未配置。
- CLOUDBASE_AUTH_FAILED：API Key 不正确、过期或环境不匹配。
- DB_SCHEMA_NOT_INITIALIZED：先执行 SQL，等待 Schema Cache 刷新。
- CLOUDBASE_PERMISSION_DENIED：核对 service_role 权限，不要关闭 RLS。
- CLOUDBASE_HTTP_TIMEOUT：HTTPS 网关超时，不是 PG_HOST 直连超时。
- IDEMPOTENCY_CONFLICT：同一键被用于不同操作或参数。

## 安全与费用边界

所有业务表启用 RLS；不给 anon/authenticated 表读写或 RPC 执行权限。
RPC 使用 SECURITY INVOKER，仅 service_role 可执行。不创建匿名初始化接口，不在冷启动迁移。

CI 使用一次性 PostgreSQL 17 容器验证事务、回滚、并发超扣、重复请求、冲正及权限。
HTTP 请求测试使用 MockTransport，不代表真实 CloudBase 凭证已验证。
代码构建及 SQL 测试都不连接用户云端数据库。实际 SQL 初始化及密钥填写仍由用户完成。

不升级套餐，不新建固定 IP 或付费实例。HTTPS API 仍消耗环境资源额度，不能保证无限免费。
不进行持续轮询、压测或无限重试；免费额度不足则停止。

## 官方依据

- https://docs.cloudbase.net/database/postgresql/connecting-to-postgresql
- https://docs.cloudbase.net/database/postgresql/http/rpc
- https://docs.cloudbase.net/database/postgresql/functions
- https://docs.cloudbase.net/authentication-v2/auth/auth-pg

## English

Select cloudbase_http, configure a server-side API Key and a separate private test token, execute the generated SQL
once in the console, then upload the tested ZIP. RPC protects atomic stock changes and idempotency.
This is a single-user test backend, not production authentication. Cloud connectivity must be verified separately.
