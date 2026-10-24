# Safecast Map + Dashboard — System Specification

**This file is the source of truth.** Where SPEC.md and an implementation
disagree, the SPEC is right and the code is the bug — fix the code or propose
a SPEC change in the same PR, never let them drift silently. Work happens
against tasks in [`CONTRACT.yaml`](CONTRACT.yaml); the process is
[`/superagent`](.claude/skills/superagent/SKILL.md).

Sections marked **PROPOSAL — to be ratified by the team in week 1** are the
architect's starting position, not settled fact. Ratifying them is task
`T-003`: the team reads, argues, edits this file, and the edit is the decision.

---

## 1. What this is

A public web map and dashboard over **Safecast** radiation measurements.

[Safecast](https://safecast.org) is a volunteer citizen-science project. Its
volunteers carry **bGeigie** radiation detectors — a GPS-logging Geiger counter
in a bento box — and publish every reading they take. The full archive is
**CC0** (public domain dedication); attribution is requested as a courtesy and
we always give it.

What we build:

1. An **interactive map** of measurements — pan, zoom, filter by time, device,
   and value; readable at both world scale and street scale.
2. A **dashboard** of summaries — distribution of values, coverage over time,
   activity by device and region.
3. An **ingest path** that pulls Safecast data into our own Postgres so the map
   is fast and reproducible, instead of querying Safecast's API per pan.

What this is **not**, and will not become without a SPEC change: a dosimetry or
health-advice tool, a replacement for Safecast's own API, or a place anyone's
personal data is stored. We display public measurements and cite their source.

## 2. Upstream data sources

Safecast publishes the same measurements three ways. All three are in scope as
*inputs*; which one the pipeline uses is §5.

| Source | Shape | Good for |
|---|---|---|
| REST API — `api.safecast.org` | JSON, paged, live | recent readings, spot checks, small pulls |
| Bulk CSV export | one large CSV of the whole archive | the initial backfill |
| AWS Open Data bucket — `safecast-opendata-public-us-east-1` | files in S3, no credentials needed for public objects | repeatable bulk ingest, incremental partitions |

### 2.1 Upstream CSV schema (as published)

These are the columns Safecast's export gives us. Our own column names are
defined in §4 — this table is the *contract with upstream*, not our schema.

| Column | Meaning |
|---|---|
| `Captured Time` | when the measurement was taken |
| `Latitude` | decimal degrees |
| `Longitude` | decimal degrees |
| `Value` | the measurement, in the units of `Unit` |
| `Unit` | e.g. `cpm` (counts per minute) or a µSv/h value |
| `Location Name` | free text, optional, volunteer-supplied |
| `Device ID` | which detector produced it |
| `MD5Sum` | upstream's per-record hash — our natural dedupe key |
| `Height` | height above ground, when recorded |
| `Surface` | surface descriptor, when recorded |
| `Radiation` | radiation type/class field |
| `Uploaded Time` | when it reached Safecast |
| `Loader ID` | which upstream loader ingested it |

Invariants we hold about upstream, all of which the ingest must tolerate:

1. Fields other than time, latitude, longitude, value and unit may be **empty**.
2. `Unit` is **not** constant across the archive. Never sum, average, or color
   values of different units together — convert explicitly or facet by unit.
3. Records can be **re-published**; `MD5Sum` is what makes ingest idempotent.
4. Coordinates can be wrong (0,0 readings, transposed pairs). Validate.
5. The archive is large. Any design that requires loading it all into a browser
   or an R process at once is wrong by construction.

## 3. System shape

Two deployed pieces per tier, both on Posit Connect, plus Supabase. **There is
no server-side application tier**: every request from the browser goes to
Supabase or to the Plumber API, nothing in between.

| Piece | Source | Runs on | Dev URL | Prod URL |
|---|---|---|---|---|
| React SPA | `app/` | Posit Connect (static) | `/safecast-dev/` | `/safecast/` |
| Plumber API | `api/` | Posit Connect (R process) | `/safecast-dev-api/` | `/safecast-api/` |
| Data | `supabase/` | Supabase cloud, project `SAFECAST` | one project, both tiers | one project, both tiers |

The static content root serves the complete interface (Stations, Explore Map,
Measurement Insights, Download CSV) without a redirect. `prototype/` retains
that same interface for existing links; `insights/` retains the standalone
React Insights page. Both interfaces reuse the same Insights component and
API contract. This entrypoint change does not change any tab's data source.

All Connect URLs are under `https://connect.systems-apps.com`.

- The SPA is **static** — Vite builds `app/dist/`, Connect serves it. `VITE_*`
  values are baked at build time, so the dev and prod bundles differ and are
  built separately.
- The SPA calls the API **path-relatively**, so one bundle works wherever it is
  mounted and no tier has a hard-coded sibling URL.
- The API is **stateless** in the sense that it holds no session; it does hold a
  read-only database connection for the aggregate endpoints.
- **One Supabase project serves both tiers.** Dev and prod read the same data;
  isolation between tiers is at the Connect content level, not the data level.
  If that stops being acceptable, it is a SPEC change, not a workaround.

## 4. Data model (DRAFT for ratification at T-003)

`ratified_by: (pending: Cici, Kelan, Suprita, Tim at the T-003 meeting)`

> Drafted 2026-10-22 under T-020 from Tim's rulings D1 and rule 11 in
> [the historical-data plan §5 and §9](docs/historical/PLAN-2026-10-22-historical-data.md).
> D2 below is a **proposal** for the meeting, not a decision.

A three-tier model: raw is never edited, canonical is what the app reads, and
aggregates are what make the map fast. The tiers stay; where each tier lives is
now decided per D1 (hybrid storage).

| Tier | Where it lives | Contents | Written by |
|---|---|---|---|
| **1 — raw** | Storage: `archive/v1/year=YYYY/*.parquet` (GeoParquet by capture year) | Upstream archive rows, columns as landed, `row_key` unique (`md5sum` when valid, else a documented surrogate, flagged; `md5sum` stays nullable and is never fabricated), plus upload time and source. Rows with impossible times or coordinates go to `archive/v1/quarantine/` with a reason. Append-only; a correction is a new file. Layout: [archive-spec](docs/historical/archive-spec.md). | the archive job only |
| **2 — canonical** | Postgres: recent data (last ~90 days, REST captures) in a typed, validated table; history read from the tier-1 Parquet by the archive job | One typed row per real measurement: capture time, coordinates, value, unit as published, device id, provenance id. Bad coordinates and unparseable times are rejected with the reason recorded. | REST import; the archive job |
| **3 — aggregate** | Postgres real tables (`h3_agg_coarse`) **and** static objects in Storage (`tiles/h3/v1/`, `tiles/pmtiles/v1/`) | Per-unit H3 cell summaries (count, devices, mean, p50, p95, min, max, last capture) and per-unit street-level PMTiles. Labelled `derived`. | a refresh job from tiers 1-2 |

Source namespaces `safecast_csv` (the daily archive) and `safecast_rest` (REST captures) are never merged or deduplicated against each other.

Dose-rate units are normalised to `usv` in tiles and statistics only: `microsievert`, `uSv/h`, `usv/hr`, `uSv/hr` map to `usv`; `nSv/h` becomes `usv` / 1000 (labelled derived); bare `uSv` (a dose, not a rate) is excluded; the archive keeps the original spelling (decision D8).

The earlier proposal's table names (`raw_measurements`, `measurements`,
`tiles_<zoom>`, `measurement_stats`) are not created. The concrete objects in
use, their owners and their status are listed in
**[docs/data-registry.md](docs/data-registry.md), which is authoritative.**

**Decided answers to the three open questions** (each written here, as the
section requires):

- **PostGIS: yes.** It is installed (3.3.7) and already used: `map_observations`
  carries a generated `geometry(Point,4326)` column. Reason: bounding-box and
  radius queries on recent data need a spatial index, and the extension costs
  nothing extra on Supabase.
- **Tier 3 is real tables plus static objects in Storage, not materialized
  views.** Reason: aggregates are rebuilt by a job that also writes Storage
  objects, so the job owns the refresh; a materialized view would put a
  270 M-row refresh inside Postgres, which the archive does not live in.
- **Unit conversion happens at read time and is labelled derived.** No stored
  converted column. The cpm-per-µSv/h factor comes from
  `public.conversion_factors`, and every converted value is returned with the
  factor and its source (repo, path and line, `confirmed_by`). Never a hidden
  constant in code. Reason: Safecast's own code disagrees on the bGeigie factor
  (330, 334, 350) and no factor is confirmed by Safecast yet.

**Hybrid storage (D1).** The browser reads static objects by zoom; Postgres
stays small. From the [plan §5](docs/historical/PLAN-2026-10-22-historical-data.md):

| Zoom (web Mercator) | Layer | Object | Store |
|---|---|---|---|
| 0–4 world | H3 res 2 | `tiles/h3/v1/r2/all.json` | Storage, public read |
| 5–7 national | H3 res 4 | `tiles/h3/v1/r4/{r0 parent}.json` | Storage |
| 8–10 prefecture | H3 res 6 | `tiles/h3/v1/r6/{r2 parent}.json` | Storage |
| 11–12 city | H3 res 8 | `tiles/h3/v1/r8/{r4 parent}.json` | Storage |
| 13+ street | individual readings, one point per row, per unit | `tiles/pmtiles/v1/{unit}.pmtiles` | Storage, range requests |
| any, "recent" overlay | last ~90 days of REST data | `GET /map/measurements` | Postgres |

**D2, one table, one API: a proposal for the T-003 meeting, not yet decided.** `map_observations`
becomes the recent-data table; `measurements_slice` retires to `old/` once
Insights reads `GET /map/measurements`; Suprita's per-device summaries move to
Postgres behind Plumber; the FastAPI Connect item retires. If the team agrees,
each step is executed later by that object's own owner, never by an archive task.

**Create, never clobber (CONTRACT rule 11).** A task may create a table, column,
bucket prefix, route or Connect item only if its row is in
[docs/data-registry.md](docs/data-registry.md) first. It never `ALTER`s, `DROP`s,
`TRUNCATE`s, `DELETE`s from or `UPDATE`s an object outside its own `owns:`. A
live change applied before its PR is reviewed is recorded as a deviation.

Rules that come with the model:

1. **Raw is immutable.** Never `UPDATE` tier 1. A correction is a new ingest.
2. **The app never reads tier 1.** The SPA and the API read tiers 2 and 3.
3. **Aggregates are derived and disposable** — any tier-3 table must be
   rebuildable from tier 2 by re-running its job, with no manual step.
4. **Unit is carried all the way through.** No aggregate mixes units.
5. **Dedupe on `md5sum`** at the tier-1 → tier-2 boundary; re-ingesting the same
   file twice must change nothing.
6. Row counts, bin sizes, and zoom levels are deliberately **unspecified here**
   — they get measured against real data, then written down (`T-006`).

## 5. Ingest (DRAFT for ratification at T-003, with §4)

Detail, sizes and the mechanism for each step: [plan §5a](docs/historical/PLAN-2026-10-22-historical-data.md).

1. **Initial load, range-chunked.** The archive CSV (~33.8 GB) is read once, in
   HTTP range-request chunks (~1 GB), each converted to Parquet, uploaded and
   deleted before the next; progress is recorded in `ingest_runs` so a killed
   run resumes at the next chunk.
2. **Refresh reads only the head of the file.** The export is ordered by upload
   time, newest first; a refresh reads from byte 0 until a row is older than the
   last run's upload-time watermark. A conditional GET skips the run when
   upstream did not rebuild. No scheduled job re-reads the whole file.
3. **Bounded on Connect.** The job runs as a Connect job that shares the server
   with other apps: DuckDB `memory_limit` at most 1 GB, two threads, temp files on
   scratch, and a free-disk check before every chunk that stops cleanly if
   space is under twice the chunk size. If Connect cannot bound the job, the
   initial load runs on a machine Tim chooses and only the refresh runs there.
4. **Idempotent by identity.** Archive rows dedupe on `md5sum`; REST captures
   dedupe on the Safecast measurement `id`. Re-running any step changes nothing.
5. **REST and archive identities are never merged.** They live in separate
   namespaces (as `map_observations.source_namespace` already does) until a
   reconciliation rule is written here.
6. **Every run records what it did** in `ingest_runs`: source, window, rows
   seen, inserted, rejected and why.
7. Ingest writes **only** tier 1 (archive) or the recent tier-2 table; tier-3
   refresh is a separate, re-runnable step. Ingest runs through the broker's
   write tools or as a Connect job, never from a laptop holding a database
   password.

## 6. Plumber API contract — **PROPOSAL except `/health`**

| Route | Purpose | Status |
|---|---|---|
| `GET /health` | Liveness + dependency check. The deploy-verify gate. | **required, v1** |
| `GET /tiles` | Aggregate bins for a bounding box + zoom + time window + unit | proposed |
| `GET /stats` | Dashboard summaries for a filter set | proposed |
| `GET /devices` | Distinct devices with coverage windows | proposed |
| `GET /measurements` | Radiation readings in a bounding box (≤ 5°) + UTC date range (≤ 366 days, end exclusive), `limit` ≤ 5000. **One unit per response:** `unit` is `cpm` (default) or `usv`, returned as published, never converted; any other upstream unit (e.g. `status`, device status — not radiation) is `400 unsupported_unit`. Reads Supabase only; `503 supabase_unavailable`, never a file fallback. **T-008 limited development slice** over `public.measurements_slice` (one day, 10 km around 37.42, 141.03), not the archive. | implemented locally, **not applied to Supabase, not deployed** (T-008) |

- `GET /health` returns 200 with a JSON body that names the API, its version,
  and whether its dependencies resolved. It is the only thing that proves a
  deploy is live.
- Domain logic lives in `api/R/*.R` as plain functions with **no plumber
  imports**; `api/plumber.R` is thin routes. Tests in `api/testme.R`.
- Every route that takes a bounding box or a time window **validates and bounds
  it** — an unbounded query against the full archive is a bug, not a feature.
- Errors are JSON with a machine-readable code and a human sentence.

### 6.1 `GET /measurements` from Supabase Storage — **PROPOSAL, needs team ratification**

> Drafted on `feature/d2-storage-source-Cici`, 2026-10-16. Cici approved local
> development only; this section is **not ratified** until the team (and Tim,
> for anything touching Storage policies) accepts it. Until then the database
> source above is the contract and this is an opt-in development path.

- **Source selection is explicit.** `MEASUREMENTS_SOURCE` is `supabase_db`
  (the default when unset — the behavior above) or `supabase_storage`. Any
  other value is `503 source_misconfigured`. Neither source falls back to the
  other, to the Safecast API, or to a bundled file.
- **What is read.** CSV objects in the private bucket `safecast` whose columns
  are the Safecast REST API measurement record plus `ingested_at` and `source`
  (realtime snapshots, written by a process outside this repo). The searched
  scope is configured, never inferred from a request: either an explicit list
  of verified object paths (`SUPABASE_STORAGE_OBJECTS`) or one prefix listed
  with pagination (`SUPABASE_STORAGE_PREFIX`). Exactly one must be set.
- **No date-based pruning.** Ingestion-date folders and the gap between
  `captured_at` and `ingested_at` are not used to skip objects: one sample does
  not prove a bound. Every object in scope is searched; the time filter is on
  `captured_at` only.
- **Bounded.** At most `SUPABASE_STORAGE_MAX_OBJECTS` objects (default 50,
  hard cap 200), 10 MB per object, 100 MB per request, 20 list calls, and a
  25 s request budget. A scope that exceeds a bound is `503
  storage_scope_too_large`; a failed list or download is `503
  storage_unavailable`. Partial results are never served.
- **Same parameters, validation, bounds, unit rules and 8 output fields** as
  the database source. `user_id` and every other column are dropped on read.
- **Identity and duplicates.** `id` is Safecast's measurement id (the REST API
  `id`; it equals `original_id` in the inspected snapshot). Rows with the same
  `id` and identical output fields across objects are one measurement. Rows
  with the same `id` but different fields are **conflicts**: none of the
  variants is served, and the response lists them.
- **Response changes for this source only:** `source = "supabase_storage"`,
  `table = null`, a different `label`, and a new `coverage` object naming the
  bucket, the searched objects, rows read / rejected / merged, conflicts, the
  `captured_at` range present in scope, `complete_for_scope`, and the sentence
  that results are limited to those objects. The database source's response
  is unchanged. No React code consumed `/measurements` when this was drafted.
- **Access requirement, unmet on 2026-10-16.** The API reads with the
  publishable key (role `anon`). The bucket is private and `storage.objects`
  has no policies, so `anon` can neither list nor download. Serving this
  source needs a ratified `SELECT` policy on `storage.objects` for bucket
  `safecast` (or a decision to use a different read path). That policy is a
  security decision for the team and Tim, not part of this proposal's code.

## 7. Data and access invariants

1. **RLS is on for every table**, enabled in the same migration that creates the
   table. Public measurement data is world-readable by policy, not by absence of
   a policy.
2. **Schema changes are migration files in `supabase/migrations/` only.** A
   change applied to the database but not committed as a migration did not
   happen.
3. **Three database roles**, held by the broker and by nobody else:
   `safecast_mcp_read` (SELECT), `safecast_mcp_write` (INSERT/UPDATE),
   `safecast_mcp_ddl` (CREATE/ALTER/DROP). Students never hold a database
   credential of any kind.
4. **The service-role key appears nowhere in this repo, in no bundle, ever.**
5. **Agents reach the database only through the broker** — `safecast_query`,
   `safecast_execute`, `safecast_ddl`, `safecast_storage_*`. Every write is
   attributable to a person via their personal token.
6. No personal data is stored. The dataset is public measurements; the only
   people-shaped identifiers in this repo are GitHub handles.

## 8. Deployment invariants

1. Four Connect content items — SPA and API, each on a dev and a prod tier —
   provisioned **once, by a human**. GUIDs are pinned in
   `connect-target.yaml`; until a human provisions one, it holds the posit-dlc
   sentinel value. **Never invent a GUID and never create content from
   automation.**
2. **Branch → tier is the deployment model**: push to `dev` deploys the dev
   tier; push to `main` deploys prod. `dev` → `main` is a Tim-only PR.
3. **Manifests are committed, never regenerated in CI.** After touching
   `api/R/` or an API dependency, run `Rscript api/manifestme.R` and commit.
4. Deploys are **fire-and-forget**. Green CI means "the bundle was accepted."
   Live means `/health` answers.
5. CI uses a **publisher-role** Connect key from a repo secret — deliberately
   unable to administer the server.
6. **The three posit-dlc gates bind everyone**: human reads code before publish
   (GATE 1); human confirms the target GUID via `preflight.sh` (GATE 2); human
   decides what stays on the server (GATE 3).

## 9. Attribution

Every view, export, and page that shows a measurement credits **Safecast**
and links to https://safecast.org, and names the CC0 dedication. Derived
values — interpolations, tile means, unit conversions — are labeled as derived
and are never presented as raw Safecast readings.

## 10. Out of scope for v1

Do not volunteer these; adding one starts with a SPEC edit: user accounts and
saved views, uploading your own measurements, real-time streaming, dose
modeling or health advice, mobile apps, and any write path back to Safecast.

## Explore Map development slice (T-012)

Explore Map reads the same bounded `GET /measurements` Postgres slice as
Measurement Insights: 2024-01-15 UTC, 10 km around 37.42, 141.03, CPM only.
The full day is loaded once, with local six-hour filtering. Pan/zoom does not
fetch other regions. No upstream or embedded-sample fallback is allowed.
Values retain published CPM units; no generic dose conversion is applied.
The UI discloses response truncation/unknown completeness and rejected rows.
Empty and failed requests are distinct and retryable. Download CSV shares the
map's loaded rows and scope. Stations retains its separate source. This is a
historical slice, not a live feed or a completeness claim for the archive.

The complete interface has one map-specific source note, visible only on the
Explore Map tab. There is no top-right Data chip. Explicit layout rows reserve
remaining height for the active page even when the note or navigation wraps.
