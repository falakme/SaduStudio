# Studio and marketplace refinement

The concept now runs from a four-stage editor through a single **Pay** action, weaving, handover and receipt. No card information is collected. Pay records a simulated success for the current accepted amount. No processor or carrier is contacted by this action.

## Chromium review

Screenshots use disposable accounts and synthetic contact data. The comparison uses the previous release on the left.

| Experience | Before | After |
| --- | --- | --- |
| Materials | ![Previous materials](journey/en-1440-materials.webp) | ![Current materials](refined/en-1440-materials.webp) |
| Desktop review | ![Previous dialog](journey/en-1440-review.webp) | ![Fourth stage](refined/en-1440-review.webp) |
| Arabic phone review | ![Previous Arabic dialog](journey/ar-390-review.webp) | ![Arabic fourth stage](refined/ar-390-review.webp) |
| Collection | ![Previous collection](journey/collection-en-1440.webp) | ![Current collection](refined/home-en-1440.webp) |

- [Pattern](refined/en-1440-pattern.webp) · [Lettering](refined/en-1440-lettering.webp) · [Arabic materials](refined/ar-390-materials.webp) · [Arabic pattern](refined/ar-390-pattern.webp) · [Arabic lettering](refined/ar-390-lettering.webp)
- [UAE delivery in Arabic](refined/uae-ar-390.webp) · [Canadian address on tablet](refined/international-ca-768.webp) · [Pay](refined/checkout-en.webp) · [Arabic checkout](refined/checkout-ar.webp)
- [Order history](refined/orders-en.webp) · [Weaver workspace](refined/uae-work.webp) · [Revised offer](refined/pickup-revised-price.webp) · [Customer approval](refined/pickup-revised-checkout.webp)
- [Finishing checks](refined/uae-inspection.webp) · [Dispatch](refined/uae-ready-mobile.webp) · [Receipt](refined/uae-complete-ar.webp) · [Earnings](refined/uae-earnings.webp) · [Passport](refined/uae-passport.webp) · [Operations](refined/operator-en-1440.webp)

## Checks and performance

48 backend tests passed. Chromium covered all four products, saved revisions, direct review edits, saved addresses, stale quotations, retry, local pickup, UAE delivery, manual photo review and receipt. Address checks covered all seven emirates and GB, US, CA and SA, including invalid input and account isolation. No paid AI request was made. Tests used controlled provider responses for inspection findings. The YouTube test intercepts the player response and checks the modal lifecycle.

The following are single local Chromium measurements, without network shaping. These are browser viewport sizes, not physical devices. Home uses largest contentful paint. Studio uses a ready preview canvas plus two animation frames. Switch times include changes between products and preview modes.

| View | Cold | Warm | Cold static transfer | Warm static transfer |
| --- | ---: | ---: | ---: | ---: |
| Homepage 1440px | 324 ms | 136 ms | 1,182,439 bytes | 0 bytes |
| Scarf Studio 1440px | 828 ms | 416 ms | 1,727,119 bytes | 0 bytes |
| Scarf Studio 390px | 393 ms | 275 ms | 1,727,119 bytes | 0 bytes |

Desktop homepage cold transfer fell from 1,321,060 bytes. Studio prepares other products proactively, increasing cold transfer from about 994 kB. Across both widths and cache states switches took 43–245 ms. Run `qa/performance.py` in the [isolated release environment](RELEASE.md) to repeat.

## Operation

- The server prices in fils. The weaver can revise the item price before checkout, with the difference going to their compensation. The customer must approve the latest quote. Submitting an old amount or quote cannot advance production.
- Pickup is in Liwa. UAE delivery costs AED 25. Set `SADU_SHIPPING_COUNTRIES` to a comma-separated subset of GB, US, CA and SA or leave it explicitly empty to disable international delivery. Saudi Arabia uses `SADU_SHIPPING_GULF_FILS` (2500). Other enabled countries use `SADU_SHIPPING_WORLD_FILS` (4500). These concept rates add 5% of the item price and round up to AED 5. Validate rates with a carrier before commercial use.
- A weaver enters the actual carrier and tracking reference after dispatch. Operations resolves reported handover issues. Only the customer confirms marketplace receipt. There is no shipping API or automatic tracking verification.
- SQLite schema 9 adds session versions, request limits, saved addresses, address snapshots, carriers and handover issues. Existing orders keep their formatted addresses. The address book is private and changing a saved entry leaves historical orders intact. Changing a password ends other sessions.
- Keep concept data separate from commercial records. Payment and earnings entries do not settle money. Real settlement, carrier agreements, privacy retention policy and production load testing remain outstanding. See [release, backup and restore](RELEASE.md).
