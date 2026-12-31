# Open Implementation Items

These items do not prevent creating the project baseline. Resolve them during the indicated phase and record the result in `decisions.md` and the relevant technical document.

| ID | Item to verify/decide | Phase | Guidance |
|---|---|---|---|
| OI-001 | Exact S7-1200 CPU/firmware details for deployments. | 1 | Required only for deployment-specific documentation; no separate physical Phase 1 test. Validate software paths and state that hardware is untested. |
| OI-002 | Exact S7-1500 deployment model, firmware, and security configuration. | 1 | Resolve per deployment. The CPU 1515F-2 PN/V2.9 practical record is available in `hardware-test-results.md`; other models are not separately guaranteed. |
| OI-003 | Exact S7-300/400 rack/slot and network settings for deployments. | 1 | Keep configurable. CPU 412 is tested for S7-400; S7-300 remains software-validated. |
| OI-004 | Deployment-specific S7CommPlus protocol/TLS/authentication combination. | 1 | Apply DEC-026. CPU 1515F-2 PN V2.9 validates V1/password authentication for the recorded setup; other modes require their own verification. |
| OI-005 | Exact symbolic path notation and behavior for manually entered tags. | 1 | Resolved in this communication step: use the exact unquoted PLC catalog name and do not rewrite WinCC-style quoted paths automatically. |
| OI-006 | Which absolute memory areas are included for S7-300/400 in V1 (DB only or also I/Q/M). | 1 | Start with software/emulator-validated DB addressing; expand I/Q/M only after dedicated evidence. |
| OI-007 | Whether datatype metadata can be resolved automatically for each symbolic tag. | 1 | Manual datatype override must remain available. |
| OI-008 | Practical minimum and maximum polling interval bounds. | 1/2 | One second is the default; do not promise 250ms or 500ms without tests. |
| OI-009 | Whether driver clients should be synchronous in dedicated workers/threads or asyncio-based. | 1 | The first implementation uses the synchronous `s7commplus` client. Poller threading/process ownership remains a later acquisition decision. |
| OI-010 | Whether the initial measurement table needs time partitioning beyond the tested 100-row batches. | 2 | The append-only table and indexes are implemented and benchmarked at 100 tags/second. Reopen from measured production volume, retention, vacuum, query, and disk evidence. |
| OI-011 | Disk warning and critical thresholds. | 2 | Use configurable percentages and/or free-space thresholds. |
| OI-012 | Behavior when database writes fail or the filesystem becomes full. | 2 | Must raise a visible logger/storage fault; never silently lose samples. |
| OI-013 | Whether a reverse proxy/HTTPS is provided by the deployment environment. | 3 | Do not expose the app publicly. |
| OI-014 | Exact visual layout and default selected graph/window. | 3 | Keep initial design practical and consistent with stated RUN/STOP behavior. |
| OI-015 | Final application license. | Resolved | Apache License 2.0 plus Commons Clause 1.0, licensor Dixi83, with mandatory original-source attribution. Recorded in DEC-018, `LICENSE`, and `NOTICE`. |
| OI-016 | Exact encrypted-at-rest format, key rotation, and failure behavior for persisted PLC credentials. | 1 | Resolved by DEC-031: AES-256-GCM envelopes, Docker-provided current key, optional previous key for rotation, and fail-closed handling. |

## Do not turn open items into scope creep

An open item is not permission to implement future functionality. Resolve only what is needed for V1 and keep the documented future features out of the implementation.
