"""FastAPI application construction and browser/API routes."""

# ruff: noqa: B008 - FastAPI dependencies are declared as parameter defaults.

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import UUID

from fastapi import (
    Depends,
    FastAPI,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from s7_logger.api.schemas import (
    AdminResponse,
    ConnectionStatusResponse,
    GraphInput,
    GraphResponse,
    GraphSeriesResponse,
    LoggerStatusResponse,
    LoginInput,
    LogSessionResponse,
    MeasurementPageResponse,
    MeasurementResponse,
    PasswordChangeInput,
    PLCConnectionInput,
    PLCConnectionResponse,
    TagInput,
    TagResponse,
)
from s7_logger.config import ApplicationSettings, load_settings
from s7_logger.persistence import (
    AdminRepository,
    AppSessionRepository,
    Graph,
    GraphRepository,
    GraphSeriesSpec,
    GraphSpec,
    LoggerControlRepository,
    LogSession,
    LogSessionRepository,
    LogSessionStatus,
    MeasurementRepository,
    PersistenceConflictError,
    PersistenceNotFoundError,
    PersistenceValidationError,
    PLCConnection,
    PLCConnectionRepository,
    PLCConnectionSpec,
    Tag,
    TagRepository,
    TagSpec,
    create_database_engine,
    create_session_factory,
    session_scope,
)
from s7_logger.security import CredentialEncryption

_SESSION_COOKIE = "s7_logger_session"
_LOGIN_WINDOW = timedelta(minutes=5)
_MAX_LOGIN_FAILURES = 5
_UI_PATH = Path(__file__).resolve().parent / "index.html"
_CHART_PATH = Path(__file__).resolve().parent / "vendor" / "chart.umd.min.js"
_CHART_APP_PATH = Path(__file__).resolve().parent / "chart-app.js"
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_REALTIME_POLL_SECONDS = 0.5
_REALTIME_BATCH_SIZE = 5_000


class LoginLimiter:
    """Bounded per-process login attempts for the internal single-admin UI."""

    def __init__(self) -> None:
        self._failures: dict[str, list[datetime]] = {}
        self._lock = Lock()

    def check(self, key: str) -> None:
        with self._lock:
            self._expire(key)
            if len(self._failures.get(key, [])) >= _MAX_LOGIN_FAILURES:
                raise TooManyLoginAttempts

    def fail(self, key: str) -> None:
        with self._lock:
            self._expire(key)
            self._failures.setdefault(key, []).append(datetime.now(UTC))

    def clear(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)

    def _expire(self, key: str) -> None:
        cutoff = datetime.now(UTC) - _LOGIN_WINDOW
        self._failures[key] = [
            timestamp for timestamp in self._failures.get(key, []) if timestamp > cutoff
        ]


class TooManyLoginAttempts(RuntimeError):
    """Raised when an address exhausts its temporary login attempts."""


def create_app(
    settings: ApplicationSettings | None = None,
    session_factory: sessionmaker[Session] | None = None,
) -> FastAPI:
    limiter = LoginLimiter()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.settings = settings or load_settings()
        owned_engine: Engine | None = None
        factory = session_factory
        if factory is None:
            owned_engine = create_database_engine(application.state.settings)
            factory = create_session_factory(owned_engine)
        application.state.session_factory = factory
        keys = application.state.settings.credential_keys
        application.state.credential_encryption = CredentialEncryption(keys.current, keys.previous)
        with session_scope(factory) as session:
            AdminRepository(session).bootstrap()
        try:
            yield
        finally:
            if owned_engine is not None:
                owned_engine.dispose()

    application = FastAPI(
        title="Siemens S7 Logger",
        version="0.1.0",
        description="Internal read-only Siemens S7 data logger.",
        lifespan=lifespan,
    )
    _add_exception_handlers(application)

    def database_session(request: Request) -> Iterator[Session]:
        with session_scope(request.app.state.session_factory) as session:
            yield session

    def current_user(
        request: Request,
        session: Session = Depends(database_session),
    ) -> Any:
        token = request.cookies.get(_SESSION_COOKIE)
        if token is None:
            raise AuthenticationRequired
        try:
            return AppSessionRepository(session).user_for_token(token)
        except PersistenceNotFoundError as error:
            raise AuthenticationRequired from error

    def configured_admin(user: Any = Depends(current_user)) -> Any:
        if user.must_change_password:
            raise PasswordChangeRequired
        return user

    @application.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/", response_class=HTMLResponse, tags=["ui"])
    async def user_interface() -> HTMLResponse:
        return HTMLResponse(_UI_PATH.read_text(encoding="utf-8"))

    @application.get("/vendor/chart.umd.min.js", response_class=FileResponse, tags=["ui"])
    async def chart_library() -> FileResponse:
        return FileResponse(
            _CHART_PATH,
            media_type="text/javascript",
            headers={"Cache-Control": "public, max-age=86400, immutable"},
        )

    @application.get("/chart-app.js", response_class=FileResponse, tags=["ui"])
    async def chart_application() -> FileResponse:
        return FileResponse(
            _CHART_APP_PATH,
            media_type="text/javascript",
            headers={"Cache-Control": "no-cache"},
        )

    @application.get("/license", response_class=PlainTextResponse, tags=["licenses"])
    async def project_license() -> PlainTextResponse:
        return PlainTextResponse((_PROJECT_ROOT / "LICENSE").read_text(encoding="utf-8"))

    @application.get("/notice", response_class=PlainTextResponse, tags=["licenses"])
    async def project_notice() -> PlainTextResponse:
        return PlainTextResponse((_PROJECT_ROOT / "NOTICE").read_text(encoding="utf-8"))

    @application.get(
        "/third-party-notices",
        response_class=PlainTextResponse,
        tags=["licenses"],
    )
    async def third_party_notices() -> PlainTextResponse:
        return PlainTextResponse(
            (_PROJECT_ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        )

    @application.post("/api/auth/login", tags=["authentication"])
    def login(
        payload: LoginInput,
        request: Request,
        response: Response,
        session: Session = Depends(database_session),
    ) -> dict[str, Any]:
        client = request.client.host if request.client is not None else "unknown"
        limiter.check(client)
        user = AdminRepository(session).authenticate(payload.username, payload.password)
        if user is None:
            limiter.fail(client)
            raise InvalidCredentials
        limiter.clear(client)
        _, token = AppSessionRepository(session).create(user.id)
        response.set_cookie(
            _SESSION_COOKIE,
            token,
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
            max_age=12 * 60 * 60,
        )
        return {
            "username": user.username,
            "must_change_password": user.must_change_password,
        }

    @application.post("/api/auth/logout", tags=["authentication"])
    def logout(
        request: Request,
        response: Response,
        session: Session = Depends(database_session),
    ) -> dict[str, bool]:
        token = request.cookies.get(_SESSION_COOKIE)
        if token is not None:
            AppSessionRepository(session).revoke(token)
        response.delete_cookie(_SESSION_COOKIE, httponly=True, samesite="strict")
        return {"logged_out": True}

    @application.get("/api/auth/me", response_model=AdminResponse, tags=["authentication"])
    def me(user: Any = Depends(current_user)) -> AdminResponse:
        return AdminResponse(
            username=user.username,
            must_change_password=user.must_change_password,
        )

    @application.post("/api/auth/password", tags=["authentication"])
    def change_password(
        payload: PasswordChangeInput,
        response: Response,
        request: Request,
        user: Any = Depends(current_user),
        session: Session = Depends(database_session),
    ) -> dict[str, bool]:
        token = request.cookies.get(_SESSION_COOKIE)
        try:
            AdminRepository(session).change_password(
                user.id,
                payload.current_password,
                payload.new_password,
            )
        except ValueError as error:
            raise PersistenceValidationError(str(error)) from error
        if token is not None:
            AppSessionRepository(session).revoke(token)
        _, replacement = AppSessionRepository(session).create(user.id)
        response.set_cookie(
            _SESSION_COOKIE,
            replacement,
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
            max_age=12 * 60 * 60,
        )
        return {"changed": True}

    @application.get(
        "/api/plc-connections",
        response_model=list[PLCConnectionResponse],
        tags=["PLC connections"],
    )
    def list_connections(
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> list[PLCConnectionResponse]:
        return [_connection_response(item) for item in PLCConnectionRepository(session).list()]

    @application.post(
        "/api/plc-connections",
        response_model=PLCConnectionResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["PLC connections"],
    )
    def create_connection(
        payload: PLCConnectionInput,
        request: Request,
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> PLCConnectionResponse:
        repository = PLCConnectionRepository(session)
        model = repository.create(_connection_spec(payload))
        repository.set_credentials(
            model.id,
            username=payload.credential_username,
            encrypted_password=_encrypt_new_password(payload, model.id, request),
        )
        return _connection_response(model)

    @application.put(
        "/api/plc-connections/{connection_id}",
        response_model=PLCConnectionResponse,
        tags=["PLC connections"],
    )
    def update_connection(
        connection_id: UUID,
        payload: PLCConnectionInput,
        request: Request,
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> PLCConnectionResponse:
        repository = PLCConnectionRepository(session)
        existing = repository.require(connection_id)
        model = repository.update(connection_id, _connection_spec(payload))
        encrypted = existing.encrypted_password
        username = payload.credential_username
        if payload.clear_password:
            encrypted = None
            username = None
        elif payload.password is not None:
            encrypted = request.app.state.credential_encryption.encrypt(
                payload.password,
                connection_id=model.id,
            )
        elif username and encrypted is None:
            raise PersistenceValidationError("password is required with a configured username")
        repository.set_credentials(
            model.id,
            username=username,
            encrypted_password=encrypted,
        )
        return _connection_response(model)

    @application.delete(
        "/api/plc-connections/{connection_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["PLC connections"],
    )
    def delete_connection(
        connection_id: UUID,
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> Response:
        PLCConnectionRepository(session).delete(connection_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.get("/api/tags", response_model=list[TagResponse], tags=["tags"])
    def list_tags(
        plc_connection_id: UUID | None = None,
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> list[TagResponse]:
        return [
            _tag_response(item)
            for item in TagRepository(session).list(plc_connection_id=plc_connection_id)
        ]

    @application.post(
        "/api/tags",
        response_model=TagResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["tags"],
    )
    def create_tag(
        payload: TagInput,
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> TagResponse:
        return _tag_response(TagRepository(session).create(_tag_spec(payload)))

    @application.put("/api/tags/{tag_id}", response_model=TagResponse, tags=["tags"])
    def update_tag(
        tag_id: UUID,
        payload: TagInput,
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> TagResponse:
        return _tag_response(TagRepository(session).update(tag_id, _tag_spec(payload)))

    @application.delete(
        "/api/tags/{tag_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["tags"],
    )
    def delete_tag(
        tag_id: UUID,
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> Response:
        TagRepository(session).delete(tag_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.get("/api/graphs", response_model=list[GraphResponse], tags=["graphs"])
    def list_graphs(
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> list[GraphResponse]:
        return [_graph_response(item) for item in GraphRepository(session).list()]

    @application.post(
        "/api/graphs",
        response_model=GraphResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["graphs"],
    )
    def create_graph(
        payload: GraphInput,
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> GraphResponse:
        return _graph_response(GraphRepository(session).create(_graph_spec(payload)))

    @application.put("/api/graphs/{graph_id}", response_model=GraphResponse, tags=["graphs"])
    def update_graph(
        graph_id: UUID,
        payload: GraphInput,
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> GraphResponse:
        return _graph_response(GraphRepository(session).update(graph_id, _graph_spec(payload)))

    @application.delete(
        "/api/graphs/{graph_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["graphs"],
    )
    def delete_graph(
        graph_id: UUID,
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> Response:
        GraphRepository(session).delete(graph_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.get("/api/logger/status", response_model=LoggerStatusResponse, tags=["logger"])
    def logger_status(
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> LoggerStatusResponse:
        active = LogSessionRepository(session).get_active()
        return LoggerStatusResponse(
            desired_state=LoggerControlRepository(session).desired_state(),
            active_session=_session_response(active) if active is not None else None,
            connections=[
                _connection_response(item) for item in PLCConnectionRepository(session).list()
            ],
        )

    @application.post("/api/logger/run", response_model=LoggerStatusResponse, tags=["logger"])
    def run_logger(
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> LoggerStatusResponse:
        LoggerControlRepository(session).request_run()
        session.flush()
        return _logger_status(session)

    @application.post("/api/logger/stop", response_model=LoggerStatusResponse, tags=["logger"])
    def stop_logger(
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> LoggerStatusResponse:
        LoggerControlRepository(session).request_stop()
        session.flush()
        return _logger_status(session)

    @application.get(
        "/api/log-sessions",
        response_model=list[LogSessionResponse],
        tags=["logging sessions"],
    )
    def sessions(
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> list[LogSessionResponse]:
        return [_session_response(item) for item in LogSessionRepository(session).list()]

    @application.get(
        "/api/log-sessions/{session_id}/measurements",
        response_model=MeasurementPageResponse,
        tags=["measurements"],
    )
    def session_measurements(
        session_id: UUID,
        start: datetime | None = None,
        end: datetime | None = None,
        tag_ids: list[UUID] | None = Query(default=None),
        max_points: int = Query(default=10_000, ge=1, le=20_000),
        session: Session = Depends(database_session),
        _: Any = Depends(configured_admin),
    ) -> MeasurementPageResponse:
        log_session = LogSessionRepository(session).require(session_id)
        end_at = end or log_session.ended_at or datetime.now(UTC)
        start_at = start or log_session.started_at
        if start_at.tzinfo is None or end_at.tzinfo is None:
            raise PersistenceValidationError("start and end must include a timezone")
        page = MeasurementRepository(session).list_range(
            session_id,
            start_at=start_at,
            end_at=end_at,
            tag_ids=tuple(dict.fromkeys(tag_ids or ())),
            max_points=max_points,
        )
        return MeasurementPageResponse(
            session=_session_response(log_session),
            measurements=[_measurement_response(item) for item in page.measurements],
            sampled=page.sampled,
        )

    @application.websocket("/api/log-sessions/{session_id}/measurements/ws")
    async def session_measurements_ws(
        websocket: WebSocket,
        session_id: UUID,
        after_id: int = 0,
        tag_ids: str | None = None,
    ) -> None:
        token = websocket.cookies.get(_SESSION_COOKIE)
        if token is None:
            await websocket.close(code=4401)
            return
        try:
            parsed_tag_ids = _parse_websocket_tag_ids(tag_ids)
            with session_scope(websocket.app.state.session_factory) as session:
                user = AppSessionRepository(session).user_for_token(token)
                if user.must_change_password:
                    raise PasswordChangeRequired
                log_session = LogSessionRepository(session).require(session_id)
                if log_session.status is not LogSessionStatus.RUNNING:
                    raise PersistenceValidationError("Realtime updates require a RUNNING session")
        except (AuthenticationRequired, PersistenceNotFoundError):
            await websocket.close(code=4401)
            return
        except PasswordChangeRequired:
            await websocket.close(code=4428)
            return
        except PersistenceValidationError:
            await websocket.close(code=4404)
            return

        await websocket.accept()
        cursor = max(after_id, 0)
        try:
            while True:

                def read_measurements(
                    next_cursor: int = cursor,
                ) -> tuple[list[MeasurementResponse], int]:
                    with session_scope(websocket.app.state.session_factory) as session:
                        repository = MeasurementRepository(session)
                        measurements = [
                            _measurement_response(item)
                            for item in repository.list_after(
                                session_id,
                                after_id=next_cursor,
                                tag_ids=parsed_tag_ids,
                                limit=_REALTIME_BATCH_SIZE,
                            )
                        ]
                        sent_cursor = measurements[-1].id if measurements else next_cursor
                        return measurements, sent_cursor

                measurements, sent_cursor = await asyncio.to_thread(read_measurements)
                cursor = max(cursor, sent_cursor)
                await websocket.send_json(
                    {
                        "type": "measurements",
                        "session_id": str(session_id),
                        "cursor": cursor,
                        "measurements": [item.model_dump(mode="json") for item in measurements],
                    }
                )
                await asyncio.sleep(_REALTIME_POLL_SECONDS)
        except WebSocketDisconnect:
            return

    return application


class AuthenticationRequired(RuntimeError):
    pass


class PasswordChangeRequired(RuntimeError):
    pass


class InvalidCredentials(RuntimeError):
    pass


def _add_exception_handlers(application: FastAPI) -> None:
    @application.exception_handler(AuthenticationRequired)
    async def authentication_required(_: Request, __: AuthenticationRequired) -> JSONResponse:
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})

    @application.exception_handler(PasswordChangeRequired)
    async def password_change_required(_: Request, __: PasswordChangeRequired) -> JSONResponse:
        return JSONResponse(
            status_code=428,
            content={"detail": "The initial administrator password must be changed"},
        )

    @application.exception_handler(InvalidCredentials)
    async def invalid_credentials(_: Request, __: InvalidCredentials) -> JSONResponse:
        return JSONResponse(status_code=401, content={"detail": "Invalid username or password"})

    @application.exception_handler(TooManyLoginAttempts)
    async def too_many_attempts(_: Request, __: TooManyLoginAttempts) -> JSONResponse:
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many login attempts; try again later"},
        )

    @application.exception_handler(PersistenceNotFoundError)
    async def not_found(_: Request, error: PersistenceNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(error)})

    @application.exception_handler(PersistenceValidationError)
    async def validation(_: Request, error: PersistenceValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(error)})

    @application.exception_handler(PersistenceConflictError)
    async def conflict(_: Request, error: PersistenceConflictError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(error)})

    @application.exception_handler(RequestValidationError)
    async def request_validation(_: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": [item["msg"] for item in error.errors()]},
        )


def _connection_spec(payload: PLCConnectionInput) -> PLCConnectionSpec:
    return PLCConnectionSpec(
        name=payload.name,
        host=payload.host,
        plc_family=payload.plc_family,
        communication_driver=payload.communication_driver,
        rack=payload.rack,
        slot=payload.slot,
        poll_interval_ms=payload.poll_interval_ms,
        enabled=payload.enabled,
    )


def _tag_spec(payload: TagInput) -> TagSpec:
    return TagSpec(
        plc_connection_id=payload.plc_connection_id,
        name=payload.name,
        address_or_symbolic_path=payload.address_or_symbolic_path,
        address_kind=payload.address_kind,
        data_type=payload.data_type,
        description=payload.description,
        enabled=payload.enabled,
    )


def _graph_spec(payload: GraphInput) -> GraphSpec:
    return GraphSpec(
        name=payload.name,
        description=payload.description,
        sort_order=payload.sort_order,
        series=tuple(
            GraphSeriesSpec(
                tag_id=item.tag_id,
                color=item.color,
                sort_order=item.sort_order,
            )
            for item in payload.series
        ),
    )


def _encrypt_new_password(
    payload: PLCConnectionInput,
    connection_id: UUID,
    request: Request,
) -> str | None:
    if payload.clear_password:
        return None
    if payload.password is None:
        return None
    encryption: CredentialEncryption = request.app.state.credential_encryption
    return encryption.encrypt(
        payload.password,
        connection_id=connection_id,
    )


def _connection_response(model: PLCConnection) -> PLCConnectionResponse:
    status = model.status
    return PLCConnectionResponse(
        id=model.id,
        name=model.name,
        host=model.host,
        plc_family=model.plc_family,
        communication_driver=model.communication_driver,
        rack=model.rack,
        slot=model.slot,
        poll_interval_ms=model.poll_interval_ms,
        enabled=model.enabled,
        credential_username=model.credential_username,
        has_password=model.encrypted_password is not None,
        status=ConnectionStatusResponse(
            state=status.state,
            last_successful_read=status.last_successful_read,
            diagnostic_code=status.diagnostic_code,
            diagnostic_detail=status.diagnostic_detail,
            updated_at=status.updated_at,
        ),
    )


def _tag_response(model: Tag) -> TagResponse:
    return TagResponse(
        id=model.id,
        plc_connection_id=model.plc_connection_id,
        name=model.name,
        address_or_symbolic_path=model.address_or_symbolic_path,
        address_kind=model.address_kind,
        data_type=model.data_type,
        description=model.description,
        enabled=model.enabled,
    )


def _graph_response(model: Graph) -> GraphResponse:
    return GraphResponse(
        id=model.id,
        name=model.name,
        description=model.description,
        sort_order=model.sort_order,
        series=[
            GraphSeriesResponse(
                id=series.id,
                tag_id=series.tag_id,
                color=series.color,
                sort_order=series.sort_order,
            )
            for series in sorted(model.series, key=lambda item: (item.sort_order, item.id))
        ],
    )


def _session_response(model: LogSession) -> LogSessionResponse:
    return LogSessionResponse(
        id=model.id,
        started_at=model.started_at,
        ended_at=model.ended_at,
        status=model.status,
        notes=model.notes,
    )


def _measurement_response(model: Any) -> MeasurementResponse:
    return MeasurementResponse(
        id=model.id,
        observed_at=model.observed_at,
        tag_id=model.tag_id,
        value=model.value,
        quality=model.quality,
        diagnostic_code=model.diagnostic_code,
        diagnostic_detail=model.diagnostic_detail,
    )


def _parse_websocket_tag_ids(value: str | None) -> tuple[UUID, ...]:
    if value is None:
        return ()
    try:
        return tuple(dict.fromkeys(UUID(item) for item in value.split(",") if item))
    except ValueError as error:
        raise PersistenceValidationError("tag_ids must contain UUID values") from error


def _logger_status(session: Session) -> LoggerStatusResponse:
    active = LogSessionRepository(session).get_active()
    return LoggerStatusResponse(
        desired_state=LoggerControlRepository(session).desired_state(),
        active_session=_session_response(active) if active is not None else None,
        connections=[
            _connection_response(item) for item in PLCConnectionRepository(session).list()
        ],
    )


app = create_app()
