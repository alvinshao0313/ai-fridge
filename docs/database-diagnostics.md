# 数据库故障诊断（Database diagnostics）

## 为什么增加此补丁

云函数平台的调用状态 200 与应用 HTTP 响应码不是同一层。应用返回 HTTP 500 时，平台仍可能记录一次完成的调用。此前截图中请求约 5248 毫秒结束，尚无驱动异常证据，不能直接认定密码错误或查询缓慢。

CloudBase 默认采集标准输出；当前部署包中的 Uvicorn 将访问日志输出到 stdout，将错误日志输出到 stderr。只看请求链路日志可能看不到具体异常。
官方说明：https://docs.cloudbase.net/cloud-function/debugging/log

## 补丁行为

- `app/core/db_errors.py` 将 SQLAlchemy 异常转成固定中文、英文错误码。
- 只在内存中匹配驱动异常，不输出原始错误、SQL、数据库地址、用户名或密码。
- 响应包含独立生成的 `error.request_id`，与 stdout 中的 `database_request_failed` 记录关联；它不是平台 RequestId。
- 不新增公开诊断接口，不执行数据库迁移，不更改数据库地址、认证或 SSL。
- 不自动重试。保持 `PGCONNECT_TIMEOUT=5` 和函数执行上限 30 秒。
- `/health` 仍只表示应用存活，不证明数据库连接或业务表就绪。

## 使用

本补丁是 Python 代码变更，必须重新构建和部署新 ZIP，仅保存环境变量不会更新代码。上传通过 CI 的内部部署 ZIP 后，测试一次 `GET /api/v1/ingredients`，查看 Body 的 `error.code` 和 `error.message`。不要在旧的在线 Hello World 草稿中点击部署。

| 错误码 | 所表示的故障种类 |
|---|---|
| DB_CONNECTION_TIMEOUT | 数据库驱动报告连接超时；继续核对官方连接入口及网络路径 |
| DB_CONNECTION_REFUSED | 连接被拒绝 |
| DB_HOST_UNRESOLVED | 主机名解析失败 |
| DB_NETWORK_UNREACHABLE | 网络不可达 |
| DB_AUTH_FAILED | 数据库身份认证失败 |
| DB_ACCESS_REJECTED | 数据库访问策略拒绝连接 |
| DB_TLS_ERROR | TLS/SSL 协商错误；不要擅自禁用加密 |
| DB_DATABASE_NOT_FOUND | 数据库名称不匹配 |
| DB_SCHEMA_NOT_INITIALIZED | 缺少业务表或字段；先确认目标库，再进行受控迁移 |
| DB_PERMISSION_DENIED | 账号权限不足 |
| DB_POOL_TIMEOUT | 等待连接池空闲连接超时，与建立网络连接超时不同 |
| DB_QUERY_CANCELED | 查询被取消或触发时限，不等于网络故障 |
| DB_ERROR / DB_CONNECTION_UNAVAILABLE | 现有分类不足，不能凭此臆测根因 |

这些是故障分类，不是云端根因已查明的承诺。特别是 `inet_server_addr()` / `inet_server_port()` 返回 SQL 会话服务端信息，不保证是云函数可用的连接入口。连接参数以 CloudBase 控制台及官方文档为准：
https://docs.cloudbase.net/database/postgresql/connecting-to-postgresql

当前仍未完成多用户认证与授权，只用于受控测试，不应公开供真实用户使用。本补丁不创建或升级任何云资源。

## English

Database failures return fixed, sanitized error codes and an application-generated request ID. No raw exception, SQL, connection URL or credential is returned or logged by this handler. A new deployment is required. The patch improves observability; it does not establish CloudBase database connectivity.
