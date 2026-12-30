# PLC Communication Specification

**Status:** Confirmed protocol direction; single S7-1516F hardware validation planned  
**Safety classification:** Read-only application

## 1. Confirmed protocol mapping

| PLC family | Allowed communication path | Library | Prohibited path |
|---|---|---|---|
| S7-300 | Classic S7 protocol, read-only use | `python-snap7` | S7CommPlus symbolic driver in V1 |
| S7-400 | Classic S7 protocol, read-only use | `python-snap7` | S7CommPlus symbolic driver in V1 |
| S7-1200 | S7CommPlus symbolic access only | `s7commplus` | PUT/GET or classic-S7 fallback |
| S7-1500 | S7CommPlus symbolic access only | `s7commplus` | PUT/GET or classic-S7 fallback |

The product requirement is explicit: **do not use PUT/GET for S7-1200 or S7-1500**. Do not make this optional per connection and do not silently fall back to it when symbolic access fails.

Terminology note: `python-snap7` uses the classic S7 protocol for S7-300/400. This is not the same as adding Siemens `PUT`/`GET` instructions to a PLC program. The V1 requirement is to use the documented classic S7 client path for legacy PLCs and S7CommPlus symbolic access for S7-1200/1500.

## 2. Proposed libraries and references

### 2.1 `python-snap7`

- Purpose: classic Siemens S7 protocol.
- V1 use: S7-300 and S7-400 only.
- Python import name recommended by current documentation: `s7`.
- Current upstream documentation states Python 3.11+ for the current major version.
- Do not enable this driver's S7-1200/1500 compatibility path in this application.

References:
- https://python-snap7.readthedocs.io/en/stable/introduction.html
- https://python-snap7.readthedocs.io/en/latest/plc-support.html
- https://github.com/gijzelaerr/python-snap7

### 2.2 `s7commplus`

- Purpose: S7CommPlus protocol for S7-1200 and S7-1500.
- V1 use: S7-1200/1500 symbolic tag reads only.
- Current project documentation lists S7CommPlus V1, V2 with TLS, and V3 framing, plus synchronous and asyncio clients and symbolic browsing.
- This is an unofficial third-party implementation and is not affiliated with or supported by Siemens.
- CPU firmware, protection settings, protocol version, TLS configuration, and authentication affect compatibility.
- Current package documentation reports that some async hardware paths have not yet been retested on hardware. Do not assume async is validated; compare synchronous and asynchronous client behavior during Phase 1.

References:
- https://pypi.org/project/s7commplus/
- https://s7commplus.readthedocs.io/en/latest/
- https://github.com/gijzelaerr/s7commplus-python

The upstream project currently describes itself as beta. Treat the protocol as a risk requiring isolated real-PLC acceptance tests before production use.

## 3. Communication interface design

Create a common application-level abstraction for a read-only PLC connection. The domain/application layer must not depend on either library's concrete client classes.

The abstraction should support:

- connecting and disconnecting;
- checking connection state;
- reading one configured tag;
- reading a set of tags in a batch where the driver supports it;
- returning normalized value, datatype, timestamp, quality, and diagnostics.

The abstraction must not define any generic `write`, `set`, `force`, `reset`, `download`, `upload`, CPU-control, or clock-setting method.

Do not pass the raw library client outside its adapter implementation.

## 4. S7-300/400 address handling

V1 tags for S7-300/400 use manually entered absolute addresses. At minimum, investigate and test common DB access forms:

- `DBn.DBXbyte.bit` for BOOL;
- `DBn.DBBbyte` for BYTE;
- `DBn.DBWbyte` for WORD/INT;
- `DBn.DBDbyte` for DWORD/DINT/REAL.

The implementation must validate address syntax and datatype/size compatibility before polling. The exact supported address grammar (including I, Q, and M areas) is an implementation-time decision recorded in `open-items.md`; do not claim support until tested.

Rack/slot defaults vary by PLC family and hardware configuration. Keep them configurable and document the selected values in each connection.

## 5. S7-1200/1500 symbolic access

V1 tags are created manually by the operator. The operator enters a symbolic path/tag name. The driver may validate the path and resolve datatype information from the PLC if supported, but V1 must not implement bulk tag import from TIA Portal.

Examples of symbolic path syntax must be confirmed against the installed library version and
software/emulator fixtures. The physical Phase 1 check uses the available S7-1516F; it does not
provide physical evidence for every S7-1200/1500 model.

Support for optimized data blocks and symbolic browsing will be physically verified on the
S7-1516F and checked with software/emulator tests for the S7CommPlus adapter. Other S7-1200/1500
CPU/firmware combinations remain physically unverified.

## 6. Authentication and connection configuration

The connection model may include username/password or certificate/TLS settings only when supported
and required by the selected PLC protocol configuration. Authentication follows these confirmed
rules:

- Attempt the first connection without user-provided certificates or private keys.
- Request certificate/key material only after the selected PLC and its protection configuration
  establish that it is required. Do not make certificate configuration a general prerequisite.
- An empty username means password-only authentication.
- A non-empty username means username/password authentication.
- Never claim that a password is used if the protocol path does not use it.
- Never store plaintext credentials.
- Do not log credentials or session keys.
- Verify how the selected `s7commplus` version handles UMAC user login, passwords, TLS, and certificate validation.
- Do not weaken TLS certificate verification silently.

Classic S7 access to S7-300/400 may not use the same authentication model. The UI must reflect actual driver capabilities rather than showing a misleading password field for every PLC.

S7-300 remains open and not physically tested. S7-400 has supplemental read-only evidence for one
CPU 412 configuration. S7-1200 remains open and not physically tested. S7-1500 has supplemental
read-only evidence for one CPU 1515F-2 PN configuration. Older or untested models may impose
limitations; these configuration-specific limitations must not block the approved driver paths or
create a broad compatibility matrix.

## 7. Polling behavior

- Each PLC is polled independently.
- Default interval: 1 second.
- Polling interval is configurable per connection.
- Do not run overlapping poll cycles for one PLC.
- One slow/unreachable PLC must not delay the other connections.
- Use finite connect/read timeouts.
- Reconnect with bounded backoff.
- Preserve diagnostic state and last successful read time.
- A failed read must not be stored as a valid value.
- Missing values must not be interpolated or fabricated.

## 8. Read-only enforcement

The libraries may expose write-capable functions. The application must not use them.

Required controls:

1. Only a narrow read-only interface is exposed to the rest of the application.
2. Do not return or inject raw client objects into routes, services, tasks, or user-controlled code.
3. Static tests or review checks must flag imports/calls to known write methods, including `db_write`, `write_area`, `write_value`, and any equivalent discovered during dependency review.
4. Unit tests use fake drivers that implement only the read-only interface.
5. Test evidence documents that the application does not issue write operations in its supported workflows.
6. PLC network segmentation and PLC-side security remain required because the underlying protocol/network endpoint may still technically permit writes by other clients.

No claim of protocol-level write prevention may be made unless the PLC or network infrastructure actually enforces it.

## 9. Phase 1 hardware acceptance

Phase 1 performs physical validation on one available **Siemens S7-1516F (S7-1500)** only. Record
the exact order number, firmware, TIA/optimized-DB configuration, security mode, library, Python and
client mode in one acceptance record.

Required scenarios:

1. Establish a symbolic S7CommPlus connection.
2. Read several datatypes and verify known values.
3. Read symbolic tags from optimized data blocks.
4. Poll with a one-second interval.
5. Recover after an intentional connection interruption.
6. Verify from source/static checks and captured evidence that the application sends read
   operations only.

PUT/GET and classic-S7 fallback are prohibited for this test. The result applies only to the exact
S7-1516F configuration tested.

S7-1200, S7-300, and S7-400 receive no separate formal physical Phase 1 acceptance. Their adapters
are validated against the pinned libraries' primary documentation, unit tests, and
emulator/integration tests where available. Any ad-hoc probe provides supplemental evidence for
one exact configuration, as recorded in `hardware-test-results.md`, and does not expand the formal
acceptance scope. Do not guarantee compatibility with an untested CPU, firmware, rack/slot,
address area, protection, or TLS configuration.

## 10. Safe test procedure

- Use a non-safety-critical test PLC or isolated lab environment.
- Obtain authorization from the PLC owner.
- Do not test on a live process without an approved risk assessment.
- Use read-only test scenarios and known test tags.
- Verify that the logger's code path contains no writes before connecting to hardware.
- Capture connection/read errors and firmware details without exposing credentials.
- Perform formal Phase 1 physical acceptance only on the S7-1516F. Keep owner-authorized interim
  probes separate and scope their evidence to the exact configuration.
