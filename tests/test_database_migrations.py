from io import StringIO
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _config(monkeypatch: pytest.MonkeyPatch, *, sql_output: StringIO | None = None) -> Config:
    monkeypatch.setenv("S7_LOGGER_DATABASE_PASSWORD", "migration-test-secret-value")
    monkeypatch.setenv(
        "S7_LOGGER_CREDENTIAL_MASTER_KEY",
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
    )
    config = Config(str(REPOSITORY_ROOT / "alembic.ini"))
    config.attributes["configure_logger"] = False
    if sql_output is not None:
        config.output_buffer = sql_output
    return config


def test_migration_history_has_one_head(monkeypatch: pytest.MonkeyPatch) -> None:
    scripts = ScriptDirectory.from_config(_config(monkeypatch))

    assert scripts.get_heads() == ["20261230_03"]
    assert scripts.get_bases() == ["20261230_01"]


def test_upgrade_renders_phase1_configuration_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    output = StringIO()

    command.upgrade(_config(monkeypatch, sql_output=output), "head", sql=True)
    sql = output.getvalue()

    for table in (
        "app_user",
        "plc_connection",
        "plc_connection_status",
        "tag",
        "log_session",
    ):
        assert f"CREATE TABLE {table}" in sql
    assert "ck_plc_connection_family_driver" in sql
    assert "uq_log_session_one_running" in sql
    assert "S7COMMPLUS" in sql
    assert "CREATE TABLE measurement" in sql
    assert "CREATE TABLE logger_control" in sql
    assert "ix_measurement_session_tag_time" in sql
    assert "ix_measurement_observed_at_brin" in sql
    assert "CREATE TABLE graph" in sql
    assert "CREATE TABLE graph_series" in sql
    assert "ALTER TABLE plc_connection ADD COLUMN encrypted_password" in sql
    assert "CREATE TABLE app_session" in sql


def test_downgrade_renders_full_reversal(monkeypatch: pytest.MonkeyPatch) -> None:
    output = StringIO()

    command.downgrade(
        _config(monkeypatch, sql_output=output),
        revision="20261230_03:base",
        sql=True,
    )
    sql = output.getvalue()

    assert "DROP TABLE measurement" in sql
    assert "DROP TABLE logger_control" in sql
    assert "DROP TABLE graph_series" in sql
    assert "DROP TABLE graph" in sql
    assert "DROP TABLE app_session" in sql
    assert "DROP TABLE log_session" in sql
    assert "DROP TABLE tag" in sql
    assert "DROP TABLE plc_connection_status" in sql
    assert "DROP TABLE plc_connection" in sql
    assert "DROP TABLE app_user" in sql
