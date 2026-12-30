"""SQLAlchemy engine and database-session lifecycle."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from s7_logger.config.settings import ApplicationSettings


def create_database_engine(settings: ApplicationSettings) -> Engine:
    """Create an engine from validated external database settings."""
    url = URL.create(
        "postgresql+pg8000",
        username=settings.database.username,
        password=settings.database.password.get_secret_value(),
        host=settings.database.host,
        port=settings.database.port,
        database=settings.database.name,
    )
    return create_engine(url, pool_pre_ping=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a synchronous session factory with explicit transaction control."""
    return sessionmaker(
        bind=engine,
        class_=Session,
        expire_on_commit=False,
        autoflush=False,
    )


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Commit one unit of work or roll it back without hiding database errors."""
    session = factory()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()
