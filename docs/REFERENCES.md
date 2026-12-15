# V2 design research

These are implementation and review criteria. The observations below come from public source files and sample images. They describe those specific examples and do not establish how a company's current commercial interface works.

## Product decisions

| Source examined | Observation | Check in Sadu Studio |
| --- | --- | --- |
| [Apple Food Truck sample](https://github.com/apple/sample-food-truck/blob/main/README.md) | Sidebar and detail share a selection. The recent orders view uses a compact stack of product thumbnails. | Returning to the queue should preserve context. Give weavers enough of the actual design to recognize an order, with a larger view before acceptance. |
| [Linear workflow schema](https://github.com/linear/linear/blob/master/packages/sdk/src/schema.graphql) | Workflow states carry a readable name, description, position and color separately. | Read the order timeline in grayscale. The current stage, exceptions and next task should still be identifiable. Derive each from server state. |
| [Stripe checkout sample](https://github.com/stripe-samples/checkout-single-subscription/blob/main/checkout-demo.gif) | After plan comparison, a test-mode flag and large price stay together beside the form. The action names the commitment. | Compare delivery and pickup with fees in the same position. Keep the final AED total and simulation notice visible at confirmation. Collect no card details. |
| [Figma plugin examples](https://github.com/figma/plugin-samples/tree/master/invert-image) and [comparison image](https://github.com/figma/plugin-samples/blob/master/_screenshots/invert-image.png) | The example applies an operation to selected image fills. Its paired illustrations retain the same orientation, silhouette and scale to isolate color differences. | Keep camera position through yarn edits. Preserve textile orientation in RTL. In inspection, separate the approved reference and photograph when alignment is unknown. |

## Interaction details

- [Radix Dialog](https://github.com/radix-ui/primitives/blob/main/packages/react/dialog/src/dialog.tsx) retains a trigger reference for focus restoration on dismissal. Test Escape and keyboard return from zoom and commission review. Prefer native dialog behavior.
- [shadcn/ui Button](https://github.com/shadcn-ui/ui/blob/main/apps/v4/registry/new-york-v4/ui/button.tsx) separates common focus and disabled handling from size and emphasis. Keep action hierarchy consistent across dense tables and mobile forms. Allow translated labels to wrap.
- [React Bits Stepper](https://github.com/DavidHDev/react-bits/blob/main/src/content/Components/Stepper/Stepper.jsx) measures available space and tracks the furthest reached step separately from the visible step. Check long Arabic labels inside the controls column. Revisiting a step must preserve selections.
- [Motion reduced-motion hook](https://github.com/motiondivision/motion/blob/main/packages/framer-motion/src/utils/reduced-motion/use-reduced-motion.ts) exposes the device preference to application logic. Honor it in scripted transitions as well as CSS. Preserve immediate selected, busy and success signals.

## Visual review still requiring access

The network proxy rejected direct requests for the [live product](https://sadustudio.falak.me/) and the following storefronts and documentation. The following are review questions based on the brief. No live-site visual findings are claimed.

- [LOEWE](https://www.loewe.com/usa/en/home) and [Aesop](https://www.aesop.com/us/) — Does the opening image convey material and scale before a reader encounters the copy? Does the craft story identify illustration and avoid implying practitioner endorsement?
- [Bang & Olufsen](https://www.bang-olufsen.com/en/us) and [Vitra](https://www.vitra.com/en-us/home) — Can someone compare silhouettes and materials without changing scale or encountering inconsistent backgrounds?
- [Apple configurator](https://www.apple.com/shop/buy-mac/macbook-air), [Linear](https://linear.app/docs/issues), [Stripe](https://docs.stripe.com/payments/checkout) and [Figma](https://www.figma.com/design/) — Is the selected object, current cost or next decision visible at phone width?
- [React Bits](https://reactbits.dev/), [shadcn/ui](https://ui.shadcn.com/docs/components/button), [Radix](https://www.radix-ui.com/primitives/docs/components/dialog) and [Motion](https://motion.dev/docs/react-accessibility) — The source files linked above were accessible independently of the documentation sites.

## Rights and distribution

No external reference imagery, example code or component packages were imported for this study. The samples remain with their respective owners. Review the applicable license at the exact revision before any future reuse. Keep the existing notices with distributed assets.

| Bundled resource | License checked |
| --- | --- |
| [Instrument Serif](../static/fonts/Instrument-Serif-OFL.txt), [DM Sans](../static/fonts/DM-Sans-OFL.txt), [Noto Sans Arabic](../static/fonts/Noto-Sans-Arabic-OFL.txt) | SIL Open Font License 1.1 |
| [Lucide and Feather-derived icons](../static/LUCIDE-LICENSE.txt) | ISC and MIT respectively |
| [Three.js](../static/THREE-LICENSE.txt) | MIT |

For heritage claims, use the [project's cultural sources](../CULTURAL-SOURCES.md). A sample layout or generated image supplies no evidence of provenance.
