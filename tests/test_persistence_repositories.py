import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import Engine

from s7_logger.config import SecretValue
from s7_logger.domain import AddressKind, DataType, PLCDriver, PLCFamily
from s7_logger.domain.enums import ConnectionState
from s7_logger.persistence import (
    AdminRepository,
    AppSessionRepository,
    GraphRepository,
    GraphSeriesSpec,
    GraphSpec,
    LogSessionRepository,
    LogSessionStatus,
    PersistenceConflictError,
    PersistenceValidationError,
    PLCConnectionRepository,
    PLCConnectionSpec,
    TagRepository,
    TagSpec,
    create_session_factory,
    session_scope,
)
from s7_logger.security import CredentialEncryption

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def postgres_engine() -> Iterator[Engine]:
    database_url = os.environ.get("S7_LOGGER_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("S7_LOGGER_TEST_DATABASE_URL is not configured")
    engine = create_engine(database_url)
    existing_tables = set(inspect(engine).get_table_names())
    if existing_tables - {"alembic_version"}:
        engine.dispose()
        raise RuntimeError("S7_LOGGER_TEST_DATABASE_URL must point to an empty database")

    config = Config(str(REPOSITORY_ROOT / "alembic.ini"))
    config.attributes["configure_logger"] = False
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")
    try:
        yield engine
    finally:
        command.downgrade(config, "base")
        engine.dispose()


@pytest.mark.postgresql
def test_connection_and_tag_crud_round_trip(postgres_engine: Engine) -> None:
    factory = create_session_factory(postgres_engine)
    connection_id: UUID
    tag_id: UUID

    with session_scope(factory) as session:
        repository = PLCConnectionRepository(session)
        connection = repository.create(
            PLCConnectionSpec(
                name="Press 1",
                host="192.0.2.10",
                plc_family=PLCFamily.S7_400,
                communication_driver=PLCDriver.CLASSIC_S7,
                rack=0,
                slot=3,
            )
        )
        connection_id = connection.id
        tag = TagRepository(session).create(
            TagSpec(
                plc_connection_id=connection_id,
                name="Pressure",
                address_or_symbolic_path="DB11.DBW64",
                address_kind=AddressKind.ABSOLUTE,
                data_type=DataType.INT,
            )
        )
        tag_id = tag.id

    with session_scope(factory) as session:
        connection = PLCConnectionRepository(session).require(connection_id)
        tag = TagRepository(session).require(tag_id)
        assert connection.name == "Press 1"
        assert connection.plc_family is PLCFamily.S7_400
        assert connection.status.state is ConnectionState.DISCONNECTED
        assert tag.plc_connection_id == connection_id
        assert tag.data_type is DataType.INT

        TagRepository(session).update(
            tag_id,
            TagSpec(
                plc_connection_id=connection_id,
                name="Pressure Raw",
                address_or_symbolic_path="DB11.DBW64",
                address_kind=AddressKind.ABSOLUTE,
                data_type=DataType.INT,
                description="Raw pressure",
            ),
        )
        PLCConnectionRepository(session).update(
            connection_id,
            PLCConnectionSpec(
                name="Press 1",
                host="press-1.internal",
                plc_family=PLCFamily.S7_400,
                communication_driver=PLCDriver.CLASSIC_S7,
                rack=0,
                slot=3,
                poll_interval_ms=2000,
                enabled=False,
            ),
        )

    with session_scope(factory) as session:
        connection = PLCConnectionRepository(session).require(connection_id)
        tag = TagRepository(session).require(tag_id)
        assert connection.host == "press-1.internal"
        assert connection.poll_interval_ms == 2000
        assert not connection.enabled
        assert tag.name == "Pressure Raw"
        assert tag.description == "Raw pressure"

        with pytest.raises(PersistenceValidationError, match="driver"):
            PLCConnectionRepository(session).update(
                connection_id,
                PLCConnectionSpec(
                    name="Press 1",
                    host="press-1.internal",
                    plc_family=PLCFamily.S7_1500,
                    communication_driver=PLCDriver.S7COMMPLUS,
                    rack=None,
                    slot=None,
                ),
            )

        TagRepository(session).delete(tag_id)
        PLCConnectionRepository(session).delete(connection_id)

    with session_scope(factory) as session:
        assert PLCConnectionRepository(session).get(connection_id) is None
        assert TagRepository(session).get(tag_id) is None


@pytest.mark.postgresql
def test_tag_constraints_are_enforced_at_repository_boundary(
    postgres_engine: Engine,
) -> None:
    factory = create_session_factory(postgres_engine)

    with session_scope(factory) as session:
        connection = PLCConnectionRepository(session).create(
            PLCConnectionSpec(
                name="Symbolic PLC",
                host="192.0.2.20",
                plc_family=PLCFamily.S7_1500,
                communication_driver=PLCDriver.S7COMMPLUS,
                rack=None,
                slot=None,
            )
        )
        with pytest.raises(PersistenceValidationError, match="SYMBOLIC"):
            TagRepository(session).create(
                TagSpec(
                    plc_connection_id=connection.id,
                    name="Bad Address",
                    address_or_symbolic_path="DB1.DBW0",
                    address_kind=AddressKind.ABSOLUTE,
                    data_type=DataType.INT,
                )
            )

        valid_spec = TagSpec(
            plc_connection_id=connection.id,
            name="Level",
            address_or_symbolic_path="Global.Level",
            address_kind=AddressKind.SYMBOLIC,
            data_type=DataType.REAL,
        )
        TagRepository(session).create(valid_spec)
        with pytest.raises(PersistenceConflictError, match="constraint"):
            TagRepository(session).create(valid_spec)


@pytest.mark.postgresql
def test_log_session_lifecycle_and_single_running_guard(postgres_engine: Engine) -> None:
    factory = create_session_factory(postgres_engine)
    started_at = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)

    with session_scope(factory) as session:
        repository = LogSessionRepository(session)
        log_session = repository.create(
            started_at=started_at,
            notes="Integration test",
        )
        session_id = log_session.id
        assert repository.get_active() is log_session

    with session_scope(factory) as session:
        repository = LogSessionRepository(session)
        with pytest.raises(PersistenceConflictError, match="constraint"):
            repository.create(started_at=started_at + timedelta(seconds=1))

    with session_scope(factory) as session:
        repository = LogSessionRepository(session)
        with pytest.raises(PersistenceValidationError, match="timezone-aware"):
            repository.close(
                session_id,
                ended_at=datetime(2026, 1, 2, 12, 1),
            )
        closed = repository.close(
            session_id,
            ended_at=started_at + timedelta(minutes=1),
            status=LogSessionStatus.STOPPED,
        )
        assert closed.status is LogSessionStatus.STOPPED
        assert closed.ended_at == started_at + timedelta(minutes=1)
        assert repository.get_active() is None

    with session_scope(factory) as session:
        persisted = LogSessionRepository(session).require(session_id)
        assert persisted.notes == "Integration test"
        assert persisted.started_at == started_at


@pytest.mark.postgresql
def test_admin_graph_and_encrypted_credential_repositories(postgres_engine: Engine) -> None:
    factory = create_session_factory(postgres_engine)
    token: str
    user_id: UUID
    connection_id: UUID
    tag_id: UUID
    graph_id: UUID
    plaintext_password = "postgresql-integration-secret"  # noqa: S105

    with session_scope(factory) as session:
        user = AdminRepository(session).bootstrap()
        user_id = user.id
        assert user.must_change_password
        assert AdminRepository(session).authenticate("admin", "admin") is user
        _, token = AppSessionRepository(session).create(user.id)

        connection = PLCConnectionRepository(session).create(
            PLCConnectionSpec(
                name="Authenticated PLC",
                host="192.0.2.30",
                plc_family=PLCFamily.S7_1500,
                communication_driver=PLCDriver.S7COMMPLUS,
                rack=None,
                slot=None,
            )
        )
        encrypted_envelope = CredentialEncryption(
            SecretValue("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
        ).encrypt(plaintext_password, connection_id=connection.id)
        assert plaintext_password not in encrypted_envelope
        PLCConnectionRepository(session).set_credentials(
            connection.id,
            username="logger",
            encrypted_password=encrypted_envelope,
        )
        connection_id = connection.id
        tag = TagRepository(session).create(
            TagSpec(
                plc_connection_id=connection.id,
                name="Temperature",
                address_or_symbolic_path="Main.Temperature",
                address_kind=AddressKind.SYMBOLIC,
                data_type=DataType.REAL,
            )
        )
        tag_id = tag.id
        graph = GraphRepository(session).create(
            GraphSpec(
                name="Process values",
                series=(
                    GraphSeriesSpec(tag_id=tag.id, color="#00B8D9", sort_order=0),
                ),
            )
        )
        graph_id = graph.id

    with session_scope(factory) as session:
        assert AppSessionRepository(session).user_for_token(token).id == user_id
        persisted = PLCConnectionRepository(session).require(connection_id)
        assert persisted.credential_username == "logger"
        assert persisted.encrypted_password is not None
        assert plaintext_password not in persisted.encrypted_password
        assert (
            CredentialEncryption(
                SecretValue("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
            ).decrypt(persisted.encrypted_password, connection_id=connection_id)
            == plaintext_password
        )
        graph = GraphRepository(session).require(graph_id)
        assert len(graph.series) == 1
        assert graph.series[0].tag_id == tag_id
        assert graph.series[0].color == "#00B8D9"
        AdminRepository(session).change_password(
            user_id,
            "admin",
            "replacement-admin-password",
        )

    with session_scope(factory) as session:
        user = AdminRepository(session).require_active(user_id)
        assert not user.must_change_password
        assert AdminRepository(session).authenticate("admin", "replacement-admin-password") is user
        assert AdminRepository(session).authenticate("admin", "admin") is None
        graph = GraphRepository(session).update(
            graph_id,
            GraphSpec(
                name="Process values updated",
                series=(
                    GraphSeriesSpec(tag_id=tag_id, color="#FF0000", sort_order=0),
                ),
            ),
        )
        assert graph.name == "Process values updated"
        assert len(graph.series) == 1
        assert graph.series[0].tag_id == tag_id
        assert graph.series[0].color == "#FF0000"
        GraphRepository(session).delete(graph_id)
        TagRepository(session).delete(tag_id)
        PLCConnectionRepository(session).delete(connection_id)
