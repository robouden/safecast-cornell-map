# Map data: the current MVP and the path to larger coverage

The map and Measurement Insights use the same real historical slice. The
first map milestone is a trustworthy bounded data view, not a global live feed.

## What is connected

Safecast public REST API → checked import → Supabase Postgres
`public.measurements_slice` → Posit Connect Plumber `GET /measurements` → map.
The map uses the same source/query checks as Insights. It loads the full-day
CPM response once and filters six-hour UTC windows locally. Pan/zoom explores
these loaded points; it does not fetch data for another city. API failure
shows an error and retry, never a saved sample. CSV exports the same map data.
Stations retains its separate source.

Scope: 10 km around 37.42, 141.03; 2024-01-15 UTC. The recorded import holds
828 records: 556 CPM measurements and 272 status records. Status records are
not radiation and are not served by this endpoint. No automatic refresh or
upstream synchronization is configured for this slice. A new API request is
not the same as importing new upstream data.

## Database, bucket, file format, API

| Concept | What it does | Role here |
|---|---|---|
| Postgres database/table | Stores typed rows, filters with SQL, indexes, constraints and permissions | Current serving source for map and Insights |
| Storage file bucket | Stores objects addressed by a path, with file access policies | Optional archive of source files or generated tiles; not required for this slice |
| JSON / CSV | File formats for records | Source capture, exchange, inspection; not a query engine |
| Parquet | Compressed columnar file format | Potential large historical archive, queried by an engine such as DuckDB |
| GeoJSON | Geographic response/file format | Optional map transport; current API uses JSON latitude/longitude fields |
| Map tiles / aggregates | Derived display products at different scales | Future large-area rendering; label derived values |
| API | Validates queries and returns bounded responses | Shared contract between storage and the two pages |

Uploading CSV into a regular file bucket does not turn its rows into a Postgres
table. A process still needs to read/query it. Likewise, file format and storage
service are different choices: Parquet can live inside a bucket.

For this MVP retain the existing table and API. Do not duplicate data into a
map-only table or move it to Storage merely to connect another page. For large
archives, the repo's [data architecture](data-architecture.md) recommends a
hybrid: historical files for analysis and bounded serving tables/aggregates for
the app. Its sizing and prices are dated measurements, not current quotations;
verify them before making capacity or budget decisions. A future archive
migration needs its own approved scope.

## The table that already exists

See the [committed migration](../supabase/migrations/20261009000000_measurements_slice.sql).
One row is one upstream measurement/status record, not one device or city.

| Columns | Meaning |
|---|---|
| `id bigint` (primary key) | Safecast REST record identifier; prevents duplicate IDs |
| `captured_at timestamptz` | Measurement time; use this for date filtering |
| `latitude`, `longitude` (double precision) | Point coordinates |
| `value double precision`, `unit text` | Original published value and unit |
| `device_id integer` (nullable) | Device reference; missing does not invalidate a point |
| `height integer`, `location_name text` | Optional upstream context |
| `measurement_import_id integer` | Upstream upload/import provenance |
| `source`, `fetch_query`, `raw_file` | Where the imported row came from |
| `fetched_at`, `loaded_at` (timestamptz) | Retrieval and insertion times; neither is measurement time |

The table enables row-level security. Public clients do not get unrestricted
table reads. The existing bounded `measurements_slice_query` function is the
API's read path. The map adds no keys, permissions, database writes or tables.
The API exposes a smaller projection: id, time, coordinates, value, unit,
device and height. That is sufficient to draw and inspect a point.

## Safecast's upstream schema

Checked against the public `Safecast/safecastapi` repository on 2026-10-22;
this is the published application schema, not a direct inspection of their
running production database.

The upstream `public.measurements` definition has 23 fields. Its main fields
are `id`, `value`, `unit`, `captured_at`, `location` (PostGIS geography Point,
SRID 4326), `device_id`, `location_name`, `height`, `measurement_import_id`,
`md5sum`, and creation/update timestamps. It also has ownership, revision,
sensor, station and channel references. We do not need to copy its entire
application schema to display measurements, and do not import people identifiers.

The official CSV export is a different projection: 13 columns including
measurement time, latitude, longitude, value, unit, location name, device ID,
MD5, height, surface, radiation, uploaded time and loader ID. It does not expose
the REST record ID. Thus this slice uses REST `id` for deduplication, whereas
the proposed archive pipeline uses the exported hash. Do not interchange their
identifiers or assume API, CSV and sensor streams have identical schemas.

Sources:
- [Upstream schema](https://github.com/Safecast/safecastapi/blob/main/db/structure.sql)
- [CSV export projection](https://github.com/Safecast/safecastapi/blob/main/cron/dump_measurements.sql)
- [Supabase database](https://supabase.com/docs/guides/database/overview)
- [Supabase Storage](https://supabase.com/docs/guides/storage)

## MVP acceptance and later work

The first slice should prove all of the following:

1. Real API rows map to the exact coordinates and retain original CPM values.
2. Click a point to inspect its ID, time, value, device and source. Overlapping
   points must not be mistaken for fewer records; disclose overlap.
3. The fixed geographic/date scope is visible; empty results do not imply zero
   radiation. Response truncation/unknown completeness and rejected rows are visible.
4. Loading, request failure/retry, empty response and missing tiles are distinct.
5. Six-hour filters update points and counts consistently. Tab switches preserve
   usable map sizing and do not overwrite the source badge with Stations metadata.
6. No generic CPM-to-dose conversion, fabricated fallback, or silent status-row mixing.
7. Verify tests, a build, browser behavior and the actual dev API. Deployment is
   a separate reviewed step; passing tests alone does not prove it is live.

Next decide geographic coverage, date range and freshness with the team. Larger
coverage requires a query contract for map bounds and zoom, spatial query indexes
as justified by measurements, debouncing/canceling requests, and an explicit
paging/aggregation strategy. Current API caps at 5,000 rows without pagination;
never label a capped response as all records. Wider coverage also needs import
provenance, deduplication, update/retraction rules, monitoring, backups, access
control and bandwidth/query-cost budgets. A globally zoomed-out map should use
aggregates/tiles rather than sending millions of individual points to a browser.

---

## Verification recorded on 2026-10-22

- `cd app && npm test`: 7 files, 69 tests passed.
- `VITE_API_BASE=/safecast-dev-api npm run build` then
  `npm run build:insights-preview -- --tier dev`: successful production bundle.
- Local built page proxying the real dev API: 556 Leaflet measurement paths;
  06–12 UTC produces 140; point details retain ID/time/CPM; CSV previews 140 rows
  labelled 06–12 UTC; Insights still loads 556 records from 12 devices.
- Controlled local HTTP 503 and empty responses: explicit errors/retry and
  empty messages; retry restored 556 points from the real API. These are UI
  failure tests, not claims that the database was empty or unavailable.
- Existing reader helper: `broker_whoami` confirmed reader; `safecast_query`
  grouped `public.measurements_slice` into 556 CPM and 272 status rows. No writes.
- Broker helper configuration is local/ignored, with builder disabled. Its
  transport was verified separately; this running chat has not hot-loaded its
  tool list. Restart/reload the client to expose the configured MCP tools.
- Known pre-existing limitation: the Stations tab's local fallback still names
  localhost:8010. The build reports this warning; this PR does not change its API.
- No deployment: this work is for PR review into dev.

## For agents

Reuse `app/modules/lib/measurements.js`; map adaptation lives in
`app/modules/lib/mapMeasurements.js` and is exported in the existing browser
embed. Do not change shared Insights behavior or database permissions for a map
UI task. Tests use the committed real slice as a response stand-in; label this
as offline testing, not database evidence. Prefer broker read-only cross-checks
when the broker is available. Never commit filled MCP configs, credentials,
build artifacts or downloaded raw exports.
