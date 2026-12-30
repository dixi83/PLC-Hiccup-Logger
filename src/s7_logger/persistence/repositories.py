"""Typed repositories for Phase 1 configuration and session metadata."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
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
    LoggerControl,
    LogSession,
    Measurement,
    PLCConnection,
    PLCConnectionStatus,
    Tag,
)
from s7_logger.persistence.session_types import LogSessionStatus

_CLASSIC_FAMILIES = frozenset({PLCFamily.S7_300, PLCFamily.S7_400})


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
