---
name: hexagon-maps
description: How Safecast builds hexagon (H3) maps - aggregating many readings into hex bins on a MapLibre map, with a zoom ladder, diverging colour against a fixed reference, derived-not-raw labelling and the CC0 credit. Reuses app/modules/archive/ (HexMap, Legend, CellCard, DistributionCard) and app/modules/lib/tiles.js. Load for "hexagon map", "H3", "hex bins", "aggregate readings on a map", "heatmap of readings", "choropleth", "MapLibre", or when someone wants a hexagon map of real-time readings.
---

# hexagon-maps — aggregate readings into hexagons, the way this repo does it

The historical track already built the hexagon map: `app/modules/archive/`
(MapLibre, H3 cells, diverging colour, cards) fed by `app/modules/lib/tiles.js`.
A real-time hexagon map **reuses that module and changes only where the cells
come from**. Do not build a parallel one. Module detail:
[app/modules/archive/README.md](../../../app/modules/archive/README.md).

Terms (gloss them for students; wording is canon in
[/glossary](../glossary/SKILL.md)): **H3** is Uber's hexagonal grid: every
location belongs to one cell per **resolution** (0 coarse to 15 fine), and a
cell id is a 15-character hex string. **cpm** = Geiger counter counts per
minute (not a dose; not comparable across detector models). **µSv/h** =
microsieverts per hour (a dose rate).

Current behaviour (decision D17 in
[the plan](../../../docs/historical/PLAN-2026-10-23-historical-map-demo.md)):
**diverging colour only** (Rank is removed), the midpoint is a **fixed national
reference**, and the legend can be **minimised** to its colour bar. If the
module's README disagrees with this file, the module wins; fix this file.

## 1. Hexagons or points?

| Use | When |
|---|---|
| **Hexagons** | Many readings (thousands and up) in view and the question is a regional pattern. Cells at one resolution are near-equal area, so colours compare fairly (unlike lat/lng squares or admin areas). The zoom ladder bounds how many cells are on screen. |
| **Points** | A few readings, or the question is about one device or one drive. Individual markers (the real-time prototype's Leaflet map) answer "what did this sensor say". |
| **Both** | Hexagons zoomed out, points zoomed in. Only after the hexagon layer works alone, and only as its own CONTRACT task. |

A hexagon is a **derived aggregate** (n, mean, p50, p95), never a reading. If a
user needs raw values, that is a points or export feature.

## 2. Reuse first

| Need | Import (do not rewrite) |
|---|---|
| The map | `app/modules/archive/HexMap.jsx` (lazy MapLibre, one GeoJSON source, hover/selected, resize handling) |
| Legend, unit toggle, ramp | `Legend.jsx` (`scale`, `unit`, `onUnitChange`, `res`, `windows`) |
| A clicked cell | `CellCard.jsx` `({ record, meta, onClose })`, `record` through `normaliseUnit` |
| Distribution of on-screen cells | `DistributionCard.jsx` `({ records, unit, selectedCell, windowLabel })` |
| Credit line | `SourceNote.jsx` |
| Pure helpers | `app/modules/lib/tiles.js`: `resForZoom`, `parentRes`, `parentsInView`, `recordsInView`, `cellPolygon`, `divergingScale`, `DIVERGING_RAMP`, `normaliseUnit`, `createTileCache`, `histogram` |
| Basemaps | `basemaps.js` (four Esri rasters, the same provider as the prototype) |

**Copy vs import.** Import the cards, `Legend`, the `tiles.js` helpers and
`basemaps.js` as they are. `HexMap.jsx` and `useHexTiles.js` are coupled to the
static tile bucket (`current.json`, `parents.json`, windows). For a real-time
source, **write an alternative data hook** next to your page, in
`app/modules/<feature>/`, with the same return shape as `useHexTiles`
(`{status, error, records, scale, res, window, bbox, build, ...}`), and have
`HexMap` accept it by prop (a small change to the archive module, made only in a
CONTRACT task that owns it; another unit may be editing it). Copying `HexMap.jsx`
wholesale means two maps to fix: refuse that.

**One map library.** MapLibre GL 6 (`maplibre-gl` 6.15.0) is the map. Leaflet
stays only in the prototype's real-time map; do not add it to `app/`. **No
deck.gl**, no Mapbox, no second H3 binding (`h3-js` 4.5.0 is the one).

## 3. Resolution and the zoom ladder

`resForZoom(z)` in `tiles.js`: zoom 0-4 -> res 2, 5-7 -> res 4, 8-10 -> res 6,
11+ -> res 8. Average edge length: res 2 about 158 km, res 4 about 22.6 km,
res 6 about 3.2 km, res 8 about 0.46 km (`Legend` shows the chip).

- Pick the resolution from **zoom**, never from data size. Keep the ladder; a
  new resolution is a new aggregate set to build.
- **Parent tiling:** a res-N tile covers one parent cell at **res - 4** (r4 ->
  res 0, r6 -> res 2, r8 -> res 4; r2 is the single `all-cells` object).
  `parentsInView(bbox, res, parentsSet)` lists the parents on screen. An
  unlisted parent is an empty area, not an error.
- A window may publish fewer resolutions (year windows stop at res 6):
  `availableRes` + `clampRes` choose what is actually drawn.
- **The browser never aggregates raw rows.** Shipping raw readings (268 M in the
  archive; even a day of real-time points) to JavaScript to bin them grows the
  payload, the memory and the privacy surface with the raw count. The browser
  gets **at most a few thousand records per view**, already aggregated.
  Background: [docs/data-architecture.md](../../../docs/data-architecture.md).

## 4. Where aggregation happens for real-time data

Chain: readings in Postgres -> aggregate per (h3 cell, unit) **server-side** ->
Plumber route -> SPA calls it **path-relatively** (the same bundle serves dev
and prod) -> records feed the cards.

1. **Cell ids.** H3 in SQL needs the `h3` extension. Checked 2026-10-24 with
   `safecast_query` `select name from pg_available_extensions where name like 'h3%'`:
   **no h3 extension is available** on project SAFECAST (only `postgis` 3.3.7). So:
   - **Compute the cell id at ingest** (R `h3jsr::point_to_cell()` or JS
     `latLngToCell(lat, lng, res)`), store it (e.g. `h3_r6 text`), and `GROUP BY`
     it in a view or SQL function. A new column on `map_observations` is
     **Kelan's table**: get Kelan's agreement and a CONTRACT task; never `ALTER` it yourself.
   - or **compute h3 in the API**: the route reads a bounded bbox/window and bins
     with `h3jsr`, then summarises with dplyr. Fine for a small recent window; it
     does not scale to the archive.
   - Re-run the query if the extension might have been added since; if it exists,
     a view/function using it is the cleaner path.
   - PostGIS grids are not H3: `ST_HexagonGrid` cells will not match the tiles.
2. **Through the R Plumber API** (the only API framework; FastAPI/Express are
   denied). `api/R/*.R` holds plain tidyverse functions, `api/plumber.R` thin
   routes. One bounded route, e.g. `GET /hexes?res=6&unit=cpm&bbox=w,s,e,n&since=...`;
   reject a bbox/res pair that would return more than a few thousand cells.
3. **Per-unit records; cpm and usv are never mixed or converted.** One record per
   (cell, unit) with the **same fields as the tile schema**
   ([archive-spec 5.2](../../../docs/historical/archive-spec.md)) so the cards
   work unchanged: `h3` (string, never a number: JS loses 64-bit integers),
   `unit` (`cpm`|`usv`), `n`, `n_devices`, `n_device_null`, `mean`, `p50`, `p95`,
   `min`, `max`, `last_captured_at` (ISO 8601 UTC). `p50`/`p95` are
   `quantile_cont` over the cell's raw rows, never averages of averages. Include a
   note that values are derived aggregates, not raw readings.
4. **Registry and contract first.** Before any new table, view, column, route or
   Connect item: a row in [docs/data-registry.md](../../../docs/data-registry.md)
   (the human table **and** the `registry:` YAML block) merged with the code, plus
   a `CONTRACT.yaml` task that `owns:` it. CONTRACT rule 11: create, never
   clobber; never alter another track's live tables. **RLS on every table**, in
   the same migration; public reads go through a bounded view/RPC
   ([/supabase-connect](../supabase-connect/SKILL.md)). Agents reach the database
   only through the broker (reader to look, builder for one write).
5. In the SPA the fetch lives in `app/modules/lib/<feature>.js`, not inline in
   components.

## 5. Rendering rules (already in HexMap; keep them)

Snippets copied from the real module: [reference.md](reference.md).

- **One GeoJSON source** with `promoteId: 'h3'`, one polygon per record
  (`cellPolygon(h3)`, cached by id). Never one layer per cell.
- **Data-driven `fill-color`**: interpolate the feature's `pos` (0..1) over
  `DIVERGING_RAMP`, alpha from `n`. Hover and selection use **feature-state**,
  not data updates or style rebuilds.
- **Lazy-load MapLibre** with a dynamic `import('maplibre-gl')` inside an effect;
  pages that never mount the map must not pay ~1 MB.
- **MapLibre 6 worker trap.** v6 parses tiles in a worker the bundler must emit.
  Import `maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url` (see
  `maplibreWorker.js`) and call `setWorkerUrl(url)` before `new Map`. Plain `?url`
  ships the worker without its shared sibling module and fails only in a
  **production build**. Mock `maplibreWorker.js` in tests.
- **Shadow-root embeds** (`app/insights-embed.jsx`): CSS added to `document.head`
  is invisible inside a shadow root. Import with `?inline` and inject
  (`maplibre-gl/dist/maplibre-gl.css?inline`, `hexmap.css?inline`, `archive.css?inline`).
- **Re-read the visible area on `'resize'` as well as `'moveend'`.** MapLibre
  fires `resize`, not `moveend`, when a panel or phone layout changes the
  container; otherwise the first view can stay empty.
- **Debounce 250 ms** from view change to fetch (the first view is immediate);
  **one `AbortController` per view** so a newer view aborts the older; an aborted
  request is never cached and never shown as an error.
- LRU-cache fetched aggregates by path/query and share in-flight requests.
- Crossfade 250 ms on a resolution change; none under `prefers-reduced-motion`.
- Put `data-status` (`loading|ready|empty|error`) on `.hexmap` so tests can wait on it.

## 6. Colour

- **Diverging only.** `DIVERGING_RAMP` = ColorBrewer RdYlBu reversed (11 colours):
  blue below, neutral light yellow (`#ffffbf`) at, red above a reference. It is
  colour-blind safe, so every theme uses it. No rainbow, no red-vs-green pair.
- **The reference is FIXED, never the on-screen median.** An on-screen median
  makes a calm city look hot, and a place changes colour when you pan (D17).
  Today the midpoint is the **national (Japan) median per window and unit**, with
  ends at the Japan p5/p95; the goal is a **global historical median**. A
  real-time map uses the same reference (the historical median of the same unit
  and area), not the median of whatever the real-time query returned.
  `divergingScale(values)` in `tiles.js` is the maths (log ratio, clipped at
  p5/p95); give it the reference values, not the view's.
- **Opacity by n**: `sqrt(n)` mapped 0.35 to 0.9, so sparse cells look less
  certain. Show `n` on the cell card.
- **One unit per view** (cpm or µSv/h toggle); never two units on one scale.

## 7. Honesty and attribution

- Every view that shows a measurement names **Safecast (CC0)** and links
  <https://safecast.org> (the map attribution control and `SourceNote`).
- Label aggregates **derived**: hexagon values are medians/percentiles of
  readings, not raw Safecast readings; interpolations and unit conversions are
  labelled as such. Colour is relative to a reference, not an absolute dose.
- Show **n** and the **time window** (for real-time, "last N hours") on the card
  and caption. An empty area says "no readings", never a made-up value.
- No fake data. A placeholder carries `// FAKE DATA` at the site and never
  renders where it could pass as a measurement.

## 8. Verification (name the command, paste the output)

1. **Vitest**, `cd app && npm test`: mock `maplibre-gl` and `maplibreWorker.js`
   as `app/tests/hexmap.test.jsx` does (a fake Map recording sources, layers,
   `setData` calls, feature-state), drive it with **real fixtures**
   (`app/tests/fixtures/`: a real tile, or a recorded API response). Assert the
   feature count for a known view, the unit filter, and abort on a newer view.
2. **Build**: `cd app && npm run build`, and the embed bundle
   (`vite.embed.config.js`) if the map ships in the embed. A **production build**
   is the only place the worker trap shows; open the built output, not just `npm run dev`.
3. **Playwright screenshots** at **1280x800** and **390x844** in **light, dark and
   colour-safe** (`#historical?theme=light|dark|colour-safe` for the archive page;
   your page needs the same switch). Wait for `.hexmap[data-status="ready"]`
   before shooting; assert **zero console errors**. Look at the images: legend not
   covering the map on a phone, labels legible, colours distinguishable.
4. Click a cell: the card shows unit, n, window, the derived label. Pan across a
   resolution boundary: no flash, no stale hexagons.

## 9. Steps for a real-time hexagon map

1. **CONTRACT task + registry row + `/superagent` units** first: the task has an
   owner, `owns:` files and a `definition_of_done`; the registry row exists
   before any new table, view, column, route or Connect item; units get disjoint
   `owns:` (data/API, hook, page, tests). See [/superagent](../superagent/SKILL.md).
2. Read the newest `docs/HANDOFF-*.md`, the archive README and archive-spec
   section 5. `broker_whoami`; reader token to look around.
3. Decide the cell source (section 4: `h3` column at ingest, or h3 in the API).
   Fix the record shape = the tile record shape.
4. Plumber route in `api/plumber.R`, function in `api/R/`, test in `api/testme.R`;
   bounded response.
5. `app/modules/lib/<feature>.js` fetch helper, then the data hook (same return
   shape as `useHexTiles`: debounce, abort, cache).
6. Page in `app/modules/<feature>/` composing `HexMap`, `Legend`, `CellCard`,
   `DistributionCard`, `SourceNote`; fixed-reference diverging colour.
7. Tests, build, Playwright (section 8); fix until zero console errors.
8. Check the task in with a one-line `result`; PR into `dev` (never `main`).
   Deploy only through the [/posit-dlc](../posit-dlc/SKILL.md) gates.

Related: [/supabase-connect](../supabase-connect/SKILL.md),
[/web-design-guidelines](../web-design-guidelines/SKILL.md),
[/vercel-react-best-practices](../vercel-react-best-practices/SKILL.md).
