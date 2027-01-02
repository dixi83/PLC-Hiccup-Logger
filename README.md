# Siemens S7 Logger

Project documentation for an internal, read-only Siemens S7 data logger.

This repository contains the initial application foundation, product requirements, architecture
decisions, communication constraints, security requirements, licensing notes, delivery roadmap,
and a Copilot prompt.

## Product summary

The application runs on Linux using Docker Compose and provides an English web GUI. It logs data from 1–5 Siemens PLC connections and approximately 100 manually configured tags in total. The global RUN/STOP control starts and stops one logging session across all configured PLC connections. Each PLC has its own polling interval, defaulting to one second.

## Confirmed PLC communication scope

| PLC family | Communication | Status |
|---|---|---|
| S7-300 | Classic S7 / `python-snap7` | Open; not separately hardware-tested |
| S7-400 | Classic S7 / `python-snap7` | Tested on CPU 412 with version 3.9.1 |
| S7-1200 | S7CommPlus symbolic / `s7commplus` | Open; not separately hardware-tested |
| S7-1500 | S7CommPlus symbolic / `s7commplus` | Tested on CPU 1515F-2 PN with version 0.11.0 / V1 |

**Important:** PUT/GET is explicitly excluded for S7-1200 and S7-1500. The project must not silently
fall back to classic S7/PUT-GET on these PLCs. S7-300 and S7-1200 are intended supported
families but have not been separately hardware-tested. Exact deployment issues are handled for
the configured CPU, firmware, protection, protocol version, and security settings.

For S7-300/400, use the classic S7 protocol through `python-snap7`; do not confuse this with implementing Siemens PUT/GET instructions in the PLC program.

## Documentation map

- `.github/copilot-instructions.md` — repository-wide rules for GitHub Copilot.
- `docs/requirements.md` — functional and non-functional requirements.
- `docs/architecture.md` — proposed application architecture.
- `docs/plc-communication.md` — supported PLC communication paths and validation rules.
- `docs/database-design.md` — initial logical data model and storage considerations.
- `docs/security.md` — authentication, secrets, network, and read-only safety controls.
- `docs/licensing.md` — application licensing and third-party attribution requirements.
- `docs/roadmap.md` — three development phases and acceptance criteria.
- `docs/decisions.md` — confirmed decisions and items requiring validation.
- `docs/open-items.md` — implementation-time questions that should not block documentation creation.
- `COPILOT_START_PROMPT.md` — first prompt to give Copilot after adding these files to a repository.
- `LICENSE` — Apache License 2.0 plus Commons Clause License Condition v1.0.
- `NOTICE` — project attribution and original-source notice.
- `THIRD_PARTY_NOTICES.md` — third-party attribution register and reviewed dependency inventory.

## License

PLC-Hiccup-Logger is **Source Available – Apache 2.0 with Commons Clause 1.0**. Free use,
commercial internal use, source viewing, modification, forking, and free redistribution are
permitted under the license. The official Commons Clause "Sell" restriction prevents selling the
software as a standalone product, selling substantially unchanged copies, or selling it under
another name as the same product. A larger product with independent, substantial added value is
not automatically restricted.

See [LICENSE](LICENSE) and [NOTICE](NOTICE). The original source is
https://github.com/dixi83/PLC-Hiccup-Logger. Third-party dependencies retain their own licenses and
are listed in `THIRD_PARTY_NOTICES.md`.

## Development baseline

The repository supports Python 3.11 and later. Local development and the initial container
baseline use Python 3.13 on slim Debian trixie. Dependencies are managed with
[`uv`](https://github.com/astral-sh/uv); commit `uv.lock` with every dependency change and use
`uv sync --locked` in reproducible environments.

```bash
uv sync --dev
uv run pytest
uv run ruff check .
uv run mypy src tests tools
uv run python -m tools.check_dependency_governance
uv run python -m tools.check_plc_read_only
```

The Phase 1 container foundation requires an operator-provided PostgreSQL password and a separate
random 32-byte PLC credential master key. Generate the key as base64 in a Git-ignored file:

```bash
mkdir -p secrets
openssl rand -base64 32 > secrets/plc-credential-master-key
sudo chown 10001:10001 secrets/plc-credential-master-key
chmod 400 secrets/plc-credential-master-key
read -rsp "PostgreSQL password: " POSTGRES_PASSWORD
export POSTGRES_PASSWORD
docker-compose up --build
curl http://127.0.0.1:8000/health
```

The database password must be at least 12 characters and must not be a common default or
placeholder. For local Compose use, copy `.env.example` to `.env`, replace its blank
`POSTGRES_PASSWORD`, and keep `S7_LOGGER_CREDENTIAL_MASTER_KEY_FILE` pointed at the private key
file. The application receives the database password as `S7_LOGGER_DATABASE_PASSWORD` and the
credential key as the read-only Docker secret
`/run/secrets/plc_credential_master_key`.

Outside Compose, the web application can instead read a mounted regular file through
`S7_LOGGER_DATABASE_PASSWORD_FILE`. Do not configure both sources. Startup fails for a missing,
invalid, weak, or unreadable secret, and safe settings metadata always redacts it.

The database port is not published. The PostgreSQL service is only reachable on the Compose
backend network, while its data is stored in the `postgres_data` volume.

Run the versioned Phase 1 schema migrations explicitly after PostgreSQL is healthy:

```bash
docker-compose run --rm web alembic upgrade head
```

Migrations use Alembic, SQLAlchemy, and the pure-Python `pg8000` PostgreSQL driver. They create
configuration/session metadata, global control state, and append-only measurements. PLC
revision `20261230_03` adds expiring administrator sessions, graph configuration, and encrypted PLC
password envelopes. The latter are versioned AES-256-GCM values bound to a connection UUID.

At the browser root, sign in with `admin` / `admin` and change the password immediately. The
configuration API and interface are then available for PLC connections, tags, graphs, connection
status, logging sessions, and global RUN/STOP. The interface never displays a stored PLC password.

```bash
open http://127.0.0.1:8000/
```

RUN creates one global session and one independent worker per enabled PLC with tags. STOP closes
the session after workers disconnect. A service restart always recovers to STOP and marks an
unfinished session interrupted. A PostgreSQL write failure closes the logger as `ERROR`.

The project uses a `src` layout. FastAPI and Uvicorn are pinned for the Phase 1 web foundation;
the protocol-independent domain layer defines closed PLC families, drivers, datatypes, address
kinds, quality states, and immutable read/status results. The read-only PLC drivers now use
`python-snap7` 3.9.1 and `s7commplus` 0.11.0. The Phase 1 implementation order and hardware status
remain defined in
`docs/phase-1-implementation-plan.md`. Dependency lock, inventory, SBOM, and legal-review
placeholders are described in `compliance/README.md`.

## Release deployment

The release-tagged workflow publishes a non-`latest` public GHCR application image for `web` and
`poller`, while PostgreSQL remains a separately digest-pinned service. Each release's source-free
deployment archive is generated from `deploy/` and contains the release Compose file, environment
template, operator guide, notices, license information, dependency inventory, and SBOM.

### Future released-image procedure

The commands below describe how an explicitly published pre-release will be installed. They do
**not** imply that `v0.1.0-pre.1` currently exists. Once a pre-release is published, Docker Engine
and the Docker Compose plugin will be the only software requirements on the target Linux host.
Do not clone the repository or install Python.

After a release is published, download and unpack its deployment ZIP, then create the local
configuration:

```bash
cd plc-hiccup-logger-v0.1.0-pre.1-deployment
cp .env.example .env
chmod 600 .env
${EDITOR:-nano} .env
```

Generate a database password of at least 12 characters. It must not start with `admin`, `changeme`,
`password`, `replace-`, or `secret`:

```bash
DB_PASSWORD="$(openssl rand -base64 32)"
sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${DB_PASSWORD}|" .env
unset DB_PASSWORD
grep -q '^POSTGRES_PASSWORD=.\{12,\}$' .env
```

Create the PLC-credential master key and assign it to the non-root container UID/GID 10001:

```bash
mkdir -p secrets
umask 077
head -c 32 /dev/urandom | base64 > secrets/plc-credential-master-key
sudo chown 10001:10001 secrets/plc-credential-master-key
sudo chmod 400 secrets/plc-credential-master-key
```

The released GHCR image is public. Pull it anonymously; no GitHub account or PAT is required.

The supplied [deploy/compose.release.yaml](deploy/compose.release.yaml) uses the following
topology. Keep the explicit image version; do not use `latest`.

```yaml
services:
  web:
    image: ghcr.io/dixi83/plc-hiccup-logger:0.1.0-pre.1
    command: ["uvicorn", "s7_logger.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
    depends_on:
      db:
        condition: service_healthy
    ports:
      - "8000:8000"
    environment:
      S7_LOGGER_DATABASE_HOST: db
      S7_LOGGER_DATABASE_NAME: s7_logger
      S7_LOGGER_DATABASE_USER: s7_logger
      S7_LOGGER_DATABASE_PASSWORD: "${POSTGRES_PASSWORD}"
      S7_LOGGER_CREDENTIAL_MASTER_KEY_FILE: /run/secrets/plc_credential_master_key
    secrets:
      - plc_credential_master_key
    networks: [frontend, backend]

  poller:
    image: ghcr.io/dixi83/plc-hiccup-logger:0.1.0-pre.1
    command: ["python", "-m", "s7_logger.acquisition.main"]
    depends_on:
      db:
        condition: service_healthy
    environment:
      S7_LOGGER_DATABASE_HOST: db
      S7_LOGGER_DATABASE_NAME: s7_logger
      S7_LOGGER_DATABASE_USER: s7_logger
      S7_LOGGER_DATABASE_PASSWORD: "${POSTGRES_PASSWORD}"
      S7_LOGGER_CREDENTIAL_MASTER_KEY_FILE: /run/secrets/plc_credential_master_key
    secrets:
      - plc_credential_master_key
    networks: [backend]

  db:
    image: postgres:17-trixie@sha256:00bac32e99d4924150fa2a55aa5ae7ef0cea493b04f9484af55219ca20152a57
    environment:
      POSTGRES_DB: s7_logger
      POSTGRES_USER: s7_logger
      POSTGRES_PASSWORD: "${POSTGRES_PASSWORD}"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    networks: [backend]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U s7_logger -d s7_logger"]

networks:
  frontend:
  backend:
    internal: true

volumes:
  postgres_data:

secrets:
  plc_credential_master_key:
    file: ./secrets/plc-credential-master-key
```

Use the supplied file rather than copying this abbreviated example into production. The full
release file also includes `read_only`, restart policy, capability restrictions, all healthchecks,
the configured database port, and the required non-root UID/GID.

Pull, migrate, and start the complete stack:

```bash
docker compose -f compose.release.yaml pull
docker compose -f compose.release.yaml up --detach db
until docker compose -f compose.release.yaml exec -T db \
  sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'; do
  sleep 2
done
docker compose -f compose.release.yaml run --rm web alembic upgrade head
docker compose -f compose.release.yaml up --detach web poller
docker compose -f compose.release.yaml ps
curl --fail http://127.0.0.1:8000/health
```

For a failed fresh installation that initialized PostgreSQL with an invalid or too-short password,
correct `.env` and recreate only the still-empty database:

```bash
docker compose -f compose.release.yaml down --volumes
```

Open `http://127.0.0.1:8000/`, sign in with `admin` / `admin`, and complete the forced password
change. Keep the deployment on an internal network; PostgreSQL is not published to the host.

Publishing is fail-closed: integration tests, dependency governance, the PLC read-only guard,
valid-version-tag readiness, and image validation must complete before GHCR or a GitHub Pre-release
is published. Explicitly creating and pushing the version tag is the release approval. The
application-license decision and dependency review are complete and recorded. See
`deploy/README-DEPLOYMENT.md` for the operator procedure.

## Status

The communication layer is implemented with a read-only factory, classic-S7 and synchronous
symbolic drivers. S7-400 and S7-1500 have the practical CPU evidence recorded in
`docs/hardware-test-results.md`; S7-300 and S7-1200 are open and software-tested. The backend now
includes administrator authentication, the configuration API/UI, encrypted PLC credentials,
global RUN/STOP, independent polling, bounded reconnect, crash recovery, graph metadata, and
PostgreSQL measurement persistence. RUN and STOP visualization now uses the configured graphs,
authenticated WebSocket updates, bounded HTTP history filtering, central range/zoom controls, and
Chart.js step/gap rendering. Disk warning automation remains a later task.
