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

Use **Sign in** to continue with your email and password. Choose **Buyer** or **Weaver** for a new account. Buyers design and commission textiles, and weavers manage availability and assigned work in **Weaver desk**. `admin@falak.me` manages the studio-wide queue in **Operations**. SQLite stores the account type, account data, drafts, and commission history.

1. Watch or skip the opening on the home page, then choose **Make your own** to enter Studio or **Learn about Al Sadu** to read about the craft. In Studio, choose a bookmark, scarf, dress or pillow, then change yarn colors and bands. The optional Arabic or Latin name renders directly in the fabric preview.
2. **Save design** returns a bearer link for the exact revision. Anyone with the link can open a copy. **Request a quote** submits the design and a fulfilment route. In **Operations**, select the commission, review the woven name if one is present, then approve and allocate.
3. Sign in as the assigned weaver and accept in **Weaver desk**. The eligible weaver with the lowest committed-hours ratio receives the offer. At most one offer is active. For a single-account demo, submit the commission while signed in as the Operations admin and use the seeded weaver profiles in **Weaver desk**.
4. In **Operations**, issue a quote. Then return to **Studio → My commissions** and approve that exact quote.
5. Back in **Weaver desk**, open the revision-locked work sheet, start weaving and submit for quality review.
6. In **Operations**, pass the simulated inspection. Open the public QR record, then mark the commission dispatched and delivered. The record shows the weaver’s display name only if they opted in. Operations can revoke the record.

## Demo boundaries

The Operations admin can switch to Studio and the seeded weaver profiles for the single-account demo. Buyers see their own commissions, and registered weavers see their assigned offers and work. Resume links give anyone holding the link access to a copy of the saved revision.

Payments, making, fulfilment and maker payouts are simulated. International shipping is quote-only. Email verification, verified identity, shipment integrations and real practitioner approvals are outside this build. Product dimensions, prices and production windows are demo estimates. The textile contours and woven lettering are visual proofs for maker review. Interface labels support Arabic and English with RTL layout. Some server messages and audit notes are in English.

A TLS-inspecting build environment may require its CA bundle during the dependency install. Pass it as a BuildKit secret:

```sh
docker build --secret id=cloud_ca,src=/etc/ssl/certs/ca-certificates.crt -t sadu-studio:local .
docker compose up -d --no-build --wait
```

## Release and submission

- [Deployment, backup and rollback](docs/RELEASE.md)
- [Tatweer pitch, demo script and remote test protocol](docs/SUBMISSION.md)
- [Cultural source register and practitioner review requirements](CULTURAL-SOURCES.md)
- [Visual direction and references](docs/VISUAL-DIRECTION.md)
- [Front-end component and license decisions](docs/COMPONENTS.md)
