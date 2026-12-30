# Open Implementation Items

These items do not prevent creating the project baseline. Resolve them during the indicated phase and record the result in `decisions.md` and the relevant technical document.

| ID | Item to verify/decide | Phase | Guidance |
|---|---|---|---|
| OI-001 | Exact S7-1200 CPU/firmware details for deployments. | 1 | Required only for deployment-specific documentation; no separate physical Phase 1 test. Validate software paths and state that hardware is untested. |
| OI-002 | Exact S7-1516F order number, firmware, and security configuration for the single hardware test. | 1 | Required for the one Phase 1 acceptance record. |
| OI-003 | Exact S7-300/400 rack/slot and network settings for deployments. | 1 | Keep configurable and verify with software/emulator tests; no separate formal Phase 1 acceptance. Any exact CPU probe is supplemental only. |
| OI-004 | S7CommPlus protocol version/TLS/authentication combination for the S7-1516F and software-supported configurations. | 1 | Apply DEC-026: no user certificate by default, empty username means password-only, and non-empty username means username/password. Verify exact protocol modes on the S7-1516F and document other combinations from upstream documentation without a physical guarantee. |
| OI-005 | Exact symbolic path notation and behavior for manually entered tags. | 1 | Verify with `s7commplus` software fixtures and the available S7-1516F TIA project. |
| OI-006 | Which absolute memory areas are included for S7-300/400 in V1 (DB only or also I/Q/M). | 1 | Start with software/emulator-validated DB addressing; expand I/Q/M only after dedicated evidence. |
| OI-007 | Whether datatype metadata can be resolved automatically for each symbolic tag. | 1 | Manual datatype override must remain available. |
| OI-008 | Practical minimum and maximum polling interval bounds. | 1/2 | One second is the default; do not promise 250ms or 500ms without tests. |
| OI-009 | Whether driver clients should be synchronous in dedicated workers/threads or asyncio-based. | 1 | Compare software behavior and validate the selected path on the S7-1516F. |
| OI-010 | Exact physical measurement schema, partition interval, and index strategy. | 2 | Benchmark around 100 samples/second and historical chart queries. |
| OI-011 | Disk warning and critical thresholds. | 2 | Use configurable percentages and/or free-space thresholds. |
| OI-012 | Behavior when database writes fail or the filesystem becomes full. | 2 | Must raise a visible logger/storage fault; never silently lose samples. |
| OI-013 | Whether a reverse proxy/HTTPS is provided by the deployment environment. | 3 | Do not expose the app publicly. |
| OI-014 | Exact visual layout and default selected graph/window. | 3 | Keep initial design practical and consistent with stated RUN/STOP behavior. |
| OI-015 | Final application rights-holder and final legal wording. | Before release | Replace placeholders and obtain review. |
| OI-016 | Exact encrypted-at-rest format, key rotation, and failure behavior for persisted PLC credentials. | 1 | Resolve before implementing credential persistence. Use the DEC-024 external secret-loading contract; do not store plaintext or choose a key store implicitly. |

## Do not turn open items into scope creep

An open item is not permission to implement future functionality. Resolve only what is needed for V1 and keep the documented future features out of the implementation.
