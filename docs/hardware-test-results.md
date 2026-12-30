# Hardware Test Results

## 1. Interim read-only connection probe

- **Date:** 2026-12-30
- **Host:** Intended Linux test host
- **Python:** 3.13.5
- **Scope:** One-time, read-only connectivity and data-access probe outside the regular Phase 1
  implementation sequence.
- **Safety:** The temporary runners exposed no PLC write or control API. No reset, CPU-state
  change, upload, download, force, clock change, or PUT/GET fallback was attempted.
- **Artifacts:** Results below were generated from sanitized output. IP addresses and credentials
  are not recorded.

## 2. Result summary

| Test | CPU 412 / S7-400 | CPU 1515F-2 PN / S7-1500 |
|---|---|---|
| TCP reachable | PASS | PASS |
| Protocol connection | PASS | PASS |
| Authentication | N.v.t. | PASS |
| CPU identification | PASS | PASS |
| Symbolic access | N.v.t. | PASS (targeted catalog name) |
| Data read | PASS | PASS (one targeted REAL) |
| Connection closed | PASS | PASS |
| Read-only confirmed | PASS | PASS |

## 3. CPU 412 / S7-400

- **Model:** CPU 412-2 PN/DP
- **Order code:** 6ES7 412-2EK07-0AB0
- **Firmware:** V7.0.3
- **Library:** `python-snap7` 3.9.1
- **Protocol:** Classic S7
- **Rack/slot:** 0/3
- **Safe tag:** `DB11.DBW64`
- **Expected datatype:** INT
- **Result:** `PASS`

TCP port 102 was reachable, the protocol session opened, CPU information was read, the one
approved two-byte INT was read and decoded, and the connection was closed. This is evidence for
this exact CPU, firmware, rack/slot, address, and library release only.

## 4. CPU 1515F-2 PN / S7-1500

- **Model:** CPU 1515F-2 PN
- **Order code:** 6ES7 515-2FM02-0AB0
- **Firmware supplied and reported by PLC:** V2.9
- **Library/client:** `s7commplus` 0.11.0, synchronous `Client`
- **Negotiated protocol:** S7CommPlus V1
- **TLS:** Inactive
- **Authentication:** PASS
- **Reported protection level:** 0
- **Session setup:** PASS
- **Requested symbolic tag:** `"Global.Sensors".303LT301.Level_M`
- **Expected datatype:** REAL
- **Result:** `PASS` after resolving the exact PLC catalog name

TCP port 102 was reachable and the S7CommPlus session, password authentication, and CPU
identification succeeded. The symbolic catalog lookup rejected the supplied HMI-style path with
`Unknown symbolic tag`. No data value was therefore read. The client closed the connection.

A one-time retest at 2026-12-30 13:48 UTC reproduced the initial catalog-lookup result:
S7CommPlus V1, no TLS, successful password authentication and session setup, CPU 1515F-2 PN V2.9
identified, followed by the same unknown-symbolic-tag error. The retest received no value and closed
the connection cleanly.

At 2026-12-30 13:54 UTC, a targeted diagnostic used the PLC's symbol catalog rather than the WinCC
HMI address. The exact catalog name was `Global.Sensors.303LT301.Level_M`; the supplied WinCC path
had quoted only the `Global.Sensors` prefix. The catalog reported softdatatype `8`, which is
`Softdatatype.REAL` in `s7commplus 0.11.0`. The typed symbolic read completed successfully and the
connection closed cleanly. Therefore the data-read portion of this targeted diagnostic is `PASS`.

The temporary diagnostic initially labelled this stage `FAIL` because its reporting checked whether
Python's string form of the IntEnum contained the text `REAL`. On this Python version that string
form is `"8"`, even though the value is exactly `Softdatatype.REAL`. This was a reporting predicate
defect in the temporary runner, not a PLC read failure.

The visible-value confirmation was then repeated once. The terminal displayed a REAL of
approximately 5.2 for `Global.Sensors.303LT301.Level_M`; the process owner independently confirmed
that the tank contained approximately 5.2 m at that time. The connection closed normally. The
value is not stored in the repository or permanent test artifacts.

This result is consistent with the upstream limitation that symbolic naming is
firmware/project-dependent and must be resolved from the PLC catalog rather than assumed from an
HMI display path. Upstream documentation also reports that an S7-1515 V2.9 legacy V1 SessionKey
path was not previously working on another device; this one-time probe established the session but
the targeted follow-up did prove one symbolic REAL read. No PUT/GET or classic-S7 fallback was
attempted.

Final status for the exact tested configurations:

- CPU 412-2 PN/DP V7.0.3, classic S7, DB11.DBW64 INT: **PASS**.
- CPU 1515F-2 PN V2.9, S7CommPlus V1, Software Unit symbolic access: **PASS** after resolving the
  PLC catalog name.
- Exact CPU 1515F REAL read and independent process-value check: **PASS**.
- Read-only behavior and clean disconnect for both PLC tests: **PASS**.
- Formal Phase 1 S7-1516F acceptance: **NOT TESTED**.

## 5. Read-only evidence

The temporary test source was checked before execution with an AST allowlist. The only client
operations permitted were:

- TCP reachability;
- connect/disconnect;
- CPU identification;
- one classic-S7 DB read;
- one S7CommPlus symbolic resolution and typed read.

The test completed with no operation from either library's write or control surface.

## 6. Library and firmware conclusions

- `python-snap7 3.9.1` appears suitable for further read-only S7-400 adapter work, demonstrated on
  the exact CPU 412-2 PN/DP V7.0.3 configuration tested.
- `s7commplus 0.11.0` appears capable of reaching, identifying, authenticating, and reading one
  symbolic REAL from the exact CPU 1515F-2 PN V2.9 configuration tested over S7CommPlus V1. The
  WinCC/HMI address needed catalog-name resolution before the successful read.
- The results do not establish compatibility for other CPU revisions, firmware, security modes,
  rack/slot configurations, symbolic naming conventions, or optimized blocks.

## 7. Phase 1 plan impact

This probe does not replace or weaken the regular Phase 1 S7-1516F acceptance test. That acceptance
still requires symbolic reads, several datatypes, optimized DB access, one-second polling,
reconnect behavior, and read-only evidence on the exact S7-1516F.

Before symbolic-adapter acceptance, add a deterministic preflight that resolves the supplied
symbolic name against the PLC catalog and reports the supported exact name without inventing or
scanning alternative tags. The S7-1515 result remains partial until a confirmed catalog name for
the existing approved tag is provided.
