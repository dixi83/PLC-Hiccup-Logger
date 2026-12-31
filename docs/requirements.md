# Product Requirements — Siemens S7 Logger

**Status:** Initial baseline  
**Version:** 0.1  
**Scope:** Version 1 (V1)

## 1. Purpose

The Siemens S7 Logger is an internal web application for collecting, storing, and visualizing selected tag values from Siemens S7 PLCs. The logger is monitoring software only. It must never issue a write or control command to a PLC.

The application is intended for use on an organization's internal network and is not intended to be exposed publicly to the internet.

## 2. Target environment and scale

- Host operating system: Linux.
- Deployment: Docker Compose.
- User interface: browser-based web application.
- GUI language: English.
- Backend language: Python preferred.
- Initial scale: 1–5 PLC connections and approximately 100 tags in total.
- Default polling interval: 1 second per PLC; configurable independently for each PLC.
- Data retention: indefinite, limited only by available storage. No automatic deletion is permitted in V1.

## 3. Supported PLC families and communication

| PLC family | V1 communication method | V1 library | Notes |
|---|---|---|---|
| S7-300 | Classic S7 protocol, read-only use | `python-snap7` | Open for implementation; not physically tested. Absolute addressing; verify CPU/rack/slot and address format. |
| S7-400 | Classic S7 protocol, read-only use | `python-snap7` | Supplemental hardware evidence exists for an exact CPU 412 configuration. Absolute addressing; rack/slot may vary. |
| S7-1200 | S7CommPlus symbolic access only | `s7commplus` | Open for implementation; not physically tested. PUT/GET and classic-S7 fallback are excluded. |
| S7-1500 | S7CommPlus symbolic access only | `s7commplus` | Supplemental hardware evidence exists for an exact CPU 1515F-2 PN configuration. PUT/GET and classic-S7 fallback are excluded. |

For S7-300/400, the intended client path is the classic S7 protocol. This does not mean that the application adds or uses Siemens `PUT`/`GET` instructions in the PLC program.

For S7-1200/1500, the application must use S7CommPlus symbolic access. If that path is unavailable, the connection must report an actionable error. It must not silently fall back to classic S7 or PUT/GET.

The S7-400 family has practical read-only hardware validation on CPU 412 with `python-snap7`
3.9.1 and classic S7. The S7-1500 family has practical read-only hardware validation on
CPU 1515F-2 PN with `s7commplus` 0.11.0 and S7CommPlus V1. S7-300 and S7-1200 are intended
supported families but have not been separately hardware-tested. Older or configuration-specific
models may have limitations that are handled when encountered. No broad model/firmware
compatibility matrix is required.

## 4. Functional requirements

### 4.1 General application

| ID | Requirement | Priority |
|---|---|---|
| APP-001 | Run on Linux using Docker Compose. | Must |
| APP-002 | Provide a browser-based web GUI served by the application. | Must |
| APP-003 | Target internal-network use; no public-internet exposure is required. | Must |
| APP-004 | All user-visible GUI text is English. | Must |
| APP-005 | Use Python for backend/acquisition where practical. | Should |
| APP-006 | All application source and documentation are version-controlled with Git. | Must |
| APP-007 | Preserve configuration and measurements across container restarts. | Must |
| APP-008 | Never send write/control commands to a PLC. | Must / Safety |
| APP-009 | Display third-party source and license attributions. | Must |

### 4.2 PLC connection management

The user can configure 1–5 PLC connections.

Each connection contains:

- User-defined connection name.
- IP address or hostname.
- PLC family: S7-300, S7-400, S7-1200, or S7-1500.
- Communication method selected or constrained by PLC family.
- Rack and slot where applicable.
- Optional PLC username/password or other authentication settings only where supported by the selected protocol and PLC configuration. An empty username selects password-only authentication; a non-empty username selects username/password authentication.
- Initial connection attempts must not require or send user-provided certificates/private keys. Request those materials only if the PLC's security configuration actually requires them; certificate configuration must not be a general connection prerequisite.
- Polling interval, with a default of 1 second.
- Connection and acquisition status.
- Last successful read timestamp.
- Last error and connection diagnostics.

The UI must not offer PUT/GET for S7-1200/1500. It must not offer S7CommPlus as a communication method for S7-300/400.

### 4.3 Tag management

Tags are created manually in V1. Bulk import, PLC project import, and automatic TIA Portal/SIMATIC Manager import are out of scope.

Each tag contains:

- Parent PLC connection.
- Display name.
- Address for classic S7 or symbolic path for S7CommPlus.
- Datatype.
- Optional description.
- One or more graph assignments.
- A color for the tag's series in each assigned graph.
- Enabled/disabled state, if needed to temporarily stop polling without deleting configuration.

Initial datatype scope:

- `BOOL`
- `BYTE`
- `WORD`
- `INT`
- `DWORD`
- `DINT`
- `REAL`
- `LREAL`

The application should infer a likely datatype from an absolute address where possible. The user must be able to select or override the datatype. For symbolic tags, the driver may resolve datatype metadata from the PLC where supported, but V1 tag creation remains manual.

BOOL values must be displayed as a step/state series rather than interpolated as an analogue curve.

### 4.4 Graph management

The user can create and configure multiple graphs.

Each graph contains:

- Name.
- Optional description.
- One or more assigned tags.
- Series color per assigned tag.

There is no fixed product limit on the number of graphs, but the UI and performance must be tested with realistic configurations. The initial target remains approximately 100 tags total.

### 4.5 Global logging control

There is one global RUN/STOP control for all configured PLC connections.

**RUN**

- Creates a new logging session.
- Starts acquisition for all enabled tags on all configured PLC connections.
- Each PLC uses its own polling interval.
- Polling continues independently of browser tabs or user navigation.
- Individual PLC disconnections do not stop the global session; the logger records the communication state, retries according to policy, and resumes collection when possible.
- Shows real-time graphs.
- Offers selectable real-time windows: `1h`, `30m`, `10m`, `1m`.

**STOP**

- Stops further acquisition for the current global session.
- Closes the current session and records its end time.
- Does not delete measurements or historical sessions.
- Shows the complete historical session and allows the user to select a time range.

The logger RUN/STOP controls only the logger. They must never control the PLC CPU, program, or process.

### 4.6 Historical view in STOP

The historical view provides:

- Complete session view.
- Start and end range handles on a timeline selector.
- Zoom presets: `Complete`, `24h`, `12h`, `1h`, `30m`, `10m`, `1m`.
- No separate `1d` preset; `24h` is the single-day view.
- Horizontal navigation/scrollbar when the selected zoom window is shorter than the complete session.
- A clear indication of the selected start and end timestamps.
- Handling of missing samples and PLC communication gaps without drawing misleading continuous values.

### 4.7 Timekeeping

- Store timestamps in UTC.
- Display timestamps in the browser's configured/local timezone.
- Use the Linux host's system clock.
- NTP synchronization, when internet is available, is the responsibility of the Linux host or site infrastructure; the application must not attempt to modify the host clock.
- The GUI should indicate whether the host reports time synchronization status when that information is available to the deployment.
- The logger must continue operating on an isolated network with no internet; NTP is not a runtime dependency.

Chart API timestamps remain timezone-aware UTC values. The browser converts them to local time
only at presentation time. Range handles and WebSocket cursors use absolute instants rather than
local wall-clock strings, so daylight-saving transitions do not change the selected duration.

### 4.8 Measurement visualization

- RUN uses all configured graphs and the configured graph/tag series colors.
- RUN offers `1h`, `30m`, `10m`, and `1m` moving windows without full-page refreshes.
- Historical STOP mode offers `Complete`, `24h`, `12h`, `1h`, `30m`, `10m`, and `1m`.
- A central pair of start/end handles controls every historical graph. Horizontal navigation
  preserves the selected duration.
- Historical responses and realtime messages are authenticated and bounded.
- `GOOD` values are plotted; failed qualities carry `NULL` and create chart gaps. BOOL values are
  stepped, and missing or bad values are never rendered as zero.
- Realtime and historical chart payloads are bounded independently from the indefinite raw-data
  retention policy. Query-time sampling does not alter or delete measurements.

### 4.9 Authentication

V1 has one local administrator account only.

- Initial username: `admin`.
- Initial password: `admin`.
- Force password change on first successful login.
- Block normal configuration API access until the initial password is changed.
- Use opaque, expiring, HttpOnly, SameSite session cookies and mark them Secure on HTTPS.
- Store password hashes, never plaintext passwords.
- Do not implement user/role management in V1.

Optional PLC passwords are persisted only as authenticated ciphertext using an external key.
Password ciphertext and plaintext must not appear in API responses, logs, or browser storage.

### 4.9 Storage and retention

- Store measurements in persistent storage outside the container writable layer.
- Retain all recorded measurements and sessions indefinitely unless an administrator intentionally removes data outside the application or a later explicitly approved feature is added.
- Do not implement automatic retention deletion or automatic downsampling in V1.
- Monitor database/disk usage and warn when available space is low.
- Define safe behavior when the database or disk is unavailable or full. Never silently report successful logging when measurements are not being persisted.

The acquisition implementation records each configured tag observation, including failed reads,
under the active session. `GOOD` rows contain a numeric value; failed qualities contain `NULL`.
A database persistence fault ends the active acquisition as `ERROR`; it is never treated as a
successful sample. Poller restart defaults to STOP and marks an open session `INTERRUPTED`.

## 5. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-001 | PLC acquisition must run independently of browser activity. |
| NFR-002 | Each PLC connection must fail and recover independently. |
| NFR-003 | Data gaps and bad reads must be visible and distinguishable from valid values. |
| NFR-004 | Store timestamps in UTC and display local time. |
| NFR-005 | Do not log secrets or decrypted PLC credentials. |
| NFR-006 | Pin tested dependencies and maintain a lock file. |
| NFR-007 | Provide automated unit and integration tests. |
| NFR-008 | Preserve the exact read-only hardware evidence for the tested S7-400 and S7-1500 configurations and mark S7-300/S7-1200 as open hardware-unverified families. |
| NFR-009 | No data or configuration may depend on the lifetime of a container. |
| NFR-010 | Performance must be measured at the target scale, including 100 tags at a 1-second interval. |

## 6. Licensing requirements

PLC-Hiccup-Logger project-owned code and documentation use Apache License 2.0 plus Commons Clause
License Condition v1.0. Free and commercial internal use, source viewing, modification, forking,
and free distribution are allowed under the applicable terms. The official Commons Clause
definition of "Sell" restricts sale of the Software as a product whose value derives entirely or
substantially from the Software's functionality. Third-party dependencies retain their own
licenses. Required copyright notices, authors, license texts, and source links must be preserved.

See `licensing.md` and `THIRD_PARTY_NOTICES.md`.

## 7. Explicit V1 exclusions

- TIA Portal tag import.
- SIMATIC Manager tag import.
- OPC UA.
- Report generation/export.
- User management beyond one administrator.
- Roles and permissions.
- Per-user logs and per-user RUN/STOP.
- User-facing backup/export workflow.
- Any PLC write, command, control, force, download, upload, or reset operation.

## 8. Acceptance baseline

V1 is not complete until the phase acceptance criteria in `roadmap.md` are met, including
software verification for all four intended families, preservation of the recorded CPU 412 and
CPU 1515F-2 PN evidence, and proof that the application code has no PLC write path.
