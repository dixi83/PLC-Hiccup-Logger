import asyncio
import base64
import hashlib
import json
import socket
import struct
import threading
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

import pytest
from sqlalchemy import create_engine
from uvicorn import Config, Server

import s7_logger.api.app as app_module
from s7_logger.api.app import create_app
from s7_logger.config import load_settings
from s7_logger.domain import (
    AddressKind,
    DataType,
    PLCDriver,
    PLCFamily,
    ReadQuality,
)
from s7_logger.persistence import (
    AdminRepository,
    AppSession,
    AppSessionRepository,
    AppUser,
    Base,
    LogSession,
    LogSessionRepository,
    Measurement,
    MeasurementRepository,
    PLCConnection,
    PLCConnectionRepository,
    PLCConnectionSpec,
    PLCConnectionStatus,
    Tag,
    TagRepository,
    TagSpec,
    create_session_factory,
    session_scope,
)


async def _request(
    application: Callable[[dict[str, Any], Callable[[], Awaitable[dict[str, Any]]], Any], Any],
    method: str,
    path: str,
    *,
    cookie: str | None = None,
    query: str = "",
) -> tuple[int, Any, list[tuple[bytes, bytes]]]:
    messages: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        messages.append(message)

    headers: list[tuple[bytes, bytes]] = [(b"content-type", b"application/json")]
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
        "query_string": query.encode(),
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


async def _websocket_messages(
    application: Any,
    path: str,
    *,
    cookie: str | None = None,
    query: str = "",
    sent_messages: int = 1,
) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    connected = False

    async def receive() -> dict[str, Any]:
        nonlocal connected
        if not connected:
            connected = True
            return {"type": "websocket.connect"}
        await asyncio.sleep(10)
        return {"type": "websocket.disconnect", "code": 1000}

    async def send(message: dict[str, Any]) -> None:
        messages.append(message)

    headers = [(b"cookie", cookie.encode())] if cookie else []
    scope = {
        "type": "websocket",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "scheme": "ws",
        "path": path,
        "raw_path": path.encode(),
        "query_string": query.encode(),
        "root_path": "",
        "headers": headers,
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
        "subprotocols": [],
        "state": {},
    }
    task = asyncio.create_task(application(scope, receive, send))
    for _ in range(100):
        if (
            any(message["type"] == "websocket.close" for message in messages)
            or sum(message["type"] == "websocket.send" for message in messages) >= sent_messages
        ):
            break
        await asyncio.sleep(0.01)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    return messages


def _websocket_handshake(
    connection: socket.socket,
    path: str,
    token: str,
) -> bytes:
    key = base64.b64encode(b"0123456789abcdef").decode("ascii")
    request = (
        f"GET {path} HTTP/1.1\r\n"
        "Host: 127.0.0.1\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        f"Cookie: s7_logger_session={token}\r\n"
        "\r\n"
    )
    connection.sendall(request.encode("ascii"))
    response = b""
    while b"\r\n\r\n" not in response:
        response += connection.recv(4096)
    return response


def _receive_exact(connection: socket.socket, length: int) -> bytes:
    result = b""
    while len(result) < length:
        chunk = connection.recv(length - len(result))
        if not chunk:
            raise AssertionError("WebSocket connection closed before the frame was complete")
        result += chunk
    return result


def _receive_websocket_json(connection: socket.socket) -> dict[str, Any]:
    while True:
        first, second = _receive_exact(connection, 2)
        opcode = first & 0x0F
        length = second & 0x7F
        if length == 126:
            length = struct.unpack("!H", _receive_exact(connection, 2))[0]
        elif length == 127:
            length = struct.unpack("!Q", _receive_exact(connection, 8))[0]
        masking_key = _receive_exact(connection, 4) if second & 0x80 else b""
        payload = _receive_exact(connection, length)
        if masking_key:
            payload = bytes(value ^ masking_key[index % 4] for index, value in enumerate(payload))
        if opcode == 1:
            decoded: dict[str, Any] = json.loads(payload)
            return decoded
        if opcode == 8:
            raise AssertionError("WebSocket closed before a JSON message arrived")


def _chart_fixture(tmp_path: Path) -> tuple[Any, Any, str, UUID, UUID, datetime]:
    engine = create_engine(f"sqlite:///{tmp_path / 'chart.sqlite'}")
    tables: list[Any] = [
        AppUser.__table__,
        AppSession.__table__,
        PLCConnection.__table__,
        PLCConnectionStatus.__table__,
        Tag.__table__,
        LogSession.__table__,
        Measurement.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    factory = create_session_factory(engine)
    started_at = datetime(2026, 7, 14, 10, 0, tzinfo=UTC)
    with session_scope(factory) as database:
        admin = AdminRepository(database).bootstrap()
        admin.must_change_password = False
        database.flush()
        _, token = AppSessionRepository(database).create(admin.id)
        connection = PLCConnectionRepository(database).create(
            PLCConnectionSpec(
                name="Chart PLC",
                host="192.0.2.40",
                plc_family=PLCFamily.S7_400,
                communication_driver=PLCDriver.CLASSIC_S7,
                rack=0,
                slot=3,
            )
        )
        tag = TagRepository(database).create(
            TagSpec(
                plc_connection_id=connection.id,
                name="Motor running",
                address_or_symbolic_path="DB1.DBX0.0",
                address_kind=AddressKind.ABSOLUTE,
                data_type=DataType.BOOL,
            )
        )
        log_session = LogSessionRepository(database).create(started_at=started_at)
        database.add_all(
            [
                Measurement(
                    id=1,
                    session_id=log_session.id,
                    tag_id=tag.id,
                    observed_at=started_at,
                    value_numeric=0.0,
                    quality=ReadQuality.GOOD,
                ),
                Measurement(
                    id=2,
                    session_id=log_session.id,
                    tag_id=tag.id,
                    observed_at=started_at + timedelta(seconds=1),
                    value_numeric=None,
                    quality=ReadQuality.BAD_READ,
                    diagnostic_code="INVALID_VALUE",
                ),
                Measurement(
                    id=3,
                    session_id=log_session.id,
                    tag_id=tag.id,
                    observed_at=started_at + timedelta(seconds=2),
                    value_numeric=1.0,
                    quality=ReadQuality.GOOD,
                ),
            ]
        )
        database.flush()
        session_id = log_session.id
        tag_id = tag.id

    settings = load_settings(
        {
            "S7_LOGGER_DATABASE_PASSWORD": "operator-generated-value-2026",
            "S7_LOGGER_CREDENTIAL_MASTER_KEY": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
        }
    )
    application = create_app(settings, factory)
    return application, engine, token, session_id, tag_id, started_at


def test_history_measurements_require_authentication_and_preserve_quality(
    tmp_path: Path,
) -> None:
    application, engine, token, session_id, tag_id, started_at = _chart_fixture(tmp_path)

    async def exercise() -> None:
        async with application.router.lifespan_context(application):
            path = f"/api/log-sessions/{session_id}/measurements"
            status, _, _ = await _request(application, "GET", path)
            assert status == 401

            status, page, _ = await _request(
                application,
                "GET",
                path,
                cookie=f"s7_logger_session={token}",
                query=urlencode(
                    [
                        ("start", started_at.isoformat()),
                        ("end", (started_at + timedelta(seconds=2)).isoformat()),
                        ("tag_ids", str(tag_id)),
                    ]
                ),
            )
            assert status == 200
            assert page["sampled"] is False
            assert [point["quality"] for point in page["measurements"]] == [
                "GOOD",
                "BAD_READ",
                "GOOD",
            ]
            assert [point["value"] for point in page["measurements"]] == [
                0.0,
                None,
                1.0,
            ]
            assert page["measurements"][1]["diagnostic_code"] == "INVALID_VALUE"
            assert all(point["observed_at"].endswith("Z") for point in page["measurements"])

    asyncio.run(exercise())
    engine.dispose()


def test_history_filters_and_downsamples_without_fabricating_nulls(tmp_path: Path) -> None:
    application, engine, token, session_id, _, started_at = _chart_fixture(tmp_path)

    async def exercise() -> None:
        async with application.router.lifespan_context(application):
            status, page, _ = await _request(
                application,
                "GET",
                f"/api/log-sessions/{session_id}/measurements",
                cookie=f"s7_logger_session={token}",
                query=urlencode(
                    {
                        "start": (started_at + timedelta(seconds=1)).isoformat(),
                        "end": (started_at + timedelta(seconds=1)).isoformat(),
                        "max_points": 1,
                    }
                ),
            )
            assert status == 200
            assert len(page["measurements"]) == 1
            assert page["measurements"][0]["value"] is None
            assert page["sampled"] is False

    asyncio.run(exercise())
    engine.dispose()


def test_realtime_websocket_authentication_cursor_and_new_measurements(tmp_path: Path) -> None:
    application, engine, token, session_id, _, _ = _chart_fixture(tmp_path)

    async def exercise() -> None:
        async with application.router.lifespan_context(application):
            path = f"/api/log-sessions/{session_id}/measurements/ws"
            unauthenticated = await _websocket_messages(application, path)
            assert unauthenticated[-1] == {"type": "websocket.close", "code": 4401, "reason": ""}

            messages = await _websocket_messages(
                application,
                path,
                cookie=f"s7_logger_session={token}",
                query="after_id=1",
            )
            assert messages[0] == {
                "type": "websocket.accept",
                "subprotocol": None,
                "headers": [],
            }
            payload = json.loads(messages[-1]["text"])
            assert payload["type"] == "measurements"
            assert payload["cursor"] == 3
            assert [point["quality"] for point in payload["measurements"]] == [
                "BAD_READ",
                "GOOD",
            ]

    asyncio.run(exercise())
    engine.dispose()


def test_realtime_websocket_cursor_does_not_skip_filtered_batch_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    application, engine, token, session_id, tag_id, started_at = _chart_fixture(tmp_path)
    factory = create_session_factory(engine)
    with session_scope(factory) as database:
        other_connection = PLCConnectionRepository(database).create(
            PLCConnectionSpec(
                name="Other PLC",
                host="192.0.2.41",
                plc_family=PLCFamily.S7_400,
                communication_driver=PLCDriver.CLASSIC_S7,
                rack=0,
                slot=4,
            )
        )
        other_tag = TagRepository(database).create(
            TagSpec(
                plc_connection_id=other_connection.id,
                name="Other PLC tag",
                address_or_symbolic_path="DB1.DBW2",
                address_kind=AddressKind.ABSOLUTE,
                data_type=DataType.INT,
            )
        )
        for measurement_id in range(4, 9):
            database.add(
                Measurement(
                    id=measurement_id,
                    session_id=session_id,
                    tag_id=tag_id if measurement_id % 2 == 0 else other_tag.id,
                    observed_at=started_at + timedelta(seconds=measurement_id - 1),
                    value_numeric=float(measurement_id),
                    quality=ReadQuality.GOOD,
                )
            )
    monkeypatch.setattr(app_module, "_REALTIME_BATCH_SIZE", 2)

    async def exercise() -> None:
        async with application.router.lifespan_context(application):
            messages = await _websocket_messages(
                application,
                f"/api/log-sessions/{session_id}/measurements/ws",
                cookie=f"s7_logger_session={token}",
                query=f"after_id=3&tag_ids={tag_id}",
                sent_messages=2,
            )
            payloads = [
                json.loads(message["text"])
                for message in messages
                if message["type"] == "websocket.send"
            ]
            assert [item["id"] for item in payloads[0]["measurements"]] == [4, 6]
            assert payloads[0]["cursor"] == 6
            assert [item["id"] for item in payloads[1]["measurements"]] == [8]
            assert payloads[1]["cursor"] == 8

    asyncio.run(exercise())
    engine.dispose()


def test_uvicorn_websocket_transports_new_measurements_without_restart(tmp_path: Path) -> None:
    application, engine, token, session_id, tag_id, started_at = _chart_fixture(tmp_path)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    server = Server(
        Config(
            application,
            host="127.0.0.1",
            port=port,
            log_level="warning",
            lifespan="on",
        )
    )
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.01)
    assert server.started

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
            response = _websocket_handshake(
                connection,
                f"/api/log-sessions/{session_id}/measurements/ws?after_id=1&tag_ids={tag_id}",
                token,
            )
            assert response.startswith(b"HTTP/1.1 101 ")
            first = _receive_websocket_json(connection)
            assert [item["id"] for item in first["measurements"]] == [2, 3]
            assert first["cursor"] == 3

            with session_scope(create_session_factory(engine)) as database:
                database.add(
                    Measurement(
                        id=4,
                        session_id=session_id,
                        tag_id=tag_id,
                        observed_at=started_at + timedelta(seconds=3),
                        value_numeric=1.0,
                        quality=ReadQuality.GOOD,
                    )
                )

            second = _receive_websocket_json(connection)
            assert [item["id"] for item in second["measurements"]] == [4]
            assert second["cursor"] == 4
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()
        engine.dispose()
    assert not thread.is_alive()


def test_frontend_contains_synchronized_chart_controls_and_quality_rules() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "s7_logger" / "api"
    html = (root / "index.html").read_text(encoding="utf-8")
    javascript = (root / "chart-app.js").read_text(encoding="utf-8")

    for zoom in ("Complete", "24h", "12h", "1h", "30m", "10m", "1m"):
        assert f">{zoom}</button>" in html
    assert 'data-zoom="86400000"' in html
    assert 'id="range-start"' in html and 'id="range-end"' in html
    assert 'id="history-scroll"' in html
    assert "new WebSocket" in javascript
    assert "spanGaps: false" in javascript
    assert 'stepped: tag.data_type === "BOOL"' in javascript
    assert 'measurement.quality === "GOOD" ? measurement.value : null' in javascript
    assert "this.seenIds.has(measurement.id)" in javascript
    assert "this.refreshForMode(enteredLive)" in javascript
    chart_asset = (root / "vendor" / "chart.umd.min.js").read_bytes()
    license_text = (
        Path(__file__).resolve().parents[1] / "compliance" / "licenses" / "chart.js" / "LICENSE.md"
    ).read_text(encoding="utf-8")
    assert hashlib.sha256(chart_asset).hexdigest() == (
        "48444a82d4edcb5bec0f1965faacdde18d9c17db3063d042abada2f705c9f54a"
    )
    assert "MIT License" in license_text
    color_license = (
        Path(__file__).resolve().parents[1]
        / "compliance"
        / "licenses"
        / "kurkle-color"
        / "LICENSE.md"
    ).read_text(encoding="utf-8")
    assert "MIT License" in color_license


def test_measurement_repository_returns_bounded_history_projection(tmp_path: Path) -> None:
    application, engine, _, session_id, tag_id, started_at = _chart_fixture(tmp_path)
    del application
    with session_scope(create_session_factory(engine)) as database:
        repository = MeasurementRepository(database)
        page = repository.list_range(
            session_id,
            start_at=started_at,
            end_at=started_at + timedelta(minutes=1),
            tag_ids=(tag_id,),
            max_points=2,
        )

    assert len(page.measurements) <= 2
    assert page.sampled is True
    assert page.measurements[-1].value == 1.0
    engine.dispose()
