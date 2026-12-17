# Commissioning and workspace review

These screenshots use isolated accounts and synthetic orders. The homepage
retains the existing art direction. Workspace titles use DM Sans or Noto Sans
Arabic. At 700 CSS pixels and below the same navigation landmark moves to
the bottom. The Studio action bar shares its safe-area offset.

Studio | Orders | Messages | Updates
--- | --- | --- | ---
![Studio](product-en-390.webp) | ![Orders](orders-en-390.webp) | ![Messages](messages-en-390.webp) | ![Updates](updates-en-390.webp)

Arabic Studio | Saved revisions | Weaver queue | Operations
--- | --- | --- | ---
![Studio](product-ar-390.webp) | ![Designs](designs-ar-390.webp) | ![Work](maker-ar-390.webp) | ![Operations](operator-ar-390.webp)

## Rendering

Run `sh tools/thumbnail-assets.sh` with ImageMagick after changing projection
artwork. It builds 384px WebP sources and nearest-neighbor PNG coordinate maps.
The browser shares the Studio projection logic and fetches nearby product
sources concurrently. Failed compact loads fall back to the original pair.
Only public assets are cached across visits. Recipe JSON comes from authorized
rows and locked revisions. Public records still omit private personalization.

Run `python qa/textile_rows.py` with Playwright Chromium. The matrix covers
390px and 1440px English and Arabic, including visible canvas and title checks.
A separate touch context at 3× density checks the pixels after a warm reload,
holds the first product offline, then rejects one and both map sizes.
The local four-product run transferred 110,095 bytes of thumbnail resources on
a cold visit and zero on the warm visit. These measurements exclude page
scripts, fonts and styles.

![Desktop review](en-1440-review.webp)
![Arabic work queue](maker-ar-1440.webp)
![Arabic passport](passport-ar-1440.webp)

## Addresses and payment

The country chooser uses all 249 ISO entries. Delivery depends on the configured
subset of supported address rules. Phone regions come from phonenumberslite.
Both the accepted shipping cost and destination are stored against the order.
For operational requirements see [matching](../MATCHING.md),
[marketplace](../MARKETPLACE.md) and [release](../RELEASE.md).

UAE | Canada
--- | ---
![UAE](uae-ar-390-detail.webp) | ![Canada](international-ca-390-detail.webp)

![Customer payment pending](uae-payment-pending.webp)
![Operations receipt review](uae-receipt-review.webp)
