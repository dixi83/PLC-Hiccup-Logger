# Security Requirements — Siemens S7 Logger

## 1. Security objectives

- Keep the application restricted to the intended internal network.
- Protect the admin account and PLC credentials.
- Prevent the logger application from intentionally issuing PLC writes.
- Avoid leaking credentials through logs, API responses, browser storage, or backups.
- Make acquisition and storage failures visible.

## 2. Network deployment

- Do not expose the application directly to the public internet.
- Do not configure internet port-forwarding for the web UI.
- Restrict access to the intended internal subnet/VLAN using the host firewall and network infrastructure.
- Place the logger in an appropriate OT/industrial network zone and apply the organization's OT security policy.
- Restrict outbound access. Internet access is not required for normal logging; it may be used for host NTP or controlled software updates.
- Restrict PLC connectivity to the required PLC IP addresses and ports.
- Use network segmentation and access-control rules between the logger and PLC network.

A standard S7 client connection may use a protocol endpoint that technically supports both reads and writes. Network allowlisting alone does not distinguish a read from a write. The application's read-only adapter is therefore a software safety control, not a complete protocol-level authorization boundary.

## 3. PLC read-only policy

- No PLC write or control operation may exist in the product feature set.
- Keep raw driver clients private to adapter modules.
- Expose only read-oriented adapter methods.
- Add automated checks that detect accidental write API use.
- Do not include write examples in application code or operator documentation.
- Do not use logger RUN/STOP to control the PLC.
- Validate that all workflows and tests are read-only.

The repository command `uv run python -m tools.check_plc_read_only` scans Python source before PLC
adapters or hardware tests are added. It rejects known write/control API access, dynamic attempts
to select those APIs, and imports of `s7`, `snap7`, or `s7commplus` outside `src/s7_logger/plc/`.
This static control is defense in depth; dependency API review and manual safety review remain
required.

For stronger protection, configure PLC security and network architecture so the logger has the minimum access permitted by the particular PLC and protocol. Do not assume all S7-300/400 installations provide the same read-only access control.

## 4. Application authentication

V1 uses one local admin account.

- Initial login: username `admin`, password `admin`.
- Force a password change on first login before normal application use.
- Hash passwords using a modern password-hashing scheme (Argon2id preferred; use a maintained implementation).
- Use secure session cookies: HttpOnly, SameSite, and Secure when HTTPS is enabled.
- Implement login rate limiting or a temporary lockout policy.
- Avoid revealing whether a username exists in authentication error messages.
- Provide logout and session expiry.

Do not implement multi-user or role management in V1.

## 5. PLC credentials and secrets

- Store PLC credentials only where the actual selected protocol and PLC configuration require them.
- Encrypt stored credentials at rest using an application secret/key provided outside the database (environment variable or mounted secret).
- Do not commit keys or `.env` files.
- Do not store plaintext passwords in configuration JSON, logs, database backups, error traces, or browser storage.
- Never include passwords/session keys in API responses.
- Verify TLS certificate validation settings when using S7CommPlus TLS; do not disable certificate checks silently.
- Document the impact of losing the encryption key: encrypted credentials may become unrecoverable.

PLC passwords are persisted only as versioned AES-256-GCM envelopes. Each encryption uses a fresh
12-byte nonce and authenticates the owning connection UUID, preventing an envelope from being
moved to another connection without detection. The database value is shaped as
`v1:<key-id>:<nonce-base64>:<ciphertext-and-tag-base64>`; it never contains plaintext.

Application settings are loaded at startup from explicit configuration. The current database
secret must be supplied through `S7_LOGGER_DATABASE_PASSWORD` or one mounted regular file named by
`S7_LOGGER_DATABASE_PASSWORD_FILE`; these sources are mutually exclusive. There is no production
secret default. Missing, empty, short, common-placeholder, or unreadable values stop application
startup rather than allowing the service to start with an unsafe fallback. `SecretValue` and the
safe settings representation redact the value in `str`, `repr`, and metadata serialization.
The protected value is available only through the explicit trusted-consumer accessor.

This loading contract does not select a credential-at-rest encryption algorithm. That separate
decision is recorded as DEC-031. `S7_LOGGER_CREDENTIAL_MASTER_KEY` (or its `_FILE` counterpart)
must contain a base64-encoded random 32-byte value. Docker Compose maps a host secret file to
`/run/secrets/plc_credential_master_key`. Because Compose file secrets preserve host ownership,
set the file owner to the non-root container UID/GID 10001 and mode `0400` before starting the
services. Do not make the key world-readable to avoid the ownership restriction.

During key rotation, set the new key as the current secret and the old key as
`S7_LOGGER_CREDENTIAL_MASTER_KEY_PREVIOUS`/`_FILE`, then restart web and poller containers. The
poller decrypts old-key data and immediately stores a current-key envelope when that connection is
next loaded. After all configured credentials have been accessed and verified, remove the previous
key. Missing, malformed, unknown-key, or unauthenticated data fails closed; the application never
returns a password or uses ciphertext as a password.

## 6. Host time and NTP

- The Linux host is responsible for NTP.
- The application reads the host clock and must not attempt to modify it.
- No public internet connection is required to keep logging running.
- If host time synchronization status is displayed, distinguish unavailable status from a known unsynchronized state.

## 7. Docker and secrets

- Use non-root containers where practical.
- Pin image tags; avoid `latest` in production deployment.
- Mount persistent database storage explicitly.
- Mount secrets read-only.
- Do not bake credentials into Docker images.
- Expose only the required web port.
- Keep database ports internal to the Compose network unless there is a documented operational need.
- Include health checks and restart policies, but do not let an automatic restart hide a persistent fault.

## 8. Logging and auditability

- Use structured application logs.
- Record connection failures, recovery, session start/stop, configuration changes, and storage faults.
- Do not log passwords, API session identifiers, decrypted secrets, or private key material.
- Record enough context to troubleshoot protocol failures: PLC identifier, driver, CPU/firmware information when known, operation type (read), and safe error code/message.

## 9. Backup and restore

User-facing backup/export is out of V1 scope. Nevertheless, deployment documentation must explain that the database volume and secret key need an operator-managed backup strategy. A database backup without the credential-encryption key may not restore PLC connectivity.
