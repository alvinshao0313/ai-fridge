"""覆盖数据库故障分类和 HTTP 脱敏响应；不连接任何云数据库。"""
import json
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError, SQLAlchemyError, TimeoutError

from app.core.db_errors import classify_database_error, database_exception_handler


class DriverError(Exception):
    """模拟 psycopg 原始异常，同时提供 SQLSTATE。"""
    def __init__(self, message: str, sqlstate: str | None = None):
        super().__init__(message)
        self.sqlstate = sqlstate


@pytest.mark.parametrize("message,state,expected", [
    ("connection timeout expired", None, "DB_CONNECTION_TIMEOUT"),
    ("connection timed out", None, "DB_CONNECTION_TIMEOUT"),
    ("Connection refused", None, "DB_CONNECTION_REFUSED"),
    ("could not translate host name", None, "DB_HOST_UNRESOLVED"),
    ("Network is unreachable", None, "DB_NETWORK_UNREACHABLE"),
    ("No route to host", None, "DB_NETWORK_UNREACHABLE"),
    ("password authentication failed", "28P01", "DB_AUTH_FAILED"),
    ("database missing", "3D000", "DB_DATABASE_NOT_FOUND"),
    ("relation missing", "42P01", "DB_SCHEMA_NOT_INITIALIZED"),
    ("column missing", "42703", "DB_SCHEMA_NOT_INITIALIZED"),
    ("no such table: ingredients", None, "DB_SCHEMA_NOT_INITIALIZED"),
    ("permission denied", "42501", "DB_PERMISSION_DENIED"),
    ("too many clients", "53300", "DB_CONNECTION_LIMIT"),
    ("query timed out", "57014", "DB_QUERY_CANCELED"),
    ("server does not support SSL", None, "DB_TLS_ERROR"),
    ("certificate verify failed", None, "DB_TLS_ERROR"),
    ("no pg_hba.conf entry", "28000", "DB_ACCESS_REJECTED"),
    ("server closed the connection", None, "DB_CONNECTION_UNAVAILABLE"),
])
def test_driver_error_classification(message, state, expected):
    error = OperationalError("SELECT secret", {}, DriverError(message, state))
    assert classify_database_error(error).code == expected


def test_pool_timeout_is_not_network_timeout():
    assert classify_database_error(TimeoutError("pool timeout")).code == "DB_POOL_TIMEOUT"


def test_integrity_conflict_remains_a_conflict():
    fault = classify_database_error(IntegrityError("INSERT", {}, DriverError("duplicate", "23505")))
    assert fault.code == "DB_CONSTRAINT_CONFLICT"
    assert fault.status_code == 409


def test_unknown_error_does_not_invent_a_cause():
    fault = classify_database_error(ProgrammingError("SELECT", {}, DriverError("unexpected")))
    assert fault.code == "DB_ERROR"
    assert fault.status_code == 500


def test_http_response_and_stdout_never_expose_credentials(capsys):
    api = FastAPI()
    api.add_exception_handler(SQLAlchemyError, database_exception_handler)

    @api.get("/probe/{name}")
    def probe(name: str):
        raise OperationalError(
            "SELECT secret_column FROM private_table", {"password": "secret-value-123"},
            DriverError("connection timeout expired at postgresql://alice:secret-value-123@private-db:5432/private_database"),
        )

    with TestClient(api) as client:
        response = client.get("/probe/private-name?token=secret-query-token")
    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "DB_CONNECTION_TIMEOUT"
    assert response.headers["x-request-id"] == body["error"]["request_id"]
    UUID(body["error"]["request_id"])
    assert response.headers["cache-control"] == "no-store"
    output = capsys.readouterr().out
    record = json.loads(output)
    assert record["request_id"] == body["error"]["request_id"]
    assert record["route"] == "/probe/{name}"
    for secret in ["secret-value-123", "private-db", "private_database", "private-name", "secret-query-token", "secret_column", "private_table", "alice"]:
        assert secret not in response.text + output


def test_handler_is_registered_on_real_app(monkeypatch):
    # 避免独立运行本文件时读取开发者已有的数据库配置。
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    from app.main import app
    assert app.exception_handlers[SQLAlchemyError] is database_exception_handler
