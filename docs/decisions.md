# Architecture and Product Decisions

This document records confirmed decisions so that implementation tasks do not reopen settled choices without an explicit change request.

| ID | Decision | Status | Notes |
|---|---|---|---|
| DEC-001 | Linux deployment using Docker Compose. | Confirmed | Persistent volumes required. |
| DEC-002 | Python is the preferred backend language. | Confirmed | FastAPI is the proposed framework. |
| DEC-003 | GUI language is English. | Confirmed | All user-visible labels/messages. |
| DEC-004 | Internal-network application, not public internet. | Confirmed | Network controls still required. |
| DEC-005 | No PLC write/control operations. | Hard requirement | Applies to all PLC families, APIs, tests, and future features. |
| DEC-006 | S7-300 uses classic S7 read communication through `python-snap7`. | Confirmed | Open for implementation and not physically tested; validate with documentation and software tests. |
| DEC-007 | S7-400 uses classic S7 read communication through `python-snap7`. | Confirmed and hardware-tested | Practical validation: CPU 412, `python-snap7` 3.9.1, classic S7. |
| DEC-008 | S7-1200 uses S7CommPlus symbolic access only. | Confirmed | Open for implementation and not physically tested. No PUT/GET or classic-S7 fallback. |
| DEC-009 | S7-1500 uses S7CommPlus symbolic access only. | Confirmed and hardware-tested | Practical validation: CPU 1515F-2 PN, `s7commplus` 0.11.0, S7CommPlus V1. No PUT/GET or classic-S7 fallback. |
| DEC-010 | Initial scale is 1–5 PLCs and about 100 tags total. | Confirmed | Performance target, not a universal maximum guarantee. |
| DEC-011 | Poll interval is configured per PLC, default 1 second. | Confirmed | Minimum/maximum values to be set after timing tests. |
| DEC-012 | One global RUN/STOP controls all configured PLCs. | Confirmed | RUN/STOP controls logger only. |
| DEC-013 | Tags are created manually in V1. | Confirmed | No TIA/STEP 7 bulk import. |
| DEC-014 | Data is retained indefinitely while storage is available. | Confirmed | No automatic retention deletion/downsampling. |
| DEC-015 | 24h is the single-day zoom preset; no separate 1d preset. | Confirmed | Presets: Complete, 24h, 12h, 1h, 30m, 10m, 1m. |
| DEC-016 | Initial authentication is one admin account, `admin:admin`, with forced password change. | Confirmed | No user/role management in V1. |
| DEC-017 | Third-party authors, libraries, licenses, and source links must be attributed. | Confirmed | Maintain notices and About page. |
| DEC-018 | License project-owned code and documentation under Apache 2.0 with Commons Clause 1.0 and mandatory original-source attribution. | Confirmed | Use `LICENSE` and `NOTICE`; do not call the result unrestricted Open Source. Third-party dependencies retain their own licenses. |
| DEC-019 | PostgreSQL is the provisional persistence choice. | Proposed | Must be benchmarked at 100 tags/1s before production. |
| DEC-020 | FastAPI + separate polling worker + PostgreSQL via Docker Compose. | Proposed | Validate during Phase 1/2. |
| DEC-021 | After unexpected restart, default to STOP and mark previous session interrupted. | Proposed | Safer than pretending continuous acquisition. |
| DEC-022 | Use the practical family hardware matrix in `hardware-test-results.md`. | Confirmed | S7-400 is tested on CPU 412 with `python-snap7` 3.9.1; S7-1500 is tested on CPU 1515F-2 PN with `s7commplus` 0.11.0/V1. S7-300 and S7-1200 remain open and not separately hardware-tested. |
| DEC-023 | Use `uv` with a committed lock file, a `src` layout, and Python 3.11+ compatibility. Development and the initial container series use Python 3.13 on slim Debian trixie. | Confirmed | Runtime dependencies are exactly pinned and container image digests remain fixed. All dependency changes require `uv.lock` and legal/notice review. |
| DEC-024 | Load application secrets only from external environment variables or mounted files, with validated fail-closed startup and redacted representations. | Confirmed for Phase 1 | A direct value and its `_FILE` counterpart are mutually exclusive. Database credentials have no committed/default secret. This decides loading, not the later encrypted-at-rest format or key rotation policy for persisted PLC credentials (OI-016). |
| DEC-025 | Use Alembic with SQLAlchemy and the pure-Python pg8000 PostgreSQL driver for Phase 1 schema migrations. | Confirmed for database foundation | Exact versions are locked and their runtime license artifacts reviewed. Migrations are explicit operator commands, not an application-start side effect. |
| DEC-026 | Apply optional, on-demand authentication and certificate configuration. | Confirmed | Empty username selects password-only authentication; a non-empty username selects username/password authentication. Attempt the connection first without user-provided certificates/private keys, request them only when the PLC requires them, and do not make certificate configuration a general prerequisite. |
| DEC-027 | Store Phase 2 measurements in one append-only PostgreSQL table with batched inserts. | Confirmed for the tested V1 target | UTC observation time, GOOD-only numeric value, explicit quality/diagnostics, session/tag/time and BRIN indexes. The 10×100-row benchmark requires each batch below one second. Time partitioning remains deferred until production evidence requires it. |
| DEC-028 | Use one independent polling worker per PLC and a database-owned global RUN/STOP request. | Confirmed | Blocking driver calls run in a thread, overlapping polls are prohibited per PLC, disconnected PLCs use bounded backoff, and a PostgreSQL advisory lock enforces one poller owner. |
| DEC-029 | A poller restart defaults to STOP and marks stale running sessions interrupted. | Confirmed | Before serving control requests, recovery closes open sessions, disconnects operational status, and sets the desired global state to STOP. Polling resumes only after a new RUN request. |
| DEC-030 | A measurement-storage failure is a global logger fault. | Confirmed | Workers stop, the active session closes as ERROR, control returns to STOP, and no success-shaped fallback is emitted. |
| DEC-031 | Persist PLC passwords with versioned AES-256-GCM envelopes and an external 32-byte master key. | Confirmed for Phase 1 | Each envelope binds the connection UUID as authenticated data and includes a non-secret key fingerprint. The current key comes from `S7_LOGGER_CREDENTIAL_MASTER_KEY` or `_FILE`; an optional previous key allows controlled rotation. The poller re-encrypts previous-key values after a successful decrypt. Missing, malformed, unknown-key, or unauthenticated data fails closed. |
| DEC-032 | Use authenticated WebSockets for RUN updates and authenticated filtered HTTP for history. | Confirmed for V1 visualization | WebSocket reconnects resume from a measurement-ID cursor. No second message broker or polling inside the browser is required. |
| DEC-033 | Apply bounded query-time downsampling while retaining every raw measurement. | Confirmed for V1 visualization | PostgreSQL selects bucket endpoints/extrema plus BOOL and quality transitions. This is a presentation response, not retention deletion or an automatic summary store. |
| DEC-034 | Bundle Chart.js 4.5.1 with the web application instead of using a CDN. | Confirmed | The exact MIT asset and license are retained in the repository; isolated deployments remain functional without internet access. |
| DEC-035 | Treat an explicitly pushed valid release-version tag as release publication approval. | Confirmed | No separate GitHub Actions approval variable is required. The release workflow still performs tag validation, full CI, governance, safety, image, installation, and artifact checks before publication. |

## Change control

A change to a confirmed decision must be explicitly requested or approved by the project owner. Copilot must update this table and all affected requirements/architecture documents when such a change is approved.
