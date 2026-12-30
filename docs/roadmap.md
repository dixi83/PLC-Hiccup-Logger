# Development Roadmap — Three Phases

## Delivery strategy

Build and validate the application in three phases. Do not build the complete GUI before the PLC
communication path has been demonstrated on the available S7-1516F and the other protocol paths
have passed their software tests.

The phase order is intentional:

1. Prove the communication and application foundation.
2. Build reliable acquisition and persistent storage.
3. Complete the GUI and prepare the first release.

---

## Phase 1 — Foundation and PLC Communication

### Goal

Establish the repository, containerized Python foundation, data model, and working read-only communication drivers for the supported PLC families.

### Scope

1. Create the Git repository structure and baseline developer tooling.
2. Create Docker Compose services and health checks.
3. Create the FastAPI application skeleton.
4. Create initial database models and migrations.
5. Define the common read-only PLC adapter interface.
6. Implement the classic S7 read-only adapter using `python-snap7` for S7-300/400.
7. Implement the S7CommPlus symbolic read-only adapter using `s7commplus` for S7-1200/1500.
8. Enforce the PLC-family/driver mapping in configuration validation.
9. Implement manual PLC connection and tag configuration through an initial API or minimal development UI.
10. Implement datatype parsing/conversion for the initial datatype set.
11. Implement connection diagnostics, finite timeouts, and reconnect behavior.
12. Add a fake driver/server test strategy and one read-only S7-1516F acceptance-test procedure.
13. Add automated checks preventing accidental use of PLC write APIs.

### Acceptance criteria

- Docker Compose starts the application and database reliably on Linux.
- Configuration survives container restart.
- S7-300 and S7-400 classic S7 reads pass software/emulator tests where available. S7-300 is open
  and not physically tested. The supplemental S7-400 CPU 412 result applies only to its recorded
  model, firmware, and configuration.
- S7-1200 and S7-1500 use S7CommPlus symbolic access only; no PUT/GET or classic-S7 fallback exists.
- S7-1200 is open and not physically tested. The supplemental S7-1500 CPU 1515F-2 PN result applies
  only to its recorded model, firmware, and configuration.
- The available S7-1516F passes symbolic connection, multiple-datatype reads, optimized-DB tag
  reads, one-second polling, reconnect, and read-only verification.
- S7-1200 has no separate physical hardware test and is explicitly marked not physically tested.
- The exact CPU model, firmware, protocol version, authentication and tested datatype set are
  recorded for the S7-1516F test.
- Manual tags can be defined for both absolute and symbolic addressing, according to the supported driver.
- Datatypes are validated and converted correctly for tested cases.
- A PLC disconnection does not crash the application or block another PLC's connection.
- Automated tests and code review show no application path that calls a PLC write/control operation.
- Untested hardware configurations are clearly identified; there are no blanket compatibility
  guarantees.

### Phase exit

Do not proceed to full acquisition implementation until the adapter contracts, the S7-1516F
acceptance procedure/result, software tests for the remaining families, and read-only controls have
been reviewed.

---

## Phase 2 — Logging Engine and Persistent Data

### Goal

Build a reliable background acquisition engine with global RUN/STOP and durable historical measurement storage.

### Scope

1. Implement one global logging-session state machine.
2. Implement one independent polling schedule per PLC connection.
3. Use a default 1-second interval, configurable per PLC.
4. Support the initial target of up to five PLCs and approximately 100 tags.
5. Prevent overlapping polls for the same PLC and avoid unbounded backlogs.
6. Implement bounded retry/backoff and clear connection-state transitions.
7. Normalize values and persist UTC observation timestamps and quality states.
8. Persist session start/end/status and preserve historical sessions.
9. Make RUN and STOP idempotent.
10. Ensure polling continues independently of browser connections.
11. Define graceful shutdown and unexpected-restart behavior. Default after restart to STOP and mark an interrupted session accurately.
12. Benchmark database throughput, indexing, partitioning, storage growth, disk monitoring, and historical query speed.
13. Implement disk-space warnings and a clear storage-failure state.
14. Do not delete old data automatically.

### Acceptance criteria

- Global RUN starts one session and one acquisition schedule per enabled PLC.
- Global STOP stops all polling schedules and closes the session.
- Repeated RUN/STOP requests do not create duplicate workers or sessions.
- One unavailable PLC does not stop collection from other PLCs.
- The logger recovers from PLC disconnection and records the recovery.
- The configured per-PLC intervals are respected within the documented scheduler tolerance.
- Data and session records survive container restarts.
- Missing/bad data is represented as quality/gaps, never as fabricated valid samples.
- The storage design is benchmarked at the target load (100 tags at one-second polling) and the results are documented.
- Low disk space and database write failures are visible; the application does not claim successful logging when persistence fails.
- No retention deletion or downsampling is performed automatically.

### Phase exit

Do not proceed to final GUI acceptance until the acquisition engine and measurement storage have passed sustained-load and recovery tests.

---

## Phase 3 — Web GUI and V1 Release

### Goal

Deliver the complete English-language operator interface and deployment-ready V1 release.

### Scope

1. Implement admin login and mandatory first-login password change.
2. Implement GUI management of PLC connections.
3. Implement manual tag creation and editing.
4. Implement graph creation and graph-series configuration.
5. Implement color selection per tag per graph.
6. Implement RUN dashboard and realtime charts.
7. Implement RUN time windows: 1h, 30m, 10m, 1m.
8. Implement STOP historical session selection.
9. Implement historical start/end range selector with two handles.
10. Implement zoom presets: Complete, 24h, 12h, 1h, 30m, 10m, 1m.
11. Implement horizontal navigation when zoomed into part of a longer session.
12. Show connection state, last successful reads, data gaps, and storage warnings.
13. Show available host time-sync status when safely available.
14. Implement About / Licenses view and complete third-party notices.
15. Complete operator/deployment documentation, Docker configuration, health checks, and release procedure.
16. Run end-to-end testing and final security review.

### Acceptance criteria

- GUI is English throughout.
- Admin can log in and is forced to change `admin:admin` on first use.
- Admin can add/edit PLC connections and manually create tags.
- PLC family/driver constraints are enforced in the UI and backend.
- Graphs show selected tags with configured colors.
- BOOL data is shown as a step/state series.
- RUN displays current data with all specified time windows.
- STOP displays the complete selected session with start/end selection and all specified zoom presets.
- Horizontal navigation works when the visible window is shorter than the full session.
- Historical data remains available after STOP and after application/container restart.
- Communication gaps and bad values are not misleadingly drawn as continuous valid data.
- The GUI clearly reports disconnected PLCs, stale data, and storage faults.
- The application can be deployed from documented steps on Linux using Docker Compose.
- Third-party notices and application license are included.
- Final read-only safety review passes.

## Future scope — not part of V1

- TIA Portal tag import.
- SIMATIC Manager tag import.
- OPC UA communication.
- Report generation/export.
- Multi-user accounts and roles.
- Per-user logging sessions and controls.
- User-facing backup/export workflow.

Future scope must be added through an explicit requirements change and should reuse the V1 architecture boundaries.
