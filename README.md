# Sadu Studio

[Current screenshots](docs/production/README.md) · [Automatic matching](docs/MATCHING.md) · [Earlier commission journey](docs/COMMISSION-JOURNEY.md) · [Visual system](docs/VISUAL-DIRECTION.md) · [V2 screenshot review](docs/V2-QA.md) · [Release and rollback](docs/RELEASE.md)

A bilingual marketplace concept for designing and commissioning textiles inspired by Al Sadu in Liwa. Flask serves the HTML interface and JSON endpoints. SQLite runs in the same container and persists to the `studio-data` volume. The app bundles its fonts and retains historical fixture data separately from registered weaver matching.

## Run

From this directory with Docker and Compose installed:

```sh
docker compose up --build -d --wait
```

Open [http://localhost:3000](http://localhost:3000). Use `SADU_PORT=3001 docker compose up -d` to bind a different host port. When deploying behind an HTTPS proxy, set `SADU_PUBLIC_ORIGIN` to the site origin so QR codes use that address.

On a fresh database, set the password for `admin@falak.me` with `docker compose exec studio flask --app app set-operations-password`. Then sign in with that address to open Operations. If that email already has an account, the upgrade preserves its password and grants Operations access.

`docker compose down` stops the app and keeps the data. To test with a fresh database while keeping existing data, run `SADU_PORT=3001 docker compose -p sadu-test up -d --wait` after the first build. Stop that project with `docker compose -p sadu-test down`.

## Weaver photo inspection

Set `OPENAI_API_KEY` in the server's runtime environment and restart the app. For Compose, put the variable in the local, ignored `.env` file and run `docker compose up --build -d --wait`. For Coolify, use a runtime secret. Keep the key out of client code and build arguments.

With a configured API key, a weaver can request an English and Arabic comparison via the OpenAI Responses API or choose manual checks only. The default is `gpt-4.1-mini`. Set `SADU_INSPECTION_MODEL` to override it with a vision-capable model supporting structured output. The request uses `store: false` and includes the resized photo, the order's locked design specification (including any personalised text), and a rendered design reference when the browser can generate one. Account and delivery fields are excluded. The upload page explains this before the weaver saves the photo.

Only the assigned weaver sees the report. The latest report is stored with the order in SQLite. Replacing the photo invalidates earlier findings. Suggestions never change the order, certify authenticity or replace the weaver's finishing checks.

Each worker runs up to three comparisons in the background. If the key is missing, the service is busy or the request fails, the photo remains saved and manual checks stay available. A pending check expires on screen after a minute. Use Retry while weaving to request a new check.

## Commission walkthrough

Create a customer account and a weaver account in separate browser profiles. Use the administrator account for support and exception management.

1. Open **Shop**, choose a textile, and customize the pattern, yarns or woven name. Continue through Materials, Pattern and Lettering. Add text or select no personalization. Review the design and choose a delivery preference or Liwa pickup before sending the request. No payment is taken.
2. Open **My work** as an eligible weaver. Check the preview and making requirements, then accept to claim the order and open messaging.
3. Open **My orders** and select **Pay**. The current quote is locked and the order moves directly to Making. No money is collected.
4. Open the weaving guide, start work, and upload a photograph of the finished piece with the finishing checks. Record the carrier and tracking reference after dispatch or mark the piece ready for pickup.
5. Confirm receipt as the customer. Open the textile passport and check the order-level credit in the weaver’s earnings.

## Integration boundaries

Buyers see their own orders. Registered weavers see their assigned requests and work. Resume links give anyone holding the link access to a copy of the saved revision.

The studio records external payment confirmations and earnings credits. There is no online payment gateway or bank transfer service. Fulfilment is manually recorded. International shipping uses configurable regional rates. Email verification, verified identity, shipment integrations and real practitioner approvals are outside this build. Product dimensions, prices and production windows are demo estimates. The textile contours and woven lettering are visual proofs for maker review. Interface labels support Arabic and English with RTL layout. Some server messages and audit notes are in English.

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

## Storefront and search

The public collection at /shop and /ar/shop shares the homepage studies. Each piece opens its own Studio. The Studio link resumes the latest product draft, while choosing a piece opens that product’s own draft. My orders separates autosaves from saved revisions. Removing a commissioned design retires its share link and keeps its production record and order Timeline intact.

Set SADU_PUBLIC_ORIGIN to the canonical HTTPS origin before release. Check /robots.txt and /sitemap.xml through the public proxy. The sitemap lists only the homepage and Shop in English and Arabic. Private and session-specific pages, including the Studio, and unlisted passports carry noindex. Product list markup describes the pieces without treating estimates as binding offers.

After publication, the domain owner can verify the domain in Google Search Console using DNS, submit sitemap.xml, and use URL Inspection on all four public URLs. Check the live rendered HTML and selected canonical. Structured data can be checked in Schema Markup Validator. The list has no offers, ratings or reviews and does not target a Google shopping rich result.

The database initializer adds retired_designs if absent. Back up SQLite and uploads before release. Keep the table on rollback. Older code predating retirement may list commissioned designs again, so keep the retirement filter when rolling back unrelated UI changes.
