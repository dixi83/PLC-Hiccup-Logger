import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from s7_logger.api.app import app
from s7_logger.config import SettingsError


async def _asgi_get(path: str) -> tuple[int, dict[str, str]]:
    messages: list[dict[str, Any]] = []
    request_received = False

    async def receive() -> dict[str, Any]:
        nonlocal request_received
        if request_received:
            return {"type": "http.disconnect"}
        request_received = True
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        messages.append(message)

    scope: dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [],
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }
    application: Callable[[dict[str, Any], Callable[[], Awaitable[dict[str, Any]]], Any], Any] = app
    await application(scope, receive, send)

    response_start = next(
        message for message in messages if message["type"] == "http.response.start"
    )
    response_body = b"".join(
        message.get("body", b"") for message in messages if message["type"] == "http.response.body"
    )
    return response_start["status"], json.loads(response_body)


def test_health_endpoint_reports_live_application() -> None:
    status, body = asyncio.run(_asgi_get("/health"))

    assert status == 200
    assert body == {"status": "ok"}


def test_health_endpoint_does_not_claim_database_readiness() -> None:
    status, body = asyncio.run(_asgi_get("/health/ready"))

    assert status == 404
    assert body == {"detail": "Not Found"}


def test_application_startup_rejects_missing_external_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("S7_LOGGER_DATABASE_PASSWORD", raising=False)
    monkeypatch.delenv("S7_LOGGER_DATABASE_PASSWORD_FILE", raising=False)

    with pytest.raises(SettingsError, match="must be set"):
        asyncio.run(_start_app(app))


async def _start_app(application: Any) -> None:
    async with application.router.lifespan_context(application):
        pass
