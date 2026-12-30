import json
from pathlib import Path

import pytest

from s7_logger.config.settings import SettingsError, load_settings

TEST_DATABASE_VALUE = "operator-generated-value-2026"


def _environment(**overrides: str) -> dict[str, str]:
    environment = {"S7_LOGGER_DATABASE_PASSWORD": TEST_DATABASE_VALUE}
    environment.update(overrides)
    return environment


def test_loads_safe_defaults_with_external_database_secret() -> None:
    settings = load_settings(_environment())

    assert settings.environment.value == "production"
    assert settings.database.host == "db"
    assert settings.database.port == 5432
    assert settings.database.name == "s7_logger"
    assert settings.database.username == "s7_logger"
    assert settings.database.password.get_secret_value() == TEST_DATABASE_VALUE


def test_loads_nonsecret_overrides_and_redacts_secret() -> None:
    settings = load_settings(
        _environment(
            S7_LOGGER_ENVIRONMENT="development",
            S7_LOGGER_DATABASE_HOST="database.internal",
            S7_LOGGER_DATABASE_PORT="6543",
            S7_LOGGER_DATABASE_NAME="logger_data",
            S7_LOGGER_DATABASE_USER="logger_app",
        )
    )

    safe = settings.to_safe_dict()
    database = safe["database"]

    assert settings.environment.value == "development"
    assert settings.database.host == "database.internal"
    assert settings.database.port == 6543
    assert isinstance(database, dict)
    assert database["password"] == "[REDACTED]"  # noqa: S105
    assert TEST_DATABASE_VALUE not in json.dumps(safe)
    assert TEST_DATABASE_VALUE not in repr(settings)
    assert TEST_DATABASE_VALUE not in str(settings.database.password)


def test_loads_database_secret_from_file(tmp_path: Path) -> None:
    secret_path = tmp_path / "database-password"
    secret_path.write_text(f"{TEST_DATABASE_VALUE}\n", encoding="utf-8")

    settings = load_settings({"S7_LOGGER_DATABASE_PASSWORD_FILE": str(secret_path)})

    assert settings.database.password.get_secret_value() == TEST_DATABASE_VALUE


@pytest.mark.parametrize(
    ("environment", "message"),
    [
        ({}, "must be set"),
        ({"S7_LOGGER_DATABASE_PASSWORD": ""}, "must not be empty"),
        ({"S7_LOGGER_DATABASE_PASSWORD": "password123"}, "placeholder"),
        ({"S7_LOGGER_DATABASE_PASSWORD": "short"}, "at least 12"),
    ],
)
def test_rejects_missing_weak_or_short_database_secret(
    environment: dict[str, str],
    message: str,
) -> None:
    with pytest.raises(SettingsError, match=message):
        load_settings(environment)


def test_rejects_direct_and_file_secret_sources_together(tmp_path: Path) -> None:
    secret_path = tmp_path / "database-password"
    secret_path.write_text(TEST_DATABASE_VALUE, encoding="utf-8")

    with pytest.raises(SettingsError, match="mutually exclusive"):
        load_settings(
            {
                "S7_LOGGER_DATABASE_PASSWORD": TEST_DATABASE_VALUE,
                "S7_LOGGER_DATABASE_PASSWORD_FILE": str(secret_path),
            }
        )


@pytest.mark.parametrize("port", ["not-a-number", "0", "65536"])
def test_rejects_invalid_database_port(port: str) -> None:
    with pytest.raises(SettingsError, match="S7_LOGGER_DATABASE_PORT"):
        load_settings(_environment(S7_LOGGER_DATABASE_PORT=port))


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("S7_LOGGER_ENVIRONMENT", "staging"),
        ("S7_LOGGER_DATABASE_HOST", " "),
        ("S7_LOGGER_DATABASE_NAME", " "),
        ("S7_LOGGER_DATABASE_USER", " "),
    ],
)
def test_rejects_invalid_settings(name: str, value: str) -> None:
    with pytest.raises(SettingsError):
        load_settings(_environment(**{name: value}))
