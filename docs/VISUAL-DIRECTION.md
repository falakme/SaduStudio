# Visual direction: Sadu Studio

## Direction

**A contemporary textile workroom:** a smoked-ink frame, a chalk canvas, and one restrained oxblood signal for action. Let the textile and its recorded specification provide the color and pattern. The surrounding interface should feel quiet, precise, and useful to a customer, maker, or coordinator.

The visual system must communicate that Sadu Studio is a digital commission prototype inspired by Al Sadu. It must not imply that a sample pattern is a verified traditional motif, that a generated preview is a finished textile, or that a synthetic maker is a real practitioner.

## Reference board

Use the captured release as the working baseline. These images show the layouts and product visualizations that the next art direction should preserve and refine:

| Reference | Read for | Design takeaway |
| --- | --- | --- |
| [Home · English](</workspace/sadu-evidence/release/studio/home-en.png>) | Home page, craft image, concise introduction | Keep the editorial split and direct path into the Studio. Keep the image caption that identifies it as an illustration. |
| [Studio · desktop](</workspace/sadu-evidence/release/studio/studio-en-1440.png>) | Desktop Studio | The product preview already leads; keep the four products, live controls, and short caveat visible without nesting more panels. |
| [Studio · English phone](</workspace/sadu-evidence/release/studio/studio-en-390.png>) · [Arabic phone](</workspace/sadu-evidence/release/studio/studio-ar-390.png>) | Phone Studio in both languages | Preserve the product preview as the first visual anchor. In RTL, keep the textile and palette order intentional; do not mirror the textile. |
| [Maker desk · Arabic phone](</workspace/sadu-evidence/release/studio/maker-ar-390.png>) | Maker desk on phone | Preserve the focused work list and capacity controls. Keep role switching clearly labeled as demo mode. |
| [Operations · Arabic phone](</workspace/sadu-evidence/release/studio/operator-ar-390.png>) | Operations on phone | Preserve action priority, compact quotation rows, and workload context. Prefer clear divisions over a stack of decorative cards. |
| [Public record · English](</workspace/sadu-evidence/release/public-record-en.png>) · [Arabic](</workspace/sadu-evidence/release/public-record-ar.png>) · [withdrawn](</workspace/sadu-evidence/release/public-record-withdrawn.png>) | Public record and revoked state | Keep the record readable without requiring sign-in; make demo status and withdrawal obvious. |

Official cultural references:

- [Abu Dhabi Culture: Al-Sadu](https://abudhabiculture.ae/en/Heritage-Carousel/Al-Sadu) documents traditional materials, the floor loom, uses, and design context. Use it to check factual copy, not as a source for claiming that the app's generic diamonds, chevrons, stripes, or stepped bands are traditional motifs.
- [UNESCO: Al Sadu, traditional weaving skills in the United Arab Emirates](https://ich.unesco.org/en/RL/al-sadu-traditional-weaving-skills-in-the-united-arab-emirates-02223) records the UAE element and its 2025 transfer to the Representative List after its 2011 urgent-safeguarding inscription. UNESCO recognition is not endorsement of Sadu Studio.

## Premium reference board

Use these references for specific design decisions, not as templates to copy. Keep Sadu Studio's own smoked-ink workroom, chalk canvas, oxblood accent, textile imagery, and licensed typefaces. Do not borrow brand marks, signature packaging, product photography, or proprietary layouts.

| Reference | What to study | Principle for Sadu Studio |
| --- | --- | --- |
| [Apple iPhone configurator](https://www.apple.com/shop/buy-iphone/iphone-18-pro) | Model, finish, and storage appear as explicit choices beside the current product. | Keep each supported choice discrete, name the selected swatch, and show its effect in the preview immediately. Only expose choices that this product supports. Avoid upsell language and price pressure. |
| [Aesop home](https://www.aesop.com/) and [The Aesop Library](https://www.aesop.com/library.html) | A strong, authored image introduces a small block of clear product copy; editorial stories are distinct from shopping paths. | Give the textile room to carry the color. Keep explanatory copy short and make cultural reading optional, with an explicit route back to designing. Do not imitate Aesop's packaging, amber palette, or branded voice. |
| [Bang & Olufsen Beosound Balance](https://www.bang-olufsen.com/en/us/speakers/beosound-balance) | The product page keeps the object prominent and names available color finishes in its selector. | Name each yarn color in text as well as showing the swatch. Keep the preview anchored to the real product silhouette while controls stay secondary. Never promise screen color as an exact yarn match. |
| [Figma Design Systems](https://www.figma.com/design-systems/) | Reusable variables, flexible components, and shared context support consistency while allowing variants. | Maintain one set of semantic tokens and reusable control patterns. Let customer, maker, and operations screens vary in information architecture without inventing separate visual systems. |
| [The Gentlewoman · About](https://thegentlewoman.co.uk/about) | The publication describes its editorial approach around personal style, candid photography, warmth, and real subjects. | Treat maker work and authorship with human specificity: truthful captions, explicit consent, and no anonymous “artisan” stereotype. Use only real, consented practitioner imagery; until then, show the textile and label concepts honestly. |

## Palette

Use the existing shared atelier values in `static/atelier.css` as the source of truth. Keep oxblood for actions, selected states, and a few short rules; keep large reading surfaces chalk-colored.

| Token | Value | Use |
| --- | --- | --- |
| Smoked ink (`--atelier-ink`) | `#211f1c` | Header, footer, high-contrast text, narrow structural rules |
| Chalk canvas (`--atelier-chalk`) | `#f4efe6` | Main page background |
| Oxblood (`--atelier-accent`) | `#943a31` | Primary action, active navigation, focused emphasis |
| Paper (`--paper`) | `#fbf8f1` | Reading surfaces, forms, preview surround |
| Hairline (`--atelier-hairline`) | `#d8cfc1` | Dividers, fine borders, table rules |
| Muted text (`--muted`) | `#655e53` | Supporting copy and secondary labels |

Keep status meaning independent of color. Maintain clear text contrast and visible keyboard focus; use the existing shared focus treatments and reduced-motion behavior as the baseline.

## Typography and directionality

- Use Instrument Serif for short Latin editorial headings. Keep the sans family for navigation, controls, data, and long text.
- Use bundled Noto Sans Arabic for Arabic, with generous line height and no synthetic “Arabic serif” styling. Keep Arabic labels direct and compact.
- Keep dates, dimensions, IDs, URLs, and AED values in deliberate LTR islands using `<bdi>` or equivalent. Let surrounding Arabic layout remain RTL.
- Use logical CSS properties. Do not mirror a product, weave, or reference image when switching direction.
- Keep headlines to one clear thought. Use hierarchy and spacing, not extra uppercase labels or decorative badges, to distinguish sections.

## Screen composition

- **Home:** one craft or product image, a concise proposition, and a single primary design action. Optional cultural context follows; it never gates design.
- **Studio:** keep the woven product visualization dominant. Use a compact product selector, a restrained palette, and progressive disclosure for bands and optional lettering. Put estimate and commission action where they remain visible without competing with the preview. Preserve the caveat that colors and motifs are synthetic and approximate.
- **Maker desk:** organize around offers, accepted work, due dates, compensation, and the revision-locked worksheet. Use compact work rows and practical production details.
- **Operations:** prioritize requests requiring action. Use readable queues, concise quote composition, and a quiet workload summary. Keep audit history secondary.
- **Public record:** lead with the recorded design and status. Show inspection, revision, date, and consented synthetic attribution only. Clearly distinguish a demo database record from an independent authenticity certificate.

## Material and motif treatment

Use texture only where it helps a user read the woven preview. Fine warp and weft, thread color, and the product silhouette belong in the textile image; keep the rest of the interface largely unpatterned. Avoid all-over geometric wallpaper, stock “heritage” ornaments, generic gradients, and decorative borders on every card.

Keep product visualizations clearly identified as digital concepts. Do not use generated portraits or imply a pictured person is a real Al Sadu weaver. Do not attribute historical meaning to generic controls; get practitioner review before naming or marketing a design as traditional.

## Responsive and interaction finish

At phone widths, keep the product preview prominent and provide a clear, reachable path to palette, lettering, review, and commission controls. Avoid compressing a desktop sidebar into a long, undifferentiated stack. Keep controls at least 44px high where practical, preserve keyboard focus, and do not rely on color alone for selected or error states.
