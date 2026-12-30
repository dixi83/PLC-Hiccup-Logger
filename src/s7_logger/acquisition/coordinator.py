"""Global RUN/STOP coordinator and independent per-PLC polling tasks."""

import asyncio
from collections.abc import Callable, Sequence
from contextlib import suppress
from enum import StrEnum
from time import monotonic
from uuid import UUID

from s7_logger.acquisition.configuration import PLCWorkItem
from s7_logger.acquisition.store import AcquisitionStoreProtocol
from s7_logger.domain import ConnectionState, ConnectionStatus, TagReadResult
from s7_logger.persistence import LogSessionStatus
from s7_logger.plc import (
    PLCConnectionConfiguration,
    PLCDriverError,
    PLCReadDriver,
    create_plc_driver,
)


class AcquisitionState(StrEnum):
    """Current in-process acquisition state."""

    STOPPED = "STOPPED"
    RUNNING = "RUNNING"
    ERROR = "ERROR"


class AcquisitionCoordinator:
    """Coordinate one global session without importing a concrete PLC client."""

    def __init__(
        self,
        store: AcquisitionStoreProtocol,
        *,
        driver_factory: Callable[[PLCConnectionConfiguration], PLCReadDriver] = create_plc_driver,
        initial_retry_seconds: float = 1.0,
        maximum_retry_seconds: float = 30.0,
    ) -> None:
        self._store = store
        self._driver_factory = driver_factory
        self._initial_retry_seconds = initial_retry_seconds
        self._maximum_retry_seconds = maximum_retry_seconds
        self._state = AcquisitionState.STOPPED
        self._session_id: UUID | None = None
        self._tasks: dict[UUID, asyncio.Task[None]] = {}
        self._stop_event = asyncio.Event()
        self._fault: Exception | None = None
        self._transition_lock = asyncio.Lock()

    @property
    def state(self) -> AcquisitionState:
        return self._state

    @property
    def session_id(self) -> UUID | None:
        return self._session_id

    @property
    def fault(self) -> Exception | None:
        return self._fault

    async def run(self) -> UUID:
        """Start one global session; repeated RUN is idempotent."""
        async with self._transition_lock:
            if self._state is AcquisitionState.RUNNING and self._session_id is not None:
                return self._session_id
            self._stop_event.clear()
            self._fault = None
            session_id = await asyncio.to_thread(self._store.start_session)
            self._session_id = session_id
            self._state = AcquisitionState.RUNNING
            try:
                work_items = await asyncio.to_thread(self._store.load_work_items)
                self._tasks = {
                    item.connection_id: asyncio.create_task(
                        self._poll_worker(session_id, item),
                        name=f"plc-poller-{item.connection_id}",
                    )
                    for item in work_items
                }
            except Exception as error:
                self._fault = error
                self._state = AcquisitionState.ERROR
                try:
                    await asyncio.to_thread(
                        self._store.close_session,
                        session_id,
                        status=LogSessionStatus.ERROR,
                        notes="Unable to load acquisition configuration",
                    )
                except Exception as close_error:
                    self._fault = close_error
                    raise close_error from error
                self._session_id = None
                raise
            return session_id

    async def stop(
        self,
        *,
        status: LogSessionStatus = LogSessionStatus.STOPPED,
        notes: str | None = None,
    ) -> None:
        """Stop all workers and close the global session."""
        async with self._transition_lock:
            if self._state is AcquisitionState.STOPPED and self._session_id is None:
                return
            self._stop_event.set()
            tasks = list(self._tasks.values())
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            self._tasks.clear()
            session_id = self._session_id
            if session_id is not None:
                try:
                    await asyncio.to_thread(
                        self._store.close_session,
                        session_id,
                        status=status,
                        notes=notes,
                    )
                except Exception as error:
                    self._fault = error
                    self._state = AcquisitionState.ERROR
                    raise
            self._session_id = None
            self._state = (
                AcquisitionState.ERROR
                if status is LogSessionStatus.ERROR
                else AcquisitionState.STOPPED
            )

    async def _poll_worker(self, session_id: UUID, item: PLCWorkItem) -> None:
        driver: PLCReadDriver | None = None
        connected = False
        retry_seconds = self._initial_retry_seconds
        try:
            driver = self._driver_factory(item.connection)
            while not self._stop_event.is_set():
                cycle_started = monotonic()
                if not connected:
                    try:
                        await asyncio.to_thread(driver.connect)
                    except PLCDriverError:
                        await self._save_connection_status(
                            item.connection_id, driver.connection_status()
                        )
                        retry_seconds = min(
                            retry_seconds * 2,
                            self._maximum_retry_seconds,
                        )
                    except Exception as error:
                        self._record_fault(error)
                        return
                    else:
                        connected = True
                        retry_seconds = self._initial_retry_seconds
                        await self._save_connection_status(
                            item.connection_id, driver.connection_status()
                        )
                else:
                    try:
                        results = await asyncio.to_thread(driver.read_tags, item.tags)
                        await self._save_measurements(session_id, results)
                        status = driver.connection_status()
                        await self._save_connection_status(item.connection_id, status)
                        if status.state is ConnectionState.ERROR:
                            connected = False
                            await asyncio.to_thread(driver.disconnect)
                            retry_seconds = min(
                                retry_seconds * 2,
                                self._maximum_retry_seconds,
                            )
                    except asyncio.CancelledError:
                        raise
                    except Exception as error:
                        self._record_fault(error)
                        return
                if self._stop_event.is_set():
                    break
                interval = retry_seconds if not connected else item.poll_interval_ms / 1000
                remaining = max(0.0, interval - (monotonic() - cycle_started))
                with suppress(TimeoutError):
                    await asyncio.wait_for(self._stop_event.wait(), timeout=remaining)
        except asyncio.CancelledError:
            pass
        except Exception as error:
            self._record_fault(error)
        finally:
            if driver is not None and connected:
                await asyncio.to_thread(driver.disconnect)
            if driver is not None:
                try:
                    await self._save_connection_status(
                        item.connection_id, driver.connection_status()
                    )
                except Exception as error:
                    if self._fault is None:
                        self._record_fault(error)

    async def _save_measurements(self, session_id: UUID, results: Sequence[TagReadResult]) -> None:
        await asyncio.to_thread(self._store.save_measurements, session_id, results)

    async def _save_connection_status(self, connection_id: UUID, status: ConnectionStatus) -> None:
        await asyncio.to_thread(self._store.save_connection_status, connection_id, status)

    def _record_fault(self, error: Exception) -> None:
        self._fault = error
        self._state = AcquisitionState.ERROR
        self._stop_event.set()

    def record_external_fault(self, error: Exception) -> None:
        """Surface a control-plane or supervisor persistence failure."""
        self._record_fault(error)

    def clear_external_fault(self) -> None:
        """Clear a recovered control-plane fault when no session is active."""
        if self._session_id is None:
            self._fault = None
            self._state = AcquisitionState.STOPPED
