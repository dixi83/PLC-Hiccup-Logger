"""Immutable PLC work configuration loaded for one logging session."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from s7_logger.persistence import PLCConnectionRepository, session_scope
from s7_logger.plc import (
    PLCAuthentication,
    PLCConnectionConfiguration,
    PLCSecret,
    PLCTlsConfiguration,
    TagDefinition,
)
from s7_logger.security import CredentialEncryption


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


class DatabaseCredentialProvider:
    """Decrypt persisted PLC credentials only at the poller boundary."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        encryption: CredentialEncryption,
    ) -> None:
        self._session_factory = session_factory
        self._encryption = encryption

    def authentication_for(self, connection_id: UUID) -> PLCAuthentication:
        with session_scope(self._session_factory) as session:
            connection = PLCConnectionRepository(session).require(connection_id)
            encrypted = connection.encrypted_password
            if encrypted is None:
                return PLCAuthentication(username=connection.credential_username or "")
            password = self._encryption.decrypt(encrypted, connection_id=connection.id)
            if not self._encryption.uses_current_key(encrypted):
                PLCConnectionRepository(session).set_credentials(
                    connection.id,
                    username=connection.credential_username,
                    encrypted_password=self._encryption.encrypt(
                        password,
                        connection_id=connection.id,
                    ),
                )
            return PLCAuthentication(
                username=connection.credential_username or "",
                password=PLCSecret(password),
            )

    def tls_for(self, connection_id: UUID) -> PLCTlsConfiguration:
        del connection_id
        return PLCTlsConfiguration()
