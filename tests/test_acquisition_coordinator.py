import asyncio
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import monotonic
from uuid import UUID, uuid4

import pytest

from s7_logger.acquisition import (
    AcquisitionCoordinator,
    AcquisitionState,
    PLCWorkItem,
    PollerService,
)
from s7_logger.domain import (
    AddressKind,
    ConnectionInfo,
    ConnectionState,
    ConnectionStatus,
    DataType,
    PLCDriver,
    PLCFamily,
    ReadQuality,
    TagReadResult,
)
from s7_logger.persistence import LogSessionStatus
from s7_logger.plc import (
    PLCConnectionConfiguration,
    PLCDriverError,
    PLCErrorCode,
    TagDefinition,
)

NOW = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)


@dataclass
class FakeStore:
    work_items: list[PLCWorkItem]
    sessions: list[UUID]
    closed: list[tuple[UUID, LogSessionStatus, str | None]]
    measurements: list[tuple[UUID, tuple[TagReadResult, ...]]]
    statuses: list[tuple[UUID, ConnectionStatus]]
    write_error: Exception | None = None
    close_error: Exception | None = None
    close_errors: list[Exception] = field(default_factory=list)
    desired_error: Exception | None = None
    load_error: Exception | None = None
    recover_failures: int = 0
    recover_calls: int = 0
    control_state: LogSessionStatus = LogSessionStatus.STOPPED

    @classmethod
    def create(cls, work_items: list[PLCWorkItem]) -> "FakeStore":
        return cls(work_items, sessions=[], closed=[], measurements=[], statuses=[])

    def load_work_items(self) -> list[PLCWorkItem]:
        if self.load_error is not None:
            raise self.load_error
        return list(self.work_items)

    def start_session(self) -> UUID:
        session_id = uuid4()
        self.sessions.append(session_id)
        return session_id

    def close_session(
        self,
        session_id: UUID,
        *,
        status: LogSessionStatus,
        notes: str | None = None,
    ) -> None:
        if self.close_errors:
            raise self.close_errors.pop(0)
        if self.close_error is not None:
            raise self.close_error
        self.closed.append((session_id, status, notes))

    def save_measurements(self, session_id: UUID, results: Sequence[TagReadResult]) -> None:
        if self.write_error is not None:
            raise self.write_error
        self.measurements.append((session_id, tuple(results)))

    def save_connection_status(self, connection_id: UUID, status: ConnectionStatus) -> None:
        self.statuses.append((connection_id, status))

    def desired_state(self) -> LogSessionStatus:
        if self.desired_error is not None:
            raise self.desired_error
        return self.control_state

    def request_run(self) -> None:
        self.control_state = LogSessionStatus.RUNNING

    def request_stop(self) -> None:
        self.control_state = LogSessionStatus.STOPPED

    def recover_after_restart(self) -> int:
        self.recover_calls += 1
        if self.recover_failures:
            self.recover_failures -= 1
            raise RuntimeError("recovery database unavailable")
        return 0


class FakeDriver:
    def __init__(
        self,
        connection_id: UUID,
        *,
        fail_connects: int = 0,
        read_delay: float = 0.0,
    ) -> None:
        self.connection_id = connection_id
        self.fail_connects = fail_connects
        self.read_delay = read_delay
        self.connected = False
        self.reading = False
        self.maximum_concurrent_reads = 0
        self.connect_calls = 0
        self.disconnect_calls = 0
        self.status = ConnectionStatus(ConnectionState.DISCONNECTED)
        self.lock = threading.Lock()
        self.read_count = 0

    def connect(self) -> ConnectionInfo:
        self.connect_calls += 1
        if self.fail_connects:
            self.fail_connects -= 1
            self.status = ConnectionStatus(
                ConnectionState.ERROR,
                diagnostic_code=PLCErrorCode.PLC_COMMUNICATION_ERROR.value,
                diagnostic_detail="Unavailable",
            )
            raise PLCDriverError(PLCErrorCode.PLC_COMMUNICATION_ERROR, "Unavailable")
        self.connected = True
        self.status = ConnectionStatus(ConnectionState.CONNECTED)
        return ConnectionInfo(
            family=PLCFamily.S7_1500,
            driver=PLCDriver.S7COMMPLUS,
        )

    def disconnect(self) -> None:
        self.connected = False
        self.disconnect_calls += 1
        self.status = ConnectionStatus(ConnectionState.DISCONNECTED)

    def read_tags(self, tags: Sequence[TagDefinition]) -> list[TagReadResult]:
        with self.lock:
            if self.reading:
                self.maximum_concurrent_reads += 1
            self.reading = True
        if self.read_delay:
            import time

            time.sleep(self.read_delay)
        results = [
            TagReadResult(
                tag_id=tag.tag_id,
                value=bool(self.read_count % 2) if tag.data_type is DataType.BOOL else 42,
                data_type=tag.data_type,
                observed_at=NOW,
                quality=ReadQuality.GOOD,
            )
            for tag in tags
        ]
        self.read_count += 1
        with self.lock:
            self.reading = False
        return results

    def read_tag(self, tag: TagDefinition) -> TagReadResult:
        return self.read_tags((tag,))[0]

    def connection_status(self) -> ConnectionStatus:
        return self.status


def work_item(
    connection_id: UUID,
    *,
    interval_ms: int = 5,
    tag_count: int = 1,
) -> PLCWorkItem:
    return PLCWorkItem(
        connection_id=connection_id,
        connection=PLCConnectionConfiguration(
            family=PLCFamily.S7_1500,
            driver=PLCDriver.S7COMMPLUS,
            host="plc.example.test",
        ),
        poll_interval_ms=interval_ms,
        tags=tuple(
            TagDefinition(
                tag_id=str(uuid4()),
                address=f"Global.Tag{index}",
                address_kind=AddressKind.SYMBOLIC,
                data_type=DataType.INT,
            )
            for index in range(tag_count)
        ),
    )


def test_run_is_idempotent_and_stop_closes_session() -> None:
    asyncio.run(_run_idempotence_scenario())


async def _run_idempotence_scenario() -> None:
    connection_id = uuid4()
    store = FakeStore.create([work_item(connection_id)])
    store.work_items = [work_item(connection_id)]
    driver = FakeDriver(connection_id)
    coordinator = AcquisitionCoordinator(
        store, driver_factory=lambda configuration: driver, initial_retry_seconds=0.01
    )

    first = await coordinator.run()
    second = await coordinator.run()
    await asyncio.sleep(0.04)
    await coordinator.stop()
    await coordinator.stop()

    assert first == second
    assert len(store.sessions) == 1
    assert store.closed == [(first, LogSessionStatus.STOPPED, None)]
    assert coordinator.state is AcquisitionState.STOPPED
    assert driver.read_count > 0
    assert driver.disconnect_calls == 1


def test_each_plc_polls_without_overlap_or_blocking_another() -> None:
    asyncio.run(_run_concurrency_scenario())


async def _run_concurrency_scenario() -> None:
    first_id = uuid4()
    second_id = uuid4()
    store = FakeStore.create([work_item(first_id), work_item(second_id)])
    store.work_items = [work_item(first_id), work_item(second_id)]
    drivers = {
        first_id: FakeDriver(first_id, read_delay=0.03),
        second_id: FakeDriver(second_id),
    }
    configurations = {item.connection.host: item.connection_id for item in store.work_items}
    del configurations
    queue = iter((drivers[first_id], drivers[second_id]))
    coordinator = AcquisitionCoordinator(
        store,
        driver_factory=lambda configuration: next(queue),
        initial_retry_seconds=0.01,
    )

    await coordinator.run()
    await asyncio.sleep(0.08)
    await coordinator.stop()

    assert drivers[first_id].read_count >= 1
    assert drivers[second_id].read_count >= drivers[first_id].read_count
    assert drivers[first_id].maximum_concurrent_reads == 0
    assert drivers[second_id].maximum_concurrent_reads == 0


def test_connection_failure_retries_independently() -> None:
    asyncio.run(_run_reconnect_scenario())


async def _run_reconnect_scenario() -> None:
    connection_id = uuid4()
    store = FakeStore.create([])
    store.work_items = [work_item(connection_id)]
    driver = FakeDriver(connection_id, fail_connects=2)
    coordinator = AcquisitionCoordinator(
        store,
        driver_factory=lambda configuration: driver,
        initial_retry_seconds=0.005,
    )

    await coordinator.run()
    await asyncio.sleep(0.08)
    await coordinator.stop()

    assert driver.connect_calls >= 3
    assert driver.read_count > 0
    assert any(status.state is ConnectionState.ERROR for _, status in store.statuses)


def test_storage_fault_stops_with_error_status() -> None:
    asyncio.run(_run_storage_fault_scenario())


async def _run_storage_fault_scenario() -> None:
    connection_id = uuid4()
    store = FakeStore.create([])
    store.work_items = [work_item(connection_id)]
    store.write_error = RuntimeError("database unavailable")
    driver = FakeDriver(connection_id)
    coordinator = AcquisitionCoordinator(
        store,
        driver_factory=lambda configuration: driver,
        initial_retry_seconds=0.005,
    )

    session_id = await coordinator.run()
    await asyncio.sleep(0.04)
    await coordinator.stop(status=LogSessionStatus.ERROR, notes="storage fault")

    assert coordinator.fault is store.write_error
    assert coordinator.state is AcquisitionState.ERROR
    assert store.closed == [(session_id, LogSessionStatus.ERROR, "storage fault")]


def test_service_reconciles_persistent_run_and_stop_requests() -> None:
    asyncio.run(_run_service_reconciliation_scenario())


async def _run_service_reconciliation_scenario() -> None:
    connection_id = uuid4()
    store = FakeStore.create([work_item(connection_id)])
    store.control_state = LogSessionStatus.RUNNING
    driver = FakeDriver(connection_id)
    coordinator = AcquisitionCoordinator(store, driver_factory=lambda configuration: driver)
    service = PollerService(coordinator, store, control_poll_seconds=0.005)
    process_stop = asyncio.Event()
    service_task = asyncio.create_task(service.run(process_stop))

    await asyncio.sleep(0.03)
    assert coordinator.state.value == AcquisitionState.RUNNING.value
    store.request_stop()
    await asyncio.sleep(0.03)
    assert coordinator.state.value == AcquisitionState.STOPPED.value

    process_stop.set()
    await service_task
    assert store.closed[-1][1] is LogSessionStatus.STOPPED


def test_stop_waits_for_in_flight_read_before_closing_session() -> None:
    asyncio.run(_run_drain_scenario())


async def _run_drain_scenario() -> None:
    connection_id = uuid4()
    store = FakeStore.create([work_item(connection_id, interval_ms=1)])
    driver = FakeDriver(connection_id, read_delay=0.08)
    coordinator = AcquisitionCoordinator(store, driver_factory=lambda configuration: driver)

    await coordinator.run()
    await asyncio.sleep(0.01)
    started = monotonic()
    await coordinator.stop()
    elapsed = monotonic() - started

    assert elapsed >= 0.05
    assert store.measurements
    assert store.closed
    assert driver.read_count == 1


def test_close_failure_retains_session_for_retry() -> None:
    asyncio.run(_run_close_retry_scenario())


async def _run_close_retry_scenario() -> None:
    connection_id = uuid4()
    store = FakeStore.create([work_item(connection_id)])
    close_error = RuntimeError("database write unavailable")
    store.close_error = close_error
    driver = FakeDriver(connection_id)
    coordinator = AcquisitionCoordinator(store, driver_factory=lambda configuration: driver)
    session_id = await coordinator.run()
    await asyncio.sleep(0.02)

    with pytest.raises(RuntimeError, match="database write unavailable"):
        await coordinator.stop()

    assert coordinator.session_id == session_id
    assert coordinator.state is AcquisitionState.ERROR
    assert coordinator.fault is close_error

    store.close_error = None
    await coordinator.stop(status=LogSessionStatus.ERROR, notes="retry close")
    assert coordinator.session_id is None
    assert store.closed == [(session_id, LogSessionStatus.ERROR, "retry close")]


def test_control_database_failure_closes_active_session_as_error() -> None:
    asyncio.run(_run_control_failure_scenario())


async def _run_control_failure_scenario() -> None:
    connection_id = uuid4()
    store = FakeStore.create([work_item(connection_id)])
    driver = FakeDriver(connection_id)
    coordinator = AcquisitionCoordinator(store, driver_factory=lambda configuration: driver)
    session_id = await coordinator.run()
    store.desired_error = RuntimeError("control database unavailable")
    process_stop = asyncio.Event()
    service_task = asyncio.create_task(
        PollerService(coordinator, store, control_poll_seconds=0.005).run(process_stop)
    )

    await asyncio.sleep(0.04)
    assert coordinator.session_id is None
    assert coordinator.state is AcquisitionState.ERROR
    assert store.closed[-1][0] == session_id
    assert store.closed[-1][1] is LogSessionStatus.ERROR

    process_stop.set()
    await service_task


def test_configuration_failure_retains_session_when_error_close_fails() -> None:
    asyncio.run(_run_configuration_close_scenario())


async def _run_configuration_close_scenario() -> None:
    store = FakeStore.create([])
    store.load_error = RuntimeError("cannot load configuration")
    store.close_error = RuntimeError("cannot close session")
    coordinator = AcquisitionCoordinator(
        store, driver_factory=lambda configuration: FakeDriver(uuid4())
    )

    with pytest.raises(RuntimeError, match="cannot close session"):
        await coordinator.run()

    assert coordinator.session_id is not None
    assert coordinator.fault is store.close_error
    session_id = coordinator.session_id
    store.close_error = None
    await coordinator.stop(status=LogSessionStatus.ERROR)
    assert store.closed == [(session_id, LogSessionStatus.ERROR, None)]


def test_service_retries_failed_startup_recovery() -> None:
    asyncio.run(_run_recovery_retry_scenario())


async def _run_recovery_retry_scenario() -> None:
    connection_id = uuid4()
    store = FakeStore.create([work_item(connection_id)])
    store.control_state = LogSessionStatus.RUNNING
    store.recover_failures = 1
    driver = FakeDriver(connection_id)
    coordinator = AcquisitionCoordinator(store, driver_factory=lambda configuration: driver)
    process_stop = asyncio.Event()
    service_task = asyncio.create_task(
        PollerService(coordinator, store, control_poll_seconds=0.005).run(process_stop)
    )

    await asyncio.sleep(0.04)
    assert store.recover_calls >= 2
    assert coordinator.session_id is not None
    assert coordinator.fault is None
    process_stop.set()
    await service_task


def test_shutdown_preserves_existing_fault_as_error_session() -> None:
    asyncio.run(_run_fault_shutdown_scenario())


async def _run_fault_shutdown_scenario() -> None:
    connection_id = uuid4()
    store = FakeStore.create([work_item(connection_id)])
    driver = FakeDriver(connection_id)
    coordinator = AcquisitionCoordinator(store, driver_factory=lambda configuration: driver)
    await coordinator.run()
    coordinator.record_external_fault(RuntimeError("control plane failed"))
    process_stop = asyncio.Event()
    process_stop.set()

    await PollerService(coordinator, store, control_poll_seconds=0.005).run(process_stop)

    assert store.closed[-1][1] is LogSessionStatus.ERROR


def test_shutdown_reclassifies_close_failure_retry_as_error() -> None:
    asyncio.run(_run_shutdown_close_retry_scenario())


async def _run_shutdown_close_retry_scenario() -> None:
    connection_id = uuid4()
    store = FakeStore.create([work_item(connection_id)])
    store.close_errors = [RuntimeError("initial close failed")]
    driver = FakeDriver(connection_id)
    coordinator = AcquisitionCoordinator(store, driver_factory=lambda configuration: driver)
    await coordinator.run()
    process_stop = asyncio.Event()
    process_stop.set()

    await PollerService(coordinator, store, control_poll_seconds=0.005).run(process_stop)

    assert store.closed[-1][1] is LogSessionStatus.ERROR
    assert coordinator.fault is not None
