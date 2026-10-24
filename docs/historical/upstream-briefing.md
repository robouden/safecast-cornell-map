# Upstream Safecast: how data is stored, aggregated and served

Source: read-only local clones under `~/safecast-upstream/` (a sibling folder, read-only) (safecastapi, safecast-new-map, Tilemap). Paths below are relative to the repo named in each section. Line ranges are from my reads; where I give only a file, the fact spans most of it.

## Digest

Safecast's database (safecastapi, Rails + PostGIS) stores raw readings with the unit as the device reported it: bGeigie drives are stored as raw counts per minute (cpm) with `device_id` NULL, and the conversion to microsieverts per hour (uSv/h) is hard-coded per `device_id` in SQL scripts, not in the schema. Every Safecast map pre-aggregates: the old Tilemap bins to a ~19 m Web Mercator pixel grid at zoom 13 (mean of the newest 270 days) and serves static PNG tiles from S3, while the newer Go map (safecast-new-map) copies approved drives from the API every 5 minutes into its own PostGIS `markers` table and averages points into pixel-grid cells on the fly per zoom level. Fixed/realtime sensors are not in the Rails API at all; they come from a separate service (`tt.safecast.org/devices`, plus Elasticsearch and Grafana).

## 1. safecastapi (Rails app behind api.safecast.org)

### 1a. Routes (`config/routes.rb`, lines 8-83)

Guests can read everything by default: `Ability` gives `can :read, :all` (`app/models/ability.rb`, lines 24-31). I did not test each endpoint's auth.

| Route | What it returns | Per-device or realtime? |
|---|---|---|
| `GET /measurements(.json/.csv)`, `/measurements/:id`, `/measurements/count` and `/count` (routes 58-62, 79) | Measurements; count is a Postgres row estimate, not an exact count (`measurements_controller.rb`, lines 104-115) | Filter by `device_id` only |
| `GET /devices`, `/devices/:id`, `/devices/:id/measurements` (52-54) | Device catalogue | `device_id` is a hardware model, see 1b |
| `GET /measurement_imports(/:id)(/measurements)` (55-57) | Import batches | Per drive |
| `GET /bgeigie_imports(.json)(/:id)`, `/bgeigie_imports/:id/bgeigie_logs(.json)`, `.kml`, `.kmz` (35-51) | Drive (track) records; per-line logs with `lat, lng, cpm, usv, captured_at` (`app/views/bgeigie_logs/index.json.jbuilder`) | Per drive; no device serial in the JSON |
| `GET /users`, `/users/:id`, `/users/:id/measurements`, `/users/me` (63-66) | Users: id, name, measurements_count | No |
| `GET /device_stories`, `/device_stories/:id`, `/airnote/:device_urn` (11, 67-69) | HTML pages only (views are `.erb`/`.js`; no JSON view) | Yes, fixed sensors, metadata only |
| `GET /ingest`, `/ingest.csv?area&field&uploaded_after&uploaded_before` (9, 83) | Time series of one field for hard-coded device groups, queried from Elasticsearch index `ingest-measurements-*` (`ingest_controller.rb`, 4-50; `app/models/ingest_measurement.rb`, line 7) | Yes, fixed sensors (realtime history) |
| `GET /radiation_index` (8) | Reads a static `public/system/g20.csv` | No |
| `GET /api_docs` (81) | Swagger docs; swagger blocks exist only for `GET /measurements`, `GET /measurements/{id}`, `POST /measurements` (`app/controllers/concerns/swagger_blocks/controllers/measurements.rb`, 11-60) and `GET /users` (`users_controller.rb`, 12-25) | n/a |

No JSON endpoint serves live fixed-sensor readings. Search terms found in code: `ttserve` / `tt.safecast.org` (`app/safecast/tasks/device_stories/update_metadata.rb`, 48-50), `grafana.safecast.cc` (`app/helpers/device_stories_helper.rb`, 14-15, 118-120). `pointcast`, `solarcast` and `realtime` do not appear in the Rails code; airnote devices are recognised by the `note:dev` URN prefix (`app/models/device_story.rb`, 31-33).

Daily bulk dumps (cron, `cron.yaml` lines 1-22): `dump_measurements` 02:00 daily, to `/system/measurements.tar.gz` (`cron/dump_measurements`, last line); `dump_clean` 03:00 daily, to `/system/mclean.tar.gz` (`cron/dump_clean`, last line); `dump_measurements_ios` every 8 hours; `imbrogno_export` weekly (9 cities within 3 km); `radiation_index_export` weekly Sunday 01:00; `device_story_update_metadata` every 5 minutes.

### 1b. Devices and device stories

| Table | Columns | Meaning |
|---|---|---|
| `devices` (`db/structure.sql` 371-379) | id, manufacturer, model, sensor, measurements_count, timestamps | A hardware **model** catalogue (unique by manufacturer + model, `app/models/device.rb` 7-9). No serial number, no sensitivity or calibration column. |
| `device_stories` (297-310) | user_id, `device_urn`, `metadata` jsonb, comment, device_id, `last_location` geography, last_values, `last_seen`, last_location_name, custodian_name | One row per fixed sensor URN. Refreshed every 5 minutes from `https://tt.safecast.org/devices` (overridable by env var): copies device, last `when_captured`, contact name, lon/lat, location (`update_metadata.rb`, 10-14; `device_story.rb`, 7-18). Charts are Grafana iframes. |
| `bgeigie_logs` (178-199) | `device_tag`, `device_serial_id`, captured_at, cpm, counts_per_five_seconds, total_counts, cpm_validity, NMEA lat/lon, altitude, GPS fix fields, `computed_location`, md5sum | The only place a per-unit serial is kept (drive-log level). |
| `measurement_imports` (540-570) | source (S3 file), md5sum, status, measurements_count, approved/rejected, subtype (None, Drive, Cosmic...), auto-approval flags, height, orientation, cities, version | The drive record. |

### 1c. How `unit` is populated

`measurements.unit` is a free `varchar`; the model only requires presence (`app/models/measurement.rb`, 9). Values seen:

| Value | Where |
|---|---|
| `cpm` | Written by the bGeigie importer as `value = cpm` raw, `device_id` not set (`app/models/bgeigie_import.rb`, 143-151 and 319-327). Specs also use it (`spec/integration/api/measurements_spec.rb`, 14, 87). |
| `usv` (label "uSv/h") | The web form offers exactly two choices: `usv` and `cpm` (`app/views/measurements/new.html.erb`, 47-51). Specs use `usv`. |
| `microsievert` | Accepted by the export SQL as a synonym of `usv` (`cron/dump_measurements_ios.sql`, 243, 297). |

I found no enum, seed list or constraint beyond these. The SQL comment says a `device_id` of NULL "is assumed to be a bGeigie with a LND7317 sensor" (`dump_measurements_ios.sql`, 118).

### 1d. Revision model (`app/models/measurement.rb`, 99-117)

`revise(new_params)` duplicates the row, sets `original_id` on the copy to the first version's id, saves the copy, then marks the old row with `expired_at = new.created_at` and `replaced_by = new.id`. `Measurement.most_recent(original_id)` returns the row where `replaced_by IS NULL`. The REST `original_id` filter matches `original_id = v OR id = v` (`measurements_controller.rb`, 31-33). I found no scope in the controller that hides superseded rows by default.

### 1e. Radiation index (weekly)

`cron/radiation_index_export.sql` runs one query per city (20 cities: Berlin, Paris, London, Tokyo, etc.), selecting `value` for every measurement within 3.5 to 8 km of the city centre using `ST_DWithin`. It does not filter on `unit` or device, so cpm and uSv/h values would mix. Ankara alone uses `AVG(value)`. `cron/calculate_radiation_index` (Ruby) sorts the values, takes the median, drops points beyond 1.5 times the interquartile range, then records the min and max of what remains. It writes `g20.csv` (3 rows: median, minimum, maximum) that `/radiation_index` reads. Note: the median is computed from the sorted values read back from CSV as strings (`CSV.read(...).flatten.sort`, lines 53-56).

## 2. safecast-new-map (Go; simplemap.safecast.org)

### 2a. Storage

Production runs PostgreSQL + PostGIS for map data; DuckDB with "DuckLake" (Postgres catalog + Parquet files) is used for analytics logs only (`docs/architecture-overview.mmd`, 56-61; `wiki/Deployment.md`, 455-470; `docs/DEPLOYMENT.md`, 158-186).

| Table (pgx) | Key columns | Source |
|---|---|---|
| `markers` | id, doseRate (uSv/h), date (unix seconds), lon, lat, countRate (CPS), **zoom**, speed, trackID, altitude, detector, radiation, temperature, humidity, device_id, transport, device_name, tube, country, has_spectrum, `geom` POINT 4326; UNIQUE (doseRate, date, lon, lat, countRate, zoom, speed, trackID) | `pkg/database/database.go`, 1008-1031 |
| `realtime_measurements` | device_id, value, unit, lat, lon, measured_at, fetched_at, extra; UNIQUE (device_id, measured_at) | same file, 1060-1075 |
| `tracks` (trackID only), `uploads` (filename, source, source_id, user, detector, safecast_import_id, ...), `spectra` (channels, calibration, raw bytes, linked to a marker) | | 1056-1135 |

Indexes: GIST on `geom`, btree (zoom, lat, lon), (trackID, zoom, lat, lon), (date, trackID), (zoom, date), (speed), `realtime(device_id, fetched_at)` (`database.go`, 778-817).

Size (`marker_statistics.md`, 1-26, generated 2026-01-01): 518,389,239 total marker rows = 111,039,924 original measurements + 407,349,315 zoom-optimized rows across 20 zoom levels. Originals by year: 2.4 M (2012), about 9.8 M each for 2013-14, 14.0 M (2017) falling to 4.2 M (2025). This is far below the 268 M-row Rails archive you already cite; the repo does not explain the gap.

### 2b. Zoom-level aggregation

Two generations exist.

| | Old (precomputed) | Current (on the fly) |
|---|---|---|
| Storage | One extra row per point per zoom 1 to 20 (`precomputeMarkersForAllZoomLevels`, `cmd/unified-server/markers.go`, 535-552, marked deprecated) | Only `zoom = 0` raw rows stored; comment claims about 10x storage saving (`handlers_tracks.go`, 304-306) |
| Serving | Query rows `WHERE zoom = N` (`database.go`, 3595-3610) | Query raw rows in bounds, cluster in Go, per request (`handlers_tracks.go`, 249-365; `markers.go`, 519-533) |

Cluster rule (`markers.go`, 93-165, 514-533): project each point to Web Mercator pixels at the requested zoom (256 px tiles); `radius_px = 10 * zoom / 20` (`markerRadiusPx = 10`, line 15); cell = `2 * radius + 1` px square; all points in a cell become one marker whose lat, lon, doseRate, countRate, speed are the **arithmetic mean**; altitude, temperature, humidity are means over valid values; date is the newest; detector and radiation are the first non-empty. At zoom 15 and above raw points are returned untouched. Worked example (my arithmetic): at zoom 10 the cell is 11 px, about 1.7 km at the equator; at zoom 14 it is 15 px, about 140 m.

A second path, the streaming endpoint, uses a different rule (`handlers_tracks.go`, 398-480): cell key is `int(lat * 2^zoom), int(lon * 2^zoom)` and it keeps the **maximum dose-rate point** (spectrum-bearing points win); zoom 13 and above skips de-duplication. A sampling helper keeps 15% (zoom 7), 20% (zoom 6), 2% (zoom 5 and below) of points (491-520); I did not trace its call sites.

### 2c. Viewport API

`GET /get_markers?zoom&minLat&minLon&maxLat&maxLon[&trackID|trackIDs][&speeds][&dateFrom&dateTo]` returns a JSON array; `GET /stream_markers` streams (`pkg/httpapi/legacy_routes.go`, 48-49; `handlers_tracks.go`, 230-365). Clustered results are cached in memory keyed by zoom, bounds and filters, but only if fewer than 10,000 markers (lines 343-347). Latest realtime rows are appended when the realtime poller is enabled. Other REST routes: `/api/radiation`, `/api/area`, `/api/tracks`, `/api/track/{id}`, `/api/sensors`, `/api/sensor/{id}/current|history`, `/api/stats`, `/api/spectrum/...` (`wiki/API-Documentation.md`, 29-255).

### 2d. Fetching from api.safecast.org (`doc/SAFECAST_API_FETCHER.md`, 26-86; `pkg/safecast-fetcher/client.go`)

Every 5 minutes (flag `-safecast-fetcher-interval`): query `bgeigie_imports.json` with status approved and an optional `uploaded_after`, page through all results; skip those already in `uploads` (`source='safecast-api'`, `source_id`); download the raw log from the S3 `source.url`; check the `$BNRDD` header; parse, convert cpm to uSv/h, insert markers. The client base URL is hard-coded to an AWS hosting address of the Rails app.

### 2e. JSON archive

`GET /api/json/weekly.tgz` (daily, weekly, monthly or yearly via `-json-archive-frequency`; default weekly): a tar.gz of one JSON file per track, rebuilt in the background (`pkg/jsonarchive/generator.go`, `frequency.go`, 19-106; `wiki/Data-Import-Export.md`, 65-90, 163-180). Full URL: `https://simplemap.safecast.org/api/json/weekly.tgz` (`cmd/unified-server/main.go`, 75). Per-marker fields (`pkg/trackjson/trackjson.go`, 42-58): id, timeUnix, timeUTC, lat, lon, altitudeM, doseRateMicroSvH, doseRateMicroRh, countRateCPS, speedMS, speedKMH, temperatureC, humidityPercent, detectorName, detectorType, radiationTypes. The uSv/h value is already converted.

### 2f. Database backends (`wiki/Database-Setup.md`, 9-20, 520-531; `pkg/database/drivers/`)

| Backend | Role | Notes |
|---|---|---|
| PostgreSQL via pgx + PostGIS | Production; the only one with a geometry column and GIST index | Pool = 4x CPU cores (min 16) |
| DuckDB | Fast local/analytics | Embedded, single writer, pool 1; uses 20% of RAM by default |
| SQLite (and "Chai" alias using the same pure-Go SQLite) | Single user | Pool 1, WAL mode |
| ClickHouse | Large-scale analytics | Custom HTTP driver, pool as Postgres; no schema in the main `CREATE TABLE` switch I read |

No benchmark or latency numbers exist in the repo (I searched README, wiki, docs). Hardware facts: one server on Hetzner behind AWS CloudFront; the Patroni plan targets a "100GB+" Postgres, recommending 8 cores, 16 GB RAM and 400 GB NVMe per node, minimum 4 cores and 8 GB (`docs/patroni-cluster-setup-plan.md`, 5, 53-59). That is a plan, not a measurement.

### 2g. Realtime sensors

A poller reads `https://tt.safecast.org/devices` every 5 minutes (`pkg/safecast-realtime/fetcher.go`, 416-421) and writes `realtime_measurements`. The checked-in snapshot `rawdata/safecast-realtime/devices.json` holds 1,432 device records: 1,243 `note:*` (Airnote and Radnote), 48 `safecast:*`, 44 `geigiecast-zen`, 43 `geigiecast`, 31 `pointcast`, 23 `ngeigie`. Fields include `device_urn`, `when_captured`, `loc_lat`, `loc_lon`, tube readings `lnd_7318u`, `lnd_7318c`, `lnd_712u`, `lnd_7128ec`, `lnd_78017w`, plus battery, temperature, humidity and `pms_*` particle counts.

## 3. Tilemap (older production web map, Google Maps API v3)

| Step | What happens | Source |
|---|---|---|
| 1. SQL on the API server | Filter with sanity rules and blacklists; convert cpm to uSv/h per device; reproject to Web Mercator pixels at zoom 13 (~19 m); keep distinct x,y with newest date; value = **mean of that pixel's most recent 270 days**; store nSv/h as integer minus 32768; export to SQLite | `methodology.html` (Measurements sections); matches `safecastapi/cron/dump_measurements_ios.sql`, 137-150 (inferred link) |
| 2. Mac app | An OS X Safecast app downloads that SQLite, rasterises zoom 13 as 16-bit float tiles; zoom 0 to 12 are iterative means of child tiles (cells with data only); PNG export with 64-colour log10 palette; zoom 14 to 17 interpolated (bilinear plus Lanczos mask) | `methodology.html`; `server_scripts/README.md` |
| 3. Publish | Python interpolation script, then `Retile` assembles 512x512 tiles, then `aws s3 sync ... --cache-control "max-age=7200"` to buckets; run daily from cron on an OS X server | `server_scripts/README.md`; `TileExportRetileAndSyncS3.sh`, 48-64, 84 |
| 4. Client | Tile URL pattern `{LAYER}.safecast.org.s3.amazonaws.com/{z}/{x}/{y}.png` (and a Japan region bucket) | `safemap.js`, 1156-1158 |

`bitstore.js` (separate repo, README 185-193): a client-side bitmap index of which tiles exist, so the browser never requests missing tiles (a 404 is slower than a hit on their server).

Realtime layer (`rt_viewer.js`, `README.md` 205-213): fetches one JSON array of all sensors. Documented URL is `http://realtime.safecast.org/wp-content/uploads/devices.json` (`rt_viewer.js`, line 29); the code now also parses the `tt.safecast.org/devices` format (line 1282) and `api-proxy.js` rewrites both hosts. Sensors at identical lat/lon are treated as one dual sensor and the maximum is shown.

bGeigie log viewer (`bgeigie_viewer.js`, minified): lists drives from `api.safecast.org/bgeigie_imports.json?order=created_at+desc` (also by user, text query, Cosmic subtype); a single drive is `api.safecast.org/bgeigie_imports/{id}.json`, whose `source.url` is the raw log file on S3. The file is downloaded and parsed in browser web workers. Everything is client-side.

## 4. cpm to uSv/h conversion constants

Convention: factor = counts per minute (cpm) that equal 1 uSv/h.

| Factor (cpm per uSv/h) | Applies to | Where |
|---|---|---|
| **334** (x 0.0029940119760479) | bGeigie / LND 7317 (7318) tube, `device_id` NULL; since 2016-05-31 "per Pieter" | `dump_measurements_ios.sql`, 18, 161, 242; `Tilemap/bgeigie_viewer_worker.js`, 434-437; `safecast-new-map/cmd/unified-server/file_parsers.go`, 38; `pkg/safecast-realtime/conversion.go`, 16-20 (fields `lnd_7317`/`lnd_7318`) |
| 350 | `device_id` 5, 15, 16, 17, 18, 22, 69, 89; also the old bGeigie constant before 2016-05-31 | `dump_measurements_ios.sql`, 162, 244; `Tilemap/methodology.html` still says bGeigie is cpm/350 (stale) |
| 100 | `device_id` 6, 7, 11, 13, 23 | `dump_measurements_ios.sql`, 163, 245 |
| 132 | `device_id` 4, 9, 10, 12, 19, 24 | same, 164, 246 |
| 1750 | `device_id` 21 | same, 165, 248 |
| 11000 | `device_id` 21 **and** `user_id` 530, marked TEMPORARY | same, 166, 247 |
| 108 | LND 712 and LND 7128 EC (new map); `lnd_712u` values pass through unconverted | `conversion.go`, 22-27, 66-77 |
| 330 | Rails `BgeigieLog#usv` (drive KML/KMZ and `bgeigie_logs.json`) | `safecastapi/app/models/bgeigie_log.rb`, 21-23 |
| 33.4 (and 3340 for millirem) | All `lnd_*` fields in the device-story chart query (7128ec, 7318c, 712u, 7318u, 78017w), no tube distinction | `ingest_measurement.rb`, 86-190; 10x off the 334 used elsewhere, reason undocumented |
| about 145 (x 0.0069) | "LND 7318" in an AI tool | `cmd/unified-server/tool_sensor_current.go`, 196 |
| about 175 (x 0.0057) | Radnote devices in the old map | `Tilemap/rt_viewer.js`, 1327-1330 |
| about 100 | Generic text "100 CPM is about 1 uSv/h (varies by device)" | `cmd/unified-server/reference_data.go`, 14 |

What the data says about per-device conversion: it is a lookup keyed on `device_id` (plus one user override) hard-coded in an export script, because "database schema limitations" do not store sensitivity (`dump_measurements_ios.sql`, 112-118). The `devices` table has no such column. The four repos disagree (330, 334, 350 for bGeigie; 33.4 versus 108 versus 334 for realtime tubes). Value sanity windows used with these conversions: cpm 10 to 350,000 for NULL device; cpm 10 to 30,000 for `device_id` up to 24 and 69, 89; uSv/h 0.02 to 5.0; captured_at after 2011-03-01 and before now + 48 h; a 1 degree dead zone around (0,0) (`dump_measurements_ios.sql`, 293-300, 33-34 history).

## What this means for a Supabase + Posit Connect rebuild

- The bulk path Safecast itself offers is the nightly CSV (13 of 23 columns) plus `bgeigie_imports.json` with S3 log files; the REST endpoint is the only per-row path and has no fixed-sensor data.
- Unit and device are not enough to convert cpm: the correct factor depends on `device_id`, with NULL meaning bGeigie, and the lookup lives only in `dump_measurements_ios.sql`.
- Raw cpm and converted uSv/h are mixed in the same `value` column, distinguished only by `unit`; any Rails-side stat that ignores `unit` (the radiation index SQL) mixes them.
- `replaced_by IS NULL` marks the current revision; nothing in the REST controller filters it.
- Safecast's own map serves precomputed aggregates: mean per ~19 m pixel over the newest 270 days (Tilemap) or mean per pixel cell per zoom (new map); neither aggregate is a raw reading and both are derived values.
- The new map keeps 111 M raw rows and used to store 407 M zoom rows; it now stores zoom 0 only and clusters in Go per request, with an in-memory cache for results under 10,000 markers.
- Fixed sensors live outside the Rails database: `tt.safecast.org/devices` (about 1,432 devices in the saved snapshot, readings in tube-specific fields), Elasticsearch `ingest-measurements-*`, Grafana.
- The new map's incremental sync is 5-minute polling of approved imports, deduplicated by import id; its `weekly.tgz` export carries already-converted `doseRateMicroSvH`.
- Existing data-cleaning rules are blacklists of id ranges, user ids and per-area value windows inside `dump_clean.sql` and `dump_measurements_ios.sql`; no other documented QA exists besides the import auto-approval flags (`measurement_imports` columns `auto_apprv_*`).
- New-map production is one Postgres + PostGIS server with GIST and (zoom, lat, lon) indexes; no benchmark figures are published in any of the three repos.

## Incomplete

Not verified within the time box: which `bgeigie_imports` JSON fields are exposed (no jbuilder template; default serialisation); call sites of `calculateSampleRate`; whether `weekly.tgz` contains only zoom 0 rows; the `clickhouse` table definition; the contents of the Tilemap "dump" SQL linked from methodology (I inferred it is `dump_measurements_ios.sql`); per-endpoint authentication behaviour.
