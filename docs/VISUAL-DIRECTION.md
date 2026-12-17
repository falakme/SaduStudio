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

Only burgundy and peach are exact SVG definitions. The supporting palette and typography are interpretations of the film.

## Typography

Use `font: var(--type-display)` for Latin editorial titles. Reserve Instrument Serif for expressions of the brand, such as the collection and introductions. Use DM Sans for working interfaces. Use the Arabic tokens for Noto Sans Arabic, with extra room for connected forms and vowel marks. Keep letter spacing normal in Arabic.

| Token | Use |
|---|---|
| `--type-title` | Workspace titles, 24–34px in English and 23–32px in Arabic |
| `--type-section` | Decision points, product details and form headings |
| `--type-label` | Navigation, form labels and actions |
| `--type-body` | Body copy with 1.55 English or 1.75 Arabic line height |
| `--type-price` | Primary amount in the estimate or order |
| `--type-support` | Secondary help, timestamps and labels |

Preload the locally served WOFF2 faces relevant to the page and language. The Arabic font is a lossless WOFF2 conversion of the supplied regular TTF using fontTools, retaining 1,561 Unicode mappings and the shaping tables. Keep the OFL notices with the assets. Align numerals in prices, quantities and times. Use bdi for dimensions and identifiers. Mirror directional cues in RTL, keeping textile coordinates, photographs and yarn sequences intact.

## Composition and interaction

- Use the 4, 8, 12, 16, 24, 32 and 48px spacing scale. Shell gutters grow from 16 to 72px. The collection changes from four to two columns at 950px. Its image leads on phones. The Studio has a separate mobile editor with a visible preview. Keep frequent actions near the thumb.
- Give each stage one primary action. Keep the textile framing stable while controls change. Show the item estimate and making window above Continue. Reserve the commission action for final review. Use explicit completion marks and preserve the physical band order in RTL.
- Load the official film in a native dialog only on request. Remove the privacy-enhanced YouTube frame on close and keep a direct viewing link available.
- Group content with space and rules. Reserve shadows for floating surfaces. Use a 4px corner on actions and keep primary touch targets at least 44px high. Keep selected, current, complete and error states legible without relying on hue.
- Use native links, forms, details and dialogs. Use short feedback transitions and respect reduced motion. Keyboard users can focus the preview and use +, −, arrows and 0. Focus must return to the trigger after a dialog closes.
- Route-specific styles load from base.html. Collection styles live in collection.css. Studio, maker, orders, chat and operations styles use v2-*.css. Keep page-specific selectors scoped. Extend common controls and tokens before adding local variants.
- Keep role access on the server. Only Operations can switch workspace views. An offer, a revised quote, an approved amount and a simulated payment are distinct. Never treat a chat reply as approval. The public record excludes private lettering, and withdrawal replaces the design with a status message.

See [art direction](ART-DIRECTION.md), [reference research](REFERENCES.md) and [visual QA](V2-QA.md).

## Functional screens and textile summaries

Keep the homepage editorial. Inside the application, use the title, section,
body, label and support tokens from art-system.css through workspace.css.
Use DM Sans in English and Noto Sans Arabic in Arabic. Align names and metadata
to the reading edge. Keep textile projection independent of text direction.

Use the thumbnail macro in components.html for order references. Load recipes
in batches from authorized orders by their locked design and revision. Saved
designs use their own latest revision and drafts use their own recipe.
The browser projects nearby rows with the Studio renderer, reusing up to 24
rendered recipes per page. If an asset fails, show the product name.

Updates shows the latest status per order and groups messages by conversation.
Keep the event history in the order detail and individual messages in the thread.

[See bilingual workspace examples](textile-rows/README.md).

## Page composition

Keep the footer and the editorial homepage together. Mobile application pages
use the fixed role navigation with the safe-area inset. The storefront uses
its header navigation at every width. Public passports provide language,
sharing and print controls without an account navigation bar.

Use proportional text for every script, including numeric values and identifiers.
Use bdi for mixed-direction content. Keep Arabic letter spacing natural.
Group related information through alignment and space. Keep a single fine
rule between repeated records, and emphasize the total once in each quote.

Render flat textile views with transparency on the page surface. For a public
record the sage field and design caption belong to the layout. Neither is
part of the textile bitmap. [Current examples](production/README.md).
