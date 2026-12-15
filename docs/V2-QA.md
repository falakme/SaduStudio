# V2 browser review

The baseline was captured from revision `834920b` on the same cloud computer before implementation. Both sets use Chromium with isolated demo data. Screenshots are compressed for review. IDs, order counts and dates can differ. Fixed mobile navigation can appear mid-page in a full-page capture.

| Screen | Before | V2 |
|---|---|---|
| Homepage and collection | [Before](review/home-en-before.webp) | [After](review/home-en.webp) |
| Studio · desktop | [Before](review/studio-en-1440-before.webp) | [After](review/studio-en-1440.webp) |
| Studio · Arabic phone | [Before](review/studio-ar-390-before.webp) | [After](review/studio-ar-390.webp) |
| Commission review | [Before](review/request-before.webp) | [After](review/request.webp) |
| Review · Arabic phone | [Before](review/mobile-review-ar-before.webp) | [After](review/mobile-review-ar.webp) |
| Customer progress | [Before](review/paid-before.webp) | [After](review/paid.webp) |
| Receipt · Arabic | [Before](review/complete-ar-before.webp) | [After](review/complete-ar.webp) |
| Weaver queue · Arabic phone | [Before](review/maker-ar-390-before.webp) | [After](review/maker-ar-390.webp) |
| Weaver offer | [Before](review/offer-mobile-before.webp) | [After](review/offer-mobile.webp) |
| Conversation | [Before](review/message-before.webp) | [After](review/message.webp) |
| Public passport | [Before](review/passport-before.webp) | [After](review/passport.webp) |
| Operations · Arabic phone | [Before](review/operator-ar-390-before.webp) | [After](review/operator-ar-390.webp) |

## More views

[Arabic storefront](review/shop-ar.webp) · [Tablet storefront](review/shop-tablet.webp) · [Sign in](review/login.webp) · [Orders](review/orders-ar-390.webp) · [Arabic conversation](review/message-reply-ar-768.webp) · [Simulated payment retry](review/payment-retry-en-390.webp) · [Quotation approval](review/approval.webp) · [Arabic worksheet](review/worksheet-ar-768.webp) · [Weaver workspace](review/weaver.webp) · [Weaving guide](review/guide.webp) · [Photo upload](review/upload-ar-390.webp) · [Inspection](review/inspection-en-1440.webp) · [Weaver earnings](review/earnings-en-390.webp)

The inspection capture uses the generated bookmark illustration as a synthetic test upload. It exercises manual completion without a live model. No AI findings are inferred from it.

## Checks

- Unit and integration tests cover authorization, CSRF, customer isolation, stale revisions, allocation races, payment retries, private inspection, earnings, public record withdrawal and indexing headers.
- The browser marketplace journeys include buyer and weaver registration, messaging, sample upload, inspection zoom, manual checks, handover, delivery or pickup, receipt, earnings and the public record. The UAE run captured 16 persistent states at 390, 768 and 1440 pixels in English and Arabic. The Studio and storefront suites also check narrow phones, landscape and larger desktop widths.
- A second browser journey checks decline, requested changes, resubmission and original revision links. The legacy fixture tests re-quotation, rejection of stale approval, rework and revocation in a temporary database.
- An external axe-core 4.10.3 scan ran WCAG A/AA rules through 2.1 on 11 representative routes in each language at desktop width. The scan does not certify accessibility. Visual and keyboard checks cover the product picker, review, dialog, zoom, offline fallback and selected focus states.
- In a cold local Chromium load at 390 and 1440px, recorded subresource transfers were about 1.1 and 1.3 MiB and layout shift was under 0.001. The film and renderer were absent from both initial request lists. These are local observations, not production field metrics.
- The public site could not be fetched through the network proxy. Live AI inference, physical-device keyboard behavior, production traffic and Safari were not verified. See [release operations](RELEASE.md) to reproduce the local tests.
