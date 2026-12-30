"""Database-facing operations used by the polling coordinator."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session, sessionmaker

from s7_logger.acquisition.configuration import CredentialProvider, PLCWorkItem
from s7_logger.domain import ConnectionStatus, TagReadResult
from s7_logger.persistence import (
    LoggerControlRepository,
    LogSessionRepository,
    LogSessionStatus,
    MeasurementRepository,
    PLCConnectionRepository,
    TagRepository,
    disconnect_all_connections,
    interrupt_open_sessions,
    session_scope,
)
from s7_logger.plc import PLCConnectionConfiguration, TagDefinition


class AcquisitionStoreProtocol(Protocol):
    """Persistence boundary consumed by the acquisition coordinator."""

    def load_work_items(self) -> list[PLCWorkItem]: ...

    def start_session(self) -> UUID: ...

    def close_session(
        self,
        session_id: UUID,
        *,
        status: LogSessionStatus,
        notes: str | None = None,
    ) -> None: ...

    def save_measurements(self, session_id: UUID, results: Sequence[TagReadResult]) -> None: ...

    def save_connection_status(self, connection_id: UUID, status: ConnectionStatus) -> None: ...

    def desired_state(self) -> LogSessionStatus: ...

    def request_run(self) -> None: ...

    def request_stop(self) -> None: ...

    def recover_after_restart(self) -> int: ...


class PollingStore:
    """Repository adapter for one acquisition session."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        credential_provider: CredentialProvider,
    ) -> None:
        self._session_factory = session_factory
        self._credential_provider = credential_provider

    def load_work_items(self) -> list[PLCWorkItem]:
        """Snapshot enabled connection/tag configuration for a new run."""
        with session_scope(self._session_factory) as session:
            connections = PLCConnectionRepository(session).list(enabled_only=True)
            tags = TagRepository(session)
            items: list[PLCWorkItem] = []
            for connection in connections:
                configured_tags = tags.list(
                    plc_connection_id=connection.id,
                    enabled_only=True,
                )
                if not configured_tags:
                    continue
                items.append(
                    PLCWorkItem(
                        connection_id=connection.id,
                        connection=PLCConnectionConfiguration(
                            family=connection.plc_family,
                            driver=connection.communication_driver,
                            host=connection.host,
                            rack=connection.rack,
                            slot=connection.slot,
                            authentication=self._credential_provider.authentication_for(
                                connection.id
                            ),
                            tls=self._credential_provider.tls_for(connection.id),
                        ),
                        poll_interval_ms=connection.poll_interval_ms,
                        tags=tuple(
                            TagDefinition(
                                tag_id=str(tag.id),
                                address=tag.address_or_symbolic_path,
                                address_kind=tag.address_kind,
                                data_type=tag.data_type,
                            )
                            for tag in configured_tags
                        ),
                    )
                )
            return items

    def start_session(self) -> UUID:
        """Create the global running session."""
        with session_scope(self._session_factory) as session:
            return LogSessionRepository(session).create(started_at=datetime.now(UTC)).id

    def close_session(
        self,
        session_id: UUID,
        *,
        status: LogSessionStatus,
        notes: str | None = None,
    ) -> None:
        """Close a session as stopped, interrupted, or failed."""
        with session_scope(self._session_factory) as session:
            LogSessionRepository(session).close(
                session_id,
                ended_at=datetime.now(UTC),
                status=status,
                notes=notes,
            )

    def save_measurements(self, session_id: UUID, results: Sequence[TagReadResult]) -> None:
        """Persist one PLC read batch atomically."""
        values = [
            (
                UUID(result.tag_id),
                result.observed_at,
                result.value,
                result.quality,
                result.diagnostic_code,
                result.diagnostic_detail,
            )
            for result in results
        ]
        with session_scope(self._session_factory) as session:
            MeasurementRepository(session).append_many(session_id, values)

    def save_connection_status(self, connection_id: UUID, status: ConnectionStatus) -> None:
        """Persist sanitized status from the adapter."""
        with session_scope(self._session_factory) as session:
            PLCConnectionRepository(session).update_status(connection_id, status)

    def desired_state(self) -> LogSessionStatus:
        with session_scope(self._session_factory) as session:
            return LoggerControlRepository(session).desired_state()

    def request_run(self) -> None:
        with session_scope(self._session_factory) as session:
            LoggerControlRepository(session).request_run()

    def request_stop(self) -> None:
        with session_scope(self._session_factory) as session:
            LoggerControlRepository(session).request_stop()

    def recover_after_restart(self) -> int:
        """Leave the logger stopped and mark stale running sessions interrupted."""
        with session_scope(self._session_factory) as session:
            count = interrupt_open_sessions(session, ended_at=datetime.now(UTC))
            disconnect_all_connections(session)
            LoggerControlRepository(session).request_stop()
            return count


def try_acquire_poller_leader(engine: Engine) -> Connection | None:
    """Acquire and hold the application-wide PostgreSQL poller lock."""
    connection = engine.connect()
    acquired = bool(
        connection.exec_driver_sql("SELECT pg_try_advisory_lock(73190421)").scalar_one()
    )
    if not acquired:
        connection.close()
        return None
    return connection


def release_poller_leader(connection: Connection) -> None:
    """Release the PostgreSQL session lock before returning the connection to its pool."""
    try:
        connection.exec_driver_sql("SELECT pg_advisory_unlock(73190421)")
    finally:
        connection.close()
