"""数据库异常的安全分类：响应与 stdout 日志都不包含原始异常、SQL 或凭证。"""
from dataclasses import dataclass
import json
import re
from uuid import uuid4

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import (
    IntegrityError, InterfaceError, OperationalError, SQLAlchemyError,
    TimeoutError as PoolTimeoutError,
)


@dataclass(frozen=True)
class DatabaseFault:
    """可对外展示的固定错误码；不拼接驱动原始错误文本。"""
    code: str
    message: str
    message_en: str
    status_code: int = 503


FAULTS = {
    "timeout": DatabaseFault("DB_CONNECTION_TIMEOUT", "数据库连接超时，请核对连接入口和网络可达性。", "Database connection timed out."),
    "refused": DatabaseFault("DB_CONNECTION_REFUSED", "数据库连接被拒绝，请核对入口、端口和服务状态。", "Database connection was refused."),
    "dns": DatabaseFault("DB_HOST_UNRESOLVED", "数据库主机名无法解析，请核对连接地址。", "Database hostname could not be resolved."),
    "network": DatabaseFault("DB_NETWORK_UNREACHABLE", "数据库网络不可达，请核对网络访问路径。", "Database network is unreachable."),
    "auth": DatabaseFault("DB_AUTH_FAILED", "数据库身份认证失败，请在控制台核对账号和密码，不要在聊天中发送密码。", "Database authentication failed."),
    "access": DatabaseFault("DB_ACCESS_REJECTED", "数据库拒绝该来源的连接，请检查访问策略和连接方式。", "Database access policy rejected the connection."),
    "tls": DatabaseFault("DB_TLS_ERROR", "数据库 TLS/SSL 协商失败，请按控制台要求核对证书和连接设置。", "Database TLS/SSL negotiation failed."),
    "database": DatabaseFault("DB_DATABASE_NOT_FOUND", "指定数据库不存在，请核对数据库名称。", "The configured database does not exist."),
    "schema": DatabaseFault("DB_SCHEMA_NOT_INITIALIZED", "业务表或字段尚未就绪，请先核对数据库目标和迁移状态。", "Required database tables or columns are not ready."),
    "permission": DatabaseFault("DB_PERMISSION_DENIED", "数据库账号缺少本次操作权限。", "Database permission was denied."),
    "limit": DatabaseFault("DB_CONNECTION_LIMIT", "数据库连接数已达上限。", "Database connection limit was reached."),
    "pool": DatabaseFault("DB_POOL_TIMEOUT", "等待数据库连接池空闲连接超时。", "Timed out waiting for a pooled database connection."),
    "query": DatabaseFault("DB_QUERY_CANCELED", "数据库查询被取消或触发查询时限，不能据此认定是网络故障。", "Database query was canceled or exceeded its time limit."),
    "integrity": DatabaseFault("DB_CONSTRAINT_CONFLICT", "数据写入违反约束，请刷新数据后核对操作。", "Database constraint conflict.", 409),
    "connection": DatabaseFault("DB_CONNECTION_UNAVAILABLE", "数据库连接不可用，请结合服务端诊断记录排查。", "Database connection is unavailable."),
    "unknown": DatabaseFault("DB_ERROR", "数据库请求失败，请使用请求编号查询诊断记录。", "Database request failed.", 500),
}


def sqlstate_of(error: SQLAlchemyError) -> str | None:
    """只允许输出标准的五位 SQLSTATE；不输出驱动对象及其属性集合。"""
    original = getattr(error, "orig", None)
    value = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)
    return value if isinstance(value, str) and re.fullmatch(r"[0-9A-Z]{5}", value) else None


def classify_database_error(error: SQLAlchemyError) -> DatabaseFault:
    """优先使用 SQLSTATE；无 SQLSTATE 的连接错误才通过固定短语分类。

    原始文本只用于内存中的匹配，绝不传回客户端或写入日志。分类表示
    驱动报告的故障种类，不等于已经确定故障背后的网络或配置根因。
    """
    if isinstance(error, PoolTimeoutError):
        return FAULTS["pool"]
    state = sqlstate_of(error)
    state_map = {
        "28P01": "auth", "28000": "auth", "3D000": "database",
        "42P01": "schema", "42703": "schema", "42501": "permission",
        "53300": "limit", "57014": "query",
    }
    # 不采用 str(error)：SQLAlchemy 包装对象可能含 SQL 和绑定参数。
    text = str(getattr(error, "orig", "")).lower()
    if "no pg_hba.conf entry" in text:
        return FAULTS["access"]
    if state in state_map:
        return FAULTS[state_map[state]]
    if isinstance(error, IntegrityError):
        return FAULTS["integrity"]
    if "no such table:" in text or "no such column:" in text:
        return FAULTS["schema"]
    if isinstance(error, (OperationalError, InterfaceError)):
        patterns = (
            ("dns", ("could not translate host name", "name or service not known", "temporary failure in name resolution", "nodename nor servname")),
            ("refused", ("connection refused",)),
            ("network", ("network is unreachable", "no route to host")),
            ("auth", ("password authentication failed",)),
            ("tls", ("ssl error", "ssl connection", "ssl syscall", "does not support ssl", "certificate verify failed", "certificate verification failed", "tls handshake")),
            ("timeout", ("timeout expired", "connection timeout", "connect timeout", "timed out")),
        )
        for name, fragments in patterns:
            if any(fragment in text for fragment in fragments):
                return FAULTS[name]
        return FAULTS["connection"]
    return FAULTS["unknown"]


async def database_exception_handler(request: Request, error: SQLAlchemyError) -> JSONResponse:
    """将数据库故障转换为脱敏 JSON，同时输出一条可关联的标准输出日志。"""
    fault = classify_database_error(error)
    request_id = str(uuid4())
    route = getattr(request.scope.get("route"), "path", "<unmatched>")
    # CloudBase 默认采集 stdout。只输出固定错误码和框架路由模板；不输出
    # exc_info、请求体、查询参数、数据库地址、用户名、密码或 SQL。
    print(json.dumps({
        "event": "database_request_failed", "request_id": request_id,
        "code": fault.code, "sqlstate": sqlstate_of(error), "route": route,
    }, ensure_ascii=False), flush=True)
    return JSONResponse(
        status_code=fault.status_code,
        content={"status": "error", "error": {
            "code": fault.code, "message": fault.message,
            "message_en": fault.message_en, "request_id": request_id,
        }},
        headers={"X-Request-ID": request_id, "Cache-Control": "no-store"},
    )
