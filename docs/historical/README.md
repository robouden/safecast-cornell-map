# The Safecast historical archive: what exists and how to read it

Data: [Safecast](https://safecast.org), CC0 1.0. Safecast's volunteers collected these
radiation measurements; crediting them is a courtesy we always pay. Any view, export or
README that shows a measurement names Safecast and links to https://safecast.org.

## What exists

The full Safecast measurement archive (268,392,167 rows, 2011 to 2026) now lives in
Supabase Storage in two buckets. Written once by the archive job; students only read.

| Where | What | Who can read it |
|---|---|---|
| Bucket `safecast` (private), prefix `archive/v1/` | **Raw archive.** 348 Parquet files (each at most 45 MB) at `year=YYYY/chunk-NNNNN.parquet`. Columns keep the names in [sql/001](../../sql/001_safecast_measurements.sql) plus `row_key`, `h3_r10`, `quality_flags`. Values are in their native unit, never converted. | Signed URL from the broker (below) |
| `archive/v1/manifest.json` | The list of every archive file, with row counts. Always start here. | Signed URL |
| `archive/v1/quarantine/` | Rows rejected for impossible times or coordinates, kept for audit with a `reason`. Never served, never aggregated. | Signed URL |
| `archive/v1/runs/<run_id>/manifest.json` | Frozen copy of the manifest for one run. | Signed URL |
| Bucket `safecast-tiles` (public), prefix `tiles/h3/v1/` | **Map tiles:** per-hexagon statistics (H3 cells, resolutions 2, 4, 6, 8). `index.json` points at the current build. | Anyone, no credentials |

Also live in Postgres (read with `safecast_query`): `public.devices` (285 rows) and
`public.conversion_factors` (33 rows, all still unconfirmed by Safecast).

Ignore the duplicate Japan tiles under `safecast-tiles/h3/`: a wrong-prefix copy from an
earlier run, not part of the layout. Tim decides whether to delete it.

**Who it is for:** the app (map layer, Insights), the Plumber API, and any teammate or
agent who needs history older than the live REST data.

**What "derived" means.** Raw rows are the Parquet files. Everything in `tiles/` is a
statistic computed from them (count, mean, median `p50`, `p95`, min, max per cell and unit),
so every tile says `"derived": true`. Label it as derived anywhere you show it, and never
present a tile value as a raw Safecast reading. cpm (counts per minute) and usv
(microsieverts per hour, a dose rate) are separate units and are never mixed or converted
here. cpm-to-dose conversion is a separate, labelled product.

Detail: [archive-spec.md](archive-spec.md) (formats and rules),
[full-archive-profile-2026-10.md](full-archive-profile-2026-10.md) (what is in the data).
The registry of every object is [docs/data-registry.md](../data-registry.md).

## For agents

Nobody holds a storage key. Call the broker tool `safecast_storage_sign` (reader token,
scope `safecast:storage:read`) with `bucket: "safecast"`, `path: "<object path>"`,
`expires_in: 3600` (the maximum). It returns a short-lived URL. Keep it in memory or an
environment variable (`SAFECAST_URL` below); never write it to a file, a log or chat.

### 1. R (duckdb)

```r
library(DBI)
con <- dbConnect(duckdb::duckdb())
dbExecute(con, "INSTALL httpfs; LOAD httpfs;")
url <- Sys.getenv("SAFECAST_URL")   # signed URL for one chunk, from the broker
dbGetQuery(con, sprintf("SELECT count(*) AS n FROM read_parquet('%s')", url))
# arrow alternative: arrow::read_parquet(url) downloads the whole chunk (up to 45 MB)
```

### 2. Python (duckdb)

```python
import os, duckdb
con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs;")
url = os.environ["SAFECAST_URL"]    # signed URL for one chunk, from the broker
print(con.execute("SELECT count(*) FROM read_parquet(?)", [url]).fetchone()[0])
```

### 3. Manifest: pick the chunks for one year

Sign `archive/v1/manifest.json`, fetch it, then use only its object list (never a glob;
compaction and late deltas depend on this). Paths are bucket-relative; sign each one you read.

```python
import os, json, urllib.request
m = json.load(urllib.request.urlopen(os.environ["SAFECAST_MANIFEST_URL"]))
part = next(p for p in m["partitions"] if p["partition"] == "year=2024")
paths = [o["path"] for o in part["objects"]]          # sign each with safecast_storage_sign
print(m["counts"]["totals"]["rows_archived"], sum(o["rows"] for o in part["objects"]))
```

Check your `count(*)` for a chunk against that object's `rows` in the manifest.

### 4. Tiles (public, no credentials)

```
https://xnbyvefosvgdnvuxmhir.supabase.co/storage/v1/object/public/safecast-tiles/
  tiles/h3/v1/index.json                                          the only mutable object, max-age 60
  tiles/h3/v1/b<run_id>/r2/all/all-cells.json                     world overview
  tiles/h3/v1/b<run_id>/r{4|6|8}/all/<parent>.json                parent = the H3 cell 4 resolutions up
```

Never build a tile URL yourself: read `index.json`, then use each `objects[].path`. A tile
missing from `objects` has no data. Tile files are immutable and CDN-cached; range requests
return 206.

```js
const BASE = "https://xnbyvefosvgdnvuxmhir.supabase.co/storage/v1/object/public/safecast-tiles/";
const index = await (await fetch(BASE + "tiles/h3/v1/index.json")).json();
console.log(index.current_build, index.objects.length);
const path = index.objects.find(o => o.path.includes("/r6/all/")).path;
const tile = await (await fetch(BASE + path)).json();
console.log(tile.derived, tile.credit);                   // true "Safecast (CC0)"
for (const r of tile.records.slice(0, 3)) console.log(r.h3, r.unit, r.n, r.p50);
// h3 is a 15-character hex string, not a number: JavaScript cannot hold 64-bit integers
```

Example (build `b20261023T171358Z`): Tokyo res-6 cell `862f5a32fffffff` in
`r6/all/822f5ffffffffff.json` has cpm n = 521,274, p50 = 33; usv n = 378, p50 = 0.09.

### 5. Quarantine and unit rules

- Rows with an unparseable time or number, a missing unit, a capture before 2011-03-01,
  a capture more than a day after upload, out-of-range or (0, 0) coordinates go to
  `quarantine/` with a `reason`, not into the year files. The archive dedupes on `row_key`
  (`md5sum` when valid, else a flagged surrogate).
- Only the units `cpm` and `usv` reach tiles. Everything else (`status`, `celcius`, PM
  readings, `211`) is stored in the archive under its original spelling and excluded from tiles.
- Dose-rate spellings `microsievert`, `uSv/h`, `usv/hr`, `uSv/hr` count as `usv`; `nSv/h`
  becomes `usv` divided by 1000 (derived); bare `uSv` is excluded. The archive keeps the
  original spelling. Rows with negative values are excluded from tiles.

### 6. Not built yet

- Per-year (`y2011` and so on) and `recent5y` tile windows: only `all` exists.
- PMTiles street-level tiles (`tiles/pmtiles/v1/`): none yet; the map stops at res 8.
- The monthly refresh job (Connect scheduled item): the archive is a single load, so new
  Safecast data does not appear until it exists. Tiles currently cover the build named in
  `index.json`; the pointer switches builds when a new one completes.
