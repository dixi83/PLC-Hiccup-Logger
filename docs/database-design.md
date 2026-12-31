# Database Design — Initial Logical Model

**Status:** Implemented initial metadata and append-only measurement schema

## 1. Design goals

- Persist configuration and measurement data across container restarts.
- Support a single global logging session at a time in V1.
- Keep historical sessions queryable after STOP.
- Support 1–5 PLC connections and approximately 100 tags total.
- Support independent polling intervals per PLC.
- Retain all measurements indefinitely while storage capacity remains available.
- Record data quality and communication gaps explicitly.

## 2. Proposed entities

### 2.1 `app_user`

V1 contains one admin account, but store it in a normal user table to make future extension possible.

Suggested fields:

- `id` (primary key)
- `username` (unique)
- `password_hash`
- `must_change_password`
- `is_active`
- `created_at`, `updated_at` (UTC)

Do not store plaintext passwords.

### 2.2 `plc_connection`

Suggested fields:

- `id`
- `name`
- `host`
- `plc_family` (`S7-300`, `S7-400`, `S7-1200`, `S7-1500`)
- `communication_driver` (`CLASSIC_S7`, `S7COMMPLUS`)
- `rack`, `slot` (nullable when not applicable)
- `poll_interval_ms`
- `enabled`
- `created_at`, `updated_at`

Validation must enforce the approved family/driver matrix: S7-300/400 use classic S7; S7-1200/1500 use S7CommPlus only. Do not allow S7-1200/1500 to select PUT/GET/classic-S7 fallback.

Do not store unencrypted passwords or private keys in the connection row. Revision `20261230_03`
adds an optional credential username and a versioned AES-256-GCM password envelope. The password
key is external to PostgreSQL. API responses expose only username and a boolean `has_password`
value, never the envelope or decrypted value.

### 2.3 `tag`

Suggested fields:

- `id`
- `plc_connection_id` (foreign key)
- `name`
- `address_or_symbolic_path`
- `address_kind` (`ABSOLUTE`, `SYMBOLIC`)
- `data_type`
- `description` (nullable)
- `enabled`
- `created_at`, `updated_at`

Ensure the address kind is compatible with the PLC's configured driver.

### 2.4 `graph`

Suggested fields:

- `id`
- `name`
- `description` (nullable)
- `sort_order`
- `created_at`, `updated_at`

### 2.5 `graph_series`

Join table assigning tags to graphs.

Suggested fields:

- `id`
- `graph_id`
- `tag_id`
- `color`
- `sort_order`

The series color belongs to the graph/tag relationship because one tag may use a different color in different graphs.

### 2.6 `log_session`

Suggested fields:

- `id`
- `started_at` (UTC)
- `ended_at` (UTC, nullable while active)
- `status` (`RUNNING`, `STOPPED`, `INTERRUPTED`, `ERROR`)
- `started_by` (nullable in V1 if session ownership is not exposed)
- `notes` (optional)

V1 permits only one active global session.

The initial migration also creates `plc_connection_status` as a one-to-one operational metadata
record with a closed connection state, UTC last-successful-read timestamp, and sanitized diagnostic
fields. It does not store raw clients, protocol request objects, or credentials.

Revision `20261230_03` also creates `graph`/`graph_series` configuration and hashed, expiring
`app_session` records. Series colors belong to the graph/tag relationship. Session cookies contain
an opaque random token; only its SHA-256 identifier is persisted. It does not store raw clients, protocol request objects, or credentials.

The persistence implementation maps these metadata tables with SQLAlchemy 2.1. Repository
boundaries provide validated CRUD for PLC connections and tags and controlled creation, lookup,
listing, and lifecycle closure for log sessions. Historical log sessions are intentionally not
deletable through this repository. Database uniqueness and state constraints remain authoritative
and are translated to explicit persistence conflict errors.

### 2.7 `measurement`

Initial logical fields:

- auto-incrementing `id`
- `observed_at` (UTC timestamp when the logger observed the returned value)
- `tag_id`
- `session_id`
- `value_numeric` (for initial numeric and boolean types; BOOL normalized to 0/1)
- `quality` (for example `GOOD`, `BAD_READ`, `COMMUNICATION_ERROR`)
- optional `diagnostic_code`

Revision `20261230_02` implements this as an append-only PostgreSQL table using one `DOUBLE
PRECISION` numeric value. Indexed read paths are `(session_id, tag_id, observed_at)` and
`(tag_id, observed_at)`; a BRIN index covers the append-ordered UTC time column. Batches are
inserted atomically. Partitioning remains unnecessary for the tested V1 target and can be
reconsidered from production-size evidence rather than introduced speculatively.

The same revision adds `logger_control`, a one-row singleton whose only desired states are
`RUNNING` and `STOPPED`. It is operational control, not an acquisition state or PLC command.

Do not store fabricated values for failed reads. Missing samples should remain gaps and/or be represented by connection/tag quality records.

## 3. Acquisition timestamp semantics

The PLC source values may not contain a trustworthy timestamp. Unless a PLC-specific timestamp tag is explicitly configured later, `observed_at` means the time the logger received/accepted the read response, not the exact moment the PLC process variable changed.

Use:

- UTC wall-clock timestamp for persisted observations;
- monotonic clock for measuring elapsed polling intervals and timeouts;
- an optional poll-cycle identifier or batch timestamp so values read in one cycle can be correlated.

## 4. Volume estimate

At 100 tags sampled once per second:

| Period | Approximate sample rows |
|---|---:|
| Per second | 100 |
| Per minute | 6,000 |
| Per hour | 360,000 |
| Per day | 8,640,000 |
| Per 365-day year | 3,153,600,000 |

This estimate excludes indexes, row overhead, WAL, backups, and metadata. Actual disk use must be benchmarked. Do not promise unlimited storage independent of hardware capacity.

## 5. Storage rules

- Use persistent Docker volumes.
- No automatic retention deletion.
- No automatic downsampling in V1.
- No silent overwriting of old samples.
- Warn when available disk space crosses configurable warning/critical thresholds.
- Define behavior when writes fail or storage reaches capacity; the UI must show that logging is not being persisted.
- Test restart and recovery behavior.
- Evaluate time-based partitioning and batch insert performance.
- Use a measured design, not an assumption that a default PostgreSQL table can handle billions of rows without tuning.

## 6. Query patterns to optimize

- Recent samples for selected tags over the RUN display window.
- Historical samples for selected graph series over a session and selected time range.
- Complete session start/end and status.
- Connection state and last successful poll.
- Tag metadata and graph configuration.

Avoid indexing every measurement column. Select indexes after query profiling.

The chart history path adds no migration or index. It uses the existing
`(session_id, tag_id, observed_at)` index for time-filtered access. PostgreSQL applies bounded
query-time bucket sampling after filtering. It preserves bucket endpoints, extrema, BOOL
transitions, and quality transitions where the configured point budget permits; raw rows remain
unchanged. The existing BRIN and tag/time indexes continue to serve append/recent-read workloads.

The realtime path uses monotonically increasing measurement IDs after the initial authenticated
range load. Each message is capped, and a global session cursor advances even when a requested
tag has no new sample.

## 7. Schema migrations

- Alembic 1.20.1 manages versioned schema changes through SQLAlchemy and the pure-Python `pg8000`
  PostgreSQL driver.
- Store schema migrations in Git.
- Never rely on manual schema edits in a running production container.
- Test migrations against a copy of representative data.
- Document rollback limitations for large data migrations.

Revision `20261230_01` creates the user, connection, connection-status, tag, and logging
session metadata. PostgreSQL constraints enforce the family/driver mapping, supported tag values,
positive poll intervals, session time order, and at most one `RUNNING` session. The high-volume
measurement table and logger control singleton are added by revision `20261230_02`. Revision
`20261230_03` adds application sessions, encrypted connection credentials, and graph tables.

Alembic is connected to the ORM metadata for schema comparison. The repository layer targets the
existing revision rather than creating a parallel schema, and its PostgreSQL integration tests
upgrade an empty test database, execute repository round trips, and downgrade it again.

## 8. Open design decisions

See `open-items.md` for partitioning beyond observed load and disk warning thresholds. DEC-024
defines external secret loading and DEC-031 defines the credential envelope and key rotation.

## 9. Initial benchmark

The PostgreSQL integration suite inserts ten consecutive 100-row batches, matching the intended
100-tag/one-second shape. Every batch must complete in less than one second, and all 1,000 rows must
be present afterward. This validates the initial schema and insert path, not multi-year partition,
vacuum, backup, or disk-capacity behavior.
