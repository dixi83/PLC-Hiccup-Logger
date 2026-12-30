# Phase 1 Implementation Plan — Siemens S7 Logger

**Status:** Review proposal; not an implementation approval or hardware compatibility claim  
**Scope:** Phase 1 foundation and read-only PLC communication only  
**Review date:** 2026-12-30

## 1. Executive summary

Phase 1 should establish a testable, containerized Python foundation and prove the read-only
communication boundary before acquisition, charting, or the final operator UI is implemented.
The repository baseline is internally consistent on the central safety and product constraints.
The current documentation is sufficient to begin small, reviewable Phase 1 tasks.

The primary risk is not the basic adapter shape; it is claiming guarantees that extend beyond the
available hardware evidence. Physical Phase 1 validation is deliberately limited to one available
**Siemens S7-1516F (S7-1500)**. That test validates the S7CommPlus path, including symbolic access
to optimized data blocks, at the required one-second polling interval. S7-1200, S7-300, and S7-400
are validated with upstream library documentation and software tests only. A Phase 1 release
candidate must therefore distinguish:

- code and emulator tests that passed;
- the exact S7-1516F configuration that passed;
- S7-1200, S7-300, and S7-400 capability established from upstream documentation and software
  tests;
- configurations that were not physically tested and therefore carry no hardware guarantee.

No Phase 1 task may introduce a PLC write/control path. The upstream libraries expose write,
control, block-transfer, and clock operations, but those APIs are outside the project's adapter
contract and allowed implementation surface. The S7-1516F acceptance test must be read-only; upstream write and administrative test modes must
not be copied or enabled.

PLC dependencies are not selected or pinned before their dedicated implementation and review
tasks. The completed foundation tasks pin the package-manager and web-container baseline; this
plan does not declare that any target PLC has been verified.

## 2. Confirmed decisions

### 2.1 Product and deployment

- Linux deployment with Docker Compose and persistent volumes.
- Python is the preferred backend language; FastAPI is the proposed API framework.
- The GUI and all user-visible messages are English.
- The application is for an internal OT/industrial network, not public-internet exposure.
- Initial scale is 1–5 PLC connections and approximately 100 manually configured tags.
- Each PLC has an independent polling interval; 1 second is the default.
- One global logger RUN/STOP command controls acquisition, never the PLC CPU or program.
- Tags are configured manually; TIA Portal and SIMATIC Manager import are out of scope.
- Supported datatypes are BOOL, BYTE, WORD, INT, DWORD, DINT, REAL, and LREAL, subject to driver
  and hardware validation.
- Timestamps are stored as UTC observation timestamps.
- Data is retained while storage is available; no V1 automatic deletion or downsampling is allowed.
- V1 has one administrator and forces a password change after the initial `admin:admin` login.
- Formal physical Phase 1 acceptance is performed on one S7-1516F only. S7-300 and S7-1200 remain
  open and not physically tested. Supplemental exact-configuration probes exist for S7-400
  (CPU 412) and S7-1500 (CPU 1515F-2 PN). They do not establish family-wide compatibility.

### 2.2 Mandatory protocol mapping

| PLC family | Required path | Required library | Prohibited |
|---|---|---|---|
| S7-300 | Classic S7 reads | `python-snap7` | S7CommPlus path in V1; open, not physically tested |
| S7-400 | Classic S7 reads | `python-snap7` | S7CommPlus path in V1; exact CPU 412 probe |
| S7-1200 | S7CommPlus symbolic reads | `s7commplus` | PUT/GET and classic-S7 fallback; open, not physically tested |
| S7-1500 | S7CommPlus symbolic reads | `s7commplus` | PUT/GET and classic-S7 fallback; exact CPU 1515F-2 PN probe |

Classic S7 used by `python-snap7` for S7-300/400 is not a request to add Siemens PUT/GET
instructions to the PLC project. For S7-1200/1500, a failed S7CommPlus connection is an
actionable unsupported/error state, never a reason to instantiate `python-snap7`.

Older or untested models can have configuration-specific limitations, but implementation proceeds
without a comprehensive model/firmware matrix. Authentication attempts begin without user-provided
certificates or keys. An empty username selects password-only authentication; a non-empty username
selects username/password authentication. Certificates and private keys are requested only when
the PLC actually requires them.

### 2.3 Confirmed safety boundary

- Raw third-party PLC clients remain private to concrete adapter modules.
- Application services depend only on a typed, read-oriented interface and normalized results.
- The adapter must not expose generic protocol requests or methods capable of state changes.
- Automated static checks must reject known write/control/imported APIs and dangerous upstream
  examples. Manual review remains required because static name lists cannot prove protocol safety.
- Software read-only enforcement does not make the endpoint protocol read-only. Network
  segmentation, PLC protection, least privilege, and access monitoring remain operational controls.

### 2.4 Architecture decisions still provisional

FastAPI, the separate poller process, PostgreSQL, the container topology, Chart.js, and the
physical measurement schema are proposals rather than unconditional implementation authority.
Phase 1 may validate the application/database foundation, but the high-volume measurement design
must remain subject to the Phase 2 benchmark required by the architecture and roadmap.

## 3. Documentation review

No contradiction was found in the required protocol mapping or no-write policy. The following
clarifications must be carried into implementation and acceptance criteria.

### 3.1 Readiness gaps and non-testable wording

| Baseline item | Readiness finding | Required clarification |
|---|---|---|
| "Reliable" connection behavior | No measurable reconnect/timeout target is defined. | Record connect/read timeout, backoff bounds, maximum retry interval, maximum poll overrun, and recovery evidence in tests. |
| A disconnection must not block another PLC | The intended isolation is testable, but the process/thread ownership is not selected. | Phase 1 spike must compare bounded synchronous workers/threads with the async path and record the choice. |
| Address support "where possible"/"at least investigate" | This is open-ended. | Start with non-optimized DB addresses explicitly; list every accepted grammar and tested datatype. Other I/Q/M areas remain unsupported until tested and recorded. |
| Symbolic path behavior | No concrete path grammar or behavior is committed. | Derive supported naming from the exact pinned `s7commplus` version and representative TIA projects; reject or explain unsupported paths deterministically. |
| Authentication/TLS "where supported" | The baseline was underspecified. | DEC-026 defines empty-username password-only authentication, non-empty-username username/password authentication, and certificate/key input only after the PLC requires it. Never use TLS auto-downgrade in a production adapter. |
| "Automatic datatype metadata" | It is not known whether every PLC/firmware returns metadata. | Manual datatype selection remains authoritative in Phase 1. If driver metadata is available, validate it against the declared type and report mismatches. |
| "App operable after disconnect" | Acquisition is a Phase 2 behavior, while Phase 1 proves connection recovery. | Phase 1 tests adapter reconnection on the S7-1516F without implementing the logging engine; Phase 2 tests global operation during outages. |
| Performance at 100 tags/second | No target latency, write batch size, storage budget, or tolerance is specified. | Phase 2 must define measurable thresholds before accepting the measurement design. Phase 1 only captures read-cycle timing and connection overhead evidence. |
| "Configuration survives restart" | The restart scenario and evidence are underspecified. | Test stopping/recreating containers, preserving the database volume, and reading the same connection/tag records. |
| Disk warning behavior | Percent/free-space thresholds and fault behavior are open. | Keep this a Phase 2 decision; the database layer must expose failures rather than swallow them. |

### 3.2 Documentation inconsistency requiring completion, not a decision change

The secret-provider and application-key loading contract is recorded in DEC-024: deployment
secrets are required externally through an environment variable or mounted secret file, direct and
file sources cannot be combined, invalid or placeholder values fail startup, and secret values
must be redacted. The exact encrypted-at-rest mechanism and key rotation behavior for persisted PLC
credentials remains OI-016 and must be decided before credential persistence is implemented.

### 3.3 Important phase boundary

The roadmap includes a basic connection/tag configuration API and database models in Phase 1 but
defers the polling engine, global RUN/STOP, measurement persistence, charts, and final UI to
Phase 2/3. The Phase 1 plan below preserves that boundary: it proves configuration and reads
through controlled development endpoints or tests, but does not implement background acquisition.

## 4. Upstream dependency and capability review

This section reports upstream metadata checked on 2026-12-30. It is not a version-selection or
hardware-acceptance decision.

### 4.1 `python-snap7`

- Current observed PyPI version: **3.9.1**.
- Python requirement: **3.11+**.
- Development status in PyPI metadata: Production/Stable.
- Architecture: pure Python since 3.0, with no runtime dependencies for the core package.
- Recommended import: `s7`.
- Supported project path: `s7.Client` for classic S7 on S7-300/400.
- Sync and async clients are available.
- The upstream documents say S7-1200/1500 access through this package requires PUT/GET and cannot
  provide symbolic access to optimized blocks. This capability must not be used in this project.
- For S7-300/400, exact CPU access behavior, rack/slot, protection, address area, and datatype
  behavior remain model- and configuration-dependent. Phase 1 verifies the adapter against upstream
  documented capabilities and software/emulator tests; physical validation is not performed.
- Upstream license metadata and the repository license identify MIT. Verify the license bundled in
  the exact selected release before pinning.

Primary references:

- <https://pypi.org/project/python-snap7/>
- <https://python-snap7.readthedocs.io/en/stable/introduction.html>
- <https://python-snap7.readthedocs.io/en/latest/plc-support.html>
- <https://github.com/gijzelaerr/python-snap7/blob/master/LICENSE>

### 4.2 `s7commplus`

- Current observed PyPI version: **0.11.0**.
- Python requirement: **3.11+**.
- Runtime dependency: `cryptography>=41` at package metadata review time.
- Development status: **Beta**.
- Supported upstream surface includes S7CommPlus V1, V2 with TLS, V3 framing, synchronous and
  asyncio clients, symbolic browse/read, batched reads, TLS, password/UMAC authentication, and an
  in-memory server emulator.
- The same package also contains write, block upload/download, clock, and CPU-state control APIs.
  They are third-party capabilities, not capabilities of this application, and must be made
  unreachable from the application adapter.
- Named symbolic reads return Python values when the upstream catalog can resolve the PLC type.
  Initial datatypes for this project still require an explicit compatibility test; BOOL behavior
  and symbolic/browsing behavior are described upstream as firmware-sensitive/experimental.
- Requests may be limited by CPU item count and frame size. The current upstream defaults split
  reads at 50 items/900 bytes; these are upstream defaults, not project guarantees.
- TLS should be explicit. Do not use `use_tls="auto"` in production because upstream documents that
  an active network attacker can cause fallback to plaintext when no security expectation is set.
- Use either a CA trust chain or an explicit SHA-256 certificate fingerprint. A client certificate
  may additionally be required. Never disable verification silently.
- As of the reviewed metadata, upstream synchronous V1/TLS paths have broader real-hardware
  evidence than the latest `AsyncClient` connection-frame change. The Phase 1 default for the
  S7-1516F test should therefore be the synchronous client in an isolated worker/thread unless an
  explicit async software/hardware spike passes. This is a provisional implementation
  recommendation, not a product decision.
- Upstream reports validation examples for several S7-1200 and S7-1500 CPU/firmware combinations,
  but also reports unsupported/rejected combinations. The evidence supports the software
  implementation, but does not guarantee untested CPU/firmware/security combinations.
- Upstream license metadata identifies MIT, with additional bundled material:
  - HarpoS7-derived session-key code under MIT, with its own copyright/notice;
  - S7CommPlusDriver-derived zlib preset dictionaries under LGPL-3.0-or-later, with an explicit
    notice and source attribution.
- A release-license review must examine the wheel contents and preserve all notices, even where
  package metadata's `license-files` list is not complete.

Primary references:

- <https://pypi.org/project/s7commplus/>
- <https://s7commplus.readthedocs.io/en/latest/connections.html>
- <https://s7commplus.readthedocs.io/en/latest/data-access.html>
- <https://s7commplus.readthedocs.io/en/latest/real-plc-testing.html>
- <https://github.com/gijzelaerr/s7commplus-python>
- <https://github.com/gijzelaerr/s7commplus-python/blob/master/LICENSE>
- <https://github.com/gijzelaerr/s7commplus-python/blob/master/s7commplus/v1_session_key/LICENSE-HarpoS7>
- <https://github.com/gijzelaerr/s7commplus-python/blob/master/s7commplus/zlib_dicts/NOTICE-S7CommPlusDriver>

### 4.3 S7-1516F hardware evidence

The single physical acceptance record for the S7-1516F requires:

- the exact S7-1516F order number and model designation;
- firmware version;
- rack, slot, port, network interface, and routing/configuration notes;
- TIA project generation/version and relevant block optimization setting;
- exact symbolic tags and expected values, including tags in optimized data blocks;
- S7CommPlus protocol version, V1 SessionKey/TLS/UMAC mode, certificate/fingerprint, and role, when
  relevant;
- PLC protection level and least privilege applied to the logger identity;
- pinned library, Python, and container image versions;
- sync or async client;
- tested datatypes and read scenarios;
- achieved read-cycle latency at the configured interval;
- disconnect/reconnect result;
- confirmation of one-second polling;
- evidence that only read operations were sent;
- test date, operator, sanitized artifact location, and known limitations.

No compatibility matrix for multiple CPU models is required. Successful S7-1516F evidence validates
the implemented S7CommPlus read path on that exact PLC only. S7-1200, S7-300, and S7-400 are not
physically tested; their status must be described as documented/software-tested, never
hardware-verified or guaranteed.

## 5. Proposed repository and module structure

The exact Python packaging and tooling will be selected in the first implementation tasks. The
following structure expresses responsibility boundaries rather than preselecting a framework.

```text
.
|-- .github/
|   `-- workflows/                 # lint, type, test, dependency/license and write-API checks
|-- compose.yaml                   # web, future poller, PostgreSQL; persistent volumes
|-- pyproject.toml                 # pinned direct/test dependencies and tool configuration
|-- uv.lock or equivalent          # reproducible lock file
|-- Dockerfile
|-- src/
|   `-- s7_logger/
|       |-- domain/
|       |   |-- enums.py           # PLC family, driver, datatype, quality/state enums
|       |   `-- models.py          # protocol-independent value/configuration contracts
|       |-- config/
|       |   |-- settings.py        # validated environment/secrets configuration
|       |   `-- validation.py      # family/driver/address compatibility
|       |-- plc/
|       |   |-- contract.py        # read-only adapter Protocol and result types
|       |   |-- factory.py         # closed family-to-adapter mapping
|       |   |-- classic_s7.py      # python-snap7 reads for S7-300/400 only
|       |   |-- s7commplus.py      # symbolic reads for S7-1200/1500 only
|       |   `-- diagnostics.py     # sanitized protocol-neutral diagnostics
|       |-- persistence/
|       |   |-- models.py          # Phase 1 configuration/session schema
|       |   |-- repositories.py    # database access behind typed interfaces
|       |   `-- migrations/        # version-controlled database migrations
|       |-- api/
|       |   |-- app.py             # FastAPI construction/health endpoints
|       |   `-- routes/             # development configuration endpoints
|       `-- observability/
|           `-- logging.py         # structured, redacted logging
|-- tests/
|   |-- unit/
|   |-- integration/
|   |-- safety/                    # AST/import/banned API checks
|   |-- emulator/                  # classic S7 and S7CommPlus server fixtures
|   `-- real_plc/
|       `-- README.md              # controlled, read-only acceptance procedure
|-- docs/
|   `-- hardware/
|       `-- s7-1516f-acceptance.md # one physical test record
`-- licenses/
```

Responsibilities:

- `domain`: depends on no PLC package and contains only immutable application concepts.
- `config`: validates environment and the family/driver/address matrix before an adapter is built.
- `plc`: is the only code allowed to import `s7`/`snap7` or `s7commplus`; it never leaks clients.
- `persistence`: stores configuration and metadata without importing a PLC package.
- `api`: never creates or receives a raw client and never contains protocol read logic.
- `observability`: centralizes redaction and safe structured diagnostics.
- `tests/emulator`: proves protocol behavior without physical writes or target hardware.
- `tests/safety`: proves the adapter contract and source tree do not call prohibited APIs.

## 6. Read-only PLC adapter contract proposal

The implementation contract should be expressed as a Python `Protocol` plus immutable input/result
models. Names are illustrative and may be refined in the implementation task without adding
capabilities.

```python
class ReadOnlyPlcAdapter(Protocol):
    async def connect(self, configuration: ReadOnlyConnectionConfig) -> ConnectionInfo: ...
    async def disconnect(self) -> None: ...
    async def status(self) -> ConnectionStatus: ...
    async def read_tag(self, tag: ReadTagDefinition) -> TagReadResult: ...
    async def read_tags(
        self, tags: tuple[ReadTagDefinition, ...]
    ) -> tuple[TagReadResult, ...]: ...
```

Contract requirements:

- `connect` accepts validated domain configuration, not an arbitrary options dictionary.
- `disconnect` closes logger-owned connections only; it does not send PLC CPU or program commands.
- `status` returns a closed set of application states and sanitized diagnostics.
- `read_tag` and `read_tags` are the only PLC data operations.
- Batch failure is represented per tag so one bad tag does not erase successful read evidence.
- `ReadTagDefinition` contains tag identity, path/address, declared datatype, and only validated
  protocol-neutral metadata.
- `TagReadResult` contains tag identity, normalized Python scalar, datatype, UTC observation time,
  quality, and an optional diagnostic code/detail.
- `ConnectionInfo` includes safe protocol/firmware information only after it is obtained and
  sanitized. It must never contain a password, session key, certificate private key, or challenge.
- Credentials enter adapter construction through a secret-provider boundary. API models and logging
  must never echo them.
- No raw client, transport socket, request object, generic call method, write method, or state-change
  method appears in the contract.
- The factory has an exhaustive closed mapping:
  - S7-300/S7-400 -> classic adapter;
  - S7-1200/S7-1500 -> S7CommPlus adapter;
  - every other combination -> a validation error.

The concrete S7CommPlus adapter may use `read_value`, `read_values`, `read_tag`, or `read_tags`.
It must never use symbol refresh by downloading or changing PLC state. Cache refresh may browse
only. The concrete classic adapter may use `db_read` or `read_multi_vars`-style read-only operations
after the exact pinned API is reviewed; it must not use the broad client object outside the module.

Phase 1 should use the synchronous upstream client in a dedicated worker/thread unless the async
spike passes both software tests and the S7-1516F scenarios. The public contract can remain async if
the application layer is async and the synchronous call is deliberately isolated in a bounded
executor. The selected implementation must prevent a slow PLC from blocking another PLC.

## 7. Dependency, version, and licensing review

Before a version is pinned:

1. Record the exact Python, base-image, direct-package, and transitive-package versions.
2. Verify PyPI/project ownership, release artifacts, hashes, Python/platform support, and maintenance
   activity from primary sources.
3. Confirm that the selected `s7commplus` wheel includes `cryptography` constraints acceptable for
   the deployment and security support window.
4. Build a fresh container from the lock and run unit/emulator tests there; do not rely on a
   developer machine's transitive environment.
5. Inspect the actual wheel/source archive:
   - top-level package license;
   - HarpoS7-derived license and copyright;
   - S7CommPlusDriver-derived notice and LGPL-3.0-or-later text for bundled dictionaries;
   - any additional vendored data, fonts, or templates.
6. Review direct and transitive licenses with an SBOM or equivalent inventory.
7. Obtain project-owner confirmation if any dependency license conflicts with the intended
   proprietary/restricted distribution model.
8. Update `THIRD_PARTY_NOTICES.md` and package all required texts/notices before a release.
9. Re-run the review on every dependency or base-image change.

No dependency addition or version change belongs in this documentation task.

## 8. Test strategy

### 8.1 Unit tests

- Family/driver matrix accepts only the four approved combinations.
- Unsupported family/driver combinations fail before creating a client.
- Address and symbolic-path validation rejects malformed values without sending a request.
- Declared type/driver type conversion covers bool, byte order, signed/unsigned boundaries, and
  IEEE-754 REAL/LREAL representative values.
- Failed reads return `BAD`/error quality and never fabricate a zero or previous value.
- Per-item partial batch failures retain successful tag results.
- Credentials and secret-like values are absent from serialized configuration, diagnostics, and
  structured log events.
- Timeout, reconnect, and backoff state transitions are deterministic.
- Repeated connect/disconnect operations are safe and idempotent at the adapter level.
- A fake driver implementing only the read-only contract proves higher layers do not need raw
  clients.

### 8.2 Emulator/integration tests

- `python-snap7` test server exercises allowed classic-S7 read address scenarios.
- `s7commplus` server emulator exercises symbolic browse/read and supported elementary datatypes.
- TLS success, trust failure, password/UMAC failure, and certificate fingerprint mismatch use local
  test certificates and secrets.
- A dropped emulator connection causes one bounded read retry/reconnect according to the selected
  policy.
- A slow or failed PLC adapter does not block an independent adapter in the Phase 1 concurrency
  spike.
- FastAPI health/readiness and configuration APIs preserve data over a controlled database-container
  restart.
- Tests assert that the API never serializes secrets or raw client/client-class details.

Emulator evidence proves application integration only. It does not prove physical PLC compatibility.

### 8.3 Static read-only safety tests and review gates

- AST or equivalent checks reject calls/imports/attribute accesses for all known write/control
  operations, including `db_write`, `db_write_multi`, `write_area`, `write_value`, `write_values`,
  `write_tag`, `write_tags`, `upload`, `download`, `start`, `stop`, `force`, `clock` setters, and
  operating-state request APIs.
- Fail on forbidden imports outside `src/s7_logger/plc/`.
- Fail if a raw client type crosses a module-public annotation or return value.
- Scan for prohibited dependency fallback construction, especially `python-snap7` from
  S7-1200/1500 validation paths.
- Require a code-owner/manual safety review for every edit under the PLC adapter directory.
- Maintain an allowlist narrowly scoped to tests and documented read calls; do not broadly ignore a
  whole driver file.
- Review the dependency's actual API when upgraded because a name-only blacklist is not complete.

### 8.4 S7-1516F acceptance test

The formal physical Phase 1 acceptance test is performed on the available **Siemens S7-1516F**. It
is read-only and requires written owner authorization, an
isolated lab/non-safety-critical PLC, and an approved procedure. The logger test suite must not
enable upstream `--allow-write`, `--allow-admin`, scratch-write, CPU STOP/RUN, force, download,
upload, or clock-changing scenarios.

Ad-hoc read-only probes outside the formal acceptance sequence do not replace these six
S7-1516F scenarios. A 2026-12-30 interim probe is recorded in `hardware-test-results.md`: the
exact CPU 412 configuration passed a classic-S7 INT read, and the exact CPU 1515F-2 PN V2.9
configuration passed a symbolic REAL read after resolving the PLC catalog name. No application
driver implementation or broader hardware-compatibility conclusion follows from that probe.

Required S7-1516F scenarios:

1. Establish a symbolic S7CommPlus connection.
2. Read several configured datatypes and compare their values with independently observed known
   values.
3. Read symbolic tags from optimized data blocks.
4. Poll with a one-second interval for a defined test period and record measured timing.
5. Interrupt the network connection, then demonstrate bounded reconnect/recovery without
   restarting or changing the PLC.
6. Confirm from code checks and captured evidence that the application issues read operations only.

Before the test, record the CPU/order number, firmware, TIA configuration, library/client mode,
protocol, security/protection mode, test tags, date, and operator. After the test, record pass, fail,
or blocked plus known limitations, and retain sanitized logs/artifacts in the repository or an
approved internal evidence location.

The formal Phase 1 S7-1516F real-PLC acceptance test has not been run. The interim probe above is
not a substitute for it.

PUT/GET is never used in the S7-1516F test. The result applies only to the exact tested
S7-1516F/firmware/security configuration and is not a hardware-compatibility guarantee for every
S7-1500, S7-1200, S7-300, or S7-400.

### 8.5 S7-1516F acceptance record

```markdown
| S7-1516F order no./firmware | TIA/DB mode | Protocol/security | Library/Python/client | Required read scenarios/datatypes | 1-second polling/reconnect | Read-only evidence | Result/limitations |
|---|---|---|---|---|---|---|---|
```

One formal acceptance record is sufficient. "Pass" means all six requested hardware scenarios
passed. "Blocked" means the PLC or an indispensable configuration prerequisite was unavailable.
"Fail" means at least one required scenario failed. S7-1200, S7-300, and other S7-400
configurations remain outside formal physical acceptance; any ad-hoc exact-configuration evidence
is recorded separately with no family-wide guarantee.

## 9. Ordered Phase 1 implementation tasks

Each item is intended to be handed to Copilot as one focused implementation task with its own tests
and review. A later item must not start until its prerequisites and explicit owner decisions are met.

### Foundation

1. **Initialize the Python repository baseline.** Select and document the package manager,
   Python 3.11+ image, `src` layout, lint/type/test commands, lock policy, and `.gitignore`; do not
   select PLC package versions yet. **Completed by the repository baseline and DEC-023.**
2. **Create dependency-governance tooling.** Add placeholders for SBOM/license inventory, exact
   version checks, and notices; add no runtime dependency. **Completed by the compliance
   inventory, notice placeholders, and automated governance check.**
3. **Add the source-tree PLC write-API safety guard.** Define forbidden APIs and import-boundary
   tests, including regression fixtures, before PLC adapters exist. **Completed by the AST-based
   read-only source guard and its regression fixtures.**
4. **Create the Docker Compose foundation.** Add pinned base images, FastAPI health endpoint,
   PostgreSQL health check, persistent named volume, non-root settings where practical, and internal
   database networking. **Completed by the digest-pinned Dockerfile and Compose services, the
   health endpoint, and container smoke tests.**
5. **Add validated application settings and secret loading.** Require external configuration;
   reject committed/default production secrets and expose no secret in logs/serialization.
   **Completed by startup-validated settings, environment/file secret loading, redacted safe
   representations, Compose wiring, and regression tests.**
6. **Create the domain model and closed enums.** Add typed PLC family, driver, address kind,
   datatype, quality, and result models independent of third-party libraries. **Completed by
   immutable domain enums/results with UTC normalization, datatype/range validation, explicit
   failed-read representation, and unit tests.**

### Database and API foundation

7. **Add database migrations for Phase 1 configuration metadata.** Cover users, connections, tags,
   sessions/status metadata, and the family/driver constraints. Do not implement high-volume
   measurements yet. **Completed by Alembic revision `20261230_01`, explicit Compose-compatible
   migration commands, offline tests, and a real PostgreSQL upgrade/downgrade test.**
8. **Add repositories for configuration persistence.** Keep SQL out of domain and PLC modules.
   **Completed by SQLAlchemy ORM mappings for the existing Alembic revision, explicit session
   management, validated repositories for connections/tags/log sessions, unit validation tests,
   and PostgreSQL upgrade/CRUD/lifecycle/downgrade integration tests.**
9. **Add a minimal configuration API and authenticated development access path.** Enforce
   family/driver/address validation; do not add final GUI or user management.
10. **Add restart and health integration tests.** Prove configuration and migration state survive
    container recreation and persistent database faults fail visibly.

### Adapter foundation

11. **Implement the read-only adapter contract and factory.** Add immutable config/result types and
    exhaustive family routing with fake-adapter tests.
12. **Add the address/datatype parser for classic S7.** Implement the upstream-documented
    DB-address forms after software/emulator tests. Keep I/Q/M unsupported until explicitly added
    and tested in software and on suitable later hardware.
13. **Add the `python-snap7` classic adapter behind the contract.** Allow S7-300/400 only, perform
    read operations only, sanitize diagnostics, and enforce finite timeouts.
14. **Add `s7commplus` symbolic lookup and typed read support.** Use the exact selected release;
    allow S7-1200/1500 only, validate metadata/type, and prohibit fallback and auto TLS downgrade.
15. **Add credential/TLS configuration for S7CommPlus.** Support only reviewed explicit modes:
    plaintext V1 where required and authorized, CA-verified or fingerprint-pinned TLS, and optional
    on-demand client certificates. Empty username means password-only; non-empty username means
    username/password. Store no plaintext secrets.
16. **Add connection diagnostics and bounded retry behavior.** Record safe state, last successful
    read, generation/reconnect count, and sanitized errors without embedding a polling engine.
17. **Run a sync-versus-async software spike and S7-1516F check.** Recommend synchronous in an
    isolated worker by default unless async passes emulator tests and the S7-1516F test; record
    the result in `decisions.md`.

### Protocol and safety verification

18. **Add classic-S7 emulator tests.** Verify DB reads, batches, datatype boundaries, timeouts,
    disconnects, and reconnects against fake/sandbox infrastructure only.
19. **Add S7CommPlus emulator tests.** Verify symbolic browse/read, batch partial failures, TLS
    trust and authentication failures, and reconnect behavior.
20. **Add concurrency and latency isolation tests.** Show a slow connection cannot block another
    adapter and record measured overhead; do not implement the Phase 2 scheduler.
21. **Expand static safety checks and third-party API review.** Compare the pinned versions' public
    APIs against the forbidden-operation list and require the manual read-only review record.
22. **Perform license and SBOM verification for pinned versions.** Update exact versions, transitive
    inventory, all required notices, and `THIRD_PARTY_NOTICES.md`.

### Hardware evidence and phase exit

23. **Finalize the read-only S7-1516F acceptance procedure.** Include authorization, isolation,
    redaction, the six required scenarios, evidence retention, and an explicit prohibition on
    write/admin scenarios.
24. **Execute and document the single S7-1516F hardware test.** Record the exact
    CPU/firmware/security configuration. If the PLC is unavailable, mark the hardware result as
    blocked; do not expand the procedure to other PLC models.
25. **Perform the Phase 1 architecture/safety review.** Confirm adapter isolation, mapping,
    dependency/legal evidence, test results, and open hardware limitations before Phase 2 starts.

## 10. Phase 1 Definition of Done

Phase 1 is complete only when:

- the Linux/Docker Compose foundation starts reliably and the database is persistent;
- the initial configuration schema and migrations are version-controlled and restart-tested;
- PLC family/driver validation enforces the four approved mappings;
- the raw PLC clients are unreachable outside adapter implementations;
- the adapter contract exposes only connect/disconnect/status/read operations;
- static and review controls fail on known PLC write/control operations;
- every conversion in the supported datatype scope is unit-tested and/or documented as a
  driver-level limitation; S7-1516F covers representative conversion evidence on hardware;
- emulator tests cover successful reads, partial failure, timeout, reconnect, TLS/authentication
  failure, and independent-connection behavior;
- no source path, test helper, development endpoint, or accepted deployment workflow writes to a PLC;
- exact target dependencies are pinned and their direct/transitive licensing evidence is recorded;
- the single physical test has a passing, sanitized exact S7-1516F/firmware/security record;
- S7-1200, S7-300, and S7-400 are documented with completed software tests and no separate formal
  hardware acceptance; the supplemental exact CPU 412 probe does not validate other S7-400
  configurations;
- no untested model is labelled hardware-verified or guaranteed;
- unresolved limitations and Phase 2 work are documented in the decision/open-item records; and
- a documented safety review approves exit from Phase 1.

Passing emulator tests is not a substitute for the requested S7-1516F acceptance test. If that PLC
is unavailable, the software work may be complete, but the Phase 1 physical acceptance item remains
blocked and Phase 1 hardware acceptance is not complete.

## 11. Technical risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| `s7commplus` firmware/protection behavior differs by PLC | Untested models may fail despite passing software tests | One exact S7-1516F acceptance record, representative TIA project, emulator coverage, explicit no-hardware-guarantee limitation |
| Async client has recent un-retested hardware framing changes | S7-1516F connection failure or difficult recovery | Prefer sync client in isolated worker for first hardware baseline; run a dedicated async comparison |
| TLS downgrade or weak verification | Credentials/traffic exposed | Explicit TLS mode, CA or certificate fingerprint, no production `"auto"` fallback, secure tests |
| Credentials or session material leaks | OT credential compromise | Typed secret provider, response/log redaction tests, encrypted-at-rest boundary, external key |
| Library exposes write/control APIs | Accidental state change | Minimal adapter, private client, AST/import checks, manual review, no upstream write/admin tests |
| Classic S7 is accidentally used for 1200/1500 | Violates confirmed protocol scope | Exhaustive factory mapping and negative fallback tests |
| Optimized/symbolic block metadata changes | Reads resolve stale/wrong symbols | Phase 1 read-only manual cache invalidation policy; fail on missing/mismatched type; real testing |
| One slow PLC blocks others | Missed/faulty polling | Bounded executor/process isolation decision and concurrency tests before Phase 2 scheduler |
| Batch limits differ by CPU/firmware | Untested CPUs may reject read batches | Small configurable bounded batches, per-item errors, and S7-1516F evidence; no guarantee for other models |
| LGPL-derived dictionaries require extra notice handling | Release attribution/compliance failure | Wheel inspection, preserve LGPL and upstream notice/source attribution, owner/license review |
| Dependency updates change APIs or behavior | Safety/tests regress | Lock, hashes, adapter-boundary tests, per-upgrade hardware impact review |
| Documentation implies blanket hardware support | Unsafe deployment expectation | One formal S7-1516F result plus exact-scope limitations for supplemental probes and all other configurations |

## 12. Unresolved owner decisions

The following cannot be invented by implementation:

1. Exact S7-1516F order number, firmware, TIA project version, optimized DB configuration,
   protection, protocol/TLS, and authentication mode. **Required for the single hardware test.**
2. Exact target address/configuration details remain deployment-time inputs for S7-300/400 and
   S7-1200, but they do not trigger separate Phase 1 hardware tests.
3. Which representative software fixtures cover the upstream-documented S7-300/400 and S7-1200
   capabilities without making a physical compatibility claim.
4. Whether plaintext V1 S7CommPlus is operationally acceptable for a specific target or whether
   every production connection must use verified TLS. The implementation may support it as an
   isolated, explicitly selected/tested mode only after approval.
5. The first supported classic-S7 address grammar: DB only is the safest baseline recommended by
   `open-items.md`; expansion to I/Q/M needs dedicated software and later hardware evidence.
6. Exact credential-encryption/key-storage deployment contract and recovery procedure.
7. Practical connect/read timeout, retry/backoff, and polling-overrun tolerances after the
   hardware/concurrency spike.
8. Whether Phase 1's basic configuration API is JSON-only development tooling or needs a minimal
   authenticated development UI.
9. Application rights-holder, license wording, contractor/affiliate rights, and legal review
    required before release.
10. Whether the S7-1516F includes active safety-related functions. Because it is F-series, the
     acceptance environment and authorization process require a separate formal safety risk
     assessment even though the application only reads.

Until these are resolved, the related requirements remain explicit open items; code must fail
closed, avoid unsupported fallbacks, and report unsupported configurations rather than guessing.
