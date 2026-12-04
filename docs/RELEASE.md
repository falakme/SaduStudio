# Demo release operations

Use Python 3.12 and Docker Compose v2. From the repository root, run `docker compose up -d --build --wait` and open port 3000. Docker runs Gunicorn as the unprivileged `sadu` user. The Compose project owns the SQLite volume and persisted session key.

For source development with a separate database:

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
SADU_DATA_DIR="$(mktemp -d)" .venv/bin/gunicorn --no-control-socket --bind 127.0.0.1:3001 app:app
```

## Verification

Run the backend tests with an isolated temporary SQLite database and then run the browser suite against a fresh Compose project:

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m pip install playwright==1.62.0
.venv/bin/python -m playwright install chromium
docker compose -p sadu-check up -d --build --wait
export SADU_OPERATIONS_PASSWORD="$(openssl rand -hex 24)"
docker compose -p sadu-check exec -T -e "SADU_OPERATIONS_PASSWORD=$SADU_OPERATIONS_PASSWORD" studio flask --app app set-operations-password
.venv/bin/python qa/e2e.py
.venv/bin/python qa/viewports.py
docker compose -p sadu-check down
```

The CI workflow runs these checks and verifies that the container reports its source revision through `/health`.

## HTTPS demo deployment

Set `SADU_PUBLIC_ORIGIN` to the external HTTPS origin, with no path. Point the TLS reverse proxy at port 3000 and bind Compose to localhost when the proxy runs on the same host. Forward the original Host, terminate TLS, and redirect HTTP to HTTPS at the proxy. Never expose the plaintext backend on a public port. The application uses the configured origin for QR URLs.

```sh
SADU_RELEASE="$(git rev-parse HEAD)" SADU_IMAGE=sadu-studio:demo-rc docker compose build
SADU_BIND=127.0.0.1 SADU_IMAGE=sadu-studio:demo-rc \
  SADU_PUBLIC_ORIGIN=https://demo.example.com docker compose up -d --no-build --wait
curl -fsS https://demo.example.com/health
```

For a TLS-inspecting build environment, use the Cloud CA bundle through the BuildKit secret documented in the README. Keep it out of the image.

## Backup

Keep the same Compose project name throughout. Pause the app before copying its SQLite files and session key. Store the backup as sensitive data with restricted permissions.

```sh
umask 077
docker compose stop studio
docker compose run --rm --no-deps -T studio tar -C /app/data -czf - . > sadu-data.tgz
tar -tzf sadu-data.tgz
docker compose start studio
```

## Restore and rollback

Preserve the current volume by using a new Compose project. Restore into the fresh volume using a trusted archive only. When reverting a schema change, pair the previous image with its pre-upgrade backup.

```sh
export SADU_IMAGE=sadu-studio:previous-release
docker compose -p sadu-rollback run --rm --no-deps -T studio tar -C /app/data -xzf - < sadu-data.tgz
SADU_BIND=127.0.0.1 SADU_PORT=3001 docker compose -p sadu-rollback up -d --no-build --wait
curl -fsS http://127.0.0.1:3001/health
```

Verify the recovered application and switch the reverse proxy upstream to port 3001. Retain the original volume until recovery is signed off. Avoid `docker compose down --volumes` on retained demo data.

## Demo trust boundaries

- A signed browser session owns the demo workspace. Buyer, maker and operator switches act within that workspace. A fresh browser context starts a separate demo.
- A saved design link grants a read-only copy of one revision. Treat resume links as bearer credentials.
- A public record link exposes a redacted demonstration record. Keep personalized text, customer data and private notes out of product records.
- The public demo accepts synthetic inputs only. Roles represent simulated actors, and payments, payouts and shipping are simulated.
- Before commercial operation, implement real identity and authorization, privacy and retention controls, payment settlement, external load and security review, and practitioner-approved production and consent workflows.

The Cloud preview is owner-authenticated. For an anonymous demo deployment, configure request-rate and storage quotas at the hosting layer and confirm the local retention policy. Use a separate demo data volume and demo hostname.
