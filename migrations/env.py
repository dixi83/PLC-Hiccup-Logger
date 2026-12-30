"""Alembic environment using validated external application settings."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import URL, engine_from_config, pool

from s7_logger.config import load_settings
from s7_logger.persistence.models import Base

config = context.config

if config.config_file_name is not None and config.file_config.has_section("loggers"):
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def database_url() -> str:
    """Build a PostgreSQL URL without reading or serializing a committed secret."""
    configured_url = config.attributes.get("database_url")
    if configured_url is not None:
        return str(configured_url)
    settings = load_settings()
    password = settings.database.password.get_secret_value()
    return URL.create(
        "postgresql+pg8000",
        username=settings.database.username,
        password=password,
        host=settings.database.host,
        port=settings.database.port,
        database=settings.database.name,
    ).render_as_string(hide_password=False)


def run_migrations_offline() -> None:
    """Run migrations without creating a database connection."""
    context.configure(
        url=database_url(),
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        target_metadata=Base.metadata,
        transaction_per_migration=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations using a short-lived database connection."""
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = database_url()
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
