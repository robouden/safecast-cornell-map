# Serving the full Safecast archive: architecture options

*Research note, 2026-10-22. Scope: how to store and serve ~268 M Safecast
readings (lat, lon, captured_at, value, unit, device_id, md5sum) as a fast
public map at street, prefecture, national and world scale on a near-zero
budget. Baseline measurements (33.5 GB CSV, 7.3 GB zstd Parquet, DuckDB 1 to 4 s
per analytical query, ~8 s point lookup, 37 GB as a Postgres table) come from
[../data-architecture.md](../data-architecture.md) and are not re-measured here.*

## Digest

Nobody serving point data at this scale queries the raw rows on every map pan:
the working pattern in 2025-2026 (Overture, Foursquare OS Places, OpenAQ, ERA5,
and Safecast's own two maps) is "archive as columnar files in object storage,
plus precomputed per-zoom aggregates served as static files." For Safecast that
means a Parquet archive in Supabase Storage as the source of truth, a scheduled
Posit Connect job that builds per-unit H3 hexagon aggregates and a PMTiles file
of individual readings, and a small Postgres for recent data and for looking up
a reading by id. Putting all 268 M rows in Supabase Postgres works but costs
about 5x more per month, and the Postgres analytical extensions (pg_duckdb,
Analytics Buckets) are either not on managed Supabase or still alpha.

## Scores at a glance

Scale: 5 = best for Safecast. For "unit-mixing risk", 5 = lowest risk; for
"ops complexity", 5 = simplest.

| Category | A. Postgres only | B. Parquet + DuckDB + PG aggregates | C. PMTiles static tiles | D. H3 aggregates (+ DuckDB-WASM) | E. SQLite / Turso | F. PG analytics extensions |
|---|---|---|---|---|---|---|
| Monthly cost | 1 | 4 | 5 | 5 | 3 | 3 |
| Cold start / scale to zero | 2 | 3 | 5 | 5 | 4 | 2 |
| Street-level bbox latency | 4 | 3 | 5 | 3 | 3 | 2 |
| National / world view latency | 2 | 4 | 5 | 5 | 2 | 3 |
| Freshness / daily update path | 5 | 3 | 2 | 3 | 2 | 3 |
| Ops complexity (broker, no DB passwords) | 3 | 3 | 3 | 4 | 2 | 2 |
| Fit: Supabase + Posit Connect | 5 | 5 | 4 | 4 | 2 | 2 |
| Fit: React + Vite static SPA | 3 | 3 | 5 | 4 | 3 | 3 |
| Unit / detector mixing risk | 4 | 4 | 3 | 5 | 4 | 4 |
| Tooling maturity (2026) | 5 | 4 | 4 | 4 | 2 | 1 |
| Provenance back to source row | 5 | 4 | 3 | 3 | 4 | 4 |
| **Total (of 55)** | **39** | **40** | **44** | **45** | **31** | **29** |

The totals are a rough guide only. C and D are not rivals: the recommendation
below uses them together, on top of B's archive.

---

## A. Postgres + PostGIS only

**What it is.** Load every reading into one Supabase Postgres table with a
PostGIS geometry column and a GiST (Generalized Search Tree, the spatial index
type) index. The Plumber API (R web service) runs bbox and aggregate SQL per
request; materialized views hold coarse aggregates.

**Who does it at scale.** OpenAQ's live platform is PostgreSQL with
TimescaleDB and PostGIS, with the long-term archive pushed out to S3 as files
([OpenAQ archive docs](https://docs.openaq.org/docs/accessing-openaq-archive-data)).
Note that even they do not keep the full history only in Postgres.

**For Safecast.** 37 GB table plus indexes. The Micro instance (1 GB RAM) cannot
keep the index hot. Supabase lists Large compute (8 GB RAM) at $110/month and
Medium at $60/month, billed hourly, with $10 of compute credit included on paid
plans ([Supabase pricing](https://supabase.com/pricing)). The Pro plan base fee
on that page is $25/month, not the $20 assumed in the brief (check the bill).

- Cost **1**: needs Medium/Large compute plus ~45+ GB disk, roughly $85-130/month extra.
- Scale to zero **2**: the database runs 24/7 whether anyone looks at the map.
- Street bbox **4**: GiST index on a hot cache answers small boxes in milliseconds.
- National/world **2**: on-the-fly aggregation over 268 M rows is slow; needs materialized views.
- Freshness **5**: daily INSERT and a pg_cron refresh is the simplest update path ([Supabase Cron](https://supabase.com/docs/guides/cron)).
- Ops **3**: familiar SQL via `safecast_ddl`/`safecast_execute`, but bulk-loading 268 M rows through a broker is slow and painful.
- Fit Supabase/Connect **5**: this is what the stack was set up for.
- Fit SPA **3**: every view needs an API round trip.
- Unit mixing **4**: `GROUP BY unit, device_id` is trivial, but nothing forces it.
- Maturity **5**: PostGIS is the reference spatial database.
- Provenance **5**: each displayed point is a row with its md5sum.

**Strengths.** One system, strongest provenance, easiest freshness.
**Weaknesses.** Cost, always-on, world view still needs precomputation anyway.
**Biggest risk.** The bill: a ~$110+/month compute tier for a public map that
is idle most of the day.

## B. Parquet archive + DuckDB server-side + small Postgres serving tables

**What it is.** The archive lives as year-partitioned zstd Parquet (7.3 GB) in
Supabase Storage. DuckDB, an in-process analytical database, runs inside the
Plumber or FastAPI process on Connect and queries those files. Precomputed
aggregates (a few million rows) live in Postgres for the map.

**Who does it at scale.** Overture Maps ships GeoParquet with a per-row `bbox`
struct column and rows sorted by a level-8 geohash so readers can skip row
groups ([Wherobots on Overture](https://wherobots.com/blog/overture-maps-data-cloud-native-geoparquet-apache-sedona),
[GeoParquet spatial-index guide](https://geoparquet.org/geoparquet-io/concepts/spatial-indices)).
Foursquare OS Places publishes ~100 M POIs (points of interest) monthly as
Parquet / zstd GeoParquet on S3 ([Foursquare release notes](https://docs.foursquare.com/data-products/docs/places-release-notes),
[Willison](https://simonwillison.net/2024/Nov/20/foursquare-open-source-places)).

**For Safecast.** Re-write the Parquet sorted by a spatial key (geohash or H3)
within each year, with a bbox column, so a street-level query reads a few row
groups instead of a whole year. The ~8 s point lookup in our measurement is
what an unsorted file costs; sorting is the fix (UNVERIFIED for our data until
re-measured).

- Cost **4**: Storage is already paid for; Micro compute is enough for aggregate tables.
- Scale to zero **3**: Connect processes can idle down, but the first query pays process start plus DuckDB file open.
- Street bbox **3**: 1-4 s today; sub-second only after spatial sorting (UNVERIFIED).
- National/world **4**: served from small Postgres aggregate tables.
- Freshness **3**: daily new rows go to Postgres; a weekly job appends a Parquet file and rebuilds aggregates.
- Ops **3**: two engines to understand; Storage writes need the builder token.
- Fit Supabase/Connect **5**: uses only things we have.
- Fit SPA **3**: still API-mediated.
- Unit mixing **4**: aggregation is our own SQL, so per-unit grouping is easy to enforce.
- Maturity **4**: DuckDB and Parquet are mainstream; DuckDB's spatial extension is younger.
- Provenance **4**: md5sum stays in the archive (but it is 4.6 of the 7.3 GB).

**Biggest risk.** The API process on Connect becomes the bottleneck: every
street-level pan is a DuckDB scan over remote files.

## C. Static pre-aggregated tiles: PMTiles

**What it is.** PMTiles is a single-file archive of a whole tile pyramid
(every zoom level, x, y). The browser fetches only the bytes for the tiles it
needs with HTTP range requests (asking for a byte span of a file), so there is
no tile server at all
([Protomaps PMTiles docs](https://docs.protomaps.com/pmtiles/)). MapLibre GL
(open-source WebGL map library) reads it via a `pmtiles://` protocol
([MapLibre PMTiles](https://maplibre.org/flutter-maplibre-gl/advanced/pmtiles/)).
Tiles are built by tippecanoe, which is actively maintained by Felt, writes
`.pmtiles` directly, and has point-thinning options:
`--drop-densest-as-needed`, `--cluster-densest-as-needed`, and
`--accumulate-attribute` (sum/mean/max/count of dropped points onto survivors)
([felt/tippecanoe](https://github.com/felt/tippecanoe)).

**Who does it at scale.** Protomaps serves global basemaps this way and notes
that a ~300 M-tile global pyramid as separate files would cost ~$1,500 in S3
request fees to upload, versus one PMTiles file
([Protomaps docs](https://docs.protomaps.com/pmtiles/)). Safecast's own older
production map serves pre-rendered raster tiles from S3
([Safecast/Tilemap](https://github.com/Safecast/Tilemap)).

**For Safecast.** One PMTiles file per unit family (for example `cpm`,
`usv`), points only at z12+ carrying `id`, `value`, `captured_at`,
`device_id`; aggregates (from D) at lower zooms. Public Supabase bucket, since
the data is CC0. Supabase Storage has supported byte ranges since 2021
([storage#20](https://github.com/supabase/storage/issues/20)), but open issues
report a missing `Accept-Ranges` header on the S3 endpoint and edge cases with
`If-Range` and mixed-case range units
([#1489](https://github.com/supabase/storage/issues/1489),
[#1570](https://github.com/supabase/storage/issues/1570),
[#1475](https://github.com/supabase/storage/issues/1475)). Whether the Smart
CDN (on by default for Pro, [Smart CDN docs](https://supabase.com/docs/guides/storage/cdn/smart-cdn))
caches 206 partial responses is UNVERIFIED: test with
`curl -H "Range: bytes=0-1023"` against a public object first.

- Cost **5**: a few GB in Storage; Pro includes 250 GB cached egress, then $0.03/GB ([pricing](https://supabase.com/pricing)).
- Scale to zero **5**: no process to wake; idle cost is storage only.
- Street bbox **5**: one or a few tile fetches from the CDN.
- National/world **5**: same, from the low-zoom tiles.
- Freshness **2**: PMTiles is read-only; any change means rewriting the whole file ([Protomaps](https://docs.protomaps.com/pmtiles/)). Mitigation: monthly base file plus a small "recent" layer from Postgres.
- Ops **3**: tippecanoe is a C++ binary; whether Connect's job image has it is UNVERIFIED (may need a Python wheel or GitHub Actions build instead).
- Fit Supabase/Connect **4**: Storage hosts it; Connect only builds it.
- Fit SPA **5**: MapLibre plus a JS library, no backend call.
- Unit mixing **3**: tippecanoe's `--accumulate-attribute value:mean` will happily average cpm from different detectors unless we split files per unit.
- Maturity **4**: PMTiles v3 and tippecanoe are widely used; Supabase range edge cases are open.
- Provenance **3**: thinned zoom levels hide individual readings; full-zoom tiles keep `id`.

**Biggest risk.** Silent thinning: at mid zooms tippecanoe drops points to fit
the 500 KB tile budget, so the map can show "no reading here" where one exists.
Every non-max zoom must be labelled as a derived/thinned view.

## D. H3 hexagon aggregate tables, browser-rendered

**What it is.** H3 is Uber's hierarchical hexagon grid. Average cell area is
~1,770 km² at resolution 4, ~5.16 km² at resolution 7, and ~0.105 km² at
resolution 9 ([H3 cell statistics](https://h3geo.org/docs/core-library/restable/)).
Precompute, per cell, per unit, per device model and per period: count,
median, p95, min, max, first/last captured_at. deck.gl's `H3HexagonLayer`
draws them in the browser from a list of cell ids
([deck.gl docs](https://deck.gl/docs/api-reference/geo-layers/h3-hexagon-layer)).
Optionally DuckDB-WASM (DuckDB compiled to WebAssembly) queries those Parquet
files directly from the browser over range requests
([DuckDB-Wasm](https://duckdb.org/2021/10/29/duckdb-wasm)).

**Who does it at scale.** Safecast's newer Go map precomputes markers per zoom
level (111 M readings into 518 M markers over 20 zooms, per the brief) and
clusters them by zoom ([safecast-new-map wiki](https://zff.dev/Safecast/safecast-new-map/wiki/Map-Features)).
H3 aggregation in deck.gl is a standard CARTO pattern
([CARTO H3 cluster example](https://docs.carto.com/~/changes/PgVqO5KPaIsKNkRCprIQ/carto-for-developers/carto-for-deck.gl/examples/clustering-and-aggregation/h3-cluster-layer)).

**For Safecast.** A Connect job uses DuckDB (with the H3 community extension;
UNVERIFIED that it installs on Connect) to write `agg_h3_r{4,6,8,10}` Parquet
files, a few MB to a few hundred MB each (sizes UNVERIFIED), into Storage, and
loads the coarse ones into Postgres for the API. `h3-pg` exists
([h3-pg](https://access.crunchydata.com/documentation/h3-pg/4.5.0/)) but its
availability on managed Supabase is UNVERIFIED.

- Cost **5**: static files plus small tables.
- Scale to zero **5**: static.
- Street bbox **3**: resolution 10-11 hexes (~15 m-65 m) approximate street level but are not individual readings.
- National/world **5**: a few thousand hexes per screen.
- Freshness **3**: daily recompute of only the touched cells is cheap; whole-file rewrite weekly.
- Ops **4**: one job, plain GROUP BY SQL, no tile toolchain.
- Fit Supabase/Connect **4**: Storage plus Connect job; Postgres H3 support unknown.
- Fit SPA **4**: deck.gl overlays MapLibre; DuckDB-WASM adds several MB to the bundle (UNVERIFIED size).
- Unit mixing **5**: the grouping keys *are* the safeguard; make `unit` part of the primary key.
- Maturity **4**: H3 and deck.gl are mature; DuckDB-WASM range-read performance is mostly documented in 2021 sources.
- Provenance **3**: a hex is derived by definition; each cell can store the source file and a query to list its rows.

**Biggest risk.** Mis-reading derived cells as measurements. The legend, tooltip
and export must say "median of N readings, unit X, devices Y."

## E. Embedded / edge SQL: SQLite, libSQL (Turso), sql.js-httpvfs

**What it is.** Ship a SQLite file with an R-tree index and either (1) query it
from the browser with sql.js-httpvfs, which pages the database in over HTTP
range requests ([sql.js-httpvfs](https://github.com/phiresky/sql.js-httpvfs)),
or (2) host it on Turso, a managed libSQL (SQLite fork) service.

**Evidence.** sql.js-httpvfs works well only "if your database and indexes are
structured well", and its last push was August 2024
([ecosyste.ms listing](https://awesome.ecosyste.ms/projects/github.com%2Fphiresky%2Fsql.js-httpvfs)).
Turso's free tier is reported as 5 GB storage and 500 M rows read per month,
Developer $4.99/month for 9 GB ([toolradar](https://toolradar.com/tools/turso/pricing),
[xpay snapshot](https://www.xpay.sh/agent-ready-index/turso-software/));
UNVERIFIED against Turso's own pricing page.

- Cost **3**: static file is free; Turso would need a paid tier for ~10+ GB.
- Scale to zero **4**: static file version has no server.
- Street bbox **3**: R-tree lookups over range requests are OK; many round trips per query.
- National/world **2**: SQLite is row-oriented; world aggregates still need precomputation.
- Freshness **2**: rebuilding and re-uploading a multi-GB file.
- Ops **2**: Turso is a vendor outside the research-mcp broker, so it breaks the no-passwords model.
- Fit Supabase/Connect **2**: duplicates what Supabase already provides.
- Fit SPA **3**: works, but adds a worker and a WASM engine.
- Unit mixing **4**: our own SQL.
- Maturity **2**: sql.js-httpvfs is a clever but quiet single-author project.
- Provenance **4**: rows are raw readings.

**Biggest risk.** Adding a fourth vendor and a credential outside the broker
for no capability we lack.

## F. Postgres analytical extensions on Supabase

**What is actually available (2026-10).**
- **pg_duckdb** (DuckDB inside Postgres): a third-party blog says it is not
  offered on managed Supabase ([Supascale](https://www.supascale.app/blog/accelerating-analytics-with-pgduckdb-for-selfhosted-supabase));
  an informal comment claims otherwise ([discussion #679](https://github.com/orgs/supabase/discussions/679)).
  Not on Supabase's documented extension list as far as I could find: treat as
  **not available** (UNVERIFIED either way). Supabase hired a Hydra co-founder
  (Hydra co-developed pg_duckdb) to build "Supabase Warehouse"
  ([March 2026 update](https://github.com/orgs/supabase/discussions/43465)), so
  watch this space.
- **pg_mooncake** requires pg_duckdb and is beta/experimental
  ([Neon docs](https://neon.com/docs/extensions/pg_mooncake)). Not on Supabase (UNVERIFIED).
- **pg_parquet** (COPY to/from Parquet on S3): exists ([CrunchyData/pg_parquet](https://github.com/CrunchyData/pg_parquet));
  no evidence Supabase ships it.
- **Analytics Buckets**: Iceberg tables on Amazon S3 Tables, public alpha since
  late 2025, "expect rapid changes... and possible breaking updates"
  ([Supabase docs](https://supabase.com/docs/guides/storage/analytics/introduction),
  [changelog](https://supabase.com/changelog/40116-public-alpha-manage-analytics-buckets-from-the-dashboard)).
  Postgres reads them through the Iceberg wrapper, a FDW (foreign data
  wrapper: a way to query outside data as if it were a table), which supports
  SELECT and append-only INSERT with filter pushdown, but no UPDATE or DELETE
  ([Iceberg wrapper](https://supabase.com/docs/guides/database/extensions/wrappers/iceberg)).

- Cost **3**: alpha pricing unclear; queries still use the Micro instance's CPU.
- Scale to zero **2**: always-on database.
- Street bbox **2**: an FDW scan over Iceberg from a 1 GB instance will be slow (UNVERIFIED).
- National/world **3**: possible with pushdown on partition keys.
- Freshness **3**: append-only inserts fit a daily feed.
- Ops **2**: alpha feature with breaking changes; broker scope for it does not exist.
- Fit Supabase/Connect **2**: native on paper, alpha in practice.
- Fit SPA **3**: API-mediated.
- Unit mixing **4**: our SQL.
- Maturity **1**: alpha.
- Provenance **4**: raw rows retained.

**Biggest risk.** Building on an alpha whose API changes under a student team
mid-semester.

---

## Comparable domains

- **Weather and climate (ERA5).** Google's ARCO-ERA5 (analysis-ready,
  cloud-optimized) stores hourly 0.25° ERA5 reanalysis as Zarr (a chunked
  array format for object storage) in a public bucket, updated monthly
  ([google-research/arco-era5](https://github.com/google-research/arco-era5)).
  Lesson: gridded data goes to chunked arrays. Safecast is irregular points,
  so Zarr does not fit directly, but an H3 or regular-grid aggregate could be
  stored the same way.
- **OpenAQ (air quality).** Live API on PostgreSQL + TimescaleDB + PostGIS;
  the archive is daily gzipped CSV on S3 in Hive-style
  `key=value` partitions (location, year, month), queried with AWS Athena
  ([OpenAQ archive](https://docs.openaq.org/docs/accessing-openaq-archive-data),
  [Athena guide](https://docs.openaq.org/docs/querying-with-aws-athena)).
  This is architecture B almost exactly, with CSV where we would use Parquet.
- **Sensor.Community.** Over 20 billion records (~1.67 TB uncompressed),
  distributed as monthly zstd CSV on S3 and demoed in ClickHouse
  ([ClickHouse sample dataset](https://clickhouse.com/docs/get-started/sample-datasets/environmental-sensors)).
  Seventy times our size, still served as files plus a columnar engine.
- **PurpleAir.** Historical data is a paid API billed in "points" (reported as
  100,000 points per $1); UNVERIFIED against the official pricing page
  ([NOAA PSL note](https://psl.noaa.gov/repository/point/purpleair_index.html)).
  A cautionary contrast: CC0 Safecast should stay free to bulk-download.
- **Overture Maps / Foursquare OS Places.** GeoParquet with bbox columns,
  spatially sorted rows, and (for Foursquare) a geospatially partitioned copy
  on Source Cooperative ([Fused FSQ copy](https://source.coop/fused/fsq-os-places)).
  This is the template for how our Parquet archive should be laid out.
- **Rust GIS / GeoArrow.** geoarrow-rs reached v0.2 in 2024 with GeoParquet
  read/write ([Development Seed](https://developmentseed.org/blog/2024-03-29-new-in-lonboard));
  Lonboard (Python, Jupyter) renders GeoArrow through deck.gl; the R wrapper
  `deckglgeoarrow` is at 0.0.2 (July 2026) and renders only native GeoArrow
  encodings, not WKB ([CRAN](https://cran.r-project.org/web/packages/deckglgeoarrow/index.html)).
  Verdict: not production-ready as our serving layer. DuckDB already writes
  GeoParquet, and `@geoarrow/deck.gl-layers` is worth a spike for fast point
  rendering, but nothing in the plan should depend on geoarrow-rs.

## Recommendation

**Build C + D on top of B's archive.** Concretely:

1. **Archive (B).** Re-write the Parquet in Storage sorted by a spatial key
   within each year, with a bbox column (Overture pattern). It stays the single
   source of truth and the bulk-download product. Re-measure the point lookup.
2. **World / national / prefecture (D).** A scheduled Connect job (DuckDB)
   writes H3 aggregates at resolutions 4, 6, 8 keyed by `(cell, unit,
   device_model, period)`, as Parquet in a public bucket; coarse levels also
   loaded into Postgres for the API. Rendered with deck.gl. Every cell is
   labelled as derived, with N and unit.
3. **Street level (C).** One PMTiles file per unit with individual readings at
   z13+ (each carrying its `id`), built monthly by tippecanoe, served from a
   public bucket. Below z13, use D, not tippecanoe thinning.
4. **Freshness and provenance (A, small).** Postgres on Micro holds the last
   ~90 days of readings and the id-to-source lookup; the SPA overlays "recent"
   points from the API on top of the static layers.

This keeps compute at Micro, idles at storage cost only, and makes per-unit
grouping structural instead of a convention.

**Fallback 1: B alone.** If the Supabase range-request/CDN test fails or
tippecanoe will not run in the build job, serve street level through the
Plumber API with DuckDB over the spatially sorted Parquet and keep D's
aggregates in Postgres. Slower pans (seconds), same cost.

**Fallback 2: A, trimmed.** If the team cannot operate a file pipeline,
put only aggregates plus the most recent N years in Postgres on Small/Medium
compute ($15-60/month, [pricing](https://supabase.com/pricing)), and offer the
full history only as Parquet downloads.

**Next action:** run `curl -I -H "Range: bytes=0-1023"` twice against a small
test file in a public Supabase bucket and confirm a `206` response and a
`cf-cache-status: HIT` on the second call, before committing to C.

## Sources

All accessed 2026-10-22.

- Supabase pricing: https://supabase.com/pricing
- Supabase Analytics Buckets docs: https://supabase.com/docs/guides/storage/analytics/introduction
- Supabase Analytics Buckets public alpha changelog: https://supabase.com/changelog/40116-public-alpha-manage-analytics-buckets-from-the-dashboard
- Supabase Analytics Buckets blog: https://supabase.com/blog/analytics-buckets
- Supabase Iceberg wrapper: https://supabase.com/docs/guides/database/extensions/wrappers/iceberg
- Supabase extensions overview: https://supabase.com/docs/guides/database/extensions
- Supabase Cron: https://supabase.com/docs/guides/cron
- Supabase Smart CDN: https://supabase.com/docs/guides/storage/cdn/smart-cdn
- supabase/storage issues #20, #1489, #1570, #1475: https://github.com/supabase/storage/issues/20 , https://github.com/supabase/storage/issues/1489 , https://github.com/supabase/storage/issues/1570 , https://github.com/supabase/storage/issues/1475
- Supabase "Vote for Postgres extensions" discussion: https://github.com/orgs/supabase/discussions/679
- Supabase developer update March 2026: https://github.com/orgs/supabase/discussions/43465
- Supascale on pg_duckdb and Supabase: https://www.supascale.app/blog/accelerating-analytics-with-pgduckdb-for-selfhosted-supabase
- Neon pg_mooncake docs: https://neon.com/docs/extensions/pg_mooncake
- CrunchyData pg_parquet: https://github.com/CrunchyData/pg_parquet
- Protomaps PMTiles docs: https://docs.protomaps.com/pmtiles/
- MapLibre PMTiles: https://maplibre.org/flutter-maplibre-gl/advanced/pmtiles/
- felt/tippecanoe: https://github.com/felt/tippecanoe
- Safecast Tilemap: https://github.com/Safecast/Tilemap
- safecast-new-map wiki: https://zff.dev/Safecast/safecast-new-map/wiki/Map-Features
- H3 cell statistics: https://h3geo.org/docs/core-library/restable/
- h3-pg docs: https://access.crunchydata.com/documentation/h3-pg/4.5.0/
- deck.gl H3HexagonLayer: https://deck.gl/docs/api-reference/geo-layers/h3-hexagon-layer
- CARTO H3 cluster example: https://docs.carto.com/~/changes/PgVqO5KPaIsKNkRCprIQ/carto-for-developers/carto-for-deck.gl/examples/clustering-and-aggregation/h3-cluster-layer
- DuckDB-Wasm announcement: https://duckdb.org/2021/10/29/duckdb-wasm
- sql.js-httpvfs: https://github.com/phiresky/sql.js-httpvfs and https://awesome.ecosyste.ms/projects/github.com%2Fphiresky%2Fsql.js-httpvfs
- Turso pricing (third-party): https://toolradar.com/tools/turso/pricing , https://www.xpay.sh/agent-ready-index/turso-software/
- Wherobots on Overture GeoParquet: https://wherobots.com/blog/overture-maps-data-cloud-native-geoparquet-apache-sedona
- GeoParquet spatial performance: https://geoparquet.org/geoparquet-io/concepts/spatial-indices
- Foursquare OS Places release notes: https://docs.foursquare.com/data-products/docs/places-release-notes
- Simon Willison on FSQ OS Places: https://simonwillison.net/2024/Nov/20/foursquare-open-source-places
- Fused FSQ OS Places on Source Cooperative: https://source.coop/fused/fsq-os-places
- OpenAQ archive: https://docs.openaq.org/docs/accessing-openaq-archive-data
- OpenAQ Athena guide: https://docs.openaq.org/docs/querying-with-aws-athena
- ClickHouse Sensor.Community dataset: https://clickhouse.com/docs/get-started/sample-datasets/environmental-sensors
- NOAA PSL PurpleAir note: https://psl.noaa.gov/repository/point/purpleair_index.html
- ARCO-ERA5: https://github.com/google-research/arco-era5
- Development Seed, Lonboard + geoarrow-rs: https://developmentseed.org/blog/2024-03-29-new-in-lonboard
- deckglgeoarrow on CRAN: https://cran.r-project.org/web/packages/deckglgeoarrow/index.html

Safecast data is CC0; every view built from this plan names
[Safecast](https://safecast.org) and links to it.
