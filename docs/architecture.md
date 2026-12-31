# System Architecture — Siemens S7 Logger

**Status:** Proposed V1 architecture  
**Last updated:** 2026-12-30

## 1. Goals

- Provide reliable read-only data acquisition from multiple Siemens PLCs.
- Separate PLC protocol handling from logging, persistence, API, and presentation.
- Keep acquisition running independently of browser sessions.
- Preserve historical measurements across application and container restarts.
- Keep the initial implementation simple while allowing future protocol and import extensions.

## 2. Proposed technology stack

| Layer | Proposed technology | Notes |
|---|---|---|
| Backend/API | Python + FastAPI | HTTP API, authentication, configuration, history queries |
| PLC acquisition | Python worker process/service | Owns PLC client instances and polling schedules |
| S7-300/400 driver | `python-snap7` | Classic S7 protocol; read-only adapter only |
| S7-1200/1500 driver | `s7commplus` | S7CommPlus symbolic access only; no PUT/GET fallback |
| Frontend | HTML/CSS/JavaScript | English user interface |
| Charts | Chart.js 4.5.1 | Vendored MIT time-series renderer with step rendering for BOOL |
| Relational storage | PostgreSQL | Configuration, users, sessions, metadata |
| Schema migrations | Alembic + SQLAlchemy Core + pg8000 | Versioned PostgreSQL metadata migrations |
| Measurement storage | PostgreSQL partitioned measurement table initially | Benchmark before production; storage design may be refined in Phase 1/2 |
| Realtime UI updates | WebSockets or Server-Sent Events | Use one well-documented mechanism consistently |
| Deployment | Docker Compose | Persistent volumes and environment-based configuration |
| Version control | Git | Focused commits and tagged releases |

Python 3.11 or later is supported because the current versions of the proposed S7 libraries
require Python 3.11+. The Phase 1 development and initial container baseline uses Python 3.13 on
slim Debian trixie. The repository uses `uv` for dependency locking and a `src` package layout.
The Docker foundation must pin the selected image by exact digest; PLC package versions remain
unselected until their compatibility and licensing review is complete.

The implemented domain layer has closed string enums for the four PLC families, two approved
drivers, address kinds, supported datatypes, read quality, and connection states. Read results
normalize timezone-aware observations to UTC. A successful result must contain a value compatible
with its declared datatype; failed reads carry no value, which prevents zero or stale-value
fabrication. Connection metadata and status are immutable and contain only protocol-neutral,
sanitized field shapes.

The PLC layer exposes a narrow synchronous read-only protocol for connect, disconnect, one/batch
reads, and sanitized status. The concrete `python-snap7` adapter is private to S7-300/400 DB
reads; the synchronous `s7commplus` adapter is private to exact-catalog S7-1200/1500 reads. The
factory has a closed four-family mapping and no protocol fallback. Credentials are transient
redacted values, not persistence fields.

The container foundation provides the `web` service, the independent `poller` service, and the
PostgreSQL `db` service. The web service runs a FastAPI liveness endpoint as a non-root user. The
poller reads desired logger state from PostgreSQL and owns all PLC driver instances. It has no
public port and communicates with the database over the private backend network.

The web process validates application settings during FastAPI startup. Database connection
metadata has safe non-secret defaults, while the database password has no default and must come
from `S7_LOGGER_DATABASE_PASSWORD` or a mounted file named by
`S7_LOGGER_DATABASE_PASSWORD_FILE`. The two sources are mutually exclusive. Settings fail closed
for missing, empty, short, placeholder, or malformed values, and their safe representations
redact the secret. Docker Compose maps the same operator-provided `POSTGRES_PASSWORD` to the
database and web service without storing it in the image or repository.

The initial database migration is an explicitly invoked, versioned Alembic revision rather than
an untracked container-start side effect. The application image contains `alembic.ini` and the
migration scripts so operators can run `alembic upgrade head` after the database is healthy.
SQLAlchemy ORM models map the revisions without changing their schema. A typed session factory and
repositories provide validated CRUD for PLC connections, tags, logging sessions, control state,
append-only measurements, graphs, administrator sessions, and encrypted PLC credentials. The web
API exposes only username and `has_password` metadata; decryption remains private to the poller.

## 3. Container/service layout

The suggested Docker Compose topology is:

1. **web** — FastAPI application and static/frontend assets. Handles authentication, configuration, session commands, and graph/history queries.
2. **poller** — background acquisition worker. Maintains PLC connections, executes schedules, converts values, records quality and writes samples to the database.
3. **db** — PostgreSQL with persistent volume and health checks.

The web and poller services may share the same application image but run different entry points. The poller is the only service allowed to instantiate PLC client adapters. Do not run polling inside HTTP request handlers.

The final topology should be validated during implementation. Avoid adding Redis, message brokers, or additional services unless load testing or reliability evidence justifies them.

## 4. Logical component boundaries

### 4.1 Web/API layer

Responsibilities:

- Admin authentication and password change.
- CRUD for PLC connection configuration.
- CRUD for manually created tags.
- CRUD for graph definitions and graph series.
- Global RUN/STOP commands.
- Session list and session detail.
- Historical range and series queries.
- Realtime updates from the poller/database.

It must not call PLC protocol libraries directly.
It must consume only validated settings and safe, redacted settings metadata.

The implemented configuration interface is server-delivered HTML/CSS/JavaScript calling an
authenticated JSON API. It manages PLCs, tags, graphs, status, sessions, and global RUN/STOP.
The implemented visualization interface uses the configured graph metadata directly. Chart.js
4.5.1 is vendored and served by FastAPI, allowing offline operation without a CDN.

### 4.2 Acquisition coordinator

Responsibilities:

- Read desired global logging state and enabled configuration.
- Create/close log sessions.
- Start and supervise one independent polling task/worker per PLC connection.
- Apply that PLC's polling interval.
- Record connection state, last successful read, and diagnostics.
- Retry a disconnected PLC without blocking other PLCs.
- Shut down gracefully and mark interrupted sessions accurately.

A PLC communication failure must not stop acquisition from other PLCs.

The implementation uses one asynchronous worker per enabled connection. Each worker serializes
that PLC's blocking driver calls in a thread, applies its configured interval, and retries failed
connections with bounded exponential backoff. A database failure is a global storage fault: the
coordinator cancels workers and closes the session as `ERROR`. A PostgreSQL advisory lock permits
only one poller process to own acquisition.

### 4.3 Read-only PLC adapter interface

Expose only the minimum read-oriented operations required by the logger, for example:

- `connect(configuration)`
- `disconnect()`
- `read_tag(tag_definition)`
- `read_tags(tag_definitions)` where batching is supported and safe
- `get_connection_status()`

Do not expose a generic underlying protocol client or any write/control method to application services. Drivers may internally depend on third-party libraries that contain write APIs, but the logger's adapter must not wrap or invoke them.

### 4.4 Data normalization

Normalize driver responses into a library-independent result object containing at least:

- tag identifier;
- normalized value;
- declared/confirmed datatype;
- observation timestamp in UTC;
- quality/status;
- optional diagnostic detail.

Keep raw protocol exceptions in structured logs without exposing secrets. User-facing diagnostics should be actionable but should not contain passwords or secret material.

### 4.5 Persistence layer

Use repositories or equivalent interfaces so the poller does not embed SQL throughout protocol logic. Separate configuration/session metadata from high-volume measurements. See `database-design.md`.

## 5. Data flow

1. The admin creates a PLC connection and manually defines tags.
2. The admin configures graph definitions and tag series colors.
3. The admin presses RUN.
4. The backend creates a global log session and stores the desired RUN state.
5. The poller loads enabled PLCs/tags and starts independent schedules.
6. Each driver reads only according to its assigned protocol.
7. Values are normalized and stored with UTC timestamps and quality.
8. The GUI receives realtime updates and queries recent data for charts.
9. The admin presses STOP.
10. The poller stops schedules, disconnects clients, and closes the session.
11. Historical sessions remain queryable in STOP mode.

## 6. Global RUN/STOP and process recovery

There is one global logging session at a time in V1.

- RUN is idempotent: repeated requests must not create parallel polling loops or duplicate sessions.
- STOP is idempotent: repeated requests leave the logger stopped.
- Every poller instance must have a single-owner/leader guard to prevent two pollers from acquiring the same PLC configuration simultaneously.
- On graceful shutdown, close connections and close or mark the session appropriately.
- On unexpected restart, detect an open session and mark it `interrupted` unless a separately approved and tested recovery policy is implemented. Do not silently pretend logging continued while the poller was offline.
- After restart, default to STOP and require a user to start a new session. Any automatic resume behavior is out of V1 until explicitly decided.

## 7. Timing and acquisition semantics

- The host clock is authoritative.
- Persist UTC timestamps.
- A PLC read normally has no guaranteed measurement timestamp for the source variable; use an application observation timestamp and label it as such.
- Use monotonic time for scheduler intervals and UTC wall clock for stored event timestamps.
- Avoid overlapping polls for one PLC. If a poll takes longer than its interval, do not queue an unbounded backlog; record an overrun/late-poll status and proceed according to a documented skip policy.
- Preserve individual PLC polling intervals.
- Do not fabricate values during a communication outage. Missing intervals must remain gaps or be represented by quality/state metadata.

## 8. Realtime and historical UI

### RUN mode

- Refresh live chart data from the backend using WebSockets or Server-Sent Events.
- Available time windows: 1h, 30m, 10m, 1m.
- Keep the selected window independent from the PLC polling interval.
- Read a bounded initial range over HTTP, then consume authenticated WebSocket batches using
  measurement IDs as reconnect cursors. IDs prevent duplicate points after reconnect.
- Bound WebSocket messages and browser point sets; update Chart.js without page reloads or
  animations.

### STOP mode

- Query the complete selected log session.
- Provide start/end range handles over the session time axis.
- Zoom presets: Complete, 24h, 12h, 1h, 30m, 10m, 1m.
- Do not duplicate 24h with a separate 1d option.
- Provide horizontal navigation when the selected window is shorter than the session duration.
- Show missing data/quality gaps clearly.

Historical reads filter by session, UTC start/end, and requested graph tag IDs. PostgreSQL
window functions select bucket endpoints and extrema plus BOOL/quality transitions. A hard result
cap prevents unbounded browser payloads. This is query-time visualization sampling only; the raw
append-only table is not changed. The query does not create a second measurement store, and the
existing session/tag/time index is used before sorting the requested range. SQLite fallback logic
is retained only for the lightweight test harness.

## 9. Scalability and measurement volume

At 100 tags sampled once per second, the theoretical volume is:

- 100 samples per second;
- 8,640,000 samples per day;
- 3,153,600,000 samples per 365-day year.

This is a high-volume workload for a conventional relational table. PostgreSQL is the provisional choice, not a proven capacity claim. Phase 2 must benchmark realistic write rates, indexes, query latency, disk consumption, backup strategy, and partition maintenance. Consider time partitioning and batch inserts. Do not add an extension or another database without checking its license, operational complexity, and measured need.

The no-automatic-deletion requirement remains in force. A full disk/database must trigger a clear fault state and warning; the UI must not imply that samples are safely logged when they are not persisted.

## 10. Extension points for future versions

Keep these concerns modular, but do not implement them in V1:

- Additional PLC protocols such as OPC UA.
- TIA Portal and SIMATIC Manager tag import.
- Report generation/export.
- User accounts, roles, and per-user sessions.
- Backup/export workflows.

Future additions must reuse the domain model and service boundaries rather than bypassing them.
