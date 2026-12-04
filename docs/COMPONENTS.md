# Front-end component review

Reviewed 4 December 2026 against the official catalogs and repository license pages linked below. Sadu Studio is server-rendered HTML with local CSS and small vanilla JavaScript modules. The component catalogs are useful for patterns, but adopting their React/Tailwind runtime would add a framework without solving a current product need.

## Catalog and license notes

| Catalog | What it offers | License and reuse note | Fit for Sadu Studio |
| --- | --- | --- | --- |
| [React Bits catalog](https://reactbits.dev/) and [repository license](https://github.com/DavidHDev/react-bits/blob/main/LICENSE.md) | Animated React/Next components, backgrounds, text effects and interactive visual treatments. | MIT plus Commons Clause v1.0. The license permits use in a product, including commercial use, but does not permit selling, sublicensing or redistributing the components themselves. | Visual reference only. The effects are React-oriented and often compete with the quiet textile preview. No source was copied. |
| [shadcn/ui catalog](https://ui.shadcn.com/docs) and [repository license](https://github.com/shadcn-ui/ui/blob/main/LICENSE.md) | Customizable component source distributed for projects to own and adapt; current catalog includes form, navigation, overlay and data components. | The repository is MIT licensed. Check the license of any separately sourced registry item or dependency. | Useful source of design and composition ideas, but its React conventions do not fit these Jinja templates. No code was copied. |
| [Motion documentation and examples](https://motion.dev/docs/) and [repository](https://github.com/motiondivision/motion) | Animation APIs for React, JavaScript and Vue, with gesture, layout and scroll examples. | The Motion library is MIT licensed. Motion+ examples, APIs and assets are separately marked in the catalog and should be checked individually. | Not needed for the current static, state-driven interactions. Prefer the browser's native transitions and respect reduced-motion preferences if motion is added later. |
| [Aceternity UI catalog](https://ui.aceternity.com/components) and [site terms](https://ui.aceternity.com/terms) | React/Tailwind effects, landing-page blocks and visual components; the catalog labels Pro material separately. | The site terms reserve rights and restrict copying, redistribution, resale and sublicensing unless a specific item or paid license says otherwise. Confirm the license for each chosen item; do not assume the entire catalog is permissively open source. | Inspiration only. Avoid its high-intensity effects and do not copy source without a verified item license. |
| [Magic UI free catalog](https://magicui.design/docs) and [repository license](https://github.com/magicuidesign/magicui/blob/main/LICENSE.md) | Copyable animated React, TypeScript and Tailwind components and effects. The free repository is MIT licensed; Magic UI Pro has a separate license. | MIT for the linked free repository. Pro blocks and templates have their own agreement; do not treat that agreement as the free catalog license. | Could supply examples if a React application is introduced later. It is not a reason to add React here; no source was copied. |
| [Radix Primitives catalog](https://www.radix-ui.com/primitives/docs/components) and [repository license](https://github.com/radix-ui/primitives/blob/main/LICENSE) | Unstyled, accessible React primitives for dialogs, accordions, toggles, menus, tabs, form controls and focus behavior. | MIT licensed. Radix documents accessibility, keyboard behavior and focus handling, while leaving visual styles to the adopting design system. | A strong accessibility reference for the present controls. We adapted only the small horizontal-choice keyboard behavior below; no Radix package or code was copied. |
| [Lucide icon catalog](https://lucide.dev/icons) and [license](https://lucide.dev/license) | Consistent SVG icon catalog with naming and accessibility guidance. | ISC licensed; the license page identifies Feather-derived icons under MIT. Retain both notices when distributing copied icons. | Root added the focused `focus`, `zoom-in`, `zoom-out` and `sliders-horizontal` SVG bodies from Lucide at commit [`2f44fd7`](https://github.com/lucide-icons/lucide/tree/2f44fd7ca3943a86f73de4416ab316c8261eb232). Notices are included in [`static/LUCIDE-LICENSE.txt`](../static/LUCIDE-LICENSE.txt). |

## React Bits interaction review

| Candidate | Decision |
| --- | --- |
| Chroma Grid and Card-style galleries | The Studio borrows the direct sample-grid composition. Its thumbnails come from the textile renderer and retain accessible button names. Spotlight Card and Tilted Card transforms would distort samples and make the substrate compete with the weave. |
| Circular Gallery, Carousel and Flowing Menu | Four products fit a direct selector. A continuous gallery would add travel, hide options and weaken touch access. |
| Dock and Stepper | The preview tools and contextual mobile editor use compact, labeled controls. Floating magnification and a simulated multi-step indicator would obscure the product or imply a workflow that the app does not use. |
| Animated List and Scroll Reveal | A short transition communicates changes to a selected control. Ops rows keep their reading position and appear immediately. |
| Split Text, Blur Text, Image Trail and Magnet | The landing page uses its own image and typography with restrained entrance timing. Per-letter effects complicate Arabic shaping, while cursor trails and magnetism add movement unrelated to the design. |

These studies informed composition and behavior. The application uses its own markup and local styles alongside the bundled Lucide artwork.

## Chosen primitive

`static/refinement.js` adds optional keyboard navigation for a small, explicitly opted-in horizontal choice group. Add `data-refinement="roving-group"` to the group container. Its direct child buttons support Left/Right movement (reversed in RTL) and Home/End. The enhancement only moves focus: it leaves native Tab order, button activation, selection state and the existing application event handlers intact. Groups without the opt-in attribute are unaffected.

The primitive follows the interaction guidance represented by Radix Toggle Group and WAI-ARIA horizontal patterns without importing React, Radix, Tailwind, an animation runtime or catalog source. Keep the visual language in the app's existing smoked-ink, chalk-canvas and oxblood tokens. Use it only for compact product or preset choices where arrow-key movement is helpful; do not apply it to multi-select palettes or ordinary navigation.

## Sources

- [React Bits repository license](https://github.com/DavidHDev/react-bits/blob/main/LICENSE.md)
- [shadcn/ui repository README](https://github.com/shadcn-ui/ui#readme)
- [Motion README and license statement](https://github.com/motiondivision/motion#license)
- [Aceternity UI site terms](https://ui.aceternity.com/terms)
- [Magic UI repository license](https://github.com/magicuidesign/magicui/blob/main/LICENSE.md)
- [Radix Primitives introduction and accessibility notes](https://www.radix-ui.com/primitives/docs/overview/introduction)
- [Lucide icon source revision](https://github.com/lucide-icons/lucide/tree/2f44fd7ca3943a86f73de4416ab316c8261eb232)
- [Lucide license](https://lucide.dev/license) and [bundled notices](../static/LUCIDE-LICENSE.txt)
- [WAI-ARIA Authoring Practices](https://www.w3.org/WAI/ARIA/apg/)
