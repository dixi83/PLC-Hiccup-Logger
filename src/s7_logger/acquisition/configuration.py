"""Immutable PLC work configuration loaded for one logging session."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from s7_logger.plc import (
    PLCAuthentication,
    PLCConnectionConfiguration,
    PLCTlsConfiguration,
    TagDefinition,
)


@dataclass(frozen=True, slots=True)
class PLCWorkItem:
    """One independently scheduled PLC and its enabled tags."""

    connection_id: UUID
    connection: PLCConnectionConfiguration
    poll_interval_ms: int
    tags: tuple[TagDefinition, ...]


class CredentialProvider(Protocol):
    """Transient credential source; never a persistence API."""

    def authentication_for(self, connection_id: UUID) -> PLCAuthentication:
        """Return transient authentication for one connection."""
        ...

    def tls_for(self, connection_id: UUID) -> PLCTlsConfiguration:
        """Return transient explicit TLS configuration for one connection."""
        ...


class DefaultCredentialProvider:
    """Use the current no-user-certificate, no-password connection baseline."""

    def authentication_for(self, connection_id: UUID) -> PLCAuthentication:
        del connection_id
        return PLCAuthentication()

    def tls_for(self, connection_id: UUID) -> PLCTlsConfiguration:
        del connection_id
        return PLCTlsConfiguration()
