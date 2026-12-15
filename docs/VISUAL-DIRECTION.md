# Sadu Studio V2

The owner's launch film follows a bookmark from an idea in Liwa through the hands of a weaver. The site follows that sequence. The storefront introduces the material, the Studio shows the editable design, and the workspaces show a specific piece and the next decision.

## Brand

Use the supplied paths in [static/brand](../static/brand). Horizontal.svg is the English signature. Arabic.svg is drawn separately for Arabic. Primary.svg pairs the languages during the brief first visit. Use Mark.svg for small marks and App.svg for installed icons. Preserve their proportions and internal clear space. Never reverse, typeset or trace the wordmarks.

[The shared tokens](../static/art-system.css) resolve legacy variable names so a yarn's actual colour in design.py remains independent of the interface.

| Token | Value | Intended use |
|---|---|---|
| --wine | #742738 | Supplied wordmark, actions and active controls |
| --peach | #ffede3 | Supplied reversed app mark |
| --bg / --paper | #fbf8f2 / #fffdf9 | Warm ivory and elevated sheets |
| --text / --muted | #30232a / #62555a | Content and secondary guidance |
| --blush | #f6e3dc | Design, estimates and compensation |
| --sage | #e2ead8 | Maker capacity and confirmed steps |
| --lilac | #ebe5f2 | Timing and pending decisions |
| --sand | #f2ebdf | Neutral comparison and specification surfaces |
| --line / --focus | #dfd6ce / #85224c | Separators and keyboard indicators |

Only burgundy and peach are exact SVG definitions. The supporting palette and typography are interpretations of the film. Instrument Serif gives Latin headings a narrow measure. DM Sans carries controls and numerals. Local Noto Sans Arabic uses generous leading, with no decorative letter spacing. Use bdi for dimensions and identifiers. Mirror directional cues in RTL, keeping textile coordinates, photographs and yarn sequences intact.

## Composition and interaction

- Use the 4, 8, 12, 16, 24, 32 and 48px spacing scale. Shell gutters grow from 16 to 72px. The collection changes from four to two columns at 950px. Its image leads on phones. The Studio has a separate mobile editor with a visible preview. Keep frequent actions near the thumb.
- Give each stage one primary action. Keep the textile framing stable while controls change. Show the item estimate and making window above Continue. Reserve the commission action for final review. Use explicit completion marks and preserve the physical band order in RTL.
- Load the official film in a native dialog only on request. Remove the privacy-enhanced YouTube frame on close and keep a direct viewing link available.
- Group content with space and rules. Reserve shadows for floating surfaces. Use a 4px corner on actions and keep primary touch targets at least 44px high. Keep selected, current, complete and error states legible without relying on hue.
- Use native links, forms, details and dialogs. Use short feedback transitions and respect reduced motion. Keyboard users can focus the preview and use +, −, arrows and 0. Focus must return to the trigger after a dialog closes.
- Route-specific styles load from base.html. Collection styles live in collection.css. Studio, maker, orders, chat and operations styles use v2-*.css. Keep page-specific selectors scoped. Extend common controls and tokens before adding local variants.
- Keep role access on the server. Only Operations can switch demo views. An offer, a revised quote, an approved amount and a simulated payment are distinct. Never treat a chat reply as approval. The public record excludes private lettering, and withdrawal replaces the design with a status message.

See [art direction](ART-DIRECTION.md), [reference research](REFERENCES.md) and [visual QA](V2-QA.md).
