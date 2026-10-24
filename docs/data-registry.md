# Data registry

**Status: DRAFT for ratification at the T-003 meeting (Cici, Kelan, Suprita, Tim).**
Drafted under CONTRACT task T-020 (plan task P-01) on 2026-10-22. Nothing in this
file is ratified until the `ratified_by:` line in [SPEC.md §4](../SPEC.md) carries
names and a date.

## What this is

The single list of every place Safecast data lives or is served from: Postgres
tables, Storage bucket prefixes, Plumber API routes and Posit Connect content
items. SPEC §4 says what the data model *is*; this file says which concrete
objects exist, who owns each one, who writes it, who reads it, and whether it is
live yet. It exists because three paths to the same data were built in parallel
without one list to check against
([plan §3](historical/PLAN-2026-10-22-historical-data.md)).

## The rule

**Nothing is created unless its row is here first.** A migration that creates a
table, a job that writes a new bucket prefix, a new route in `api/plumber.R`, a
new Connect content item: each needs a row in this file, merged into `dev` (or in
the same PR, reviewed together), before the object exists. This is CONTRACT
header rule 11 (create, never clobber): a task may *create* only what is listed
here, and never `ALTER`s, `DROP`s, `TRUNCATE`s, `DELETE`s from or `UPDATE`s a
table or bucket path outside its own `owns:`. An object that went live before its
row was reviewed (PR 48's tables, for example) is listed with status
`live-unmerged` and recorded as a deviation in its task's `progress`, not hidden.

The hooks (T-021) and CI (T-022) read the fenced `registry:` YAML block at the
end of this file. The human tables and the YAML block must list the same names.

## How to add a row

1. In your feature branch, add one row to the right table below **and** the
   name to the matching list in the `registry:` block at the end.
2. Fill every column. `owner` is a first name. `created_by` is the CONTRACT task
   id or PR number that creates it. New rows start as `planned` or `proposed`.
3. Open the PR into `dev`. A teammate reviews the row with the code that
   creates the object. Status moves to `live` in the PR that ships it.
4. Retiring something: change status to `retiring` and name the replacement in
   `notes`. The owner moves it; nothing is deleted (it goes to `old/`, or stays
   in place with a note).

## Column vocabulary

- **tier**: `1 raw` (as landed, never edited) | `2 canonical` (typed, deduplicated,
  what the app reads) | `3 aggregate` (derived, rebuildable) | `catalogue`
  (describes datasets, devices, files) | `ops` (bookkeeping, extensions,
  deployment) | `test`.
- **status**: `live` | `live-unmerged` (exists in the live database but its PR
  is not merged) | `planned` (a CONTRACT task will create it) | `proposed` (named
  in a design doc, decided at T-003 or later) | `retiring` | `test`.
- People are named by first name only. "broker" means the research-mcp tools.

## Tables (Postgres, schema `public`)

Live list verified 2026-10-22 with `safecast_query` on
`information_schema.tables where table_schema='public'` (10 rows, including two
PostGIS views). PostGIS 3.3.7 and pg_cron 1.6.4 are installed (`pg_extension`).

| name | kind | tier | owner | created_by | writer | reader | status | notes |
|---|---|---|---|---|---|---|---|---|
| measurements_slice | table | 2 canonical | Cici | T-008 (migration 20261009000000) | T-008 loader via broker `safecast_execute` | `GET /measurements` | live | 828 rows, one day near Fukushima. D2 proposal: retire after Insights reads `GET /map/measurements`; the move is Cici's, after T-003. |
| map_observations | table (partitioned by `captured_at`) | 2 canonical | Kelan | PR 48 (migration 20261022144832) | Kelan's REST import via broker | `GET /map/measurements` (PR 50) | live-unmerged | Applied to the live database before PR 48 merged; a recorded deviation. PostGIS `location` column. D2 proposal: the canonical recent-data table. |
| map_observations_2024 | table (partition) | 2 canonical | Kelan | PR 48 | Kelan's REST import | via `map_observations` | live-unmerged | Yearly partition. Each new yearly partition needs its own row. |
| map_datasets | table | catalogue | Kelan | PR 48 | Kelan's import | API | live-unmerged | Dataset scopes (cities are scopes, not tables). |
| map_dataset_records | table | catalogue | Kelan | PR 48 | Kelan's import | API | live-unmerged | Dataset membership. |
| rmcp_probe | table | test | Tim | research-mcp broker setup | broker probe | broker probe | test | Broker connectivity check. |
| rmcp_builder_test | table | test | Tim | research-mcp broker setup | broker builder-token check | broker | test | Broker write-scope check. |
| spatial_ref_sys | table | ops | Tim | PostGIS 3.3.7 extension | PostGIS | PostGIS | live | Extension-owned; never edited by hand. |
| geography_columns | view | ops | Tim | PostGIS 3.3.7 extension | PostGIS | PostGIS | live | Extension view. |
| geometry_columns | view | ops | Tim | PostGIS 3.3.7 extension | PostGIS | PostGIS | live | Extension view. |
| devices | table | catalogue | Tim | T-025 (migration 20261023000000) | T-025 loader via broker | API, aggregator | live | Applied 2026-10-23 via the broker (T-025); 285 Safecast devices, RLS on, no anon access. |
| conversion_factors | table | catalogue | Tim | T-025 (migration 20261023000000) | T-025 loader via broker | API (read-time conversion) | live | Applied 2026-10-23 via the broker (T-025); 33 sourced cpm-per-µSv/h rows, all unconfirmed until Safecast fills `confirmed_by`; never used for conversion until then. |
| h3_agg_coarse | table | 3 aggregate | Tim | T-028 (H-04) | archive job | `GET /tiles` | planned | H3 res 2-6, per unit, derived. |
| ingest_runs | table | ops | Tim | T-028 (H-04) | every ingest job | agents, `GET /archive/manifest` | planned | One row per run: source, window, rows seen/inserted/rejected and why. Kelan's plan names the same role; one shared table is an open question for T-003. |
| suprita_devices | table | 2 canonical | Suprita | aggregator doc §4 | hourly job | aggregator | proposed | Name is a placeholder until T-003. |
| suprita_readings_recent | table | 2 canonical | Suprita | aggregator doc §4 | hourly job | aggregator | proposed | Last 30-90 days of cpm, keyed on Safecast `id`. Overlaps `map_observations`; the D2 proposal reconciles them. |
| suprita_device_hourly | table | 3 aggregate | Suprita | aggregator doc §4 | hourly job (pg_cron) | API | proposed | Per-device hourly summary. |
| suprita_device_daily | table | 3 aggregate | Suprita | aggregator doc §4 | hourly job (pg_cron) | API | proposed | Per-device daily summary. |
| suprita_device_latest | table | 3 aggregate | Suprita | aggregator doc §4 | hourly job (pg_cron) | API | proposed | Per-device latest value and percentiles. D2 proposal: these summaries move to Postgres behind Plumber. |
| map_cell_counts | table | 3 aggregate | Kelan | Japan map storage plan (PR 47 branch) | Kelan's aggregate job | API | proposed | Grid-cell counts per dataset version; overlaps `h3_agg_coarse`, decided at T-003. |

## Bucket prefixes (Supabase Storage, bucket `safecast`, private)

| name | kind | tier | owner | created_by | writer | reader | status | notes |
|---|---|---|---|---|---|---|---|---|
| japan/summary/ | prefix | 3 aggregate | Suprita | Suprita's aggregator (hourly job) | Suprita's job | Suprita's FastAPI item | live | 8 files under `2026-10-20/`; `japan/summary/latest.json` is the one overwritten pointer. |
| japan/raw/ | prefix | 1 raw | Suprita | aggregator doc §3 | hourly job | hourly job | proposed | Timestamped CSV, never overwritten. |
| japan/readings/ | prefix | 2 canonical | Suprita | aggregator doc §3 | hourly job | hourly job | proposed | Cleaned CSV per run. |
| tokyo/realtime/ | prefix | test | Suprita | test upload | broker `safecast_storage_put` | none | test | 127-row test upload; stays in place. |
| t009-storage-test/ | prefix | test | Cici | SPEC §6.1 storage-source test | broker `safecast_storage_put` | `GET /measurements` with `MEASUREMENTS_SOURCE=supabase_storage` | test | Objects under `2026-10-20/`. |
| tiles/_probe/ | prefix | test | Tim | T-024 (H-01) | T-024 probe | T-024 range-request check | test | Probe object for the 206 Partial Content gate. |
| archive/v1/ | prefix | 1 raw | Tim | T-027 (H-03) | archive job (Connect) | DuckDB jobs, exports | live | 348 Parquet chunks (<= 45 MB), 268,392,167 rows, loaded 2026-10-23; read with a signed URL ([guide](historical/README.md)). `year=YYYY/` chunk-, delta- and compacted- files; dedupe on `row_key` ([archive-spec](historical/archive-spec.md) §2); readers use the manifest's object list, never a glob. |
| archive/v1/quarantine/ | prefix | 1 raw | Tim | T-027 (H-03) | archive job | agents (audit only) | live | 1 file. Rejected rows with `reason`; never served, never aggregated. |
| archive/v1/runs/ | prefix | catalogue | Tim | T-027 (H-03) | archive job | agents | live | Immutable per-run manifest.json; first run `runs/20261023T014905Z/`. |
| archive/v1/manifest.json | object | catalogue | Tim | T-027 (H-03) | archive job | `GET /archive/manifest`, agents | live | Every archive file, row counts, upload-time watermark. |
| tiles/h3/v1/ | prefix | 3 aggregate | Tim | T-028 (H-04) | archive job | browser (public read, D5) | live | Current: world build `b20261024T023957Z` (49,546 objects, 739 MB; 18 windows: `all`, `y2011`..`y2026`, `recent5y`; res 8 for `all` and `recent5y` only, D7), live 2026-10-24; previous: world `all`-only build `b20261023T174011Z`; Japan build `b20261023T171358Z` kept. H3 res 2/4/6/8 JSON keyed by parent cell, per unit, `"derived": true`. Each build writes `b<run_id>/r{res}/{window}/{parent}.json`; objects are write-once, `Cache-Control: public, max-age=31536000, immutable`. Old builds kept until a human removes them (GATE 3). |
| tiles/pmtiles/v1/ | prefix | 3 aggregate | Tim | T-029 (H-04b) | archive job | browser (range requests) | planned | One PMTiles file per unit and era in `b<run_id>/{unit}-{era}.pmtiles`; individual readings, z13+. Write-once, `immutable` caching; changed eras only, others re-referenced by the index. |
| tiles/h3/v1/index.json | object | catalogue | Tim | T-028 (H-04) | archive job | browser, agents | live | Mutable pointer, `max-age=60`: `current_build`, `previous_build`, `built_at`, and per-object full path, sha256, bytes and over-budget flag. Written last in a build; readers fetch it first. |
| tiles/h3/v1/current.json | object | catalogue | Tim | T-043 (M-01) | archive job | browser, agents | live | Tiny pointer (under 2 KB), mutable, `Cache-Control: public, max-age=60`: `current_build`, `previous_build`, `built_at`, `resolutions`, `windows`, `parents_path`, `index_path`, `total_objects`, credit. What a browser fetches first, instead of the 6.9 MB `index.json`. Written last in a build, after `index.json` and `parents.json` ([archive-spec](historical/archive-spec.md) §5.4). Live since 2026-10-23 (527 bytes). |
| tiles/h3/v1/b<run>/parents.json | object | catalogue | Tim | T-043 (M-01) | archive job | browser, agents | live | Per window and resolution, the sorted parent ids that have a tile object (world build `b20261023T174011Z`, window `all`: 1 / 98 / 2,144 / 31,214 for res 2 / 4 / 6 / 8, about 600 KB). Write-once, `Cache-Control: public, max-age=31536000, immutable`. A tile not listed is an empty area, never an error; clients must not request it. Live since 2026-10-23 (602,535 bytes, about 87 KB gzip-served). |
| tiles/pmtiles/v1/index.json | object | catalogue | Tim | T-029 (H-04b) | archive job | browser | planned | Mutable pointer, `max-age=60`: `current_build`, `previous_build`, PMTiles list with full path, zoom range, era bounds, sha256. Written last in a build. |
| safecast-tiles | bucket (public) | 3 aggregate | Tim | T-038 (S-07) | archive job | anyone, no credentials | live | Public-read bucket for the `tiles/` objects only; `archive/` stays in private bucket `safecast`. A duplicate Japan copy under `safecast-tiles/h3/` is a wrong-prefix leftover, not part of the layout; Tim decides on deletion. |

## API routes (Plumber, `api/plumber.R`, both tiers)

| name | kind | tier | owner | created_by | writer | reader | status | notes |
|---|---|---|---|---|---|---|---|---|
| GET /health | route | ops | Tim | scaffold | none | CI verify, monitors | live | Liveness. |
| GET /version | route | ops | Tim | scaffold | none | humans, CI | live | App and R version. |
| GET /measurements | route | 2 canonical | Cici | T-008 | none | SPA (Insights, Explore Map) | live | Live on dev. Reads `measurements_slice` (or Storage per SPEC §6.1). |
| GET /map/measurements | route | 2 canonical | Kelan | PR 50 | none | SPA (slice map) | planned | Unmerged PR 50, not deployed. Reads `map_observations`. |
| GET /tiles | route | 3 aggregate | Tim | T-030 (H-06) | none | SPA (archive map) | planned | Reads `h3_agg_coarse`. |
| GET /archive/manifest | route | catalogue | Tim | T-030 (H-06) | none | SPA, agents | planned | Serves `archive/v1/manifest.json`. |
| GET /archive/export | route | 1 raw | Tim | T-034 (H-10) | none | SPA, researchers | planned | Bounded export; deferred until T-031 is live. |

## Connect content items (connect.systems-apps.com)

| name | kind | tier | owner | created_by | writer | reader | status | notes |
|---|---|---|---|---|---|---|---|---|
| safecast-web | static | ops | Tim | connect-target.yaml | CI on `main` | public | live | GUID `dc8b50b5-8aa4-4cc3-a726-f2238783cb86`, `/safecast/`. |
| safecast-api | api | ops | Tim | connect-target.yaml | CI on `main` | public | live | GUID `acdb5c88-7de6-43cf-be89-7597e8c54458`, `/safecast-api/`. |
| safecast-web-dev | static | ops | Tim | connect-target.yaml | CI on `dev` | public | live | GUID `69a1db95-54dc-47db-ae6d-66fd1d66163e`, `/safecast-dev/`. |
| safecast-api-dev | api | ops | Tim | connect-target.yaml | CI on `dev` | public | live | GUID `1d8eabe1-971d-40a8-917f-2969c5ab51ac`, `/safecast-dev-api/`. |
| suprita-aggregator-api | api (FastAPI) | ops | Suprita | manual publish | Suprita | Suprita's prototype | live | GUID `d44650ea-bbae-48d7-83a9-ff1f1ad57806`. Not in connect-target.yaml. D2 proposal: retire once the summaries are behind Plumber; Suprita's call after T-003. |
| suprita-hourly-job | scheduled job | ops | Suprita | manual publish | Suprita | writes `japan/summary/` | live | GUID `5817be2f-d125-4cd8-a165-b8d377fd1dbb`. Not in connect-target.yaml. |
| suprita-prototype | static | ops | Suprita | manual publish | Suprita | team | live | GUID `4edc7611-3aa4-46f3-bee7-a896c9bb7987`. Not in connect-target.yaml. |
| safecast-archive-job | scheduled job | ops | Tim | T-027 (H-03, D3) | Tim provisions (GATE 3) | writes `archive/v1/`, `tiles/` | planned | GUID not provisioned; stays the posit-dlc sentinel until Tim fills it in. Name is a placeholder. |

The three Suprita item names are descriptive labels for this registry, not
necessarily their Connect titles; the GUID is the identity.

## Machine contract

Hooks and CI parse this block. Keep it in step with the tables above.

```yaml
registry:
  tables:
    - measurements_slice
    - map_observations
    - map_observations_2024
    - map_datasets
    - map_dataset_records
    - rmcp_probe
    - rmcp_builder_test
    - spatial_ref_sys
    - geography_columns
    - geometry_columns
    - devices
    - conversion_factors
    - h3_agg_coarse
    - ingest_runs
    - suprita_devices
    - suprita_readings_recent
    - suprita_device_hourly
    - suprita_device_daily
    - suprita_device_latest
    - map_cell_counts
  bucket_prefixes:
    - japan/summary/
    - japan/raw/
    - japan/readings/
    - tokyo/realtime/
    - t009-storage-test/
    - tiles/_probe/
    - safecast-tiles
    - archive/v1/
    - archive/v1/manifest.json
    - tiles/h3/v1/
    - tiles/pmtiles/v1/
    - tiles/h3/v1/index.json
    - tiles/h3/v1/current.json
    - tiles/h3/v1/b<run>/parents.json
    - tiles/pmtiles/v1/index.json
    - archive/v1/quarantine/
    - archive/v1/runs/
  routes:
    - GET /health
    - GET /version
    - GET /measurements
    - GET /map/measurements
    - GET /tiles
    - GET /archive/manifest
    - GET /archive/export
  connect_items:
    - safecast-web
    - safecast-api
    - safecast-web-dev
    - safecast-api-dev
    - suprita-aggregator-api
    - suprita-hourly-job
    - suprita-prototype
    - safecast-archive-job
```

Data: Safecast (CC0 1.0), https://safecast.org. Objects marked tier 3 hold
derived values, not raw Safecast readings.
