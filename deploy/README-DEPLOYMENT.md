# PLC-Hiccup-Logger deployment

This package runs the pre-release using a published GHCR image. It does not contain application
source code and does not require Python, a compiler, or repository cloning.

## Requirements

- A supported 64-bit Linux host
- Docker Engine with the Docker Compose plugin (`docker compose`)
- Network access to GHCR while pulling the image and to configured PLC endpoints
- `sudo` permission for the container UID ownership step

The first release image is `ghcr.io/dixi83/plc-hiccup-logger:0.1.0-pre.1`.
Do not expose PostgreSQL. The release Compose file publishes only the web port.

## 1. Install Docker

Install Docker Engine and the Compose plugin using Docker's instructions for the target Linux
distribution. Verify:

```bash
docker version
docker compose version
```

Do not install Python or build tools for this deployment.

## 2. Download and unpack

Download `plc-hiccup-logger-v0.1.0-pre.1-deployment.zip` from the GitHub Release, verify that its
SHA-256 matches the release asset, and unpack it:

```bash
sha256sum plc-hiccup-logger-v0.1.0-pre.1-deployment.zip
unzip plc-hiccup-logger-v0.1.0-pre.1-deployment.zip
cd plc-hiccup-logger-v0.1.0-pre.1-deployment
```

## 3. Create local configuration

```bash
cp .env.example .env
chmod 600 .env
```

Generate a strong database password and replace the blank `POSTGRES_PASSWORD` in `.env`. The
password must contain at least 12 characters and must not start with a common placeholder such as
`admin`, `changeme`, `password`, `replace-`, or `secret`.

```bash
DB_PASSWORD="$(openssl rand -base64 32)"
sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${DB_PASSWORD}|" .env
unset DB_PASSWORD
grep -q '^POSTGRES_PASSWORD=.\{12,\}$' .env
```

If `sed` is unavailable, edit `.env` with your preferred editor. Keep `.env` local and do not
commit or upload it.

Validate the release configuration before starting services:

```bash
docker compose -f compose.release.yaml config --quiet
```

## 4. Create the credential master key

The key encrypts PLC credentials at rest. A database backup without this key cannot recover
encrypted PLC passwords.

```bash
mkdir -p secrets
umask 077
head -c 32 /dev/urandom | base64 > secrets/plc-credential-master-key
sudo chown 10001:10001 secrets/plc-credential-master-key
sudo chmod 400 secrets/plc-credential-master-key
```

The web and poller containers run as UID/GID 10001. Never make the key world-readable.

## 5. Pull, migrate, and start

The published image is public and can be pulled anonymously; no GitHub account or PAT is required.

```bash
docker compose -f compose.release.yaml pull
docker compose -f compose.release.yaml up --detach db
until docker compose -f compose.release.yaml exec -T db \
  sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'; do
  sleep 2
done
docker compose -f compose.release.yaml run --rm web alembic upgrade head
docker compose -f compose.release.yaml up --detach web poller
```

The versioned migration is deliberately explicit and is not run as an untracked side effect.

If a first-start attempt already initialized PostgreSQL with a password that the application
rejected, correct `.env` and recreate the still-empty test database volume before retrying:

```bash
docker compose -f compose.release.yaml down --volumes
```

This command deletes the local PostgreSQL volume and must only be used for a failed fresh
installation or after taking a deliberate backup.

## 6. Verify health

```bash
docker compose -f compose.release.yaml ps
curl --fail http://127.0.0.1:8000/health
docker compose -f compose.release.yaml logs web poller
```

The `db`, `web`, and `poller` services should be running and healthy. The database port is not
published. If a service is unhealthy, inspect its logs before restarting it.

## 7. Sign in and change the initial password

Open:

```text
http://127.0.0.1:8000/
```

For a remote host, use `http://HOSTNAME_OR_IP:8000/` only on the protected internal network. Sign in
with the initial credentials `admin` / `admin` and complete the forced password change before
normal configuration.

## 8. Stop or restart

```bash
docker compose -f compose.release.yaml stop
docker compose -f compose.release.yaml start
```

The database volume persists. A restart recovers the logger to STOP and leaves historical sessions
available. RUN controls only the logger; it never starts, stops, resets, downloads to, or otherwise
changes a PLC.

## PLC and network limitations

- S7-300: classic S7 read-only through `python-snap7`; not separately hardware-tested.
- S7-400: classic S7 read-only; tested on an exact CPU 412 configuration.
- S7-1200: S7CommPlus symbolic access only; not separately hardware-tested.
- S7-1500: S7CommPlus symbolic access only; tested on an exact CPU 1515F-2 PN configuration.
- S7CommPlus never falls back to PUT/GET or classic S7.
- Compatibility depends on CPU, firmware, protection, protocol version, TLS, and authentication.
- Run the host on a segmented internal OT network. Software read-only enforcement does not replace
  PLC-side permissions and network controls.

This is a pre-release, not a production-approved general compatibility guarantee. Review the
release notes, `LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md`, the SBOM, and the license information
before deployment. PLC-Hiccup-Logger is Source Available – Apache 2.0 with Commons Clause 1.0.
Back up both the PostgreSQL volume and the credential master key under operator-managed policy.
