"""Long-running poller service and control-state reconciliation."""

import asyncio
import signal
from contextlib import suppress

from s7_logger.acquisition.coordinator import AcquisitionCoordinator, AcquisitionState
from s7_logger.acquisition.store import AcquisitionStoreProtocol
from s7_logger.persistence import LogSessionStatus


class PollerService:
    """Reconcile persistent RUN/STOP requests with one coordinator."""

    def __init__(
        self,
        coordinator: AcquisitionCoordinator,
        store: AcquisitionStoreProtocol,
        *,
        control_poll_seconds: float = 0.5,
    ) -> None:
        self._coordinator = coordinator
        self._store = store
        self._control_poll_seconds = control_poll_seconds

    async def run(self, stop_event: asyncio.Event) -> None:
        """Run until process shutdown, honoring persisted desired state."""
        recovery_complete = False
        recovery_had_failure = False
        try:
            while not stop_event.is_set():
                if not recovery_complete:
                    try:
                        await asyncio.to_thread(self._store.recover_after_restart)
                        recovery_complete = True
                        if recovery_had_failure:
                            self._coordinator.clear_external_fault()
                    except Exception as error:
                        recovery_had_failure = True
                        self._coordinator.record_external_fault(error)
                        with suppress(TimeoutError):
                            await asyncio.wait_for(
                                stop_event.wait(),
                                timeout=self._control_poll_seconds,
                            )
                        continue
                if self._coordinator.fault is not None and self._coordinator.session_id is not None:
                    try:
                        await self._coordinator.stop(
                            status=LogSessionStatus.ERROR,
                            notes="Polling stopped after a control or storage fault",
                        )
                    except Exception as error:
                        self._coordinator.record_external_fault(error)
                elif self._coordinator.fault is not None:
                    try:
                        await asyncio.to_thread(self._store.request_stop)
                    except Exception as error:
                        self._coordinator.record_external_fault(error)
                else:
                    try:
                        desired = await asyncio.to_thread(self._store.desired_state)
                        if (
                            desired is LogSessionStatus.RUNNING
                            and self._coordinator.state is not AcquisitionState.RUNNING
                        ):
                            await self._coordinator.run()
                        elif (
                            desired is LogSessionStatus.STOPPED
                            and self._coordinator.state is AcquisitionState.RUNNING
                        ):
                            await self._coordinator.stop()
                    except Exception as error:
                        self._coordinator.record_external_fault(error)
                with suppress(TimeoutError):
                    await asyncio.wait_for(stop_event.wait(), timeout=self._control_poll_seconds)
        except asyncio.CancelledError:
            raise
        finally:
            while self._coordinator.session_id is not None:
                terminal_status = (
                    LogSessionStatus.ERROR
                    if self._coordinator.fault is not None
                    else LogSessionStatus.INTERRUPTED
                )
                try:
                    await self._coordinator.stop(status=terminal_status)
                    await asyncio.to_thread(self._store.request_stop)
                except Exception as error:
                    self._coordinator.record_external_fault(error)
                    await asyncio.sleep(self._control_poll_seconds)


def install_shutdown_handlers(stop_event: asyncio.Event) -> None:
    """Stop gracefully on service termination signals."""
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signal_number, stop_event.set)


async def run_service(
    coordinator: AcquisitionCoordinator,
    store: AcquisitionStoreProtocol,
) -> None:
    """Run one poller process."""
    stop_event = asyncio.Event()
    install_shutdown_handlers(stop_event)
    await PollerService(coordinator, store).run(stop_event)
