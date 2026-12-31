import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.engine import Engine

from s7_logger.acquisition import (
    DefaultCredentialProvider,
    PollingStore,
    release_poller_leader,
    try_acquire_poller_leader,
)
from s7_logger.domain import (
    AddressKind,
    ConnectionState,
    ConnectionStatus,
    DataType,
    PLCDriver,
    PLCFamily,
    ReadQuality,
    TagReadResult,
)
from s7_logger.persistence import (
    LogSessionRepository,
    LogSessionStatus,
    Measurement,
    MeasurementRepository,
    PLCConnectionRepository,
    PLCConnectionSpec,
    TagRepository,
    TagSpec,
    create_session_factory,
    session_scope,
)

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
def test_polling_store_loads_postgres_configuration(postgres_engine: Engine) -> None:
    factory = create_session_factory(postgres_engine)
    with session_scope(factory) as session:
        connection = PLCConnectionRepository(session).create(
            PLCConnectionSpec(
                name="Press 1",
                host="192.0.2.10",
                plc_family=PLCFamily.S7_400,
                communication_driver=PLCDriver.CLASSIC_S7,
                rack=0,
                slot=3,
                poll_interval_ms=250,
            )
        )
        TagRepository(session).create(
            TagSpec(
                plc_connection_id=connection.id,
                name="Pressure",
                address_or_symbolic_path="DB11.DBW64",
                address_kind=AddressKind.ABSOLUTE,
                data_type=DataType.INT,
            )
        )

    store = PollingStore(factory, DefaultCredentialProvider())
    items = store.load_work_items()

    assert len(items) == 1
    assert items[0].poll_interval_ms == 250
    assert items[0].connection.family is PLCFamily.S7_400
    assert items[0].connection.rack == 0
    assert items[0].connection.slot == 3
    assert items[0].tags[0].address == "DB11.DBW64"
    assert items[0].connection.authentication.username == ""


@pytest.mark.postgresql
def test_measurements_persist_good_and_failed_read_quality(
    postgres_engine: Engine,
) -> None:
    factory = create_session_factory(postgres_engine)
    store = PollingStore(factory, DefaultCredentialProvider())
    connection_id: UUID
    tag_id: UUID
    session_id = store.start_session()
    with session_scope(factory) as session:
        connection = PLCConnectionRepository(session).list()[0]
        tag = TagRepository(session).list(plc_connection_id=connection.id)[0]
        connection_id = connection.id
        tag_id = tag.id

    observed_at = datetime.now(UTC)
    store.save_measurements(
        session_id,
        [
            TagReadResult(
                tag_id=str(tag_id),
                value=42,
                data_type=DataType.INT,
                observed_at=observed_at,
                quality=ReadQuality.GOOD,
            ),
            TagReadResult(
                tag_id=str(tag_id),
                value=None,
                data_type=DataType.INT,
                observed_at=observed_at + timedelta(milliseconds=500),
                quality=ReadQuality.COMMUNICATION_ERROR,
                diagnostic_code="CONNECTION_LOST",
                diagnostic_detail="PLC unavailable",
            ),
        ],
    )
    store.save_connection_status(
        connection_id,
        ConnectionStatus(
            state=ConnectionState.ERROR,
            last_successful_read=observed_at,
            diagnostic_code="CONNECTION_LOST",
            diagnostic_detail="PLC unavailable",
        ),
    )

    with session_scope(factory) as session:
        measurements = MeasurementRepository(session).list_for_session(session_id)
        status = PLCConnectionRepository(session).require(connection_id).status

    assert [measurement.value_numeric for measurement in measurements] == [42.0, None]
    assert [measurement.quality for measurement in measurements] == [
        ReadQuality.GOOD,
        ReadQuality.COMMUNICATION_ERROR,
    ]
    assert status.state is ConnectionState.ERROR
    assert status.diagnostic_code == "CONNECTION_LOST"

    store.close_session(session_id, status=LogSessionStatus.STOPPED)


@pytest.mark.postgresql
def test_control_and_restart_recovery_are_persistent(postgres_engine: Engine) -> None:
    factory = create_session_factory(postgres_engine)
    store = PollingStore(factory, DefaultCredentialProvider())
    store.request_run()
    assert store.desired_state() is LogSessionStatus.RUNNING

    stale_session_id = store.start_session()
    interrupted_count = store.recover_after_restart()

    assert interrupted_count == 1
    assert store.desired_state() is LogSessionStatus.STOPPED
    with session_scope(factory) as session:
        stale = LogSessionRepository(session).require(stale_session_id)
        assert stale.status is LogSessionStatus.INTERRUPTED
        assert stale.ended_at is not None
        assert all(
            connection.status.state is ConnectionState.DISCONNECTED
            for connection in PLCConnectionRepository(session).list()
        )


@pytest.mark.postgresql
def test_only_one_poller_can_own_the_leader_lock(postgres_engine: Engine) -> None:
    first = try_acquire_poller_leader(postgres_engine)
    second = try_acquire_poller_leader(postgres_engine)

    assert first is not None
    assert second is None
    release_poller_leader(first)

    after_release = try_acquire_poller_leader(postgres_engine)
    assert after_release is not None
    release_poller_leader(after_release)


@pytest.mark.postgresql
def test_hundred_tag_batches_meet_one_second_storage_target(
    postgres_engine: Engine,
) -> None:
    factory = create_session_factory(postgres_engine)
    session_id = PollingStore(factory, DefaultCredentialProvider()).start_session()
    with session_scope(factory) as session:
        connection = PLCConnectionRepository(session).create(
            PLCConnectionSpec(
                name="Benchmark PLC",
                host="192.0.2.200",
                plc_family=PLCFamily.S7_400,
                communication_driver=PLCDriver.CLASSIC_S7,
                rack=0,
                slot=3,
                poll_interval_ms=1000,
            )
        )
        repository = TagRepository(session)
        tag_ids = [
            repository.create(
                TagSpec(
                    plc_connection_id=connection.id,
                    name=f"Tag {index}",
                    address_or_symbolic_path=f"DB1.DBD{index * 4}",
                    address_kind=AddressKind.ABSOLUTE,
                    data_type=DataType.DINT,
                )
            ).id
            for index in range(100)
        ]

    timings: list[float] = []
    for cycle in range(10):
        observed_at = datetime.now(UTC)
        started = monotonic()
        with session_scope(factory) as session:
            count = MeasurementRepository(session).append_many(
                session_id,
                [
                    (
                        tag_id,
                        observed_at,
                        cycle,
                        ReadQuality.GOOD,
                        None,
                        None,
                    )
                    for tag_id in tag_ids
                ],
            )
        timings.append(monotonic() - started)
        assert count == 100

    with session_scope(factory) as session:
        row_count = session.scalar(
            select(func.count())
            .select_from(Measurement)
            .where(Measurement.session_id == session_id)
        )

    assert row_count == 1000
    assert max(timings) < 1.0, timings
    PollingStore(factory, DefaultCredentialProvider()).close_session(
        session_id, status=LogSessionStatus.STOPPED
    )


@pytest.mark.postgresql
def test_history_query_downsamples_and_preserves_quality(
    postgres_engine: Engine,
) -> None:
    factory = create_session_factory(postgres_engine)
    started_at = datetime(2026, 7, 14, 8, 0, tzinfo=UTC)
    with session_scope(factory) as session:
        connection = PLCConnectionRepository(session).create(
            PLCConnectionSpec(
                name="Chart query PLC",
                host="192.0.2.201",
                plc_family=PLCFamily.S7_400,
                communication_driver=PLCDriver.CLASSIC_S7,
                rack=0,
                slot=3,
            )
        )
        tag = TagRepository(session).create(
            TagSpec(
                plc_connection_id=connection.id,
                name="Chart BOOL",
                address_or_symbolic_path="DB20.DBX0.0",
                address_kind=AddressKind.ABSOLUTE,
                data_type=DataType.BOOL,
            )
        )
        log_session = LogSessionRepository(session).create(started_at=started_at)
        MeasurementRepository(session).append_many(
            log_session.id,
            [
                (
                    tag.id,
                    started_at + timedelta(seconds=index),
                    None if index in {100, 700} else float(index >= 500),
                    (ReadQuality.COMMUNICATION_ERROR if index in {100, 700} else ReadQuality.GOOD),
                    "TIMEOUT" if index in {100, 700} else None,
                    None,
                )
                for index in range(1000)
            ],
        )
        session_id = log_session.id
        tag_id = tag.id

    with session_scope(factory) as session:
        page = MeasurementRepository(session).list_range(
            session_id,
            start_at=started_at,
            end_at=started_at + timedelta(seconds=999),
            tag_ids=(tag_id,),
            max_points=80,
        )

    assert page.sampled is True
    assert len(page.measurements) <= 80
    assert page.measurements[0].observed_at == started_at
    assert page.measurements[-1].observed_at == started_at + timedelta(seconds=999)
    assert any(item.quality is ReadQuality.COMMUNICATION_ERROR for item in page.measurements)
    assert all(
        item.value is None for item in page.measurements if item.quality is not ReadQuality.GOOD
    )
