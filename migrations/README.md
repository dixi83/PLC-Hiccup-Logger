# Database migrations

Migrations are versioned with Alembic and contain Phase 1 configuration/session metadata only.
They deliberately do not create the high-volume measurement table or credential storage.

Run the pending migrations against the configured PostgreSQL database from the repository:

```bash
uv run alembic upgrade head
```

In the Compose image, run:

```bash
docker-compose run --rm web alembic upgrade head
```

The database connection is assembled from the validated application settings. A database
password must be provided externally; migrations have no secret default.
