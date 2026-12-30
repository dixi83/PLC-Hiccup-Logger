"""Immutable protocol-independent result models."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import TypeAlias, TypeVar

from s7_logger.domain.enums import (
    ConnectionState,
    DataType,
    PLCDriver,
    PLCFamily,
    ReadQuality,
)

NormalizedValue: TypeAlias = bool | int | float
DomainEnum = TypeVar("DomainEnum", bound=Enum)

_INTEGER_RANGES = {
    DataType.BYTE: (0, 255),
    DataType.WORD: (0, 65_535),
    DataType.INT: (-32_768, 32_767),
    DataType.DWORD: (0, 4_294_967_295),
    DataType.DINT: (-2_147_483_648, 2_147_483_647),
}


class DomainValidationError(ValueError):
    """Raised when a domain model receives an invalid value."""


def _required_text(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise DomainValidationError(f"{field_name} must be a string")
    stripped = value.strip()
    if not stripped:
        raise DomainValidationError(f"{field_name} must not be empty")
    return stripped


def _optional_text(value: str | None, field_name: str) -> str | None:
    if value is None:
        return None
    return _required_text(value, field_name)


def _utc_datetime(value: datetime, field_name: str) -> datetime:
    if not isinstance(value, datetime):
        raise DomainValidationError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise DomainValidationError(f"{field_name} must be timezone-aware")
    return value.astimezone(UTC)


def _enum_value(value: DomainEnum, expected_type: type[DomainEnum], field_name: str) -> DomainEnum:
    if not isinstance(value, expected_type):
        raise DomainValidationError(f"{field_name} must be a {expected_type.__name__}")
    return value


def _validate_read_value(data_type: DataType, value: NormalizedValue) -> None:
    if data_type is DataType.BOOL:
        if type(value) is not bool:
            raise DomainValidationError("BOOL values must be bool")
        return

    if data_type in _INTEGER_RANGES:
        if type(value) is not int:
            raise DomainValidationError(f"{data_type.value} values must be int")
        minimum, maximum = _INTEGER_RANGES[data_type]
        if not minimum <= value <= maximum:
            raise DomainValidationError(
                f"{data_type.value} values must be between {minimum} and {maximum}"
            )
        return

    if type(value) is not float:
        raise DomainValidationError(f"{data_type.value} values must be float")
    if not math.isfinite(value):
        raise DomainValidationError(f"{data_type.value} values must be finite")


@dataclass(frozen=True, slots=True)
class TagReadResult:
    """Normalized outcome of one configured tag read."""

    tag_id: str
    value: NormalizedValue | None
    data_type: DataType
    observed_at: datetime
    quality: ReadQuality
    diagnostic_code: str | None = None
    diagnostic_detail: str | None = None

    def __post_init__(self) -> None:
        _enum_value(self.data_type, DataType, "data_type")
        _enum_value(self.quality, ReadQuality, "quality")
        object.__setattr__(self, "tag_id", _required_text(self.tag_id, "tag_id"))
        object.__setattr__(
            self,
            "observed_at",
            _utc_datetime(self.observed_at, "observed_at"),
        )
        object.__setattr__(
            self,
            "diagnostic_code",
            _optional_text(self.diagnostic_code, "diagnostic_code"),
        )
        object.__setattr__(
            self,
            "diagnostic_detail",
            _optional_text(self.diagnostic_detail, "diagnostic_detail"),
        )

        if self.quality is ReadQuality.GOOD:
            if self.value is None:
                raise DomainValidationError("GOOD reads must contain a value")
            _validate_read_value(self.data_type, self.value)
        elif self.value is not None:
            raise DomainValidationError("non-GOOD reads must not contain a value")


@dataclass(frozen=True, slots=True)
class ConnectionInfo:
    """Sanitized metadata for an established PLC connection."""

    family: PLCFamily
    driver: PLCDriver
    protocol_version: str | None = None
    cpu_model: str | None = None
    firmware_version: str | None = None

    def __post_init__(self) -> None:
        _enum_value(self.family, PLCFamily, "family")
        _enum_value(self.driver, PLCDriver, "driver")
        for field_name in ("protocol_version", "cpu_model", "firmware_version"):
            object.__setattr__(
                self,
                field_name,
                _optional_text(getattr(self, field_name), field_name),
            )


@dataclass(frozen=True, slots=True)
class ConnectionStatus:
    """Current protocol-independent application connection state."""

    state: ConnectionState
    last_successful_read: datetime | None = None
    diagnostic_code: str | None = None
    diagnostic_detail: str | None = None

    def __post_init__(self) -> None:
        _enum_value(self.state, ConnectionState, "state")
        if self.last_successful_read is not None:
            object.__setattr__(
                self,
                "last_successful_read",
                _utc_datetime(self.last_successful_read, "last_successful_read"),
            )
        object.__setattr__(
            self,
            "diagnostic_code",
            _optional_text(self.diagnostic_code, "diagnostic_code"),
        )
        object.__setattr__(
            self,
            "diagnostic_detail",
            _optional_text(self.diagnostic_detail, "diagnostic_detail"),
        )
