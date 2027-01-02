
```
curl -L -O https://github.com/dixi83/PLC-Hiccup-Logger/releases/download/v0.1.0-pre.1/plc-hiccup-logger-v0.1.0-pre.1-deployment.zip
curl -L -O https://github.com/dixi83/PLC-Hiccup-Logger/releases/download/v0.1.0-pre.1/plc-hiccup-logger-v0.1.0-pre.1-deployment.zip.sha256

sha256sum -c plc-hiccup-logger-v0.1.0-pre.1-deployment.zip.sha256
unzip plc-hiccup-logger-v0.1.0-pre.1-deployment.zip
cd plc-hiccup-logger-v0.1.0-pre.1-deployment

cp .env.example .env
chmod 600 .env
DB_PASSWORD="$(openssl rand -base64 32)"
sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${DB_PASSWORD}|" .env
unset DB_PASSWORD
grep -q '^POSTGRES_PASSWORD=.\{12,\}$' .env

mkdir -p secrets
umask 077
head -c 32 /dev/urandom | base64 > secrets/plc-credential-master-key
sudo chown 10001:10001 secrets/plc-credential-master-key
sudo chmod 400 secrets/plc-credential-master-key

docker compose -f compose.release.yaml pull
docker compose -f compose.release.yaml config --quiet
docker compose -f compose.release.yaml up --detach db
until docker compose -f compose.release.yaml exec -T db \
  sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'; do sleep 2; done

docker compose -f compose.release.yaml run --rm web alembic upgrade head
docker compose -f compose.release.yaml up --detach web poller
curl --fail http://127.0.0.1:8000/health
```

Als de eerste start al met een te kort wachtwoord is uitgevoerd, corrigeer eerst `.env` met een
wachtwoord van minimaal 12 tekens en maak alleen voor deze nog lege testinstallatie het
databasevolume opnieuw:

```bash
docker compose -f compose.release.yaml down --volumes
```

Voer daarna het `up`-, migratie- en healthcheckblok opnieuw uit. Deze reset verwijdert de lokale
PostgreSQL-data.