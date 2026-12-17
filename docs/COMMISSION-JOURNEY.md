> Historical screenshots from the earlier release. See [current checkout and review](REFINEMENT.md).

**Archive.** See [Marketplace workflows](MARKETPLACE.md) for the current payment and fulfilment process.

# Commission journey

[Collection](journey/collection-en-1440.webp) · [Mobile band controls](journey/editor-bands-mobile.webp) · [Release and rollback](RELEASE.md)

The Studio accepts default materials and bands. Customers explicitly choose whether to add lettering. The estimate and making window stay beside the next action. Only the review dialog accepts requests. Editing a choice returns to the corresponding stage.

## Studio in Chromium

| Materials | Pattern | Lettering | Final review |
| --- | --- | --- | --- |
| ![Desktop yarns](journey/en-1440-materials.webp) | ![Desktop bands](journey/en-1440-pattern.webp) | ![Desktop skip](journey/en-1440-lettering.webp) | ![Desktop summary](journey/en-1440-review.webp) |
| ![Arabic yarns](journey/ar-390-materials.webp) | ![Arabic bands](journey/ar-390-pattern.webp) | ![Arabic skip](journey/ar-390-lettering.webp) | ![Arabic summary](journey/ar-390-review.webp) |

## What happens after review

1. The customer selects a preliminary fulfilment route and supplies an address for delivery. [The submitted request](journey/assigned-en-1440.webp) enters matching. No payment occurs.
2. A weaver checks [available work](journey/work-en-1440.webp) and [the offer](journey/offer-mobile-en-1440.webp). [Messages](journey/message-en-1440.webp) and [replies](journey/message-reply-en-1440.webp) keep the conversation separate from price decisions.
3. After acceptance the customer can change fulfilment at checkout. A changed fee requires confirmation of the updated amount. [A failed simulated payment](journey/payment-retry-en-1440.webp) can be retried. [Successful checkout](journey/paid-en-1440.webp) unlocks production.
4. The weaver follows the [locked worksheet](journey/worksheet-en-1440.webp), [records progress](journey/weaving-mobile-en-1440.webp), [uploads a photo](journey/upload-en-1440.webp) and [checks the finish](journey/inspection-en-1440.webp). Automated advice is optional. These test runs used manual checks.
5. The weaver records [delivery](journey/ready-mobile-en-1440.webp) or [local pickup](journey/pickup-ready-mobile.webp). Receipt leads to a [completed commission](journey/complete-en-1440.webp), [order history](journey/orders-en-1440.webp), [weaver credit](journey/earnings-en-1440.webp) and a [public demo passport](journey/passport-en-1440.webp).

## State and compatibility

- An order revision or saved design determines the product. Resume links open an independent copy of the exact revision. Explicit product links use only that product's draft. A bare Studio URL can restore the most recent draft.
- Autosave preserves work in progress. Save design creates a shareable revision. If a signed-out customer returns to review after sign-in with a different draft of the same textile already in their account, the reviewed piece becomes an independent revision.
- SQLite initialization adds `studio_progress` without modifying existing orders. Each workspace keeps one active sequence per product. The server compares cumulative fingerprints of yarns, bands and lettering, ignoring interface language. Switching between different revisions of one product can require repeating a step. Old designs remain editable.
- Each successful advance rotates an opaque proof. Submission validates the complete design and consumes its proof in the same transaction as order creation. A repeated submission key resolves to the original request. An older tab may need to reload after a competing edit.
- Browser evidence uses synthetic accounts in disposable databases. The lifecycle matrix covers English and Arabic at 390, 768 and 1440 pixels. The film test intercepts the privacy-enhanced YouTube response to check lazy loading, keyboard handling and teardown. Verify actual streaming on an unrestricted network before release.
