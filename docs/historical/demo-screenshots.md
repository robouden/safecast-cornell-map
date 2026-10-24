# Historical map: design pass (T-046)

Impeccable critique / polish / distill, scoped to `app/modules/archive/` only.
Run 2026-10-23 by an Opus unit against the live dev server (`npx vite --port 5175`),
light, dark and colour-safe themes, 1440x900 and 390x844. The live pointer
publishes only window "all", so every view shows All years (expected).
No PRODUCT.md exists, so the incumbent implementation and design/DESIGN.md were
the authority (Impeccable's scoped-refinement path); no interview was possible
from a subagent, so decisions below are inferred from the brief.

## Findings

| # | Finding | Decision | What changed |
|---|---|---|---|
| 1 | Floating legend covers a large part of the map; "Map options" open by default on desktop | Accepted | Options collapsed by default on every width; card 288 to 272 px; segmented buttons 30 to 28 px tall; basemap buttons in the options use `--text-xs` so the four fit on one row (no wrapped "Street") |
| 2 | Histogram bars are one accent colour, unrelated to the map | Accepted | Each bar takes the map colour of its cells (mean `pos` on the same ramp the map uses: diverging ramp, or rank `colors`/dose tokens). New optional props `colorMode`, `colors` on DistributionCard; existing props unchanged. Selected bin keeps its outline |
| 3 | Neutral midpoint #ffffbf against light-gray basemap with white outlines | Accepted | Hexagon outline is now a theme token `--hex-line` (#6b6b6b light / colour-safe, #1a1a1a dark) at the existing 55% opacity, instead of white |
| 4 | Dark mode zoom (+/-) faded | Accepted (bug) | The invert rule keyed on `:root[data-theme=dark]`, but the theme lives on `.hist`; added `.hist[data-theme='dark']` selector plus surface/border for the control group, and an inset focus ring |
| 5 | Source note is one dense paragraph | Accepted | Split into lines: window/build/date; "Values are derived from Safecast readings, not raw readings. Data: Safecast (CC0)"; the tile note as its own paragraph |
| 6 | CellCard: median buried under id and metadata | Accepted | Order is now: small "Hexagon" label + close, median at `--text-3xl` (2 rem, token from colors_and_type.css) with unit chip, then window/resolution/edge, then the H3 id in small mono; stats list separated by a hairline |
| 7 | Eyebrow "SAFECAST · HISTORICAL" above the heading (Impeccable ban) | Accepted | Removed; h1 carries the page, with a one-line muted lede "Safecast readings summarised by H3 hexagon." |
| 8 | Focus ring on segmented buttons clipped by `.seg { overflow: hidden }` | Accepted | Ring drawn inset (`outline-offset: -3px`); summary of Map options gets a visible ring; unpressed segments get a hover tint; 150 ms colour transition per DESIGN.md (zeroed under reduced motion by the existing rule) |
| 9 | Hover dock wording | Declined | Copy is clear and tests assert it; "point at" was tried and reverted |
| 10 | Dose-coloured hero value (DESIGN.md "dose popup" pattern) | Declined | Diverging colour is relative to the on-screen median, so colouring the absolute value would imply a meaning it does not have |
| 11 | Legend note copy shortening | Declined | Tests assert the exact sentences, and they are accurate |
| 12 | Long-task trace (10 s pan/zoom) | Not done | Out of the 15-minute box; still owed for the T-046 definition of done |

## Before / after

- Before: `docs/historical/screenshots/2026-10-23-historical-*.png` and `.playwright-mcp/t046-before-tokyo.png` (legend with options open, single-colour histogram, median under the id).
- After (in `.playwright-mcp/`, not yet copied to `docs/historical/screenshots/`):
  - `t046-after-tokyo-selected.png` Tokyo z9 with cell 862f5a32fffffff selected: legend about half the previous height, coloured histogram, median leads the card.
  - `t046-after-japan.png` national zoom.
  - `t046-after-dark-fukushima.png` dark: zoom control legible, bars in map colours.
  - `t046-after-colour-safe.png` colour-safe theme.
  - `t046-after-phone.png` 390x844 full page; no horizontal scroll (scrollWidth 375).

## Checks

- `npx vitest run` in app/: 10 files, 176 tests passed (no test edits).
- `npm run build`: built (existing chunk-size warning only).
- The Safecast CC0 credit and the "derived, not a reading" wording remain on every view (map attribution, CellCard, SourceNote, dock).
