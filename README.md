# Siemens S7 Logger

Project documentation for an internal, read-only Siemens S7 data logger.

This package contains the initial product requirements, architecture decisions, communication constraints, security requirements, licensing notes, delivery roadmap, and a Copilot prompt. It does **not** contain application source code.

## Product summary

The application runs on Linux using Docker Compose and provides an English web GUI. It logs data from 1–5 Siemens PLC connections and approximately 100 manually configured tags in total. The global RUN/STOP control starts and stops one logging session across all configured PLC connections. Each PLC has its own polling interval, defaulting to one second.

## Confirmed PLC communication scope

| PLC family | Communication method in this project | Library |
|---|---|---|
| S7-300 | Classic S7 protocol, read operations only | `python-snap7` |
| S7-400 | Classic S7 protocol, read operations only | `python-snap7` |
| S7-1200 | S7CommPlus symbolic access only | `s7commplus` |
| S7-1500 | S7CommPlus symbolic access only | `s7commplus` |

**Important:** PUT/GET is explicitly excluded for S7-1200 and S7-1500. The project must not silently
fall back to classic S7/PUT-GET on these PLCs. Physical Phase 1 acceptance is limited to the
available S7-1516F; S7-1200 and other S7-1500 models remain subject to their exact CPU, firmware,
protection, protocol version, and security configuration without a physical guarantee.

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
- `THIRD_PARTY_NOTICES.md` — initial attribution register to complete as dependencies are selected.
- `LICENSE-DRAFT.md` — a draft outline for the application's own restricted-use license; not legal advice or a final legal instrument.

## Suggested first steps

1. Create an empty Git repository.
2. Extract these files into the repository root, preserving the `.github` and `docs` folders.
3. Review the project name and fill in the rights-holder placeholder in `LICENSE-DRAFT.md`.
4. Open `COPILOT_START_PROMPT.md` in GitHub Copilot Chat and ask it to review the documents and propose a Phase 1 implementation plan only.
5. Do not start implementation until the Phase 1 plan and the single S7-1516F hardware acceptance procedure have been reviewed.

## Status

Initial specification baseline. The PLC communication libraries must be pinned and verified during
Phase 1. Physical Phase 1 validation is limited to the available S7-1516F. S7-1200, S7-300, and
S7-400 will be software-tested and explicitly remain not physically validated; no PLC hardware
compatibility is guaranteed solely by this documentation.
