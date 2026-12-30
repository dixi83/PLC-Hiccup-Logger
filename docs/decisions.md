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
| DEC-007 | S7-400 uses classic S7 read communication through `python-snap7`. | Confirmed | Supplemental evidence covers one CPU 412 configuration only; other models/configurations remain unvalidated. |
| DEC-008 | S7-1200 uses S7CommPlus symbolic access only. | Confirmed | Open for implementation and not physically tested. No PUT/GET or classic-S7 fallback. |
| DEC-009 | S7-1500 uses S7CommPlus symbolic access only. | Confirmed | Supplemental evidence covers one CPU 1515F-2 PN configuration only. No PUT/GET or classic-S7 fallback. |
| DEC-010 | Initial scale is 1–5 PLCs and about 100 tags total. | Confirmed | Performance target, not a universal maximum guarantee. |
| DEC-011 | Poll interval is configured per PLC, default 1 second. | Confirmed | Minimum/maximum values to be set after timing tests. |
| DEC-012 | One global RUN/STOP controls all configured PLCs. | Confirmed | RUN/STOP controls logger only. |
| DEC-013 | Tags are created manually in V1. | Confirmed | No TIA/STEP 7 bulk import. |
| DEC-014 | Data is retained indefinitely while storage is available. | Confirmed | No automatic retention deletion/downsampling. |
| DEC-015 | 24h is the single-day zoom preset; no separate 1d preset. | Confirmed | Presets: Complete, 24h, 12h, 1h, 30m, 10m, 1m. |
| DEC-016 | Initial authentication is one admin account, `admin:admin`, with forced password change. | Confirmed | No user/role management in V1. |
| DEC-017 | Third-party authors, libraries, licenses, and source links must be attributed. | Confirmed | Maintain notices and About page. |
| DEC-018 | Application's own license permits internal commercial use but prohibits sale/resale. | Confirmed intent | Final legal text requires rights-holder and review. |
| DEC-019 | PostgreSQL is the provisional persistence choice. | Proposed | Must be benchmarked at 100 tags/1s before production. |
| DEC-020 | FastAPI + separate polling worker + PostgreSQL via Docker Compose. | Proposed | Validate during Phase 1/2. |
| DEC-021 | After unexpected restart, default to STOP and mark previous session interrupted. | Proposed | Safer than pretending continuous acquisition. |
| DEC-022 | Formal Phase 1 physical PLC acceptance is limited to one available S7-1516F. | Confirmed | Test symbolic reads, multiple datatypes, optimized-DB tags, one-second polling, reconnect, and read-only operation. S7-1200, S7-300, and S7-400 receive no separate formal acceptance trajectory. Any ad-hoc probe is supplemental, applies only to its exact configuration, and does not establish a family-wide guarantee. |
| DEC-023 | Use `uv` with a committed lock file, a `src` layout, and Python 3.11+ compatibility. Development and the initial container series use Python 3.13 on slim Debian trixie. | Confirmed for Phase 1 foundation | Runtime dependencies remain unselected. The Docker task must pin the exact image digest; all dependency changes require `uv.lock` and legal/notice review. |
| DEC-024 | Load application secrets only from external environment variables or mounted files, with validated fail-closed startup and redacted representations. | Confirmed for Phase 1 | A direct value and its `_FILE` counterpart are mutually exclusive. Database credentials have no committed/default secret. This decides loading, not the later encrypted-at-rest format or key rotation policy for persisted PLC credentials (OI-016). |
| DEC-025 | Use Alembic with SQLAlchemy and the pure-Python pg8000 PostgreSQL driver for Phase 1 schema migrations. | Confirmed for database foundation | Exact versions are locked and metadata-reviewed. Migrations are explicit operator commands, not an application-start side effect. Artifact/legal review remains part of task 22. |
| DEC-026 | Apply optional, on-demand authentication and certificate configuration. | Confirmed | Empty username selects password-only authentication; a non-empty username selects username/password authentication. Attempt the connection first without user-provided certificates/private keys, request them only when the PLC requires them, and do not make certificate configuration a general prerequisite. |

## Change control

A change to a confirmed decision must be explicitly requested or approved by the project owner. Copilot must update this table and all affected requirements/architecture documents when such a change is approved.
