# Sadu Studio visual system

## Selected direction

The owner selected the luxury storefront study. Its disciplined typography, warm paper and wine palette, and textile-led merchandising informed the release. The independent reviewer initially favored the design studio study for its craft imagery and mobile rhythm. The final storefront combines the luxury study’s restraint with a full-width detail rendered from Sadu’s own scarf design, followed by an asymmetric catalogue with direct Studio entry points.

The luxury, craft marketplace and design studio studies were rendered in desktop and mobile Chromium. The craft study demonstrated strong color differentiation, but its original collection carried the canvas sizing defect. The design studio study demonstrated contextual discovery. Its three-object selection was unsuitable for the live four-product catalogue.

## Reference decisions

- LOEWE’s direct product paths and story destinations informed the distinction between product entry and the optional craft story. [LOEWE](https://www.loewe.com/eur/es/home)
- Loro Piana’s category-first navigation and Hermès’ visible category shortcuts informed the four direct textile links. [Loro Piana](https://it.loropiana.com/en/) [Hermès](https://www.hermes.com/dk/en/)
- Aesop’s categories and optional editorial context informed the progressive disclosure on the shop. [Aesop](https://www.aesop.com/)
- The Citizenry’s craft-led merchandising and Nordic Knots’ surface categories informed the mix of full silhouettes and close textile detail. [The Citizenry](https://www.the-citizenry.com/) [Nordic Knots](https://nordicknots.com/)
- Apple Store and Shopify Editions informed clear action hierarchy and the distinction between a campaign surface and a browsing surface. [Apple Store](https://www.apple.com/store) [Shopify Editions](https://www.shopify.com/editions)

## Tokens and layout

| Element | Specification |
| --- | --- |
| Display | Instrument Serif regular for Latin headings, Noto Sans Arabic with additional line height for Arabic |
| Interface | DM Sans and Noto Sans Arabic with system fallbacks |
| Text and surfaces | Warm ink `#251e21`, paper `#f7f1e7`, interface surface `#fffbf5`, line `#d9ccc2`, wine action `#702d37` |
| Spacing | 4, 8, 12, 16, 24, 32 and 48px tokens with fluid shell gutters |
| Commerce grid | 12 equal tracks at wide widths and 2 at compact widths. The product silhouette stays centered and labels live outside the media frame |
| Weaver screens | 18px action support copy with large text-labeled buttons and touch targets |
| Interaction | Wine focus ring and paint transitions limited to short changes. Reduced-motion preference disables decorative animation |

## Components

- The shared `product_media` macro reserves an aspect-ratio or fixed height container. A positioned child frame makes the renderer’s canvas and the reference image independent of the grid’s intrinsic sizing. Both use contain fit. Reference images remain available during rendering and a translated message replaces failed images. The hero is a decorative close-up and uses a separate cropped surface.
- Lucide arrow icons are used in storefront navigation and merchandise links, alongside existing Studio icon controls. The ISC and applicable MIT notices ship with the app. [Lucide license](https://lucide.dev/license)
- Native links, disclosure, buttons and existing dialogs retain their keyboard behavior and current server form endpoints. CSS handles short color and state transitions.
- Reviewed React Bits, shadcn/ui, Radix UI, Base UI, Motion and Embla. React Bits adds a Commons Clause condition. The remaining libraries are permissively licensed at the core package level. The four-item catalogue fits in a responsive grid, so adding a carousel would hide choices. The existing dialog, disclosure and tab behaviors cover current controls without adding a React runtime. [React Bits license](https://github.com/DavidHDev/react-bits/blob/main/LICENSE.md) [shadcn/ui](https://github.com/shadcn-ui/ui) [Radix](https://github.com/radix-ui/primitives) [Base UI](https://github.com/mui/base-ui) [Motion](https://github.com/motiondivision/motion) [Embla](https://github.com/davidjerleke/embla-carousel)

## Defect and verification

The original grid reserved 280px on desktop, but the shared `.sample-preview > canvas` rule supplied a larger height and the implicit grid row grew with the intrinsic product proportions. The scarf canvas measured 652.5px high inside a 280px card at 1440px. At 390px it measured 368.6px inside a 187.2px card. The fix gives the renderer a definite frame and removes canvas intrinsic sizing from the card flow. The automated browser check measures the finished canvas against its frame, its product metadata, and the heritage section. It also exercises renderer failure with a healthy reference image and failure of both sources.

English and Arabic Chromium media checks cover 320, 390, 430, 768, 1024, 1280, 1440 and 1920px. Both simulated order journeys run with separate buyer and weaver sessions. Firefox timed out during launch in the Cloud environment, and WebKit required host libraries unavailable in that environment. Real production rendering and human accessibility testing remain unverified.
