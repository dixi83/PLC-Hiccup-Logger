"""Validated application settings and external secret loading."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

_REDACTED: Final = "[REDACTED]"
_MINIMUM_SECRET_LENGTH: Final = 12
_REJECTED_SECRETS: Final = frozenset(
    {
        "admin",
        "admin:admin",
        "change-me",
        "changeme",
        "password",
        "postgres",
        "postgresql",
        "replace-me",
        "s7_logger",
        "secret",
    }
)


class SettingsError(ValueError):
    """Raised when application settings are missing or invalid."""


class ApplicationEnvironment(StrEnum):
    """Supported runtime environments."""

    DEVELOPMENT = "development"
    PRODUCTION = "production"
    TEST = "test"


@dataclass(frozen=True, slots=True)
class SecretValue:
    """A secret that cannot be exposed by string or debug representations."""

    _value: str

    def get_secret_value(self) -> str:
        """Return the secret for a narrowly scoped trusted consumer."""
        return self._value

    def __str__(self) -> str:
        return _REDACTED

    def __repr__(self) -> str:
        return f"SecretValue({_REDACTED!r})"


@dataclass(frozen=True, slots=True)
class DatabaseSettings:
    """Connection settings for the provisional PostgreSQL backend."""

    host: str
    port: int
    name: str
    username: str
    password: SecretValue

    def to_safe_dict(self) -> dict[str, str | int]:
        """Return serializable metadata without exposing the password."""
        return {
            "host": self.host,
            "port": self.port,
            "name": self.name,
            "username": self.username,
            "password": _REDACTED,
        }


@dataclass(frozen=True, slots=True)
class ApplicationSettings:
    """Validated application settings safe to attach to application state."""

    environment: ApplicationEnvironment
    database: DatabaseSettings

    def to_safe_dict(self) -> dict[str, str | dict[str, str | int]]:
        """Return serializable settings metadata with secrets redacted."""
        return {
            "environment": self.environment.value,
            "database": self.database.to_safe_dict(),
        }


def _text_setting(
    environ: Mapping[str, str],
    name: str,
    *,
    default: str,
) -> str:
    value = environ.get(name, default).strip()
    if not value:
        raise SettingsError(f"{name} must not be empty")
    return value


def _port_setting(environ: Mapping[str, str]) -> int:
    raw_port = environ.get("S7_LOGGER_DATABASE_PORT", "5432")
    try:
        port = int(raw_port)
    except ValueError as error:
        raise SettingsError("S7_LOGGER_DATABASE_PORT must be an integer") from error
    if not 1 <= port <= 65535:
        raise SettingsError("S7_LOGGER_DATABASE_PORT must be between 1 and 65535")
    return port


def _environment_setting(environ: Mapping[str, str]) -> ApplicationEnvironment:
    raw_environment = environ.get("S7_LOGGER_ENVIRONMENT", "production").strip().lower()
    try:
        return ApplicationEnvironment(raw_environment)
    except ValueError as error:
        supported = ", ".join(item.value for item in ApplicationEnvironment)
        raise SettingsError(f"S7_LOGGER_ENVIRONMENT must be one of: {supported}") from error


def _read_secret_file(variable_name: str, path_value: str) -> str:
    path = Path(path_value)
    try:
        if not path.is_file():
            raise SettingsError(f"{variable_name} must reference a regular file")
        value = path.read_text(encoding="utf-8").rstrip("\r\n")
    except OSError as error:
        raise SettingsError(f"Unable to read the secret from {variable_name}") from error
    return value


def _load_database_password(environ: Mapping[str, str]) -> SecretValue:
    value_name = "S7_LOGGER_DATABASE_PASSWORD"
    file_name = f"{value_name}_FILE"
    value = environ.get(value_name)
    file_value = environ.get(file_name)

    if value is not None and file_value is not None:
        raise SettingsError(f"{value_name} and {file_name} are mutually exclusive")
    if value is None and file_value is None:
        raise SettingsError(f"{value_name} or {file_name} must be set")

    secret = value if value is not None else _read_secret_file(file_name, file_value or "")
    if not secret or not secret.strip():
        raise SettingsError(f"{value_name} must not be empty")
    normalized_secret = secret.strip().lower()
    if normalized_secret in _REJECTED_SECRETS or normalized_secret.startswith(
        ("admin", "changeme", "password", "replace-", "secret")
    ):
        raise SettingsError(f"{value_name} must not use a default or placeholder value")
    if len(secret) < _MINIMUM_SECRET_LENGTH:
        raise SettingsError(
            f"{value_name} must contain at least {_MINIMUM_SECRET_LENGTH} characters"
        )
    return SecretValue(secret)


def load_settings(environ: Mapping[str, str] | None = None) -> ApplicationSettings:
    """Load and validate settings without exposing source secret values."""
    values = os.environ if environ is None else environ
    return ApplicationSettings(
        environment=_environment_setting(values),
        database=DatabaseSettings(
            host=_text_setting(
                values,
                "S7_LOGGER_DATABASE_HOST",
                default="db",
            ),
            port=_port_setting(values),
            name=_text_setting(
                values,
                "S7_LOGGER_DATABASE_NAME",
                default="s7_logger",
            ),
            username=_text_setting(
                values,
                "S7_LOGGER_DATABASE_USER",
                default="s7_logger",
            ),
            password=_load_database_password(values),
        ),
    )
