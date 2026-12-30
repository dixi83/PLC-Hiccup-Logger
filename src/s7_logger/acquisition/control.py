"""Small operational RUN/STOP control command for the poller."""

import argparse

from s7_logger.acquisition import DatabaseCredentialProvider, PollingStore
from s7_logger.config import load_settings
from s7_logger.persistence import create_database_engine, create_session_factory
from s7_logger.security import CredentialEncryption


def main() -> int:
    parser = argparse.ArgumentParser(description="Set global PLC logger state")
    parser.add_argument("state", choices=("run", "stop"))
    arguments = parser.parse_args()
    settings = load_settings()
    engine = create_database_engine(settings)
    try:
        factory = create_session_factory(engine)
        encryption = CredentialEncryption(
            settings.credential_keys.current,
            settings.credential_keys.previous,
        )
        store = PollingStore(
            factory,
            DatabaseCredentialProvider(factory, encryption),
        )
        if arguments.state == "run":
            store.request_run()
        else:
            store.request_stop()
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
