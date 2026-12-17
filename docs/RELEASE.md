# Release operations

Use Python 3.12 and Docker Compose v2. From the repository root, run `docker compose up -d --build --wait` and open port 3000. Docker runs Gunicorn as the unprivileged `sadu` user. The Compose project owns the SQLite volume and persisted session key.

For source development with a separate database:

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
SADU_DATA_DIR="$(mktemp -d)" .venv/bin/gunicorn --config gunicorn.conf.py --worker-class gevent --no-control-socket --bind 127.0.0.1:3001 app:app
```

Keep the [matching scheduler](MATCHING.md) enabled in Gunicorn. Verify the next scheduled pass after startup. The schema 9 upgrade adds matching and external receipt tables idempotently. Preserve a fresh database backup before changing versions.

## Verification

Run the backend tests with an isolated temporary SQLite database and then run the browser suite against a fresh Compose project:

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m pip install playwright==1.62.0
.venv/bin/python -m playwright install chromium
export COMPOSE_PROJECT_NAME="sadu-check-$(date +%s)" SADU_PORT=3118 SADU_BIND=127.0.0.1
export SADU_IMAGE="sadu-studio:$COMPOSE_PROJECT_NAME" SADU_BASE_URL=http://127.0.0.1:3118
unset OPENAI_API_KEY
docker compose up -d --build --wait
export SADU_OPERATIONS_PASSWORD="$(openssl rand -hex 24)"
docker compose exec -T -e SADU_OPERATIONS_PASSWORD studio flask --app app set-operations-password
.venv/bin/python qa/lifecycle_e2e.py --route uae --matrix
.venv/bin/python qa/lifecycle_e2e.py --route pickup
.venv/bin/python qa/viewports.py --base-url "$SADU_BASE_URL"
.venv/bin/python qa/studio_v2.py
.venv/bin/python qa/journey.py
.venv/bin/python qa/textile_rows.py
.venv/bin/python qa/address_book.py
.venv/bin/python qa/performance.py
.venv/bin/python qa/revisions.py
.venv/bin/python qa/product_media.py
.venv/bin/python qa/e2e.py
docker compose down
unset COMPOSE_PROJECT_NAME SADU_IMAGE SADU_BASE_URL SADU_PORT SADU_BIND SADU_OPERATIONS_PASSWORD
```

Use a separate shell for QA. Set CHROMIUM_PATH to a local Chromium with H.264 and AAC support for playback checks. CI runs the core marketplace and layout tests and checks the source revision through `/health`. The optional matrix captures both languages during the workflow. The supplemental e2e.py suite runs account checks against the disposable Compose project and starts a separate temporary local server for historical quotation, rework and withdrawal fixtures.

## V2 rollout

After release approval, record the current image digest, Compose project and volume name. Take the backup below before changing the service. Build with an immutable tag based on the approved commit. Keep the existing project name, environment and SQLite volume. On first start SQLite migrates to schema 9. Back up schema 8 before rollout. Verify health, loading the collection in both languages, sign-in, an existing saved revision and an existing public record. Test writes only on the disposable project. The schema 8 image rejects a schema 9 volume. For rollback, restore the pre-upgrade backup into a separate volume using the previous image as described below. Preserve and reconcile post-upgrade writes before switching traffic.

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

- Guest workspaces use signed sessions. Registered accounts restore their workspace on login. Only Operations can switch roles.
- A saved design link grants a read-only copy of one revision. Treat resume links as bearer credentials.
- A public record link exposes a redacted demonstration record. Keep personalized text, customer data and private notes out of product records.
- The customer accepts the quote without being charged. Record external settlement in Operations only after independent verification. No gateway or payout transfer is connected. Dispatch and receipt are user-entered records.
- Before commercial operation, review identity verification and permissions, privacy and retention controls, payment settlement, external load and security review, and practitioner-approved production and consent workflows.

The Cloud preview is owner-authenticated. For an anonymous demo deployment, configure request-rate and storage quotas at the hosting layer and confirm the local retention policy. Use a separate demo data volume and demo hostname.
