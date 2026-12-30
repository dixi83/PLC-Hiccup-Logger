"""Read-only PLC driver contract and protocol-independent input types."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from s7_logger.domain import (
    AddressKind,
    ConnectionInfo,
    ConnectionStatus,
    DataType,
    PLCDriver,
    PLCFamily,
    TagReadResult,
)


@dataclass(frozen=True, slots=True)
class PLCSecret:
    """An in-memory secret with redacted normal representations."""

    _value: str

    def get_secret_value(self) -> str:
        """Return the secret only to a trusted PLC adapter call."""
        return self._value

    def __str__(self) -> str:
        return "[REDACTED]"

    def __repr__(self) -> str:
        return "PLCSecret('[REDACTED]')"


@dataclass(frozen=True, slots=True)
class PLCAuthentication:
    """Transient authentication material; never a persistence model."""

    username: str = ""
    password: PLCSecret | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.username, str):
            raise TypeError("username must be a string")
        if self.password is not None and not isinstance(self.password, PLCSecret):
            raise TypeError("password must be a PLCSecret")
        normalized_username = self.username.strip()
        if self.password is None and normalized_username:
            raise ValueError("password is required when username is configured")
        object.__setattr__(self, "username", normalized_username)


@dataclass(frozen=True, slots=True)
class PLCTlsConfiguration:
    """Explicit optional TLS trust and client identity configuration."""

    enabled: bool = False
    ca_file: Path | None = None
    client_certificate: Path | None = None
    client_private_key: Path | None = None
    certificate_fingerprint: str | None = None

    def __post_init__(self) -> None:
        if type(self.enabled) is not bool:
            raise TypeError("enabled must be a bool")
        certificate = self.client_certificate
        private_key = self.client_private_key
        if (certificate is None) != (private_key is None):
            raise ValueError("client_certificate and client_private_key must be supplied together")
        has_user_trust = any(
            value is not None
            for value in (
                self.ca_file,
                certificate,
                private_key,
                self.certificate_fingerprint,
            )
        )
        if has_user_trust and not self.enabled:
            raise ValueError("TLS trust material requires enabled TLS")
        if self.enabled and self.ca_file is None and self.certificate_fingerprint is None:
            raise ValueError(
                "TLS requires a CA file or certificate fingerprint for server verification"
            )
        for field_name, path in (
            ("ca_file", self.ca_file),
            ("client_certificate", certificate),
            ("client_private_key", private_key),
        ):
            if path is not None and not isinstance(path, Path):
                raise TypeError(f"{field_name} must be a Path")


@dataclass(frozen=True, slots=True)
class PLCConnectionConfiguration:
    """One validated, protocol-independent driver configuration."""

    family: PLCFamily
    driver: PLCDriver
    host: str
    port: int = 102
    rack: int | None = None
    slot: int | None = None
    connect_timeout_seconds: float = 5.0
    read_timeout_seconds: float = 5.0
    authentication: PLCAuthentication = PLCAuthentication()
    tls: PLCTlsConfiguration = PLCTlsConfiguration()

    def __post_init__(self) -> None:
        if not isinstance(self.family, PLCFamily):
            raise TypeError("family must be a PLCFamily")
        if not isinstance(self.driver, PLCDriver):
            raise TypeError("driver must be a PLCDriver")
        if not isinstance(self.host, str) or not self.host.strip():
            raise ValueError("host must not be empty")
        object.__setattr__(self, "host", self.host.strip())
        if type(self.port) is not int or not 1 <= self.port <= 65_535:
            raise ValueError("port must be between 1 and 65535")
        if self.connect_timeout_seconds <= 0 or self.read_timeout_seconds <= 0:
            raise ValueError("timeouts must be positive")


@dataclass(frozen=True, slots=True)
class TagDefinition:
    """One manually configured tag passed to a read-only driver."""

    tag_id: str
    address: str
    address_kind: AddressKind
    data_type: DataType

    def __post_init__(self) -> None:
        if not isinstance(self.tag_id, str) or not self.tag_id.strip():
            raise ValueError("tag_id must not be empty")
        if not isinstance(self.address, str) or not self.address.strip():
            raise ValueError("address must not be empty")
        if not isinstance(self.address_kind, AddressKind):
            raise TypeError("address_kind must be an AddressKind")
        if not isinstance(self.data_type, DataType):
            raise TypeError("data_type must be a DataType")
        object.__setattr__(self, "tag_id", self.tag_id.strip())
        object.__setattr__(self, "address", self.address.strip())


class PLCReadDriver(Protocol):
    """Read-only boundary exposed by concrete PLC adapters."""

    def connect(self) -> ConnectionInfo:
        """Connect and return sanitized PLC metadata."""
        ...

    def disconnect(self) -> None:
        """Close the protocol connection."""
        ...

    def read_tag(self, tag: TagDefinition) -> TagReadResult:
        """Read one configured tag without fabricating failed values."""
        ...

    def read_tags(self, tags: Sequence[TagDefinition]) -> list[TagReadResult]:
        """Read tags and return one result per item."""
        ...

    def connection_status(self) -> ConnectionStatus:
        """Return the latest sanitized state."""
        ...
