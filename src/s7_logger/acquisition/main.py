"""Container entry point for the independent polling service."""

import asyncio

from s7_logger.acquisition import (
    AcquisitionCoordinator,
    DatabaseCredentialProvider,
    PollingStore,
    release_poller_leader,
    try_acquire_poller_leader,
)
from s7_logger.acquisition.service import run_service
from s7_logger.config import load_settings
from s7_logger.persistence import create_database_engine, create_session_factory
from s7_logger.security import CredentialEncryption


async def async_main() -> None:
    settings = load_settings()
    engine = create_database_engine(settings)
    leader = try_acquire_poller_leader(engine)
    if leader is None:
        raise RuntimeError("Another poller process owns the acquisition leader lock")
    try:
        factory = create_session_factory(engine)
        encryption = CredentialEncryption(
            settings.credential_keys.current,
            settings.credential_keys.previous,
        )
        store = PollingStore(factory, DatabaseCredentialProvider(factory, encryption))
        coordinator = AcquisitionCoordinator(store)
        await run_service(coordinator, store)
    finally:
        release_poller_leader(leader)
        engine.dispose()


def main() -> int:
    asyncio.run(async_main())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
