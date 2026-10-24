# Historical hexagon map: cards and page

The historical map is one page built from props-only cards. Each card works
alone; the map itself is `HexMap.jsx` (MapLibre, loaded lazily). Wrap any card
in `<div className="hist" data-theme="light">` (themes: `light`, `dark`,
`colour-safe`) and import `archive.css` once in your host.

Values are derived aggregates of Safecast readings, never raw readings. Data:
Safecast (CC0), <https://safecast.org>.

## Using a card

**CellCard** `({ record, meta, onClose })`: one clicked hexagon. `record` is a
tile record plus `unit_label` (run it through `normaliseUnit` from
`../lib/tiles.js`); `meta` is `{ res, tilePath, build }`. `record={null}` shows
the empty prompt.

```jsx
<CellCard record={normaliseUnit(rec)} meta={{ res: 6, tilePath }} onClose={() => setSel(null)} />
```

**DistributionCard** `({ records, unit, selectedCell, windowLabel, scale })`: log-x histogram of
`p50` over the records you pass (already of one `unit`; it never mixes units).
`windowLabel` (optional, e.g. `"2025"`) is appended to the caption. `scale` (the
`{ median, lo, hi }` the map uses) colours each bar by that fixed scale at the
centre of its bin, so the chart is the map's key; without it a bar takes the
mean map position of its cells.

```jsx
<DistributionCard records={cpmRecordsOnScreen} unit="cpm" selectedCell={sel?.h3 ?? null} windowLabel="2025" />
```

**Legend** `({ scale, unit, onUnitChange, res, basemap, onBasemapChange, windows, window, onWindowChange, today })`:
floating legend with the unit toggle (cpm or µSv/h, one at a time), the colour
ramp with three labels, the edge-length chip, the basemap switcher and the time
window select. The ramp is blue to red (`scale` is `{ median, lo, hi, source }`
from the view data). With `source: 'japan'` the three labels are the national
p5 value, `Japan median X <unit>` and the national p95 value, under the line
"Blue below the Japan median for <window label>, red above. Median of 26-km
hexagon medians; values in <unit>." With `source: 'screen'` (the window has no
national data) the middle label reads `on-screen median X <unit>` and the note
says "on-screen median, no national data for this window". `windows` is the
pointer's window list; the select shows them newest year first, then "Last 5
years", then "All years (2011–2026)" (nothing greyed; a pointer that only lists
`all` shows only that). Position it inside a `position: relative` parent. There
is no colour-mode control any more (see Colour).

**Minimising the legend.** A small icon button at the card's top right
(`aria-label` "Minimise legend" / "Expand legend", `aria-expanded`) collapses the
card to just the colour bar and its three labels; clicking it again expands it.
It is a plain `<button>`, so Tab and Enter/Space work, and it has no animation of
its own (the card's hover transition is switched off under
`prefers-reduced-motion`). The choice is a per-viewer convenience in
`localStorage` key `safecast.historical.legendMin` (`"1"` minimised, `"0"`
expanded; every read and write is in try/catch). With no stored choice the card
opens expanded on desktop and minimised below 720 px wide.

```jsx
<Legend scale={scale} unit={unit} onUnitChange={setUnit} res={6} basemap={bm} onBasemapChange={setBm}
        windows={windows} window={win} onWindowChange={setWin} />
```

**SourceNote** `({ build, builtAt, tileNote, windowLabel })`: the credit line; names the
active window (default `"All years"`).

```jsx
<SourceNote build="20261023T174011Z" builtAt="2026-10-23T18:24:55Z" windowLabel="2025" />
```

**HexMap** `({ unit, window, today, basemap, ... })`: `window` is
the requested time window id (`all`, `recent5y`, `y2025`...); when it is absent or
not published, the map opens on the latest complete calendar year in
`current.json`'s `windows` (`today` is injectable for tests), else the latest year
window, else `all`. The view data it reports adds `window`, `windows` and `scale`
(`{ median, lo, hi, source, n_cells }`; `source` is `'japan'` or `'screen'`). The
resolution is the zoom ladder clamped to what the window has: year windows are
published at res 2/4/6 only, so zoom 11+ stays at res 6 there (`availableRes`,
`clampRes` in `../lib/tiles.js`); `res` in the view data and in a clicked cell's
`meta` is the resolution actually drawn.

**HistoricalMapPage** `({ initialView, theme, today })`: the whole page.
`<HistoricalMapPage />` reads the hash; `#historical` renders it in the SPA.

## Hash parameters

`#historical?theme=light|dark|colour-safe&lat=35.7&lng=139.7&z=9&cell=862f5a32fffffff&window=y2024`
(`theme` also accepts `color-safe`; `lat`/`lng` need both; `cell` preselects a
hexagon once it is on screen; `window` is `all`, `recent5y` or `y<YYYY>` and
selects that time window, default the latest complete calendar year the build
publishes). A `color=` parameter from the retired Rank mode is ignored without
error. Props `theme`, `initialView` and `today` win over the hash. The viewer's
basemap choice is kept in `localStorage` key `safecast.historical.basemap` and
whether the legend is minimised in `safecast.historical.legendMin` (both
per-viewer conveniences); dark mode defaults to the dark basemap until a choice
is made. The window is not persisted. The old `safecast.historical.colorMode`
key is no longer read.

## Colour

There is **one colour scheme: diverging** (D17). The Rank mode (colour by the
rank of a hexagon among those on screen), its legend control, the `&color=`
parameter and the stored colour mode were removed; the `colorMode` and `colors`
props of `HexMap`, `DistributionCard` and `Legend` are gone with them.

The fill follows a 0..1 position with 0.5 exactly at a **fixed reference
median**, on the ramp `DIVERGING_RAMP` (ColorBrewer RdYlBu reversed, 11 colours,
`#313695` blue to `#a50026` red, `#ffffbf` at the middle; colour-blind safe, so
it is the same in every theme). `divergingScale(values, fixed)` in
`../lib/tiles.js`: with a `fixed` `{ median, lo, hi }` the scale uses it and
ignores the values; for `v >= median` position =
`0.5 + 0.5 * clip(ln(v / median) / ln(hi / median))`, below the median the mirror
with `lo`, clipped to [0, 1], so one outlier cannot wash out the map. Without
`fixed` it derives median / p5 / p95 from the values (the on-screen fallback).

**Why a fixed reference.** An on-screen median is the wrong midpoint: a calm
city such as Tokyo (about 22 to 37 cpm) still showed red hexagons, because
"above the median of what you can see" says nothing about the dose. Colours
also changed on every pan. The midpoint is now a statistic that does not depend
on the viewport.

**The national (Japan) reference.** Interim, until a global historical median
exists (that is the planned replacement; nothing in the UI should be built on
the assumption that the reference is Japanese). For one window and one unit:

1. `JAPAN_POLYGON` is a coarse hand-drawn ring (Hokkaido, Honshu, Shikoku,
   Kyushu and the Ryukyu arc to Okinawa; it keeps off the Korean peninsula,
   Sakhalin / the Russian mainland and China). `japanCells(4)` is the set of
   res-4 cells whose centre is inside it (H3 `polygonToCells`, memoised).
2. `useHexTiles` fetches, once per window and alongside the first view, the res-4
   tiles of the res-0 parents that touch the polygon's bounding box and are
   listed for that window (`fetchNationalTiles`, through the same tile cache).
3. `nationalReference(tiles, unit)` takes the records of that unit whose cell is
   in `japanCells(4)` and whose `p50` is finite and > 0, and returns
   `{ median, lo, hi, n_cells }`: `median` is the median of those cells' `p50`,
   `lo` / `hi` their 5th / 95th percentiles (linear interpolation, the same
   quantile `divergingScale` uses), `n_cells` how many cells that is. It is
   memoised per (build, window, unit).

It is a **derived statistic** (a median of hexagon medians), not a Safecast
reading, and the legend says "Japan median" so no one reads it as a dose limit
or a national average dose. If a window has no Japan data (`n_cells` 0, or the
tiles cannot be fetched) the scale falls back to the on-screen one, the scale's
`source` is `'screen'`, and the legend says "on-screen median, no national data
for this window". The cell card adds "Japan median for <window>: X <unit>" when
the source is `'japan'`.

## Colour-safe

The diverging ramp needs no colour-safe variant. The `colour-safe` theme only
changes the page chrome: the prototype's blue `#185fa5` and amber `#ba7517` on
white and light grey.

## Motion

Cards fade and slide in over 300 ms, numbers count up over 300 ms and histogram
bars use Motion layout. All of it is off under `prefers-reduced-motion`.
