"""CloudBase PostgreSQL HTTPS/RPC 客户端；不建立数据库 TCP 连接。"""
from functools import lru_cache
import json
import re
import secrets
from uuid import uuid4

import httpx
from fastapi import Header, Request
from fastapi.responses import JSONResponse
from app.core.config import Settings, settings


class CloudBaseError(Exception):
    """仅携带可公开错误码，不保留上游原始响应或密钥。"""
    def __init__(self, code: str, message: str, status_code: int = 503):
        super().__init__(code)
        self.code, self.message, self.status_code = code, message, status_code


BUSINESS_ERRORS = {
    "INVALID_INPUT": (422, "输入不符合要求，请核对数量、单位和必填项。"),
    "NOT_FOUND": (404, "未找到指定家庭、食材、批次或库存记录。"),
    "LOCATION_MISMATCH": (409, "储存位置不属于当前家庭。"),
    "INGREDIENT_EXISTS": (409, "标准食材已存在，请选择现有食材。"),
    "INSUFFICIENT_STOCK": (409, "库存不足，不能扣减到负数。"),
    "UNTRACKED_MEASUREMENT": (409, "本批次没有记录该计量维度，不能直接扣减。"),
    "UNIT_MISMATCH": (409, "计数单位与库存不一致。"),
    "ALREADY_REVERSED": (409, "该库存事件已经冲正。"),
    "REVERSAL_NOT_ALLOWED": (409, "此类事件不能通过普通冲正接口撤销。"),
    "IDEMPOTENCY_CONFLICT": (409, "相同幂等键对应的请求内容不同，请核对操作。"),
    "EVENT_IMMUTABLE": (409, "库存事件只允许追加，不能修改或删除。"),
}


def require_test_access(token: str | None = Header(default=None, alias="X-AI-Fridge-Test-Token")) -> None:
    """临时单人测试保护，不替代正式登录与家庭授权；密钥不放进前端。"""
    expected = settings.ai_fridge_test_token
    if expected is None or len(expected.get_secret_value()) < 32:
        raise CloudBaseError("TEST_ACCESS_NOT_CONFIGURED", "请在云函数配置至少 32 位的 AI_FRIDGE_TEST_TOKEN。")
    if token is None or not secrets.compare_digest(token.encode("utf-8"), expected.get_secret_value().encode("utf-8")):
        raise CloudBaseError("TEST_ACCESS_DENIED", "测试请求缺少或使用了错误的 X-AI-Fridge-Test-Token。", 401)


class CloudBaseClient:
    """复用 HTTPS 连接，固定官方域名及 RPC 路径，禁止跳转和隐式重试。"""
    def __init__(self, config: Settings, transport: httpx.BaseTransport | None = None):
        env = config.cloudbase_env_id or ""
        key = config.cloudbase_api_key
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,79}", env) or key is None or not key.get_secret_value():
            raise CloudBaseError("CLOUDBASE_CONFIG_MISSING", "请配置 CLOUDBASE_ENV_ID 和服务端 CLOUDBASE_API_KEY。")
        value = key.get_secret_value()
        if "\r" in value or "\n" in value:
            raise CloudBaseError("CLOUDBASE_CONFIG_INVALID", "服务端 API Key 包含换行，请重新粘贴完整值。")
        self.client = httpx.Client(
            base_url=f"https://{env}.api.tcloudbasegateway.com/v1/rdb/rest/",
            headers={"Authorization": f"Bearer {value}", "Content-Type": "application/json"},
            timeout=httpx.Timeout(config.cloudbase_http_timeout, connect=5, pool=2),
            limits=httpx.Limits(max_connections=5, max_keepalive_connections=2),
            transport=transport, follow_redirects=False, trust_env=False,
        )

    def close(self) -> None:
        self.client.close()

    def rpc(self, action: str, payload: dict | None = None, key: str | None = None):
        """单次 RPC 对应单次事务；网络错误后不自动重试写入。"""
        try:
            response = self.client.post("rpc/ai_fridge_v1", json={
                "p_action": action, "p_payload": payload or {}, "p_idempotency_key": key,
            })
        except httpx.TimeoutException:
            raise CloudBaseError("CLOUDBASE_HTTP_TIMEOUT", "CloudBase HTTPS 请求超时。写入结果可能未知，重试必须复用原幂等键。") from None
        except httpx.RequestError:
            raise CloudBaseError("CLOUDBASE_HTTP_UNREACHABLE", "无法访问 CloudBase HTTPS 网关，请检查环境 ID 和函数出网。") from None
        if response.status_code >= 300:
            try:
                error = response.json()
            except ValueError:
                error = {}
            if not isinstance(error, dict):
                error = {}
            code, message = error.get("code"), error.get("message")
            if isinstance(message, str) and message in BUSINESS_ERRORS:
                status, text = BUSINESS_ERRORS[message]
                raise CloudBaseError(message, text, status)
            if response.status_code == 401:
                raise CloudBaseError("CLOUDBASE_AUTH_FAILED", "服务端 API Key 无效、已过期或不属于该环境。")
            if response.status_code == 403 or code == "42501":
                raise CloudBaseError("CLOUDBASE_PERMISSION_DENIED", "API Key 或数据库 RPC 缺少权限；不要关闭 RLS。")
            if code in {"PGRST202", "PGRST205", "42P01", "42883"}:
                raise CloudBaseError("DB_SCHEMA_NOT_INITIALIZED", "请先执行本版本初始化 SQL，或等待网关刷新 Schema Cache。")
            if code in {"23505", "23514", "23503"}:
                raise CloudBaseError("DB_CONSTRAINT_CONFLICT", "数据库约束冲突，请核对食材、数量或关联记录。", 409)
            if code in {"55P03", "57014", "40P01", "40001"}:
                raise CloudBaseError("DB_BUSY", "数据库繁忙或事务冲突；重试写入时复用原幂等键。")
            if response.status_code == 429:
                raise CloudBaseError("CLOUDBASE_RATE_LIMITED", "网关请求被限流，请停止连续重试并检查额度。", 429)
            raise CloudBaseError("CLOUDBASE_UPSTREAM_ERROR", "CloudBase HTTP API 返回异常，请检查环境状态及服务端日志。")
        try:
            result = response.json()
        except ValueError:
            raise CloudBaseError("CLOUDBASE_INVALID_RESPONSE", "CloudBase 返回的内容不是有效 JSON。", 502) from None
        if not isinstance(result, (dict, list)):
            raise CloudBaseError("CLOUDBASE_INVALID_RESPONSE", "数据库 RPC 返回了不符合约定的数据结构。", 502)
        return result


@lru_cache(maxsize=1)
def get_cloudbase_client() -> CloudBaseClient:
    """首次业务请求才校验密钥；/health 无需建立网络连接。"""
    return CloudBaseClient(settings)


async def cloudbase_exception_handler(request: Request, error: CloudBaseError) -> JSONResponse:
    request_id = str(uuid4())
    print(json.dumps({"event": "cloudbase_request_failed", "request_id": request_id,
                      "code": error.code}, ensure_ascii=False), flush=True)
    return JSONResponse(status_code=error.status_code, content={
        "status": "error", "error": {"code": error.code, "message": error.message, "request_id": request_id},
    }, headers={"Cache-Control": "no-store", "X-Request-ID": request_id})
