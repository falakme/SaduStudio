# Commissioning and workspace review

These screenshots use isolated accounts and synthetic orders. The homepage
retains the existing art direction. Workspace titles use DM Sans or Noto Sans
Arabic. At 700 CSS pixels and below the same navigation landmark moves to
the bottom on application pages. The homepage retains its navigation in the header and is the only page with a footer. The Studio action bar shares the safe-area offset with navigation.

Studio | Orders | Messages | Updates
--- | --- | --- | ---
![Studio](studio-en-390.webp) | ![Orders](orders-en-390.webp) | ![Messages](messages-en-390.webp) | ![Updates](updates-en-390.webp)

Arabic Studio | Saved revisions | Weaver queue | Operations
--- | --- | --- | ---
![Studio](studio-ar-390.webp) | ![Designs](designs-ar-390.webp) | ![Work](maker-ar-390.webp) | ![Operations](operator-ar-390.webp)

## From design to public record

Homepage | Order details | Order yarns and bands | Public passport
--- | --- | --- | ---
![Home](home-en-390.webp) | ![Order](order-ar-390.webp) | ![Design details](order-bands-en-390.webp) | ![Passport](passport-en-390.webp)

![Studio](studio-en-1440.webp)

The public record omits private lettering and only shows the maker when
attribution was authorized. The [band sequence](passport-bands-ar-390.webp) is rendered as it opens.
Copy and native sharing use the public URL without query parameters.
Withdrawing a passport removes its design and disables QR generation.
Existing printed codes still open the withdrawal notice.

## Rendering

Run `sh tools/thumbnail-assets.sh` with ImageMagick after changing projection
artwork. It builds 384px WebP sources and nearest-neighbor PNG coordinate maps.
The browser shares the Studio projection logic and fetches nearby product
sources concurrently. Failed compact loads fall back to the original pair.
For flat products the renderer derives alpha coverage from the same map,
preserving fringe edges by local contrast. The dress uses its original alpha
channel and portraits retain the model and surroundings.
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

Pay | Making
--- | ---
![One-step checkout](uae-pay.webp) | ![Ready to weave](uae-making.webp)

## Marketplace discovery

[Desktop Shop](shop-en-1440.webp) · [Arabic mobile Shop](shop-ar-390.webp) · [Draft and saved design controls](library-ar-390.webp) · [Quote and Timeline](timeline.webp) · [Arabic passport](passport-ar-390.webp)

The Shop presents the collection in a rotating gallery with pause, keyboard and swipe controls. The homepage keeps its editorial grid. The Studio opens a single product and links back to the collection. The Timeline uses stored events and the original submission timestamp. Selecting Pay approves the quote for production without a charge. Only a recorded receipt can appear as a payment event.

## Continuous Studio

Customers scroll through colours, pattern and optional lettering with the same preview in view. Review checks the selections in sequence and opens the summary and delivery form below them. Only the final button requests a commission.

The small tag allows 16 characters and the full band allows 32. Arabic vowel marks do not consume letter positions. A separate width check protects the available weaving area. Drafts retain unfinished text. Existing orders and their lettering are unchanged.

[Automatic close-up](focus-390.webp) · [Lettering validation](lettering-validation.webp) · [Hood close-up](hood-detail.webp)

Dress trim follows the arc length of the hood in the product image. If replacing that photograph, recalibrate the curve in fitHood as well as the dress warp asset.

The desktop [pattern controls](studio-pattern.webp) use viewport-relative spacing. Entering and leaving [lettering](studio-placement.webp) aligns the old and new render using their source crop centres and scales. Reduced motion uses the final crop directly. The shared frame radius adds the inset to the control radius. Nested controls include the border when measuring their inset.
