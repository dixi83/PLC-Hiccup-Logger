# GitHub Copilot Instructions — Siemens S7 Logger

## 1. Project purpose

Build an internal, read-only Siemens S7 data logger. The application runs on Linux in Docker Compose and exposes an English-language web GUI. The target scale is 1–5 PLC connections and approximately 100 manually configured tags in total.

Before making changes, read the relevant documents under `docs/`. The requirements and architecture documents are the source of truth. If code and documentation disagree, do not silently choose one: identify the conflict and propose a documented resolution.

## 2. Non-negotiable safety requirement: never write to a PLC

The application is a read-only logger.

- Never implement, call, expose, or test a PLC write operation.
- Do not use any PLC library write API, including methods such as `db_write`, `write_area`, `write_value`, or equivalent methods under another name.
- Do not implement PLC control, start/stop, reset, force, download, upload, clock-setting, or other state-changing functions.
- RUN/STOP controls the logger only. It must never start, stop, or change the PLC CPU or PLC program.
- Keep PLC access behind a narrow read-only adapter interface. Do not expose the underlying library client to API routes, frontend code, or general application services.
- Add automated tests and code-review checks that detect accidental use of write-capable APIs.
- A software-level read-only design does not make the protocol itself read-only. Document and retain the need for network segmentation and PLC-side security.

If a requested feature appears to require writing to a PLC, stop and explain the conflict. Do not implement it.

## 3. Confirmed PLC protocol mapping

Do not change this mapping without an explicit user decision:

| PLC family | Allowed protocol in this project | Library |
|---|---|---|
| S7-300 | Classic S7 protocol, read operations only | `python-snap7` |
| S7-400 | Classic S7 protocol, read operations only | `python-snap7` |
| S7-1200 | S7CommPlus symbolic access only | `s7commplus` |
| S7-1500 | S7CommPlus symbolic access only | `s7commplus` |

**PUT/GET is prohibited for S7-1200 and S7-1500 in this project.** Do not add a fallback to `python-snap7` classic S7 access for these PLC families, even if a PLC has PUT/GET enabled. If S7CommPlus is unavailable or incompatible, report the connection as unsupported/error; never fall back silently.

For S7-300/400, `python-snap7` uses the classic S7 protocol. Do not describe this as adding Siemens PUT/GET instructions to the PLC program.

S7CommPlus compatibility depends on CPU model, firmware, protection settings, S7CommPlus protocol version, TLS configuration, and authentication. S7-400 has practical CPU 412 evidence and S7-1500 has practical CPU 1515F-2 PN evidence. S7-300 and S7-1200 remain intended but are not separately hardware-tested. Keep any owner-authorized probe exact to its configuration and never use it to claim blanket compatibility.

## 4. Architecture principles

- Prefer Python for backend and acquisition logic.
- Use FastAPI for the web/API layer unless a documented technical reason requires a change.
- Use a browser-based frontend; the GUI language is English.
- Use Chart.js or another lightweight charting library only after checking its current license and fit.
- Use Docker Compose for deployment on Linux.
- Keep PLC communication, polling, data storage, API, and presentation concerns separated.
- The PLC polling worker must operate independently of browser sessions.
- Use a relational persistence layer for configuration and log/session metadata, with a measurement-storage design tested against the expected write volume.
- Store timestamps in UTC and convert to local time only for display.
- Make long-running tasks recoverable and observable; do not make a browser tab responsible for polling.
- Keep configuration and measurement data in persistent Docker volumes, not in the container writable layer.
- Use environment variables or mounted secrets for deployment-specific secrets. Never commit secrets.

The stack documented in `docs/architecture.md` is a proposal, not permission to change requirements. Any significant architectural change must be proposed first and recorded in `docs/decisions.md`.

## 5. Confirmed product requirements

- One global RUN/STOP control for all configured PLCs.
- Each PLC connection has its own configurable polling interval; default is 1 second.
- Initial target: 1–5 PLCs and approximately 100 tags total.
- Tags are created manually in the initial version. Do not implement TIA Portal or SIMATIC Manager import in version 1.
- Each tag belongs to one PLC connection and has a name, address/symbolic path, datatype, optional description, graph assignment, and series color per graph.
- Datatypes initially include BOOL, BYTE, WORD, INT, DWORD, DINT, REAL, and LREAL, subject to driver validation.
- Data is retained indefinitely until storage capacity is exhausted. Do not add automatic retention deletion. Implement disk-usage monitoring and warnings.
- STOP closes the current logging session; historical sessions remain available.
- RUN shows real-time charts with selectable windows: 1h, 30m, 10m, and 1m.
- STOP shows historical data with range selection, zoom presets Complete, 24h, 12h, 1h, 30m, 10m, and 1m. There is no separate 1d option; 24h is the single-day preset.
- When the selected historical window is shorter than the full session, provide horizontal navigation/scrolling.
- The historical range selector has start and end handles.
- The GUI is English.
- Initial authentication is a single admin account. Initial credentials are `admin:admin`, and the password must be changed on first login.

Refer to `docs/requirements.md` for the detailed requirement IDs.

## 6. Licensing and attribution

- The application's project-owned code and documentation use Apache License 2.0 with Commons Clause 1.0. This is Source Available, not unrestricted OSI Open Source.
- Preserve the exact Commons Clause definition of "Sell"; do not expand it into a general ban on commercial internal use, modification, forks, or added-value products.
- Preserve all third-party license texts, copyright notices, author credits, and source links required by dependency licenses.
- Maintain `THIRD_PARTY_NOTICES.md` and update it whenever a dependency is added, removed, or upgraded.
- Before adding a dependency, verify its current license, transitive dependencies, maintenance status, platform support, and compatibility. Record the exact version and source URL.
- Never assume the application's restrictions override a third-party component's license. If license terms conflict or are unclear, stop and report the issue.

## 7. Development workflow

For each task:

1. Read the relevant requirements and design documents.
2. Inspect the existing repository before proposing or changing files.
3. State the bounded scope and identify assumptions.
4. Implement only the requested scope. Do not expand into future-phase features.
5. Add or update automated tests.
6. Run the relevant tests, linting, formatting, and type checks available in the repository.
7. Update documentation and `THIRD_PARTY_NOTICES.md` when relevant.
8. Summarize changed files, test results, known limitations, and any unverified hardware assumptions.

Do not fabricate test success. Preserve the recorded CPU 412 and CPU 1515F-2 PN evidence, and clearly mark S7-300/S7-1200 as open hardware-unverified families. Any additional exact-configuration probe must be documented separately without a family-wide compatibility claim.

## 8. Git and code quality

- Use Git for all source and documentation changes.
- Keep commits focused and descriptive.
- Do not rewrite or discard user changes.
- Pin production dependencies and maintain a lock file.
- Use type hints, structured logging, explicit error handling, and configuration validation.
- Never log passwords, session secrets, or decrypted PLC credentials.
- Avoid broad exception swallowing and silent fallbacks.
- Keep the application operable after a temporary PLC disconnect.

## 9. Out of scope for version 1

Do not implement these unless explicitly requested in a later scope change:

- TIA Portal tag import.
- SIMATIC Manager tag import.
- OPC UA.
- Report export.
- User management beyond the initial admin account.
- Roles and permissions.
- Per-user logging sessions.
- Backup/export user workflow.
- PLC write/control functions.

## 10. Decision and uncertainty handling

When a requirement is ambiguous, first check `docs/open-items.md` and `docs/decisions.md`. Do not invent a major product decision. For small implementation details, choose the simplest safe option, document it, and keep it easy to change. For protocol behavior, firmware compatibility, licensing, or safety, do not guess: verify from primary documentation or mark as unverified.
