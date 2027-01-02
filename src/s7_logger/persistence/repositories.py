"""Typed repositories for Phase 1 configuration and session metadata."""

from __future__ import annotations

import hashlib
import math
import re
import secrets
from builtins import list as builtins_list
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from s7_logger.domain.enums import (
    AddressKind,
    ConnectionState,
    DataType,
    PLCDriver,
    PLCFamily,
    ReadQuality,
)
from s7_logger.domain.models import ConnectionStatus
from s7_logger.persistence.models import (
    AppSession,
    AppUser,
    Graph,
    GraphSeries,
    LoggerControl,
    LogSession,
    Measurement,
    PLCConnection,
    PLCConnectionStatus,
    Tag,
)
from s7_logger.persistence.session_types import LogSessionStatus
from s7_logger.security.passwords import (
    PasswordHashError,
    hash_initial_password,
    hash_password,
    verify_password,
)

_CLASSIC_FAMILIES = frozenset({PLCFamily.S7_300, PLCFamily.S7_400})
_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_POSTGRES_HISTORY_QUERY = """
WITH scoped AS (
    SELECT
        m.id,
        m.observed_at,
        m.tag_id,
        m.value_numeric,
        m.quality,
        m.diagnostic_code,
        m.diagnostic_detail,
        t.data_type,
        FLOOR(EXTRACT(EPOCH FROM m.observed_at) / :bucket_seconds)::BIGINT AS bucket
    FROM measurement AS m
    JOIN tag AS t ON t.id = m.tag_id
    WHERE m.session_id = :session_id
      AND m.observed_at >= :start_at
      AND m.observed_at <= :end_at
      {tag_filter}
),
ranked AS (
    SELECT
        scoped.*,
        LAG(quality) OVER series_order AS previous_quality,
        LAG(value_numeric) OVER series_order AS previous_value,
        ROW_NUMBER() OVER bucket_order AS first_in_bucket,
        ROW_NUMBER() OVER (PARTITION BY tag_id, bucket
                           ORDER BY observed_at DESC, id DESC) AS last_in_bucket,
        MIN(value_numeric) OVER bucket_values AS minimum_value,
        MAX(value_numeric) OVER bucket_values AS maximum_value,
        COUNT(*) OVER () AS raw_count
    FROM scoped
    WINDOW
        series_order AS (PARTITION BY tag_id ORDER BY observed_at, id),
        bucket_order AS (PARTITION BY tag_id, bucket ORDER BY observed_at, id),
        bucket_values AS (PARTITION BY tag_id, bucket)
),
extrema_ranked AS (
    SELECT
        ranked.*,
        ROW_NUMBER() OVER (
            PARTITION BY tag_id, bucket
            ORDER BY (value_numeric IS DISTINCT FROM minimum_value), observed_at, id
        ) AS minimum_rank,
        ROW_NUMBER() OVER (
            PARTITION BY tag_id, bucket
            ORDER BY (value_numeric IS DISTINCT FROM maximum_value), observed_at, id
        ) AS maximum_rank
    FROM ranked
),
selected AS (
    SELECT
        id, observed_at, tag_id, value_numeric, quality,
        diagnostic_code, diagnostic_detail, raw_count
    FROM extrema_ranked
    WHERE first_in_bucket = 1
       OR last_in_bucket = 1
       OR (data_type = 'BOOL'
           AND value_numeric IS DISTINCT FROM previous_value)
       OR quality IS DISTINCT FROM previous_quality
       OR (data_type <> 'BOOL'
           AND value_numeric IS NOT NULL
           AND (minimum_rank = 1 OR maximum_rank = 1))
),
bounded AS (
    SELECT
        selected.*,
        ROW_NUMBER() OVER (ORDER BY observed_at, id) AS selected_order,
        COUNT(*) OVER () AS selected_count,
        ROW_NUMBER() OVER (PARTITION BY tag_id ORDER BY observed_at, id) AS tag_order,
        COUNT(*) OVER (PARTITION BY tag_id) AS tag_count
    FROM selected
),
capped AS (
    SELECT *
    FROM bounded
    WHERE selected_count <= :max_points
       OR selected_order = 1
       OR selected_order = selected_count
       OR tag_order = 1
       OR tag_order = tag_count
       OR MOD(selected_order, CEIL(selected_count::numeric / :max_points)::BIGINT) = 0
    ORDER BY
        (selected_order = 1 OR selected_order = selected_count
         OR tag_order = 1 OR tag_order = tag_count) DESC,
        selected_order
    LIMIT :max_points
)
SELECT
    id, observed_at, tag_id, value_numeric, quality,
    diagnostic_code, diagnostic_detail,
    (raw_count > selected_count OR selected_count > :max_points) AS sampled
FROM capped
ORDER BY observed_at, id
"""


class PersistenceValidationError(ValueError):
    """Raised before persistence when configuration is invalid."""


class PersistenceNotFoundError(LookupError):
    """Raised when a repository operation targets no row."""


class PersistenceConflictError(RuntimeError):
    """Raised when database constraints reject a conflicting operation."""


def _text(value: str, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise PersistenceValidationError(f"{field} must be a string")
    normalized = value.strip()
    if not normalized:
        raise PersistenceValidationError(f"{field} must not be empty")
    if len(normalized) > maximum:
        raise PersistenceValidationError(f"{field} must be at most {maximum} characters")
    return normalized


def _optional_text(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _enum_value(value: object, expected: type, field: str) -> None:
    if not isinstance(value, expected):
        raise PersistenceValidationError(f"{field} must be a {expected.__name__}")


def _utc_datetime(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime):
        raise PersistenceValidationError(f"{field} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise PersistenceValidationError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def _numeric_value(value: bool | int | float | None) -> float | None:
    if value is None:
        return None
    return float(value)


@dataclass(frozen=True, slots=True)
class MeasurementSample:
    """One safe chart projection of an append-only measurement."""

    id: int
    observed_at: datetime
    tag_id: UUID
    value: float | None
    quality: ReadQuality
    diagnostic_code: str | None
    diagnostic_detail: str | None


@dataclass(frozen=True, slots=True)
class MeasurementPage:
    """Bounded history result with sampling metadata."""

    measurements: list[MeasurementSample]
    sampled: bool


@dataclass(frozen=True, slots=True)
class PLCConnectionSpec:
    """Validated create/update values for a PLC connection."""

    name: str
    host: str
    plc_family: PLCFamily
    communication_driver: PLCDriver
    rack: int | None
    slot: int | None
    poll_interval_ms: int = 1000
    enabled: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _text(self.name, "name", 100))
        object.__setattr__(self, "host", _text(self.host, "host", 255))
        _enum_value(self.plc_family, PLCFamily, "plc_family")
        _enum_value(self.communication_driver, PLCDriver, "communication_driver")
        expected_driver = (
            PLCDriver.CLASSIC_S7 if self.plc_family in _CLASSIC_FAMILIES else PLCDriver.S7COMMPLUS
        )
        if self.communication_driver is not expected_driver:
            raise PersistenceValidationError(
                f"{self.plc_family.value} requires {expected_driver.value}"
            )
        if type(self.poll_interval_ms) is not int or self.poll_interval_ms <= 0:
            raise PersistenceValidationError("poll_interval_ms must be a positive integer")
        for value, field in ((self.rack, "rack"), (self.slot, "slot")):
            if value is not None and (type(value) is not int or not 0 <= value <= 32_767):
                raise PersistenceValidationError(f"{field} must be a non-negative 16-bit integer")
        if self.communication_driver is PLCDriver.S7COMMPLUS and (
            self.rack is not None or self.slot is not None
        ):
            raise PersistenceValidationError("S7CommPlus connections do not use rack or slot")
        if type(self.enabled) is not bool:
            raise PersistenceValidationError("enabled must be a bool")


@dataclass(frozen=True, slots=True)
class TagSpec:
    """Validated create/update values for one tag."""

    plc_connection_id: UUID
    name: str
    address_or_symbolic_path: str
    address_kind: AddressKind
    data_type: DataType
    description: str | None = None
    enabled: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.plc_connection_id, UUID):
            raise PersistenceValidationError("plc_connection_id must be a UUID")
        object.__setattr__(self, "name", _text(self.name, "name", 100))
        object.__setattr__(
            self,
            "address_or_symbolic_path",
            _text(self.address_or_symbolic_path, "address_or_symbolic_path", 500),
        )
        object.__setattr__(self, "description", _optional_text(self.description, "description"))
        _enum_value(self.address_kind, AddressKind, "address_kind")
        _enum_value(self.data_type, DataType, "data_type")
        if type(self.enabled) is not bool:
            raise PersistenceValidationError("enabled must be a bool")


@dataclass(frozen=True, slots=True)
class GraphSeriesSpec:
    """One validated tag assignment and color within a graph."""

    tag_id: UUID
    color: str
    sort_order: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.tag_id, UUID):
            raise PersistenceValidationError("tag_id must be a UUID")
        if not isinstance(self.color, str) or _HEX_COLOR.fullmatch(self.color) is None:
            raise PersistenceValidationError("color must use #RRGGBB format")
        if type(self.sort_order) is not int or self.sort_order < 0:
            raise PersistenceValidationError("sort_order must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class GraphSpec:
    """Validated create/update values for one graph."""

    name: str
    description: str | None = None
    sort_order: int = 0
    series: tuple[GraphSeriesSpec, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _text(self.name, "name", 100))
        object.__setattr__(self, "description", _optional_text(self.description, "description"))
        if type(self.sort_order) is not int or self.sort_order < 0:
            raise PersistenceValidationError("sort_order must be a non-negative integer")
        tag_ids = [series.tag_id for series in self.series]
        if len(tag_ids) != len(set(tag_ids)):
            raise PersistenceValidationError("a graph cannot assign the same tag twice")


class AdminRepository:
    """Persistence and password lifecycle for the one local admin account."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def bootstrap(self) -> AppUser:
        """Create the required initial admin account if it does not exist."""
        user = self.get_by_username("admin")
        if user is None:
            user = AppUser(
                username="admin",
                password_hash=hash_initial_password(),
                must_change_password=True,
                is_active=True,
            )
            self._session.add(user)
            self._flush()
        return user

    def get_by_username(self, username: str) -> AppUser | None:
        return self._session.scalar(select(AppUser).where(AppUser.username == username))

    def require_active(self, user_id: UUID) -> AppUser:
        user = self._session.get(AppUser, user_id)
        if user is None or not user.is_active:
            raise PersistenceNotFoundError("Active administrator was not found")
        return user

    def authenticate(self, username: str, password: str) -> AppUser | None:
        user = self.get_by_username(username)
        if user is None or not user.is_active:
            return None
        try:
            valid = verify_password(password, user.password_hash)
        except PasswordHashError:
            raise
        return user if valid else None

    def change_password(self, user_id: UUID, current_password: str, new_password: str) -> AppUser:
        user = self.require_active(user_id)
        if not verify_password(current_password, user.password_hash):
            raise PersistenceValidationError("current password is incorrect")
        user.password_hash = hash_password(new_password)
        user.must_change_password = False
        user.updated_at = datetime.now(UTC)
        self._flush()
        return user

    def _flush(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise PersistenceConflictError(
                "Administrator account violates a database constraint"
            ) from error


class AppSessionRepository:
    """Issue and validate opaque cookie sessions without persisting tokens."""

    _LIFETIME = timedelta(hours=12)

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, user_id: UUID) -> tuple[AppSession, str]:
        token = secrets.token_urlsafe(32)
        model = AppSession(
            token_hash=self._token_hash(token),
            user_id=user_id,
            expires_at=datetime.now(UTC) + self._LIFETIME,
        )
        self._session.add(model)
        self._flush()
        return model, token

    def user_for_token(self, token: str) -> AppUser:
        model = self._session.get(AppSession, self._token_hash(token))
        expires_at = model.expires_at if model is not None else None
        if expires_at is not None and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if model is None or expires_at is None or expires_at <= datetime.now(UTC):
            if model is not None:
                self._session.delete(model)
                self._flush()
            raise PersistenceNotFoundError("Login session was not found or has expired")
        user = self._session.get(AppUser, model.user_id)
        if user is None or not user.is_active:
            raise PersistenceNotFoundError("Login session has no active administrator")
        return user

    def revoke(self, token: str) -> None:
        self._session.execute(
            delete(AppSession).where(AppSession.token_hash == self._token_hash(token))
        )

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("ascii")).hexdigest()

    def _flush(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise PersistenceConflictError(
                "Application session violates a database constraint"
            ) from error


class PLCConnectionRepository:
    """CRUD operations for PLC connection configuration."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, spec: PLCConnectionSpec) -> PLCConnection:
        model = PLCConnection(
            name=spec.name,
            host=spec.host,
            plc_family=spec.plc_family,
            communication_driver=spec.communication_driver,
            rack=spec.rack,
            slot=spec.slot,
            poll_interval_ms=spec.poll_interval_ms,
            enabled=spec.enabled,
            status=PLCConnectionStatus(state=ConnectionState.DISCONNECTED),
        )
        self._session.add(model)
        self._flush()
        return model

    def get(self, connection_id: UUID) -> PLCConnection | None:
        return self._session.get(PLCConnection, connection_id)

    def require(self, connection_id: UUID) -> PLCConnection:
        model = self.get(connection_id)
        if model is None:
            raise PersistenceNotFoundError(f"PLC connection {connection_id} was not found")
        return model

    def list(self, *, enabled_only: bool = False) -> list[PLCConnection]:
        statement = select(PLCConnection).order_by(PLCConnection.name)
        if enabled_only:
            statement = statement.where(PLCConnection.enabled.is_(True))
        return list(self._session.scalars(statement))

    def update(self, connection_id: UUID, spec: PLCConnectionSpec) -> PLCConnection:
        model = self.require(connection_id)
        expected_address_kind = (
            AddressKind.ABSOLUTE
            if spec.communication_driver is PLCDriver.CLASSIC_S7
            else AddressKind.SYMBOLIC
        )
        incompatible_tag = self._session.scalar(
            select(Tag)
            .where(Tag.plc_connection_id == connection_id)
            .where(Tag.address_kind != expected_address_kind)
            .limit(1)
        )
        if incompatible_tag is not None:
            raise PersistenceValidationError(
                "Cannot change the driver while incompatible tag addresses exist"
            )
        model.name = spec.name
        model.host = spec.host
        model.plc_family = spec.plc_family
        model.communication_driver = spec.communication_driver
        model.rack = spec.rack
        model.slot = spec.slot
        model.poll_interval_ms = spec.poll_interval_ms
        model.enabled = spec.enabled
        model.updated_at = datetime.now(UTC)
        self._flush()
        return model

    def update_status(
        self,
        connection_id: UUID,
        status: ConnectionStatus,
    ) -> PLCConnectionStatus:
        model = self.require(connection_id)
        if model.status is None:
            raise PersistenceNotFoundError(f"PLC connection {connection_id} has no status row")
        model.status.state = status.state
        model.status.last_successful_read = status.last_successful_read
        model.status.diagnostic_code = status.diagnostic_code
        model.status.diagnostic_detail = status.diagnostic_detail
        model.status.updated_at = datetime.now(UTC)
        self._flush()
        return model.status

    def set_credentials(
        self,
        connection_id: UUID,
        *,
        username: str | None,
        encrypted_password: str | None,
    ) -> PLCConnection:
        model = self.require(connection_id)
        if username is not None and (not isinstance(username, str) or len(username.strip()) > 255):
            raise PersistenceValidationError("credential username must be at most 255 characters")
        if username and encrypted_password is None:
            raise PersistenceValidationError("password is required with a configured username")
        if encrypted_password is not None and not encrypted_password.strip():
            raise PersistenceValidationError("encrypted password must not be empty")
        model.credential_username = username.strip() if username else None
        model.encrypted_password = encrypted_password
        model.updated_at = datetime.now(UTC)
        self._flush()
        return model

    def delete(self, connection_id: UUID) -> None:
        self._session.delete(self.require(connection_id))
        self._flush()

    def _flush(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise PersistenceConflictError(
                "PLC connection violates a database constraint"
            ) from error


class TagRepository:
    """CRUD operations for manually configured tags."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._connections = PLCConnectionRepository(session)

    def create(self, spec: TagSpec) -> Tag:
        self._validate_connection_driver(spec)
        model = Tag(
            plc_connection_id=spec.plc_connection_id,
            name=spec.name,
            address_or_symbolic_path=spec.address_or_symbolic_path,
            address_kind=spec.address_kind,
            data_type=spec.data_type,
            description=spec.description,
            enabled=spec.enabled,
        )
        self._session.add(model)
        self._flush()
        return model

    def get(self, tag_id: UUID) -> Tag | None:
        return self._session.get(Tag, tag_id)

    def require(self, tag_id: UUID) -> Tag:
        model = self.get(tag_id)
        if model is None:
            raise PersistenceNotFoundError(f"Tag {tag_id} was not found")
        return model

    def list(
        self, *, plc_connection_id: UUID | None = None, enabled_only: bool = False
    ) -> list[Tag]:
        statement = select(Tag).order_by(Tag.name)
        if plc_connection_id is not None:
            statement = statement.where(Tag.plc_connection_id == plc_connection_id)
        if enabled_only:
            statement = statement.where(Tag.enabled.is_(True))
        return list(self._session.scalars(statement))

    def update(self, tag_id: UUID, spec: TagSpec) -> Tag:
        model = self.require(tag_id)
        self._validate_connection_driver(spec)
        model.plc_connection_id = spec.plc_connection_id
        model.name = spec.name
        model.address_or_symbolic_path = spec.address_or_symbolic_path
        model.address_kind = spec.address_kind
        model.data_type = spec.data_type
        model.description = spec.description
        model.enabled = spec.enabled
        model.updated_at = datetime.now(UTC)
        self._flush()
        return model

    def delete(self, tag_id: UUID) -> None:
        self._session.delete(self.require(tag_id))
        self._flush()

    def _validate_connection_driver(self, spec: TagSpec) -> None:
        connection = self._connections.require(spec.plc_connection_id)
        expected = (
            AddressKind.ABSOLUTE
            if connection.communication_driver is PLCDriver.CLASSIC_S7
            else AddressKind.SYMBOLIC
        )
        if spec.address_kind is not expected:
            raise PersistenceValidationError(
                f"{connection.communication_driver.value} requires {expected.value} tags"
            )

    def _flush(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise PersistenceConflictError("Tag violates a database constraint") from error


class GraphRepository:
    """CRUD operations for graph definitions and their tag series."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, spec: GraphSpec) -> Graph:
        model = Graph(
            name=spec.name,
            description=spec.description,
            sort_order=spec.sort_order,
            series=self._create_series(spec.series),
        )
        self._session.add(model)
        self._flush()
        return model

    def get(self, graph_id: UUID) -> Graph | None:
        return self._session.get(Graph, graph_id)

    def require(self, graph_id: UUID) -> Graph:
        model = self.get(graph_id)
        if model is None:
            raise PersistenceNotFoundError(f"Graph {graph_id} was not found")
        return model

    def list(self) -> list[Graph]:
        return list(self._session.scalars(select(Graph).order_by(Graph.sort_order, Graph.name)))

    def update(self, graph_id: UUID, spec: GraphSpec) -> Graph:
        model = self.require(graph_id)
        model.name = spec.name
        model.description = spec.description
        model.sort_order = spec.sort_order
        model.series.clear()
        self._session.flush()
        model.series.extend(self._create_series(spec.series))
        model.updated_at = datetime.now(UTC)
        self._flush()
        return model

    def delete(self, graph_id: UUID) -> None:
        self._session.delete(self.require(graph_id))
        self._flush()

    def _create_series(self, specs: tuple[GraphSeriesSpec, ...]) -> builtins_list[GraphSeries]:
        result: builtins_list[GraphSeries] = []
        for spec in specs:
            if self._session.get(Tag, spec.tag_id) is None:
                raise PersistenceNotFoundError(f"Tag {spec.tag_id} was not found")
            result.append(
                GraphSeries(
                    tag_id=spec.tag_id,
                    color=spec.color,
                    sort_order=spec.sort_order,
                )
            )
        return result

    def _flush(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise PersistenceConflictError("Graph violates a database constraint") from error


class LogSessionRepository:
    """Controlled create, lifecycle update, and read operations for log sessions."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self,
        *,
        started_at: datetime,
        started_by: UUID | None = None,
        notes: str | None = None,
    ) -> LogSession:
        if started_by is not None and not isinstance(started_by, UUID):
            raise PersistenceValidationError("started_by must be a UUID")
        model = LogSession(
            started_at=_utc_datetime(started_at, "started_at"),
            status=LogSessionStatus.RUNNING,
            started_by=started_by,
            notes=_optional_text(notes, "notes"),
        )
        self._session.add(model)
        self._flush()
        return model

    def get(self, session_id: UUID) -> LogSession | None:
        return self._session.get(LogSession, session_id)

    def require(self, session_id: UUID) -> LogSession:
        model = self.get(session_id)
        if model is None:
            raise PersistenceNotFoundError(f"Log session {session_id} was not found")
        return model

    def get_active(self) -> LogSession | None:
        statement = select(LogSession).where(LogSession.status == LogSessionStatus.RUNNING)
        return self._session.scalar(statement)

    def list(self) -> list[LogSession]:
        statement = select(LogSession).order_by(LogSession.started_at.desc())
        return list(self._session.scalars(statement))

    def close(
        self,
        session_id: UUID,
        *,
        ended_at: datetime,
        status: LogSessionStatus = LogSessionStatus.STOPPED,
        notes: str | None = None,
    ) -> LogSession:
        if status is LogSessionStatus.RUNNING:
            raise PersistenceValidationError("closed sessions cannot remain RUNNING")
        _enum_value(status, LogSessionStatus, "status")
        normalized_end = _utc_datetime(ended_at, "ended_at")
        model = self.require(session_id)
        if model.status is not LogSessionStatus.RUNNING:
            raise PersistenceValidationError("Only a RUNNING log session can be closed")
        if normalized_end < model.started_at:
            raise PersistenceValidationError("ended_at must not precede started_at")
        model.ended_at = normalized_end
        model.status = status
        if notes is not None:
            model.notes = _optional_text(notes, "notes")
        self._flush()
        return model

    def _flush(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise PersistenceConflictError("Log session violates a database constraint") from error


class MeasurementRepository:
    """Append-only batched storage for normalized read outcomes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def append(
        self,
        *,
        session_id: UUID,
        tag_id: UUID,
        observed_at: datetime,
        value: bool | int | float | None,
        quality: ReadQuality,
        diagnostic_code: str | None = None,
        diagnostic_detail: str | None = None,
    ) -> Measurement:
        model = Measurement(
            session_id=session_id,
            tag_id=tag_id,
            observed_at=_utc_datetime(observed_at, "observed_at"),
            value_numeric=_numeric_value(value),
            quality=quality,
            diagnostic_code=_optional_text(diagnostic_code, "diagnostic_code"),
            diagnostic_detail=_optional_text(diagnostic_detail, "diagnostic_detail"),
        )
        if quality is ReadQuality.GOOD and value is None:
            raise PersistenceValidationError("GOOD measurements require a value")
        if quality is not ReadQuality.GOOD and value is not None:
            raise PersistenceValidationError("failed measurements must not contain a value")
        self._session.add(model)
        self._flush()
        return model

    def append_many(
        self,
        session_id: UUID,
        values: list[
            tuple[
                UUID,
                datetime,
                bool | int | float | None,
                ReadQuality,
                str | None,
                str | None,
            ]
        ],
    ) -> int:
        rows: list[Measurement] = []
        for tag_id, observed_at, value, quality, code, detail in values:
            if quality is ReadQuality.GOOD and value is None:
                raise PersistenceValidationError("GOOD measurements require a value")
            if quality is not ReadQuality.GOOD and value is not None:
                raise PersistenceValidationError("failed measurements must not contain a value")
            rows.append(
                Measurement(
                    session_id=session_id,
                    tag_id=tag_id,
                    observed_at=_utc_datetime(observed_at, "observed_at"),
                    value_numeric=_numeric_value(value),
                    quality=quality,
                    diagnostic_code=_optional_text(code, "diagnostic_code"),
                    diagnostic_detail=_optional_text(detail, "diagnostic_detail"),
                )
            )
        self._session.add_all(rows)
        self._flush()
        return len(rows)

    def list_for_session(
        self, session_id: UUID, *, tag_id: UUID | None = None
    ) -> list[Measurement]:
        statement = (
            select(Measurement)
            .where(Measurement.session_id == session_id)
            .order_by(Measurement.observed_at, Measurement.id)
        )
        if tag_id is not None:
            statement = statement.where(Measurement.tag_id == tag_id)
        return list(self._session.scalars(statement))

    def list_range(
        self,
        session_id: UUID,
        *,
        start_at: datetime,
        end_at: datetime,
        tag_ids: tuple[UUID, ...] = (),
        max_points: int = 10_000,
    ) -> MeasurementPage:
        """Return a bounded chart projection ordered by UTC observation time."""
        normalized_start = _utc_datetime(start_at, "start_at")
        normalized_end = _utc_datetime(end_at, "end_at")
        if normalized_end < normalized_start:
            raise PersistenceValidationError("end_at must not precede start_at")
        if type(max_points) is not int or max_points < 1:
            raise PersistenceValidationError("max_points must be a positive integer")

        if self._session.get_bind().dialect.name == "postgresql":
            tag_count = max(len(tag_ids), 1)
            points_per_tag = max(max_points // (tag_count * 4), 1)
            duration = max((normalized_end - normalized_start).total_seconds(), 0.001)
            bucket_seconds = max(duration / points_per_tag, 0.001)
            tag_filter = ""
            parameters: dict[str, object] = {
                "session_id": session_id,
                "start_at": normalized_start,
                "end_at": normalized_end,
                "bucket_seconds": bucket_seconds,
                "max_points": max_points,
            }
            if tag_ids:
                tag_filter = "AND m.tag_id = ANY(CAST(:tag_ids AS uuid[]))"
                parameters["tag_ids"] = [str(tag_id) for tag_id in tag_ids]
            query = _POSTGRES_HISTORY_QUERY.format(tag_filter=tag_filter)
            postgres_rows = self._session.execute(text(query), parameters).mappings().all()
            samples = [self._sample_from_mapping(row) for row in postgres_rows]
            return MeasurementPage(
                measurements=samples,
                sampled=bool(postgres_rows) and bool(postgres_rows[0]["sampled"]),
            )

        statement = (
            select(Measurement)
            .where(Measurement.session_id == session_id)
            .where(Measurement.observed_at >= normalized_start)
            .where(Measurement.observed_at <= normalized_end)
            .order_by(Measurement.observed_at, Measurement.id)
            .limit(max_points * 32)
        )
        if tag_ids:
            statement = statement.where(Measurement.tag_id.in_(tag_ids))
        model_rows = list(self._session.scalars(statement))
        if len(model_rows) < max_points * 32:
            sampled = len(model_rows) > max_points
            model_rows = self._downsample_models(model_rows, max_points)
        else:
            sampled = True
            model_rows = self._downsample_models(model_rows, max_points)
        return MeasurementPage(
            measurements=[self._sample_from_model(row) for row in model_rows],
            sampled=sampled,
        )

    def list_after(
        self,
        session_id: UUID,
        *,
        after_id: int,
        tag_ids: tuple[UUID, ...] = (),
        limit: int = 5_000,
    ) -> list[MeasurementSample]:
        """Return a bounded realtime cursor page."""
        if type(after_id) is not int or after_id < 0:
            raise PersistenceValidationError("after_id must be a non-negative integer")
        if type(limit) is not int or not 1 <= limit <= 10_000:
            raise PersistenceValidationError("limit must be between 1 and 10000")
        statement = (
            select(Measurement)
            .where(Measurement.session_id == session_id)
            .where(Measurement.id > after_id)
            .order_by(Measurement.id)
            .limit(limit)
        )
        if tag_ids:
            statement = statement.where(Measurement.tag_id.in_(tag_ids))
        return [self._sample_from_model(row) for row in self._session.scalars(statement)]

    def latest_id_for_session(self, session_id: UUID) -> int:
        """Return the global realtime cursor, including unrequested tags."""
        latest = self._session.scalar(
            select(Measurement.id)
            .where(Measurement.session_id == session_id)
            .order_by(Measurement.id.desc())
            .limit(1)
        )
        return int(latest or 0)

    @staticmethod
    def _sample_from_model(row: Measurement) -> MeasurementSample:
        observed_at = row.observed_at
        if observed_at.tzinfo is None:
            observed_at = observed_at.replace(tzinfo=UTC)
        return MeasurementSample(
            id=row.id,
            observed_at=observed_at,
            tag_id=row.tag_id,
            value=row.value_numeric,
            quality=row.quality,
            diagnostic_code=row.diagnostic_code,
            diagnostic_detail=row.diagnostic_detail,
        )

    @staticmethod
    def _sample_from_mapping(row: Any) -> MeasurementSample:
        return MeasurementSample(
            id=int(row["id"]),
            observed_at=row["observed_at"],
            tag_id=UUID(str(row["tag_id"])),
            value=float(row["value_numeric"]) if row["value_numeric"] is not None else None,
            quality=ReadQuality(row["quality"]),
            diagnostic_code=row["diagnostic_code"],
            diagnostic_detail=row["diagnostic_detail"],
        )

    @staticmethod
    def _downsample_models(rows: list[Measurement], max_points: int) -> list[Measurement]:
        if len(rows) <= max_points:
            return rows
        step = math.ceil(len(rows) / max_points)
        sampled = rows[::step]
        if sampled[-1].id != rows[-1].id:
            if len(sampled) < max_points:
                sampled.append(rows[-1])
            else:
                sampled[-1] = rows[-1]
        return sampled

    def _flush(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise PersistenceConflictError("Measurement violates a database constraint") from error


class LoggerControlRepository:
    """Single-writer desired state for the long-running poller."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def desired_state(self) -> LogSessionStatus:
        control = self._session.get(LoggerControl, 1)
        if control is None:
            raise PersistenceNotFoundError("logger_control singleton is missing")
        return (
            LogSessionStatus.RUNNING
            if control.desired_state == LogSessionStatus.RUNNING.value
            else LogSessionStatus.STOPPED
        )

    def request_run(self) -> None:
        self._set(LogSessionStatus.RUNNING)

    def request_stop(self) -> None:
        self._set(LogSessionStatus.STOPPED)

    def _set(self, state: LogSessionStatus) -> None:
        control = self._session.get(LoggerControl, 1)
        if control is None:
            raise PersistenceNotFoundError("logger_control singleton is missing")
        control.desired_state = state.value
        control.updated_at = datetime.now(UTC)
        self._flush()

    def _flush(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise PersistenceConflictError(
                "Logger control violates a database constraint"
            ) from error


def interrupt_open_sessions(session: Session, *, ended_at: datetime) -> int:
    """Mark startup remnants as interrupted because polling is not automatically resumed."""
    normalized_end = _utc_datetime(ended_at, "ended_at")
    open_session_ids = list(
        session.scalars(select(LogSession.id).where(LogSession.status == LogSessionStatus.RUNNING))
    )
    if open_session_ids:
        for model in session.scalars(select(LogSession).where(LogSession.id.in_(open_session_ids))):
            if normalized_end < model.started_at:
                model.ended_at = model.started_at
            else:
                model.ended_at = normalized_end
            model.status = LogSessionStatus.INTERRUPTED
    return len(open_session_ids)


def disconnect_all_connections(session: Session) -> int:
    """Set all operational connection statuses to a clean stopped state."""
    connection_ids = list(session.scalars(select(PLCConnectionStatus.plc_connection_id)))
    session.execute(
        update(PLCConnectionStatus).values(
            state=ConnectionState.DISCONNECTED,
            diagnostic_code=None,
            diagnostic_detail=None,
            updated_at=datetime.now(UTC),
        )
    )
    return len(connection_ids)
