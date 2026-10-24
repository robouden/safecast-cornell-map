# Plan: the historical hexagon map, a demo module the students can fold in

**Status:** PLAN, written 2026-10-23 for Tim's approval and an Opus orchestrator with Sonnet
units. Nothing below is implemented. It extends task T-042 from
[PLAN-2026-10-23-ship-japan.md](PLAN-2026-10-23-ship-japan.md). Tim's brief: a second way to
look at the map, switchable from real-time with one click; zoom in and out across the hexagon
resolutions; click a hexagon for its card; a distribution of the values on screen; built as
additive modules and cards the students can reuse, never touching their system; beautiful, with a
design pass; verified with Playwright screenshots. It is a template, not their job done for them.

## 1. What exists today (verified in the browser, 2026-10-23)

| Fact | Evidence |
|---|---|
| The "complete interface" Connect serves is the HTML prototype `docs/suprita/_demo/prototype-aizuwakamatsu-oct16.html`: vanilla JS, **Leaflet 1.9.4 from unpkg**, Esri raster basemap, tabs Stations / Explore Map / Measurement Insights / Download CSV, three colour modes (light, dark, colour-safe via `data-theme`). | Playwright screenshot [screenshots/2026-10-23-current-explore-map.png](screenshots/2026-10-23-current-explore-map.png) |
| React is in that page through **one embed**: `app/insights-embed.jsx` builds `safecast-insights.js` (IIFE, `window.SafecastInsights = { mount, apiBase, loadMapSlice }`) and the prototype mounts Insights into a **shadow root** so styles do not leak either way; CSS custom properties still inherit, so the page's theme tokens apply inside. | `app/insights-embed.jsx`, `app/vite.embed.config.js`, prototype line 1493 |
| The SPA proper (`app/app.jsx`) is only `InsightsPage` plus two status tiles. **There is no React map and no map library in `app/package.json`** (react, react-dom, supabase-js only). | `app/app.jsx`, `app/package.json` |
| The Explore Map tab's chrome: Area `<select>`, Period segmented control (Full day / four 6-hour windows), map with a floating legend card ("Colour is rank in this period, not the value"), a Coverage toggle, a resizable side panel (Basic / Technical view; DATA / SEARCH / EDIT), a bottom stats dock. Empty, loading, error and retry states are explicit. | screenshot |
| Design system: tokens in `design/colors_and_type.css` including the **Safecast dose gradient `--dose-0`…`--dose-14`** and the Chicha 4-bin scheme; DESIGN.md §2 says dose colours are data and one unit per visualization; §7 motion: 150 ms control transitions, crossfades not swaps, honour `prefers-reduced-motion`. | `design/DESIGN.md` §2, §6, §7 |
| Tiles from the public bucket are fetchable from a page on another origin (`Access-Control-Allow-Origin: *`). `index.json` is **6.9 MB** (478 ms from the browser) and lists 33,457 objects; one res-6 tile is 250 KB (203 ms); a request for a parent with no data returns **HTTP 400 in ~450 ms**, not 404. | `browser_evaluate` from `http://127.0.0.1:4173` |
| `npm test` 69/69; `npm run build` clean; `build:insights-preview --tier dev` assembles `dist/` (full interface at `/`, `prototype/`, `insights/`). | run 2026-10-23 |
| Library versions on npm today: maplibre-gl 6.15.0, h3-js 4.5.0, motion 14.6.0, @deck.gl/geo-layers 9.4.0, pmtiles 4.5.0. | `npm view` |

Two consequences shape the plan: the demo **cannot be "the map module made into a page"** because
no React map module exists, so it becomes the first one; and the browser must **not** download
the 6.9 MB index on every load, so a tiny pointer and a parents list are added to the bucket first.

## 2. The shape

```mermaid
flowchart LR
  subgraph bucket["safecast-tiles (public, CDN)"]
    CUR["tiles/h3/v1/current.json  (tiny pointer, max-age 60)"]
    PAR["b<run>/parents.json  (which parents have data, per res)"]
    T["b<run>/r{2,4,6,8}/all/{parent}.json  (immutable)"]
  end
  subgraph module["app/modules/archive/  (React, lazy-loaded)"]
    LIB["lib/tiles.js: pointer, paths, zoom->res, parent set, cache, quantiles, histogram"]
    MAP["HexMap.jsx: MapLibre GL + h3-js, one GeoJSON source, data-driven fill"]
    CARDS["CellCard.jsx · DistributionCard.jsx · Legend.jsx · SourceNote.jsx"]
    PAGE["HistoricalMapPage.jsx: layout = the prototype's map + side panel"]
  end
  subgraph hosts["Two hosts, one component"]
    SPA["SPA route  #historical"]
    PROTO["prototype Explore Map tab: Real-time | Historical toggle -> mountHistoricalMap(host)"]
  end
  CUR --> LIB --> MAP --> CARDS --> PAGE --> SPA
  PAR --> LIB
  T --> LIB
  PAGE --> PROTO
```

**Why MapLibre GL, not Leaflet, for the hexagons.** A city-zoom viewport holds a few thousand
polygons; Leaflet draws each as an SVG path and stutters, MapLibre draws one GeoJSON source as a
WebGL fill layer with data-driven colour and feature-state hover in one draw call. It also reads
PMTiles natively later (street level, decision D1). The prototype's Leaflet map is untouched; the
historical view is a sibling, not a replacement. deck.gl's `H3HexagonLayer` is the other
best-practice option; it is heavier and the decision D4 chose MapLibre.

**Why a tiny pointer.** Tile paths are deterministic (`b<run>/r{res}/{window}/{parent}.json`),
so a client needs only `current_build` plus the list of parents that have data; it never needs
the 6.9 MB object list, and it never requests a tile that does not exist (which costs 450 ms).

## 3. Interaction design (what the student sees)

- **Toggle:** in the prototype's Explore Map context bar, a segmented control **Real-time | Historical**
  beside Area and Period. Real-time is today's Leaflet map; Historical hides it and shows the React
  map in a shadow root, starting at the same centre and zoom, same side-panel width. In the SPA the
  same component is reachable at `#historical`.
- **Zoom ladder (D7):** zoom 0–4 → res 2, 5–7 → res 4, 8–10 → res 6, 11+ → res 8. A small
  "Hexagon ≈ 3.2 km edge · res 6" chip in the legend changes with zoom; the resolution switch is a
  250 ms opacity crossfade (DESIGN §7), never an instant swap.
- **Colour:** per unit (cpm default; a unit toggle cpm / µSv/h, never both), `p50` mapped to the
  Safecast dose gradient tokens by **quantile breaks across the cells currently on screen**, so the
  legend always spans the data in view (the prototype's "rank, not value" convention). Legend shows
  the break values with the unit. Count per cell drives opacity (few readings → lighter) so sparse
  cells never look as certain as dense ones.
- **Hover:** a light hover outline via feature-state; the stats dock shows the cell's p50, n and
  last reading (same dock position as the prototype).
- **Click:** the **CellCard** in the side panel: cell id, resolution, approximate edge length,
  unit, `n` readings, `n_devices` with id and `n_device_null` without, mean / p50 / p95 / min / max,
  last reading date, a "derived aggregate, not a reading" line, the parent tile object path, and
  Safecast CC0 credit. Numbers count up with Motion (`animate`), 300 ms, skipped under
  reduced-motion.
- **DistributionCard:** a histogram of `p50` across every cell on screen for the active unit, log-x
  bins, bars animated with Motion layout, the clicked cell's bin highlighted, text: "N cells on
  screen · median of cell medians X cpm". It updates on `moveend` with a 250 ms debounce.
- **States:** loading (skeleton hexes), empty ("No Safecast readings in this view"), error with
  retry, offline pointer ("tiles unavailable").
- **Source note:** "Historical hexagons · all years 2011–2026 · build b2026… · derived from
  268,392,167 readings · Data: Safecast (CC0)". Window selector shows "All years" and the
  per-year windows greyed with "coming soon" until T-036's remaining windows are built.

## 4. Tasks

Conventions as before: Sonnet implements, Opus reviews; 15-minute boxes; disjoint `owns`;
check out before writing, check in `pending_review`; nothing of the students' is modified except
the explicitly additive lines named in M-05; every number shown comes from a tile, never
invented; Safecast credit on every view.

#### M-01 Pointer and parents list in the bucket (bucket + builder + spec)
- **Tier:** Sonnet. **Owns:** `archive/tiles/build_h3_tiles.py` (two new outputs), `archive/tiles/test_build_h3_tiles.py`, `docs/historical/archive-spec.md` §5.3 (two rows), `docs/data-registry.md` (two rows + yaml), bucket objects `tiles/h3/v1/current.json` and `tiles/h3/v1/b20261023T174011Z/parents.json`.
- **Does:** the builder also writes `parents.json` = `{res: [parent ids with at least one object], ...}` and `current.json` = `{current_build, previous_build, built_at, resolutions, windows, parents_path, index_path, total_objects, credit}`; for the existing world build, generate both from the existing `index.json` with a one-off script and upload with `upload.py` (`current.json` last). Spec: `current.json` max-age 60, parents immutable; a missing tile is an empty parent, never an error.
- **Accept:** anonymous `curl` of `current.json` < 2 KB and `parents.json` (expected ~600 KB, gzip-served); counts in `parents.json` equal 1 / 98 / 2,144 / 31,214; both validate against a new `current.schema.json` in `archive/fixtures/`.
- **Depends on:** none. **Blocks:** M-03.

#### M-02 Data layer `app/modules/lib/tiles.js` (pure, tested, no React)
- **Tier:** Sonnet. **Owns:** `app/modules/lib/tiles.js`, `app/tests/tiles.test.js`, `app/tests/fixtures/tile-822f5ffffffffff.json` (the real Tokyo res-6 object, committed as a fixture, 250 KB), `app/tests/fixtures/current.json`.
- **Does:** `TILES_BASE` (the public bucket URL; overridable for tests); `fetchPointer()`; `resForZoom(z)`; `parentRes(res)` (= res − 4, res 2 → single object); `parentsInView(bbox, res, parentsSet)` via `h3.polygonToCells` on the viewport polygon at the parent resolution (split the polygon at the antimeridian); `tilePath(build, res, window, parent)`; an LRU cache of fetched objects (by path) with `AbortController` per view; `recordsInView(objects, bbox)` → records whose cell centre is inside; `quantileBreaks(values, k)`; `histogram(values, {log: true, bins: 12})`; `cellPolygon(h3)` → GeoJSON ring with antimeridian fix; `normaliseUnit(record)` (already normalised in tiles; pass through).
- **Accept:** `npm test` green with tests for every function including: Tokyo fixture → 1,402 records; the cell `862f5a32fffffff` has cpm n 521,274 p50 33; a bbox over Tokyo at zoom 9 selects parent `822f5ffffffffff` only; quantile breaks on a known array; histogram bin sums equal n; a cell crossing ±180 produces a valid ring.
- **Depends on:** none (uses fixtures; M-01 only changes a URL).

#### M-03 Map component `app/modules/archive/HexMap.jsx`
- **Tier:** Sonnet (Opus reviews the rendering approach). **Owns:** `app/modules/archive/HexMap.jsx`, `app/modules/archive/useHexTiles.js`, `app/modules/archive/basemaps.js` (the four Esri raster styles per D12, with attribution strings), `app/modules/archive/hexmap.css`, `app/package.json` (add `maplibre-gl`, `h3-js`, `motion`; exact pinned versions).
- **Does:** `maplibre-gl` map (lazy `import()` so the Insights-only bundle is unchanged), basemap per D12, `attributionControl` with Safecast CC0 and basemap credit; one `geojson` source (`promoteId: 'h3'`), a `fill` layer with `fill-color` from a `rank` property (0–1 quantile position of p50 among on-screen cells, mapped with `interpolate` over the dose tokens read from CSS variables at mount so themes apply), `fill-opacity` from `n` (sqrt scale, 0.35–0.9), a `line` layer for edges, feature-state `hover`; `useHexTiles(mapView)` hook: debounce 250 ms on `moveend`, compute res and parents, fetch missing objects, cancel stale, build features, emit `{records, breaks, loading, error}`; crossfade on res change by rendering the previous source at decaying opacity for 250 ms; `onCellClick`, `onCellHover` callbacks; respects `prefers-reduced-motion`.
- **Accept:** `npm run build` passes; a Vitest render test with the fixture and a mocked `maplibre-gl` asserts the source gets 1,402 features for the Tokyo view; manual check in Playwright: at zoom 9 over Tokyo the map shows res-6 hexagons, at zoom 12 res-8, with no console errors; frame rate stays smooth while panning Japan at zoom 11 (no long tasks > 100 ms in the Performance trace, recorded).
- **Depends on:** M-02; M-01 for the live pointer.

#### M-04 Cards and page `app/modules/archive/*`
- **Tier:** Sonnet. **Owns:** `app/modules/archive/HistoricalMapPage.jsx`, `CellCard.jsx`, `DistributionCard.jsx`, `Legend.jsx`, `SourceNote.jsx`, `archive.css`, `app/tests/archive-cards.test.jsx`, `app/app.jsx` (one route line: `#historical` renders the page), `app/modules/archive/README.md` (how a student mounts or copies each card).
- **Does:** the §3 interaction design using the design tokens (`--surface`, `--card-bg`, `--dose-*`, `--font-*`), the prototype's layout grammar (map left, side panel right, stats dock bottom, floating legend), Motion for card entry (`motion.div` fade/slide 300/400 ms), count-up numbers and histogram bar layout animation, all disabled under reduced motion; every card is a standalone component with a props-only interface and a 5-line usage note in the README so a student can drop it into their own page.
- **Accept:** `npm test` renders CellCard from a fixture record and asserts the numbers; DistributionCard with 1,402 records sums to 1,402; the page renders light, dark and colour-safe themes (Playwright screenshots at 1280×800 and 390×844, saved under `.playwright-mcp/`, attached to the PR); every screen credits Safecast; no `# FAKE DATA`.
- **Depends on:** M-03.

#### M-05 Fold-in: the Real-time | Historical toggle in the prototype, and the embed export
- **Tier:** Sonnet. **Owns:** `app/insights-embed.jsx` (one added export `mountHistoricalMap`), `app/vite.embed.config.js` (`inlineDynamicImports` so the IIFE still builds), `docs/suprita/_demo/prototype-aizuwakamatsu-oct16.html` **additive only**: one segmented control in the context bar, one host `<div id="historical">` beside `#map`, ≤ 25 lines of JS that toggle visibility and pass the Leaflet centre/zoom to `SafecastInsights.mountHistoricalMap(host, {center, zoom, theme})`, and one line in the Guide tour; `app/scripts/build-insights-preview.mjs` (verify step: the bundle still contains no localhost or key).
- **Does:** mounting inside a shadow root exactly like Insights; theme follows the page's `data-theme`; switching back to Real-time hides the React host and leaves Leaflet as it was; the Historical view starts where the Leaflet map was (centre/zoom passed in).
- **Accept:** `npm run build:insights-preview -- --tier dev` passes its own scans; in Playwright on the local preview: Explore Map → Historical shows hexagons over Fukushima at the Leaflet zoom, Real-time restores the Leaflet map with its legend, and Insights still mounts; the diff to the prototype HTML is additive (no deleted lines; `git diff --stat` shows insertions only).
- **Depends on:** M-04. **Risk:** the embed bundle grows from 177 KB to ~1.1 MB (MapLibre); decision D14.

#### M-06 Design pass and screenshots (Impeccable, Playwright)
- **Tier:** Opus for the review, Sonnet for the fixes. **Owns:** `app/modules/archive/**` only (fixes), `.playwright-mcp/historical-*.png`, `docs/historical/demo-screenshots.md`.
- **Does:** run the Impeccable plugin's polish/simplify pass **scoped to `app/modules/archive/`** (critique hierarchy, spacing, copy, legend readability, empty/loading states; no changes outside the module); apply the material fixes; then Playwright screenshots: Japan national zoom, Tokyo city zoom with a selected cell, dark and colour-safe modes, phone width; a 10-second Playwright trace of pan/zoom for the performance check.
- **Accept:** screenshots committed and linked from the README; the Impeccable report's accepted items listed with what changed; `npm test`, `npm run build` green.
- **Depends on:** M-05.

#### M-07 Ledger, handoff, PR
- **Tier:** Opus. **Owns:** `CONTRACT.yaml` (T-042 retitled + T-043…T-047 from Appendix A), `docs/HANDOFF-2026-10-24.md`.
- **Accept:** `python -I scripts/check_contract.py --base origin/dev` 0 FAIL; one PR into `dev` with the screenshots in its description; students tagged on the existing issue #57 thread with the toggle's location and the README (through the broker).

### Waves

| Wave | Units | Human gate |
|---|---|---|
| A (now) | M-01, M-02 | none |
| B | M-03 | Opus reviews the source/layer approach before M-04 |
| C | M-04, then M-05 | Tim looks at the first screenshots (phone) |
| D | M-06, M-07 | Tim approves the PR; students fold in |

## 5. Decisions for Tim

**Decided 2026-10-23 (mobile prompt):** D12: Esri raster, but **not the street map**: default to Esri **World Light Gray Canvas** (the clean, Carto-like one), with a basemap switcher offering Light Gray Canvas, Dark Gray Canvas, World Imagery and the prototype's current Esri street tiles, so the team can compare; the switcher is a small control in the legend card and the choice persists in localStorage (per-viewer convenience only). D13 (a) toggle in the prototype plus the SPA route. D14 (a) accept the inlined bundle. D15 default (a). Wave A approved, including the two bucket objects (M-01).

**Decided 2026-10-23 (after the first screenshots):** D16: an all-years median is not a meaningful default; the map opens on the **latest complete calendar year** (y2025 today), with All years and the other windows in the menu; per-year and recent5y tiles are built (D7 resolutions). Colour gets a **diverging option** (blue for cold, neutral at the on-screen median, orange-red for hotspots), offered beside the rank rainbow; T-048 tries it as the default and Tim judges from screenshots. Wave C (T-045 toggle, T-046 Impeccable pass) approved.

**Decided 2026-10-24 (after the 2025 screenshots):** D17: diverging colour only (Rank removed). An on-screen median makes a calm city look hot, so the midpoint becomes a fixed reference; a global historical median is the goal, a **national (Japan) median per window and unit** is the interim (median of res-4 cell medians inside a Japan polygon, ends at the Japan p5/p95). The legend can be minimised to the colour bar. Then wrap up: hexagon-map skill for agents (T-050), handoff, PR, students pinged on issue 57 (T-047).

| # | Decision | Options | Recommendation |
|---|---|---|---|
| D12 | Basemap under the hexagons | (a) the same Esri raster tiles the prototype uses, light/dark variants, in MapLibre **(recommended: visual continuity with Real-time, no new provider)**; (b) OpenFreeMap vector style (free, no key, crisp labels, a second provider) | (a) |
| D13 | Where the demo lives | (a) both: a `#historical` route in the SPA and the toggle in the prototype's Explore Map tab **(recommended: the toggle is the demo, the route is the clean template)**; (b) prototype toggle only; (c) SPA route only | (a) |
| D14 | Embed bundle growth (MapLibre inlined into `safecast-insights.js`, 177 KB → ~1.1 MB, ~320 KB gzip) | (a) accept for the demo **(recommended)**; (b) load MapLibre from a pinned CDN `<script>` in the prototype instead (keeps the bundle small; one more external dependency like Leaflet today) | (a) |
| D15 | Window selector before per-year tiles exist | (a) show "All years" live and the others greyed "coming soon" **(recommended)**; (b) hide the selector until T-036 builds the windows | (a) |

## 6. Risks and open questions

- **Performance at city zoom over Tokyo:** a 5°×5° viewport at res 8 could hold ~30k cells; the
  zoom ladder caps res 8 to zoom ≥ 11 (≈ 0.3° wide), ~2,000 cells, one draw call. Measured in M-03.
- **Antimeridian:** H3 cells crossing ±180° render as world-spanning polygons unless split;
  M-02 handles it and tests it (Fiji/Alaska data exists in the archive).
- **Quantile legend re-colours on every pan**, which is honest but can flicker; the 250 ms
  debounce plus crossfade is the mitigation, and a "lock colour scale" toggle is a one-line
  follow-up if students want it.
- **The prototype HTML is a 957 KB vanilla file owned by Suprita/Kelan**; M-05 adds ≤ 25 lines
  and deletes none, and its PR is reviewed by them (rule 11 spirit).
- **Only the `all` window exists** until T-036's remaining windows are built; the UI says so.
- **Needs Tim:** D12–D15; approval to write two small objects to the public bucket (M-01).

## Appendix A: CONTRACT blocks

See [contract-blocks-map-demo.yaml](contract-blocks-map-demo.yaml): T-042 retitled to M-03/M-04
scope, T-043 (M-01), T-044 (M-02), T-045 (M-05), T-046 (M-06), T-047 (M-07). Pasted by the
implementation session after approval.
