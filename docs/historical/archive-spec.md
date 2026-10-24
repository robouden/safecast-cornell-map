# Archive and tile layout specification, v1 (CONTRACT T-026, plan H-02)

Status: **draft for Tim's review** (2026-10-23). Binding on the loader (H-03), aggregator
(H-04), PMTiles builder (H-04b), API (H-06) and map (H-07). Rationale: [plan §5, §5a,
§6](PLAN-2026-10-22-historical-data.md); numbers: [measurements-2026-10.md](measurements-2026-10.md).
Data credit: Safecast, CC0, https://safecast.org.

Terms: **Parquet** = columnar file format; **ZSTD** = the compression codec; **H3** = Uber's
hexagonal grid, resolution `res` 0 (coarse) to 15 (fine); **PMTiles** = one file of vector
map tiles read by HTTP range requests; **row group** = the unit of a Parquet file a reader
can skip using min/max statistics; **watermark** = the newest upload time already archived.

All objects live in Storage bucket `safecast`. Per rule 11 every prefix below is new;
nothing of the students' is touched.

## 1. Parquet archive v1

### 1.1 Paths

```
archive/v1/year=YYYY/chunk-NNNNN.parquet          initial load; NNNNN = zero-padded index of the 1 GB source byte range (00000..)
archive/v1/year=YYYY/delta-<run_id>.parquet       refresh; one file per capture year the run touched
archive/v1/year=YYYY/compacted-<run_id>-NNNNN.parquet   compaction output
archive/v1/quarantine/chunk-NNNNN.parquet | delta-<run_id>.parquet   rejected rows (section 3)
archive/v1/runs/<run_id>/manifest.json            immutable per-run manifest
archive/v1/manifest.json                          current manifest (same content as the latest run's)
run_id = UTC start time, ^[0-9]{8}T[0-9]{6}Z$     e.g. 20261101T020000Z
```

`YYYY` is the UTC year of `captured_at`, 2011 to the current year. There is no
`year=unknown`: plan H-03's wording is superseded by `quarantine/`.

**The manifest is the file list.** Readers (aggregator, API, export) open exactly the
objects listed in the current `manifest.json`, never a glob over `year=*/`. That is what
makes compaction and late deltas safe.

### 1.2 Compaction

| Rule | Value |
|---|---|
| Trigger | a `year=` partition lists more than 20 objects, or more than 10 `delta-` objects |
| Output | that partition rewritten, globally sorted (1.4), as `compacted-<run_id>-NNNNN.parquet`, each at most 512 MB |
| Swap | new objects uploaded and hashed, then a new manifest lists them instead of the old ones |
| Old objects | listed under `superseded` in the manifest; **not deleted** by the job. Removal is a human decision (GATE 3). |
| Check | row count and `count(DISTINCT row_key)` of the partition equal before and after, or the run aborts before writing the manifest |

### 1.3 Columns

The 13 export columns keep the names from [sql/001](../../sql/001_safecast_measurements.sql);
three columns are added. DuckDB types (Parquet physical type in brackets).

| # | Column | Type | Null | Source / rule |
|---|---|---|---|---|
| 1 | `captured_at` | TIMESTAMPTZ [INT64 TIMESTAMP micros, UTC] | no | "Captured Time" |
| 2 | `latitude` | DOUBLE | no | "Latitude" |
| 3 | `longitude` | DOUBLE | no | "Longitude" |
| 4 | `value` | DOUBLE | no | "Value", native unit, never converted |
| 5 | `unit` | VARCHAR | no | "Unit", stored exactly as published (including `211`, `status`, `celcius`) |
| 6 | `location_name` | VARCHAR | yes | "Location Name" |
| 7 | `device_id` | INTEGER | yes | "Device ID"; present on only 24-48 % of rows by era (NULL is normal for bGeigie drives) |
| 8 | `md5sum` | BLOB(16) | **yes** | "MD5Sum" when valid (section 2), else NULL; never invented |
| 9 | `height` | INTEGER | yes | "Height" |
| 10 | `surface` | VARCHAR | yes | "Surface" |
| 11 | `radiation` | VARCHAR | yes | "Radiation" |
| 12 | `uploaded_at` | TIMESTAMPTZ | no | "Uploaded Time" |
| 13 | `loader_id` | INTEGER | yes | "Loader ID" |
| 14 | `row_key` | BLOB(16) | no | archive identity (section 2) |
| 15 | `h3_r10` | UBIGINT | no | `h3_latlng_to_cell(latitude, longitude, 10)` (DuckDB `h3` extension) |
| 16 | `quality_flags` | VARCHAR[] [LIST&lt;STRING&gt;] | no (empty list) | section 3.3 |

`h3_r10` is UBIGINT, DuckDB `h3`'s return type; H3 indexes have the top bit 0, so BIGINT
(the DoD wording) is a lossless cast. `source_namespace = 'safecast_csv'` is a constant in
the Parquet metadata and the manifest, not a column.

### 1.4 Layout inside a file

| Setting | Value | Why |
|---|---|---|
| Sort | `ORDER BY h3_r10, captured_at` | row-group min/max on `h3_r10` prune bounding boxes; time is secondary |
| Row group | `ROW_GROUP_SIZE 131072` rows (about 3.8 MB at 28.7 B/row) | small enough to prune a city, large enough to compress |
| Compression | `COMPRESSION zstd, COMPRESSION_LEVEL 3` | level 3 is what produced the measured 28.7 B/row; higher levels are unmeasured |
| Key-value metadata | `safecast.schema=archive/v1`, `safecast.run_id`, `safecast.source_namespace=safecast_csv`, `safecast.loader_version` | a file is self-describing without the manifest |

Files are sorted individually; a partition is sorted globally only after compaction.

## 2. Identity and dedupe

| Rule | Definition |
|---|---|
| Valid md5sum | the raw "MD5Sum" text matches `^[0-9A-Fa-f]{32}$` exactly (no trimming). Stored as its 16 bytes. |
| `row_key`, valid md5 | `row_key = md5sum` |
| `row_key`, otherwise (0.72 % of rows) | `row_key = MD5( "safecast_csv/v1" ‖ US ‖ f1 ‖ US ‖ … ‖ US ‖ f13 )`, where f1..f13 are the **raw CSV field texts** after CSV unquoting, in export order (Captured Time … Loader ID, the invalid MD5Sum text included), US = U+001F, UTF-8 bytes. `md5sum` stays NULL. |
| Flag | `surrogate_key_md5_missing` (empty field) or `surrogate_key_md5_malformed` (any other invalid text) |
| Dedupe key | `row_key`. First stored wins: a row whose `row_key` is already in the archive is counted (`rows_deduped`) and dropped. |
| Dedupe scope | initial load: within each output file; refresh: against the delta file(s) holding the watermark second (plan §5a); every run: a global check `count(*) - count(DISTINCT row_key)` over the manifest's objects, reported as `duplicate_row_keys` (expected 0; non-zero fails the run before the manifest is written) |
| Source namespaces | the archive is `safecast_csv`. REST-API rows (`map_observations`, Kelan's adapter) are `safecast_rest` and keep their REST `id`. **The two are never merged, joined on identity, or deduplicated against each other**; a view publishes exactly one source (Kelan's japan-map-storage plan). |

Raw text, not parsed values, so the key is reproducible from the CSV forever; the domain
prefix and the flag keep a surrogate from being mistaken for an upstream hash. This is not
the "fabricated hash" Kelan's plan forbids: `md5sum` stays NULL. Byte-identical rows
collapse to one. Test vector: `quarantine-row.example.json` (`validate.py` recomputes it).

## 3. Quarantine and quality flags

### 3.1 Quarantine (row kept, never served, never aggregated)

A row is quarantined when **any** rule below fires; all firing reasons are recorded.

| reason | Rule |
|---|---|
| `wrong_field_count` | the CSV line does not split into 13 fields |
| `unparseable_captured_at` / `unparseable_uploaded_at` | not a timestamp |
| `unparseable_latlon` / `unparseable_value` | not a finite number (NaN and ±Inf included) |
| `missing_unit` | empty Unit |
| `captured_before_2011_03_01` | `captured_at < 2011-03-01T00:00:00Z` (the year-2000 clock errors) |
| `captured_after_upload` | `captured_at > uploaded_at + 1 day` (the 2072 and 2080 clock errors) |
| `latlon_out_of_range` | latitude outside [-90, 90] or longitude outside [-180, 180] |
| `null_island` | latitude = 0 and longitude = 0 exactly |

### 3.2 Quarantine file columns

`raw_captured_time … raw_loader_id` (the 13 raw fields, VARCHAR), `row_key` BLOB(16)
(section 2), `reason` VARCHAR (first rule in table order), `reasons` VARCHAR[] (all),
`run_id` VARCHAR, `source_chunk` INTEGER (NULL for refresh). Same ZSTD settings, sorted
by `reason, row_key`. Fixture: [archive/fixtures/quarantine-row.example.json](../../archive/fixtures/quarantine-row.example.json).

### 3.3 Quality flags (row archived)

| Flag | Aggregates (H-04) | PMTiles (H-04b) |
|---|---|---|
| `surrogate_key_md5_missing`, `surrogate_key_md5_malformed` | included | included |
| `negative_value` (value &lt; 0 for a radiation unit) | excluded | excluded |
| `near_null_island` (within 1° of (0,0), not exactly (0,0); upstream's dead zone) | included (open question) | included |

### 3.4 Units

Radiation unit allowlist: `lower(trim(unit)) IN ('cpm', 'usv')`. Every other unit (`status`,
`celcius`, `PM10 ug/m3`, `PM2.5 ug/m3`, `211`, `microsievert` if seen) is **stored** in the
archive and **excluded** from tiles, PMTiles and radiation statistics. cpm and usv never
share a record or a file, and cpm is never converted to µSv/h here (conversion is H-05's
labelled, derived product).

## 4. manifest.json

Schema: [archive/fixtures/manifest.schema.json](../../archive/fixtures/manifest.schema.json);
example: [manifest.example.json](../../archive/fixtures/manifest.example.json).

| Field | Meaning |
|---|---|
| `schema` | `"archive/v1/manifest"` |
| `run_id`, `run_mode` | section 1.1; `initial` / `refresh` / `compaction` |
| `loader_version` | semver of `archive/load` |
| `started_at`, `finished_at` | UTC ISO 8601 |
| `source` | `{url, etag, last_modified, content_length, namespace: "safecast_csv"}` |
| `upload_watermark` | max parseable `uploaded_at` over every row read so far, archived or quarantined |
| `partitions[]` | `{partition: "year=YYYY", objects[]}`; each object `{path, kind: chunk/delta/compacted, run_id, rows, bytes, sha256, min_captured_at, max_captured_at, min_uploaded_at, max_uploaded_at}` |
| `quarantine` | `{objects[] (same object shape), counts: {reason: rows}}` |
| `counts` | `{rows_read, rows_archived, rows_quarantined, rows_deduped, duplicate_row_keys, surrogate_keys, non_radiation_unit_rows}` for this run, and `totals` with the same keys for the archive |
| `superseded[]` | paths replaced by compaction, awaiting a human deletion decision |
| `derived` | `{h3_index_sha256, pmtiles_index_sha256}` of the tile indexes built from this manifest (null until built) |

Written **last**, first to `runs/<run_id>/manifest.json`, then to `manifest.json`. A run
whose `source.etag` equals the current manifest's writes nothing and says so.

## 5. H3 tile objects

### 5.1 Paths and windows

```
tiles/h3/v1/b<run_id>/r2/{window}/all-cells.json
tiles/h3/v1/b<run_id>/r{4|6|8}/{window}/{parent_cell}.json   parent = the cell 4 resolutions up (r4→res 0, r6→res 2, r8→res 4)
tiles/h3/v1/b<run_id>/parents.json                           which parent ids have a tile, by window and resolution (5.4)
tiles/h3/v1/index.json                                       mutable (5.3)
tiles/h3/v1/current.json                                     mutable, the tiny pointer a browser fetches first (5.4)
b<run_id>     = "b" + the build's run_id (UTC start time, ^[0-9]{8}T[0-9]{6}Z$, section 1.1), e.g. b20261101T030000Z
{parent_cell} = lowercase 15-character H3 hex, e.g. 8029fffffffffff
{window}      = all | y2011 … y{current year} | recent5y
```

Each build writes under its own `b<run_id>/` folder; a tile object is never rewritten
after it is written (5.3). The build segment in a tile's path always equals that tile's
own `run_id` field, so a tile re-referenced by a later build still names the build that
produced it.

`all-cells` (not `all`) so it cannot be confused with the window name. `yYYYY` is the UTC
capture year; new years appear without a schema change. `recent5y` = `captured_at` in
`[built_at - 1826 days, built_at]`, so those objects are new in every build. Zoom-to-resolution
mapping: plan §5 table.

### 5.2 Object

Schema: [tile.schema.json](../../archive/fixtures/tile.schema.json); example:
[tile.example.json](../../archive/fixtures/tile.example.json).

| Field | Value |
|---|---|
| `schema` | `"tiles/h3/v1"` |
| `res`, `window`, `parent` | as in the path (`parent` = `"all-cells"` at res 2) |
| `built_at`, `run_id`, `manifest_run_id` | when, which build (equals the `b<run_id>` path segment), from which archive manifest |
| `derived` | `true` (always) |
| `credit`, `credit_url` | `"Safecast (CC0)"`, `"https://safecast.org"` |
| `note` | `"Statistics of raw readings in their native unit; not converted; not raw Safecast readings."` |
| `records[]` | one per (child cell, unit) with at least one reading |

Record: `h3` (15-hex string, never a JSON number: JavaScript loses 64-bit integers), `unit`
(`cpm` or `usv`), `n`, `n_devices` (distinct non-NULL `device_id`; a lower bound),
`n_device_null` (rows with no `device_id`, the bGeigie case), `mean`, `p50`, `p95` (both
`quantile_cont` over the raw rows of that cell and window, never averaged from children),
`min`, `max`, `last_captured_at` (ISO 8601 UTC). Inputs: archived rows with an allowlisted
unit and no excluded flag (3.3).

### 5.3 index.json, budgets, builds and caching

Schema: [index.schema.json](../../archive/fixtures/index.schema.json); example:
[index.example.json](../../archive/fixtures/index.example.json).

`tiles/h3/v1/index.json`: `{schema, current_build, previous_build, built_at, manifest_run_id,
objects: [{path, sha256, bytes, records, built_at, over_budget?}]}`. `current_build` is a
`run_id` (no `b` prefix); `previous_build` is the `run_id` it replaced, or `null` for the
first build. `objects[].path` is the **full** path (`tiles/h3/v1/b<run_id>/…`) of every
tile in the current build, so an object may live in an older build's folder than
`current_build`. An object untouched by a refresh keeps its path, `built_at` and `sha256`.

| Budget | Value |
|---|---|
| Object size | ≤ 256 KB uncompressed. Measured mean: about 25 KB (res 2), 6 KB (res 4), 8 KB (res 6), 9 KB (res 8); 12-20 KB expected at full density. |
| Over budget | the object is still written and flagged `over_budget: true` in `index.json`; the run log names it. Worst case is 2,401 children × 2 units × ~160 B ≈ 770 KB, so a dense Japanese parent can exceed it; the remedy is a v2 record encoding, not a silent cut. |

**Versioned builds** (Tim, 2026-10-23: each build writes under `tiles/h3/v1/b<run>/` with
long immutable caching; a small `index.json` points to the current build; "fast and never
stale"):

| Rule | Definition |
|---|---|
| Mutable objects | `tiles/h3/v1/current.json` (5.4), `tiles/h3/v1/index.json` and `tiles/pmtiles/v1/index.json` are the **only** mutable objects under `tiles/`. Every other tile, `parents.json` and PMTiles object is write-once. |
| Readers | fetch the index first, then build every tile URL from `objects[].path` (equivalently `current_build` plus the grammar in 5.1). A reader never lists the prefix and never guesses a build. A tile absent from `objects` has no data in that build. |
| Refresh | the job writes a **complete new build**: every tile whose data changed goes in the new `b<run_id>/` folder, and the new index lists every tile of the build. Tiles unchanged since the last build are **re-referenced, not copied**: the new index carries their existing full paths (in older build folders) and nothing is rewritten. No server-side copy is used, so a refresh costs only the changed tiles (always `recent5y`, plus the windows and parents the new archive data touched). |
| Swap | the index is written after every new object has been written and its `sha256` checked, with `previous_build` set to the old `current_build`; then `parents.json`; then `current.json` **last**. A run that fails before the swap leaves the live pointer and index untouched; its orphan build folder is harmless. |
| Rollback | restoring the index to `previous_build`'s `current_build` and `objects` is a one-object write, and the old build's objects are still in place. |
| Retention | old build folders are kept. The job **never deletes** a build folder or a tile. A human removes a build (GATE 3) only after confirming that no current index object path points into it; re-referencing means an old folder can still hold live tiles. |
| Caching | tile objects and PMTiles files: `Cache-Control: public, max-age=31536000, immutable`. `parents.json`: `public, max-age=31536000, immutable` (it sits in a build folder). `current.json` and both `index.json` files: `public, max-age=60`. `manifest.json`: `max-age=60`. A path is never rewritten, so `immutable` cannot pin stale data; a new build is visible within about a minute of the index swap. |

### 5.4 current.json and parents.json (the browser's first two requests)

`index.json` lists every tile (about 6.9 MB for the world build), which a browser should never
download. Two small objects replace it for map clients. Schema (both files):
[current.schema.json](../../archive/fixtures/current.schema.json); example:
[current.example.json](../../archive/fixtures/current.example.json).

| Object | Cache-Control | Written | Content |
|---|---|---|---|
| `tiles/h3/v1/current.json` | `public, max-age=60` | **last** in a build, after `index.json` and `parents.json`; with `index.json`, the only mutable H3 objects | Under 2 KB: `{schema: "tiles/h3/v1/current", current_build, previous_build, built_at, resolutions, windows, parents_path, index_path, total_objects, tile_path, credit, credit_url, note}`. `parents_path` and `index_path` are bucket-relative (`tiles/h3/v1/...`). `tile_path` is the template `tiles/h3/v1/b{build}/r{res}/{window}/{parent}.json` (`{build}` = `current_build`; at res 2 the parent is `all-cells`). `note` says the values are derived aggregates, not raw Safecast readings. |
| `tiles/h3/v1/b<run_id>/parents.json` | `public, max-age=31536000, immutable` | once per build, before `current.json` | `{schema: "tiles/h3/v1/parents", build, built_at, derived: true, credit, credit_url, note, parents: {window: {res: [parent id, ...]}}}`. `res` is `"2"`, `"4"`, `"6"` or `"8"`; ids are sorted 15-character hex strings, and res 2 is `["all-cells"]`. Built from `index.json`'s `objects[]`, so it lists exactly the tiles of that build, keyed by window so per-year windows need no change. World build `b20261023T174011Z`, window `all`: 1 / 98 / 2,144 / 31,214 ids for res 2 / 4 / 6 / 8, about 600 KB (served gzip-compressed). |

**A tile that `parents.json` does not list is an empty area, never an error.** A client requests
only listed parents and must not request an unlisted one; a 404 for a listed parent is a real
fault. Flow: fetch `current.json` (60 s cache), fetch `parents_path` once per build, then fetch
tiles from `tile_path`. A build that re-references older tiles (5.3) must keep this contract
by carrying the full paths in `index.json` until `parents.json` gains a per-parent build; the
current builder writes every tile into the current build's folder, so `tile_path` holds.

## 6. PMTiles

| Item | Value |
|---|---|
| Path | `tiles/pmtiles/v1/b<run_id>/{unit}-{era}.pmtiles` (same `b<run_id>` rule as 5.1), unit ∈ {`cpm`, `usv`}, era ∈ {`2011-2015`, `2016-2020`, `2021-present`} by UTC capture year: six files |
| Index | `tiles/pmtiles/v1/index.json`, the only mutable PMTiles object: `{schema, current_build, previous_build, built_at, objects: [{path, bytes, sha256, rows, min_zoom, max_zoom, min_captured_at, max_captured_at, built_at}]}`. Same pointer, swap-last, re-reference and retention rules as 5.3. |
| Layer | `readings` |
| Geometry | one point per archived row (allowlisted unit, no excluded flag) |
| Properties | `row_key` (32 lowercase hex), `captured_at` (integer Unix seconds UTC), `value` (number, native unit), `unit`, `device_id` (omitted when NULL), `loader_id` (omitted when NULL) |
| Zoom | min zoom 13; max zoom from `tippecanoe -zg`, recorded in the index |
| Thinning | none: `--no-feature-limit --no-tile-size-limit`, no dropping, no clustering |
| Rebuild | only eras whose partitions changed in the manifest are rebuilt into the new `b<run_id>/` folder; the other eras' files are re-referenced from the index by their existing paths. Caching: `public, max-age=31536000, immutable` (5.3). Range requests (HTTP 206) work unchanged on a versioned path. |

`row_key` resolves a clicked point to its archive row; with a surrogate key the row's
`quality_flags` say so.

## 7. Versioning and access

| Rule | Definition |
|---|---|
| Freeze | everything under `archive/v1/`, `tiles/h3/v1/`, `tiles/pmtiles/v1/` follows this document. Adding a window year or a new `b<run_id>/` build folder is not a change. |
| Change | any column, type, field, path grammar, key or rule change is **v2**, built alongside under `…/v2/`; v1 stays readable until a human retires it. Never edited in place. |
| Public read | `tiles/` prefix only (D5). `archive/` (including quarantine and manifests) stays private; the API serves the manifest (`GET /archive/manifest`). |
| Writers | the archive job only (Connect, D3), with its own key pair. |

## 8. Fixtures

`archive/fixtures/`: four FAKE DATA examples (tile, tile index, manifest, quarantine row), three JSON Schemas, `validate.py`:

```
python -I archive/fixtures/validate.py
```

## 9. Rows to add to SPEC §4 and the registry

For the orchestrator to merge (this unit does not edit those files).

**SPEC §4, tier-1 row, Contents cell:** replace "`md5sum` unique" with "`row_key` unique
(`md5sum` when valid, else a documented surrogate, flagged; `md5sum` nullable). Rows with
impossible times or coordinates go to `archive/v1/quarantine/` with a reason. Layout:
[archive-spec.md](docs/historical/archive-spec.md)." Add under §4: "Source namespaces
`safecast_csv` (archive) and `safecast_rest` (REST captures) are never merged or
deduplicated against each other."

**docs/data-registry.md, amend:**

| name | change |
|---|---|
| archive/v1/ | notes: "`year=YYYY/` chunk-, delta-, compacted- files; dedupe on `row_key` (archive-spec §2); readers use the manifest's object list, never a glob." |
| tiles/index.json | rename to `tiles/h3/v1/index.json`; tiles live under `tiles/h3/v1/b<run_id>/` and the index points to the current build (5.3) |

**docs/data-registry.md, add:**

| name | kind | tier | owner | created_by | writer | reader | status | notes |
|---|---|---|---|---|---|---|---|---|
| archive/v1/quarantine/ | prefix | 1 raw | Tim | T-027 (H-03) | archive job | agents (audit only) | planned | Rejected rows with `reason`; never served, never aggregated. |
| archive/v1/runs/ | prefix | catalogue | Tim | T-027 (H-03) | archive job | agents | planned | Immutable per-run `manifest.json`. |
| tiles/pmtiles/v1/index.json | object | catalogue | Tim | T-029 (H-04b) | archive job | browser | planned | Mutable pointer: `current_build`, `previous_build`, PMTiles list with zoom range, era bounds, sha256; files live in `b<run_id>/`. |

## 10. Open questions for Tim

Resolved: caching (formerly question 3). Tim decided on 2026-10-23: versioned `b<run_id>/`
build folders, `immutable` caching, `index.json` as the pointer (5.3, 6).

1. Are there legitimate readings before 2011-03-01 (imported pre-Fukushima data)? This
   spec quarantines them.
2. `near_null_island`: include (this spec) or exclude like upstream's export?
3. Does `microsievert` map to `usv`? Not seen in the sample; excluded until decided.
4. `h3_r10` UBIGINT (spec) or BIGINT (DoD wording)?
