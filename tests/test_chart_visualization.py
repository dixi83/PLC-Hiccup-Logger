import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

from sqlalchemy import create_engine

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
        if messages and messages[-1]["type"] in {"websocket.send", "websocket.close"}:
            break
        await asyncio.sleep(0.01)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    return messages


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
