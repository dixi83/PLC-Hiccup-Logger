import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine

from s7_logger.api.app import create_app
from s7_logger.config import load_settings
from s7_logger.persistence import (
    AppSession,
    AppUser,
    Base,
    PLCConnection,
    PLCConnectionStatus,
    Tag,
    create_session_factory,
)


async def _request(
    application: Callable[[dict[str, Any], Callable[[], Awaitable[dict[str, Any]]], Any], Any],
    method: str,
    path: str,
    *,
    body: dict[str, Any] | None = None,
    cookie: str | None = None,
) -> tuple[int, Any, list[tuple[bytes, bytes]]]:
    messages: list[dict[str, Any]] = []
    request_received = False
    payload = json.dumps(body).encode() if body is not None else b""

    async def receive() -> dict[str, Any]:
        nonlocal request_received
        if request_received:
            return {"type": "http.disconnect"}
        request_received = True
        return {"type": "http.request", "body": payload, "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        messages.append(message)

    headers = [(b"content-type", b"application/json")]
    if cookie is not None:
        headers.append((b"cookie", cookie.encode()))
    scope: dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }
    await application(scope, receive, send)
    response_start = next(
        message for message in messages if message["type"] == "http.response.start"
    )
    response_body = b"".join(
        message.get("body", b"") for message in messages if message["type"] == "http.response.body"
    )
    result = json.loads(response_body) if response_body else {}
    return response_start["status"], result, response_start["headers"]


def test_login_forces_password_change_before_configuration_api(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'api.sqlite'}")
    tables: list[Any] = [
        AppUser.__table__,
        AppSession.__table__,
        PLCConnection.__table__,
        PLCConnectionStatus.__table__,
        Tag.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    settings = load_settings(
        {
            "S7_LOGGER_DATABASE_PASSWORD": "operator-generated-value-2026",
            "S7_LOGGER_CREDENTIAL_MASTER_KEY": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
        }
    )
    application = create_app(settings, create_session_factory(engine))

    async def exercise() -> None:
        async with application.router.lifespan_context(application):
            status, user, headers = await _request(
                application,
                "POST",
                "/api/auth/login",
                body={"username": "admin", "password": "admin"},
            )
            assert status == 200
            assert user["must_change_password"] is True
            set_cookie = next(
                value.decode() for name, value in headers if name == b"set-cookie"
            )
            cookie = set_cookie.split(";", maxsplit=1)[0]

            status, detail, _ = await _request(
                application,
                "GET",
                "/api/plc-connections",
                cookie=cookie,
            )
            assert status == 428
            assert "must be changed" in detail["detail"]

            status, changed, headers = await _request(
                application,
                "POST",
                "/api/auth/password",
                cookie=cookie,
                body={
                    "current_password": "admin",
                    "new_password": "replacement-admin-password",
                },
            )
            assert status == 200
            assert changed == {"changed": True}
            replacement_cookie = next(
                value.decode() for name, value in headers if name == b"set-cookie"
            ).split(";", maxsplit=1)[0]

            status, connections, _ = await _request(
                application,
                "GET",
                "/api/plc-connections",
                cookie=replacement_cookie,
            )
            assert status == 200
            assert connections == []

            status, _, _ = await _request(
                application,
                "POST",
                "/api/auth/logout",
                cookie=replacement_cookie,
                body={},
            )
            assert status == 200
            status, _, _ = await _request(
                application,
                "GET",
                "/api/plc-connections",
                cookie=replacement_cookie,
            )
            assert status == 401

    asyncio.run(exercise())
    engine.dispose()
