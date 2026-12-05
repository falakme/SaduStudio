# Sadu Studio

A synthetic, bilingual demo for designing and commissioning textiles inspired by Al Sadu in Liwa. Flask serves the HTML interface and JSON endpoints. SQLite runs in the same container and persists to the `studio-data` volume. The app bundles its fonts and includes three synthetic weaver profiles.

## Run

From this directory with Docker and Compose installed:

```sh
docker compose up --build -d --wait
```

Open [http://localhost:3000](http://localhost:3000). Use `SADU_PORT=3001 docker compose up -d` to bind a different host port. When deploying behind an HTTPS proxy, set `SADU_PUBLIC_ORIGIN` to the site origin so QR codes use that address.

On a fresh database, set the password for `admin@falak.me` with `docker compose exec studio flask --app app set-operations-password`. Then sign in with that address to open Operations. If that email already has an account, the upgrade preserves its password and grants Operations access.

`docker compose down` stops the app and keeps the data. To test with a fresh database while keeping existing data, run `SADU_PORT=3001 docker compose -p sadu-test up -d --wait` after the first build. Stop that project with `docker compose -p sadu-test down`.

## Demo walkthrough

Create a customer account and a weaver account in separate browser profiles. Use the administrator account for support and exception management.

1. Open **Shop**, choose a textile, and customize the pattern, yarns or woven name. Send a request without selecting delivery or entering payment details.
2. Open **My work** as the assigned weaver. Check the preview and making requirements, message the customer if needed, and accept.
3. Open **My orders** as the customer. Choose UAE delivery or local pickup at checkout, confirm the price, and complete the simulated payment.
4. Open the weaving guide, start work, and upload a test photograph with the finishing checks. Record the demo shipment or arrange pickup.
5. Confirm receipt as the customer. Open the textile passport and check the order-level credit in the weaver’s earnings.

## Demo boundaries

Buyers see their own orders. Registered weavers see their assigned requests and work. Resume links give anyone holding the link access to a copy of the saved revision.

Payments, making, fulfilment and maker payouts are simulated. International shipping is quote-only. Email verification, verified identity, shipment integrations and real practitioner approvals are outside this build. Product dimensions, prices and production windows are demo estimates. The textile contours and woven lettering are visual proofs for maker review. Interface labels support Arabic and English with RTL layout. Some server messages and audit notes are in English.

A TLS-inspecting build environment may require its CA bundle during the dependency install. Pass it as a BuildKit secret:

```sh
docker build --secret id=cloud_ca,src=/etc/ssl/certs/ca-certificates.crt -t sadu-studio:local .
docker compose up -d --no-build --wait
```

## Release and submission

- [Marketplace lifecycle, privacy and migration](docs/MARKETPLACE.md)
- [Deployment, backup and rollback](docs/RELEASE.md)
- [Tatweer pitch, demo script and remote test protocol](docs/SUBMISSION.md)
- [Cultural source register and practitioner review requirements](CULTURAL-SOURCES.md)
- [Visual direction and references](docs/VISUAL-DIRECTION.md)
- [Front-end component and license decisions](docs/COMPONENTS.md)
