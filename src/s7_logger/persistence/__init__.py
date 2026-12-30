"""Database persistence boundary."""

from s7_logger.persistence.database import (
    create_database_engine,
    create_session_factory,
    session_scope,
)
from s7_logger.persistence.models import (
    AppUser,
    Base,
    LogSession,
    PLCConnection,
    PLCConnectionStatus,
    Tag,
)
from s7_logger.persistence.repositories import (
    LogSessionRepository,
    PersistenceConflictError,
    PersistenceNotFoundError,
    PersistenceValidationError,
    PLCConnectionRepository,
    PLCConnectionSpec,
    TagRepository,
    TagSpec,
)
from s7_logger.persistence.session_types import LogSessionStatus

__all__ = [
    "AppUser",
    "Base",
    "LogSession",
    "LogSessionRepository",
    "LogSessionStatus",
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
    "session_scope",
]
