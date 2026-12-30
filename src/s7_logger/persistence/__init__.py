"""Database persistence boundary."""

from s7_logger.persistence.database import (
    create_database_engine,
    create_session_factory,
    session_scope,
)
from s7_logger.persistence.models import (
    AppUser,
    Base,
    LoggerControl,
    LogSession,
    Measurement,
    PLCConnection,
    PLCConnectionStatus,
    Tag,
)
from s7_logger.persistence.repositories import (
    LoggerControlRepository,
    LogSessionRepository,
    MeasurementRepository,
    PersistenceConflictError,
    PersistenceNotFoundError,
    PersistenceValidationError,
    PLCConnectionRepository,
    PLCConnectionSpec,
    TagRepository,
    TagSpec,
    disconnect_all_connections,
    interrupt_open_sessions,
)
from s7_logger.persistence.session_types import LogSessionStatus

__all__ = [
    "AppUser",
    "Base",
    "LogSession",
    "LogSessionRepository",
    "LogSessionStatus",
    "LoggerControl",
    "LoggerControlRepository",
    "Measurement",
    "MeasurementRepository",
    "PLCConnection",
    "PLCConnectionRepository",
    "PLCConnectionSpec",
    "PLCConnectionStatus",
    "PersistenceConflictError",
    "PersistenceNotFoundError",
    "PersistenceValidationError",
    "Tag",
    "TagRepository",
    "TagSpec",
    "create_database_engine",
    "create_session_factory",
    "disconnect_all_connections",
    "interrupt_open_sessions",
    "session_scope",
]
