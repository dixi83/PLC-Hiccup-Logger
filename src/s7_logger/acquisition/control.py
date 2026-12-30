"""Small operational RUN/STOP control command for the poller."""

import argparse

from s7_logger.acquisition import DefaultCredentialProvider, PollingStore
from s7_logger.config import load_settings
from s7_logger.persistence import create_database_engine, create_session_factory


def main() -> int:
    parser = argparse.ArgumentParser(description="Set global PLC logger state")
    parser.add_argument("state", choices=("run", "stop"))
    arguments = parser.parse_args()
    engine = create_database_engine(load_settings())
    try:
        store = PollingStore(
            create_session_factory(engine),
            DefaultCredentialProvider(),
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
