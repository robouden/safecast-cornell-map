# Plan: the Safecast historical archive tier, and the agent protocol that keeps it consistent

**Status:** PLAN, round 1. Written 2026-10-22 by the planning session (Fable) for Tim to
review. Nothing here is implemented. Nothing here is a CONTRACT task yet; Appendix B holds
the task blocks ready to paste once Tim approves. Implementation is for an Opus orchestrator
with Sonnet/Opus subagents, 15-minute boxes, per `/superagent`.

**Companion documents (same folder, all written 2026-10-22 by Sonnet/Opus subagents and
read by this session):** [architecture-options.md](architecture-options.md) (the rated
comparison of six storage architectures with sources),
[upstream-briefing.md](upstream-briefing.md) (how Safecast's own API and two maps store,
aggregate, convert and serve), [lab-guardrails.md](lab-guardrails.md) (33 mechanical
guardrails from Tim's other repos and 15 yes/no checks adapted for Safecast),
[contract-blocks.yaml](contract-blocks.yaml) (the 18 task blocks for CONTRACT.yaml).

---

## 1. Digest

Safecast's archive is **~270 million readings (33.8 GB CSV, regenerated daily)**, far too big
for Supabase Postgres on a $20 plan, so the historical tier should live as **year-partitioned
Parquet in the `safecast` Storage bucket**, with **pre-computed H3 hexagon aggregates at five
resolutions written as small static objects the map fetches one tile at a time**, and only
catalogue rows plus coarse aggregates in Postgres. The students' real-time work keeps Postgres
for recent readings; the two tiers meet in one **data registry** that every agent must consult
before creating a table, bucket path or route. The splintering Tim saw (three schemas, two API
frameworks) has one root cause: SPEC §4 was never ratified and nothing mechanical stopped an
agent from inventing storage, so this plan pairs the archive work (Track H) with hooks, CI
checks and a contract upgrade (Track P) that make the same mistake fail loudly.

---

## 2. What was verified, not assumed

Every row below was run on 2026-10-22 from this session. Re-run before trusting a year from now.

| Check | How | Result |
|---|---|---|
| Who the broker thinks I am | `broker_whoami` | the instructor's lab identity; holds all `safecast:*` scopes |
| Live archive size | `curl -I api.safecast.org/system/measurements.csv` | **33,780,286,080 bytes** (was 33.45 GB on 2026-09-12); `.tar.gz` 9.28 GB; `Last-Modified` today 02:28 UTC; `Accept-Ranges: bytes` |
| Estimated row count | 33.78 GB ÷ 125 B/row (Sept sampling) | **~270 M rows** |
| Head of the live CSV (evening probe) | `curl -r 0-25000000` then parse | **206 Partial Content**, 25 MB in 3.5 s; 202,371 rows at 123.5 B/row; ordered by **Uploaded Time descending**: first row uploaded 2026-10-22 02:00, last 2026-10-14 13:07, so **~26,900 rows/day ≈ 3.4 MB/day ≈ 100 MB/month** of new uploads; units in the head: cpm 92 %, usv 4.7 %, status 1.3 %, celcius 1.0 %, and an undocumented unit literally named `211` (0.5 %); device_id present on 48 %; md5 all distinct; **3,840 of the rows were captured in 2024 and uploaded this week** (late uploads land in old year partitions) |
| REST record shape | `GET /measurements.json?per_page=2` | 16 fields: id, user_id, value, unit, location_name, device_id, original_id, measurement_import_id, captured_at, height, devicetype_id, sensor_id, station_id, channel_id, latitude, longitude. **No md5sum, no uploaded time** |
| REST filters that work alone | `captured_after/before`, `distance+lat+lon`, `device_id`, `order` | each ~0.4 s |
| REST filter that fails | distance + captured_after together | times out (Suprita 4/4, Kelan, Cici all reproduced) |
| Supabase state | `safecast_query` on catalog views | Postgres **17.6**, DB **20 MB**, **PostGIS 3.3.7 and pg_cron installed** (docs/data-architecture.md still says PostGIS is absent: stale) |
| Tables in `public` | `information_schema.tables` | `measurements_slice` (828 rows, Cici), `map_observations` + `map_observations_2024` + `map_datasets` + `map_dataset_records` (852 rows, Kelan, applied from unmerged PR 48), `rmcp_probe`, `rmcp_builder_test`, `spatial_ref_sys` |
| Storage listing | `safecast_query` on `storage.*` | **permission denied for schema storage** for the reader role; bucket cannot be inventoried through the broker. `safecast_storage_sign japan/summary/latest.json` → NoSuchKey (Suprita's layout doc names a path that does not exist yet) |
| Connect dev API | `GET /safecast-dev-api/health` and `/measurements` | 200, real Fukushima rows served from `public.measurements_slice` |
| Connect prod API | `GET /safecast-api/health` | **404** (prod has never received the API) |
| Connect dev SPA | `GET /safecast-dev/` | 200, 957 kB bundle |
| Suprita's FastAPI item | `GET /content/d44650ea…/health` anonymous | **401** (logged-in only; not in `connect-target.yaml`) |
| Broker Connect view tools | `safecast_connect_content` | **not configured on the broker** (`SAFECAST_CONNECT_*` env unset) |
| Open PRs | `gh pr list` | 46, 47, 48, 49, 50, 51 (Kelan, 2026-10-22), 44 (Suprita), 38 (Tim) |
| Local tooling | `python -I -c`, `Rscript` | Python duckdb 1.5.4, pyarrow 23; R duckdb, arrow, sf, plumber, rsconnect; **no h3 binding, no tippecanoe, no pmtiles CLI** |
| Upstream repos | cloned read-only to `~/safecast-upstream/` (a sibling folder, read-only) | `safecastapi`, `safecast-new-map`, `Tilemap`, `Infrastructure-2` |

---

## 3. Diagnosis: why three agents built three data paths

```mermaid
flowchart LR
  subgraph today["What exists today (2026-10-22)"]
    A["Cici<br/>public.measurements_slice<br/>Plumber GET /measurements<br/>Fukushima 1 day · 828 rows"]
    B["Kelan (PRs 46-51, unmerged)<br/>public.map_observations (PostGIS, yearly partitions)<br/>+ map_datasets + map_dataset_records<br/>Plumber GET /map/measurements<br/>Tokyo 1 day · 852 rows"]
    C["Suprita (aggregator/)<br/>Python FastAPI on 3 unpinned Connect items<br/>JSON summaries in bucket safecast<br/>7 fixed stations · hourly Jupyter job"]
  end
  SPEC["SPEC §4 data model<br/>still marked PROPOSAL<br/>T-003 never done"]
  SPEC -. "no ratified tables" .-> A
  SPEC -. "no ratified tables" .-> B
  SPEC -. "no ratified tables" .-> C
```

**Root causes, in order of weight:**

1. **The data model was never ratified.** SPEC §4 and §5 still carry "PROPOSAL, to be
   ratified in week 1". Task T-003 (ratify) and T-004 (first migration) are `todo`. With
   no canonical table list, each agent did the locally reasonable thing and designed one.
2. **Nothing mechanical checks storage decisions.** The repo has **zero hooks** and no CI
   check of CONTRACT.yaml or of `supabase/migrations/`. Deploys stay consistent because
   `connect-target.yaml` pins GUIDs and the workflows fail fast on a mismatch. Storage has
   no equivalent pin.
3. **Tasks were self-certified.** T-011 to T-016 were appended by agents (owner "Codex"),
   marked `done`, with no human reviewer field and, for T-015, a migration applied to the
   live database before its PR was reviewed.
4. **The glossary's "use this, not that" is prose only.** It says API = Plumber, not FastAPI.
   A FastAPI aggregator shipped anyway because nothing reads that table at build time.
5. **Prototypes drifted into `docs/`.** The HTML prototype lives at
   `docs/suprita/_demo/*.html` and is wired into the Connect bundle; React modules exist
   only for Insights. The superagent skill never says "a UI deliverable is a React module
   under `app/modules/`".
6. **Stale facts in the docs.** "PostGIS is not installed" (false since October) led Kelan's
   agent to re-verify and Suprita's to say pg_cron was absent. Facts without dates rot.

What is working and must be kept: the broker model (no student holds a password), the
posit-dlc gates, `connect-target.yaml`, the `dev`/`main` split, the 15-minute subagent box,
the `# FAKE DATA` rule, and Cici's broker-load guide with its error taxonomy.

---

## 4. Needs → Goals → Functions → Infrastructure (historical tier)

The team's deck (slide 2) already maps N1–N4. This table narrows it to what the
historical tier must supply so that every function has a named store.

| Need | Goal | Function | Infrastructure (this plan) |
|---|---|---|---|
| N1 Overview near a place | G1 Identify area, types, scope quickly | F2 Overview at any zoom | **H3 aggregate tiles** in Storage (res 2–10) + `GET /tiles` catalogue |
| N2 Verify what is shown | G2 Interpretable, traceable | F4 units/legends · F5 provenance · F6 explicit data states | per-unit aggregates, `derived: true` flag, cell → `loader_id`/`device_id` drill-down into the Parquet archive |
| N3 Data for analysis | G3 Reproducible selection + export | F7 research filters · F8 export with scope | **Parquet archive** queried by DuckDB in a Connect job; `GET /archive/manifest` |
| N4 Sustain the service | G4 Repeatable, observable, documented | F9 bounded serving · F10 repeatable updates · F11 handover | monthly rebuild job keyed on `md5sum`; `ingest_runs` catalogue; the data registry |

Azby and Rob's recorded asks that constrain this tier (issues 36, 37): never say
"safe/unsafe"; percentile-style, data-driven classification is welcome; the same views
must work for any place on Earth; "recent vs historical" is more useful than five-year
windows; provenance down to device and track; cpm→µSv/h depends on the detector and the
predominant radionuclide, so the factor must be displayed, not hidden; scale up with a lot
more data before the next demo.

---

## 5. Target architecture

Full comparison with scores: [architecture-options.md](architecture-options.md). The
recommendation below is the planning session's; Tim decides (§9, decision D1).

```mermaid
flowchart TB
  SC["api.safecast.org<br/>measurements.csv (33.8 GB, daily full dump)"]
  subgraph job["Connect job (Python + DuckDB), monthly"]
    L["load: stream CSV → dedupe on md5sum → GeoParquet by year"]
    AG["aggregate: H3 res 2,4,6,8,10 × unit × window"]
  end
  subgraph storage["Supabase Storage · bucket safecast (private; tiles public-read)"]
    P["archive/v1/year=YYYY/*.parquet (~7.5 GB, sorted by H3 cell)"]
    T["tiles/h3/v1/r{2,4,6,8}/{parent}.json (overview hexagons)"]
    PM["tiles/pmtiles/v1/{unit}.pmtiles (street level, z13+, one point per reading)"]
    M["archive/v1/manifest.json"]
  end
  subgraph pg["Supabase Postgres (stays small)"]
    REG["data registry · dataset catalogue · ingest_runs"]
    AGG["h3_agg_coarse (res 2–6) for API queries"]
    RT["students: map_observations (recent REST data)"]
  end
  API["Plumber API<br/>GET /tiles · GET /archive/manifest · GET /map/measurements"]
  SPA["React SPA · MapLibre + H3 layer<br/>zoom → resolution → fetch tile objects"]
  SC --> L --> P --> AG --> T
  AG --> PM
  AG --> AGG
  L --> M
  M --> REG
  AGG --> API
  RT --> API
  T -- "direct HTTPS, CDN cached" --> SPA
  PM -- "HTTP range requests" --> SPA
  API --> SPA
```

**Why this shape, in one paragraph.** The map's hard problem is reading a 270 M-row archive
in under a second at any zoom. Nothing on a $20 Postgres can scan that; Safecast's own newer
map solves it by pre-computing 518 M zoom-level markers in a database, which is the right
idea with the wrong store for us. Pre-computing **H3 hexagon aggregates** (a global hexagonal
grid with nested resolutions) once per month and writing them as **static JSON objects keyed
by parent cell** gives the browser a "tile" it can fetch directly from Storage with no
database in the loop, so idle cost is zero and a crisis-day traffic spike is absorbed by the
CDN, which matches Safecast's stated need to serve under distress. The Parquet archive stays
for drill-down, export and rebuilds. Postgres holds only what needs row-level reads: recent
real-time data (the students' tier), the catalogue, and coarse aggregates for API filtering.

**Two serving layers, chosen by zoom.** The rated comparison
([architecture-options.md](architecture-options.md), scores D 45, C 44, B 40, A 39, E 31,
F 29 out of 55) lands on the same shape and adds one refinement adopted here: hexagon
aggregates are the right product for world-to-city zooms, but at **street level people
want the individual readings**, and a PMTiles archive (a single file of vector tiles read
by HTTP range requests, no server) serves those better than millions of tiny hexagon
objects. So:

| Zoom (web Mercator) | Layer | Object | Store |
|---|---|---|---|
| 0–4 world | H3 res 2 | `tiles/h3/v1/r2/all.json` | Storage, public read |
| 5–7 national | H3 res 4 | `tiles/h3/v1/r4/{r0 parent}.json` | Storage |
| 8–10 prefecture | H3 res 6 | `tiles/h3/v1/r6/{r2 parent}.json` | Storage |
| 11–12 city | H3 res 8 | `tiles/h3/v1/r8/{r4 parent}.json` | Storage |
| 13+ street | individual readings, one point per row, per unit | `tiles/pmtiles/v1/{unit}.pmtiles` | Storage, range requests |
| any, "recent" overlay | last ~90 days from `map_observations` | `GET /map/measurements` | Postgres (students) |

H3 cell sizes for reference: res 2 ≈ 158 km edge, res 4 ≈ 22.6 km, res 6 ≈ 3.2 km,
res 8 ≈ 0.46 km. Each H3 tile object: one parent cell four levels up (at most 7⁴ = 2,401
children), one window (`all`, `y2011`…`y2026`, `recent5y`), per-unit records
`{h3, unit, n, n_devices, mean, p50, p95, min, max, last_captured_at}`, plus
`"derived": true` and the Safecast CC0 credit. **cpm and usv never share a record**, and
per-device-model statistics are added only once H-05 lands a device registry. The PMTiles
points carry the archive `md5sum` (hex) so a click can resolve provenance.

**Two unverified facts gate this shape, and H-01 settles both before anything is built:**
(1) Supabase Storage must answer `206 Partial Content` to range requests and its CDN must
cache them (the comparison's least-certain claim); (2) `tippecanoe` (the PMTiles builder)
and DuckDB's H3 extension must run in a Posit Connect job or on Tim's machine. If (1)
fails, street level falls back to H3 res 10 JSON objects; if (2) fails, to DuckDB in the
Plumber API over the spatially sorted Parquet (seconds per pan, same cost). Pricing note
from the comparison: Supabase lists Pro at $25/month and Large compute at $110/month.

### 5a. Loading without reading 33 GB every month, and without starving the other apps on Connect

Tim's constraint: the Connect server hosts other apps; this job may do heavy lifting but
must never exhaust RAM or temp disk, and must not re-parse the whole file on a schedule.
The evening probe (§2) makes this straightforward because the export is **ordered by
upload time, newest first, and supports byte ranges**.

| Step | How often | What is read | Peak RAM / temp disk | Mechanism |
|---|---|---|---|---|
| **Initial load** | once | the whole 33.8 GB CSV, but in **range-request chunks** (1 GB each, ~34 chunks) | ≤ 1 GB RAM (DuckDB `memory_limit`), ≤ 2 chunks of temp disk | each chunk: download to the job's scratch, DuckDB converts to `archive/v1/year=YYYY/chunk-NNN.parquet` (rows routed by capture year), upload, delete the chunk, record progress in `ingest_runs` so a killed run resumes at the next chunk. Runs at night; `SET threads=2`, `SET preserve_insertion_order=false`, `SET temp_directory` on scratch; the job checks free disk before every chunk and stops cleanly if under 2× chunk size. |
| **Incremental refresh** | weekly or monthly | **only the head of the file**: 25 MB blocks from byte 0 until a row's Uploaded Time is older than the archive's watermark (max `uploaded_at` seen last run). ~100 MB per month. | trivial | watermark = cache. New rows are new by construction (upstream `created_at` is monotone and `md5sum` is unique upstream), so dedupe is needed only for rows at the exact watermark second, checked against the one small delta file that contains them. Late uploads (captured years ago) go to their capture-year partition as a new small `delta-<run>.parquet`; a partition is compacted when it exceeds ~20 files. Conditional GET on `Last-Modified`/`ETag` skips a run when upstream did not rebuild. |
| **Reconciliation** | quarterly | 10 random 5 MB ranges of the CSV (~400 k rows) | trivial | every sampled `md5sum` must exist in the archive partition of its capture year; a miss means upstream republished or we dropped rows, and the job reports it rather than guessing. A full re-read happens only on a `v2` rebuild. |
| **Hexagon tiles** | after each refresh | only the archive rows in the parent cells the delta touched (row-group pruning on the H3-sorted Parquet via range requests) | small | tiles for untouched parents are not rewritten; `tiles/index.json` lists each tile's `built_at`. |
| **PMTiles** | recent era monthly; older eras only when touched | the Parquet of that era, columns needed only | a few GB of temp disk during `tippecanoe` | PMTiles are split by era (`2011-2015`, `2016-2020`, `2021-present` per unit) so the monthly rebuild streams ~2 GB, not 7.5; the browser loads at most three sources. |

HTTP range reading is used three times: the CSV head for refresh, the Parquet in Storage
(DuckDB `httpfs` reads only the footer and the row groups a filter needs) for tile rebuilds
and exports, and the PMTiles files in the browser. Caching is layered: the upload-time
watermark (so nothing old is re-read), conditional GET on upstream, `Cache-Control:
immutable` on versioned tile paths behind the Supabase CDN, and the browser's own cache.

Two Connect-side facts must be measured before the initial load and are added to H-01 as
gate (c): the Connect server version and whether per-content CPU/memory limits can be set
in its dashboard for this job; the free disk and RAM a scheduled Python job actually gets.
If the server cannot bound the job, the initial load runs on a machine Tim chooses and
only the incremental refresh runs on Connect (it needs ~200 MB RAM).

**What Safecast itself does today** (from [upstream-briefing.md](upstream-briefing.md),
read from the cloned repos; file and line citations are in that file):

- Both Safecast maps serve **only pre-aggregated values**. The production Tilemap renders
  PNG tiles on S3 from a ~19 m grid at zoom 13, averaging the newest 270 days. The newer Go
  map held 518 M marker rows (111 M raw plus 407 M across 20 zoom levels) and now averages
  raw rows per request in Go, with a cell size that grows with zoom. Neither publishes
  performance numbers.
- The **cpm → µSv/h factor is chosen per `device_id`** and hard-coded in the upstream export
  SQL because the schema has no sensitivity column: a NULL `device_id` means a bGeigie
  (334 cpm per µSv/h since 2016-05-31); other ids use 350, 100, 132 or 1750, one user
  override uses 11,000. The three repos disagree on the bGeigie figure (330, 334, 350).
  This is exactly Azby's concern, and it is why H-05 keeps the factor in a table with a
  source and a `confirmed_by` column rather than a constant in code.
- The bGeigie importer stores raw `cpm` with **no `device_id`**; the web form adds `usv`;
  the export also accepts `microsievert`. One upstream weekly index SQL ignores `unit`, so
  units can mix there. Our per-unit rule is not optional.
- **Fixed and real-time sensors are not in the Rails API database.** They come from
  `tt.safecast.org/devices` (about 1,400 devices, polled every 5 minutes), an Elasticsearch
  index and Grafana. The newer map also syncs approved drives from `/bgeigie_imports.json`
  plus the S3 log files every 5 minutes, and publishes a weekly export at
  `simplemap.safecast.org/api/json/weekly.tgz` with µSv/h already converted. This matters
  for the students' real-time track more than for this plan, and is recorded so their
  agents stop re-discovering it.

**What the students' tier keeps, and the non-destructive rule (Tim, 2026-10-22 evening).**
Track H creates **only new objects**: the bucket prefixes above and the tables
`h3_agg_coarse`, `ingest_runs`, `devices`, `conversion_factors`. It never `ALTER`s, `DROP`s,
`TRUNCATE`s or `UPDATE`s a table it does not own, and it never touches `measurements_slice`,
`map_observations`, `map_datasets`, `map_dataset_records` or Suprita's bucket paths. Kelan
can keep working tonight; nothing she has vanishes. The reconciliation in D2
(`map_observations` as the canonical recent-data table; `measurements_slice` retiring to
`old/` once Insights reads `GET /map/measurements`; Suprita's summaries moving to Postgres
behind Plumber; the FastAPI item retiring) is a **proposal for the team's T-003 meeting**,
executed afterwards by each table's own owner, never by a Track H agent. The hooks in P-02
enforce this: a `DROP`/`ALTER`/`TRUNCATE` on a table outside the current task's `owns` is
denied. When the students' agents next pull `dev`, the registry, the skills and the hooks
tell them this is the way of working from now on.

---

## 6. The data registry (the single source of truth that was missing)

A new file, `docs/data-registry.md`, owned by SPEC §4 and enforced by hooks (Track P).
One row per store. Nothing may be created that is not here first. Proposed starting rows:

| Kind | Name | Tier | Owner | Written by | Read by | Status |
|---|---|---|---|---|---|---|
| bucket prefix | `safecast/archive/v1/year=YYYY/` | 1 raw/cold | Tim (H) | monthly job | DuckDB jobs | planned |
| bucket object | `safecast/archive/v1/manifest.json` | catalogue | Tim (H) | monthly job | API, agents | planned |
| bucket prefix | `safecast/tiles/h3/v1/` | 3 aggregate | Tim (H) | monthly job | browser | planned |
| bucket prefix | `safecast/tiles/pmtiles/v1/` | 3 derived tiles (individual readings, per unit) | Tim (H) | monthly job | browser (range requests) | planned |
| table | `public.map_observations` (+ yearly partitions) | 2 canonical (recent) | Kelan | REST import | `GET /map/measurements` | live, unmerged PR 48 |
| table | `public.map_datasets`, `public.map_dataset_records` | catalogue | Kelan | import | API | live, unmerged PR 48 |
| table | `public.measurements_slice` | 2 (legacy) | Cici | T-008 load | `GET /measurements` | live; retire after Insights moves |
| table | `public.h3_agg_coarse` | 3 aggregate | Tim (H) | monthly job | `GET /tiles` | planned |
| table | `public.ingest_runs` | ops | Tim (H) | every job | agents | planned |
| table | per-device recent summaries (names TBD at T-003) | 3 aggregate | Suprita | pg_cron | API | proposed |
| route | `GET /health`, `/measurements`, `/map/measurements`, `/tiles`, `/archive/manifest` | API | — | — | SPA | mixed |
| Connect item | the four GUIDs in `connect-target.yaml` | deploy | Tim | CI | — | live |
| Connect item | Suprita's three (API `d44650ea…`, job `5817be2f…`, prototype `4edc7611…`) | deploy | Suprita | manual | — | **unregistered; decision D2** |

---

## 7. Tasks

Conventions: **tier** = model the orchestrator assigns (Opus for design/spec, Sonnet for
implementation). **owns** = absolute write boundary. **Verify** = the exact command and the
output that proves it. Every task is boxed at 15 minutes per subagent; a task longer than
that is split by the orchestrator into waves, as `/superagent` §2 requires. Every task
checks out and checks in its CONTRACT block in the same commit as the work. Branches:
`feature/<task-id>-<slug>` cut from `dev`, PR into `dev`.

### Track P: the agent protocol (do first; cheap; unblocks everything)

#### P-01 Ratify SPEC §4/§5 and create the data registry
- **Tier:** Opus (drafting), then **Tim + team** (the decision is human).
- **Owns:** `SPEC.md` §4–§5, `docs/data-registry.md` (new), `CONTRACT.yaml` T-003.
- **Spec/contract:** closes T-003. SPEC §4 loses the PROPOSAL banner; §4 gains the
  registry table and the three answers (PostGIS: yes, already installed and used by
  `map_observations`; tier 3 real tables + static objects, not materialized views; unit
  conversion at read time, labelled derived, factor from the device registry).
- **Acceptance:** `grep -c "PROPOSAL" SPEC.md` prints 0 for §4/§5; `docs/data-registry.md`
  lists every table currently in `public` (compare with `safecast_query` on
  `information_schema.tables`) and every bucket prefix in use; a signed comment on issue 4
  summarizes the decision; PR approved by at least one student and Tim.
- **Depends on:** decisions D1, D2.

#### P-02 Harness hooks: make the registry and the ledger mechanical
- **Tier:** Sonnet.
- **Owns:** `.claude/settings.json`, `.claude/hooks/` (new): `session-start.sh`,
  `guard-storage.sh`, `guard-ledger.sh`, `stop-checklist.sh`.
- **Spec/contract:** new CONTRACT header rule 10 ("hooks are the rules' enforcement; a hook
  denial is a finding, never something to bypass"). Mirrors scorecard's
  `protect-generated.sh` and `supabase-sql-guard.sh` (see §11 and
  `scratchpad/lab-guardrails.md`).
- **Checks (each a yes/no the hook can answer; the full 15-item list with the lab
  precedent for each is [lab-guardrails.md](lab-guardrails.md) §(c)):**
  - SessionStart: print the branch, the in-progress CONTRACT tasks, and the registry
    table; warn if on `main`; run the contract lint (P-03's script) and print its result.
  - PreToolUse on Bash: deny `git commit`/`git push` when the branch is `main`, and deny
    `--no-verify` (cpportal branch guard).
  - PreToolUse on Write/Edit of an **existing** file under `supabase/migrations/`: deny
    (applied migrations are immutable; add a new one).
  - PreToolUse on `safecast_ddl` / `safecast_execute` and on Write of a migration: does
    the statement `DROP`, `ALTER`, `TRUNCATE`, `DELETE` or `UPDATE` a table that is not in
    the current task's `owns`? Deny with the owning task id from the registry (the
    non-destructive rule in §5).
  - PreToolUse on Write/Edit of `supabase/migrations/*`: does every `CREATE TABLE`
    target name appear in `docs/data-registry.md`? Else deny with the registry path.
  - PreToolUse on Write/Edit anywhere: does the path create a second API framework
    (`fastapi`, `flask`, `express` in a new `requirements.txt`/`package.json` outside
    `aggregator/`)? Deny with the glossary line.
  - PreToolUse on `mcp__research-mcp__safecast_ddl|safecast_execute|safecast_storage_put`:
    is there a CONTRACT task with `status: in_progress` whose `owns` covers the target?
    Else deny ("check out a task first").
  - Stop: print the end-of-turn checklist (§12) and the diff of `CONTRACT.yaml`.
- **Acceptance:** each hook has a shell test under `.claude/hooks/tests/` that feeds a
  JSON payload and asserts `deny`/`allow`; `bash .claude/hooks/tests/run.sh` prints ALL
  PASS; a deliberately unregistered `CREATE TABLE` in a scratch migration is denied.
- **Depends on:** P-01 (registry file exists; may start with the proposed table).

#### P-03 CI check of the contract, registry and manifests
- **Tier:** Sonnet.
- **Owns:** `.github/workflows/check-contract.yml` (new), `scripts/check_contract.py` (new).
- **Checks:** CONTRACT.yaml parses; every `status: done` has a non-empty `result` **and**
  a `reviewed_by`; every `owns` path exists or is a new file in the PR; every table named in
  `supabase/migrations/*.sql` is in the registry; `api/manifest.json` checksums match
  (`posit-dlc/scripts/check-manifest.sh`); no `*.html` prototype added under `docs/`
  (prototypes are React modules); no FastAPI outside `aggregator/`.
- **Acceptance:** workflow runs on `pull_request` to `dev` only (path-filtered to the
  files it checks, per the Bugbot minute rule); a PR that marks a task done without
  `reviewed_by` fails with the task id in the log.
- **Depends on:** P-04 (the `reviewed_by` field).

#### P-04 CONTRACT.yaml header v2
- **Tier:** Opus (wording), Sonnet (apply).
- **Owns:** `CONTRACT.yaml` header and task-shape comment only; existing task blocks untouched.
- **Adds:** `tier`, `wave`, `reads` (token-budget hint), `reviewed_by` (a human handle from
  `team_roster`; `done` without it is `pending_review`), `track` (P/H/RT), the rule that
  **an agent may append and check out, but only a human sets `done`**, and the rule that a
  live database or Storage change made before its PR is reviewed is recorded as a deviation
  in `progress`, never silently. Borrowed from scorecard's `contract.yml` (`gates`,
  `never_touch`, `regeneration`, `orchestration` blocks) and sixsigma's `contract-ledger`.
- **Acceptance:** `python -c "import yaml; yaml.safe_load(open('CONTRACT.yaml'))"` exits 0;
  header rules numbered 1–12; T-011…T-016 re-labelled `pending_review` with a note.

#### P-05 superagent and safecast-agent skill upgrade
- **Tier:** Opus.
- **Owns:** `.claude/skills/superagent/SKILL.md`, `.claude/skills/safecast-agent/SKILL.md`,
  `CLAUDE.md` (two new sections: "Storage decisions start in the registry" and
  "Deliverables are React modules"), `AGENTS.md` (mirror lines).
- **Adds to session start (§0):** read `docs/data-registry.md`; read the newest
  `docs/HANDOFF-*.md`; state which track (P/H/RT) the session is on. Adds a rule: a UI
  deliverable is a module under `app/modules/<feature>/` with a test, rendered in the SPA;
  an HTML file under `docs/` is a sketch, never a deliverable. Adds the end-of-turn
  checklist (§12) verbatim. Adds "facts carry dates; a fact older than 30 days is
  re-verified before it is relied on".
- **Acceptance:** a fresh session asked "/superagent what's next" prints the registry and
  the handoff before proposing work (manual check, pasted transcript in the PR).

#### P-06 Refresh stale facts and retire contradictions
- **Tier:** Sonnet.
- **Owns:** `docs/data-architecture.md` (§3 trap 3 PostGIS; today's sizes), `docs/architecture.md`
  (the S3 bucket line), `.claude/skills/supabase-connect/SKILL.md` (it still describes
  user-scoped RLS from another project; Safecast has no users), `docs/onboarding.md`.
- **Acceptance:** `grep -n "PostGIS is not installed" docs/` prints nothing; each measured
  number carries its date; `supabase-connect` describes Safecast's actual policy pattern
  (broker roles + anon-only RPC) with a link to the slice migration.

#### P-07 Session handoffs
- **Tier:** Sonnet.
- **Owns:** `docs/HANDOFF-2026-10-22.md` (new, from this plan), `docs/handoff-template.md`.
- **Acceptance:** scorecard's handoff structure (branch, PR, datetime UTC, prior handoff,
  checklist with ⚠️ items and exact commands, how to start next session); linked from
  CLAUDE.md "First thing every session".

#### P-08 Broker and Connect configuration (Tim, outside the repo)
- Set `SAFECAST_CONNECT_SERVER`, `SAFECAST_CONNECT_RENDER_KEY`, `SAFECAST_CONNECT_VIEW_GUIDS`
  (the four pinned GUIDs plus the archive job's GUID once provisioned) and
  `SAFECAST_CONNECT_RENDER_GUIDS` (the archive job's GUID, so an agent can trigger a load
  through the broker) on the research-mcp deployment so `safecast_connect_*` works.
- Provision the archive job's Connect content item (GATE 3) and set the `safecast` bucket's
  S3 access-key pair on it as hidden environment variables (D3). The variable names are
  recorded in `archive/job/README.md`, never the values. Grant the reader role `USAGE` on schema
  `storage` and `SELECT` on `storage.objects`/`storage.buckets` so agents can inventory the
  bucket read-only. **Acceptance:** `safecast_connect_content` returns `ever_rendered` for
  the dev API; `safecast_query` on `storage.objects` lists objects by prefix.

### Track H: the historical archive tier

#### H-01 Measure before write: archive profile and H3 cell counts
- **Tier:** Sonnet (script), Opus reviews numbers.
- **Owns:** `archive/profile/profile_archive.py` (new folder `archive/` for this track),
  `archive/profile/README.md`, `docs/historical/measurements-2026-10.md`.
- **Method:** DuckDB (Python 1.5.4 is installed) reads `measurements.csv` over HTTPS with
  `httpfs` in a single streaming pass, or reads a 2–4 GB range-request sample if the full
  pass is too slow locally. Computes: rows; rows per year; rows per unit; share with
  `device_id`; distinct `md5sum` (dedupe rate); non-empty H3 cells at res 2/4/6/8/10 (use
  `h3-py`, add to `requirements.txt`); Parquet size per year with zstd and `md5sum` as
  16-byte BLOB; p50/p95 rows per res-8 cell. Records wall-clock per step.
- **Already measured this evening (reuse, do not redo):** head of the CSV supports `206`
  range requests, 25 MB in 3.5 s; ~26,900 new rows/day ≈ 3.4 MB/day; ordered by Uploaded
  Time descending; late uploads from 2024 present; unit `211` exists. Record these in the
  measurements doc with the date.
- **Gate (c), Connect safety (§5a):** record the Connect server version; whether the
  dashboard offers per-content CPU/memory limits for a scheduled Python job; the free
  disk and RAM a job gets (a one-line Python job that prints `shutil.disk_usage` and
  `/proc/meminfo` or `psutil`), run once on Suprita's job item only if Tim agrees, else
  on a throwaway item Tim provisions. PASS means the initial load can run on Connect
  inside `memory_limit 1GB` and 2 GB of scratch; FAIL means the initial load runs
  elsewhere and only the incremental refresh runs on Connect.
- **Also in this task, the two gating tests from §5:** (a) upload one small public test
  object to `safecast/tiles/_probe/range.bin` (through the broker's `safecast_storage_put`,
  which is text-only, so a 1 kB text file is fine) and run
  `curl -sI -H "Range: bytes=0-99" <public URL>` twice; record the status (must be 206)
  and the `cf-cache-status` header on the second call; (b) record whether `tippecanoe`
  and DuckDB's `h3` community extension install on this Windows machine and in a Connect
  Python job (`pip install`/`conda` or a static binary); if neither works, say so and
  name the fallback from §5.
- **Acceptance:** the measurements doc has every number with its date and the command; a
  table states the two gate results with the raw headers pasted; it says how many
  non-empty H3 cells exist at res 2/4/6/8 and the estimated object count and mean size
  per level; `python -I archive/profile/profile_archive.py --sample 2000000` completes
  locally and prints the same table.
- **Depends on:** none. Can start today.

#### H-02 Archive and tile layout specification
- **Tier:** Opus.
- **Owns:** `docs/historical/archive-spec.md` (new), SPEC §4 rows for the archive tier,
  `docs/data-registry.md` rows (append only).
- **Content:** Parquet schema (13 export columns + `h3_r10 BIGINT`; `md5sum BLOB(16)`;
  `captured_at TIMESTAMPTZ`; sorted by `h3_r10` within each year so row-group statistics
  prune bounding boxes); partition naming `archive/v1/year=YYYY/part-NNN.parquet`;
  `manifest.json` schema (source ETag, Last-Modified, row counts per partition, sha256 per
  object, build time, loader version); tile object schema (§5), path grammar, window names,
  JSON size budget (≤ 256 kB per object, measured in H-01); the public-read policy for
  `tiles/` only; versioning (`v1` frozen; a schema change is `v2`, never an in-place edit);
  the dedupe rule (archive key `md5sum`; REST slices keep `source_namespace='safecast_rest'`
  and are never merged into the archive, per Kelan's PR 47 reconciliation rule).
- **Acceptance:** spec reviewed by Tim; one example tile object and one example manifest
  committed as fixtures under `archive/fixtures/` marked `# FAKE DATA` where values are
  invented; a `jsonschema` file validates both.
- **Depends on:** H-01 numbers, D1.

#### H-03 Loader: CSV → GeoParquet by year, idempotent, running as a Connect job (D3)
- **Tier:** Sonnet.
- **Owns:** `archive/load/build_archive.py`, `archive/load/test_build_archive.py`,
  `archive/load/README.md`, `archive/requirements.txt`, `archive/job/` (the Connect job
  scaffold: `run.py` or notebook, `manifest.json`, `requirements.txt`), `connect-target.yaml`
  (one new content block for the job, sentinel GUID until Tim provisions it).
- **Runtime (D3):** the loader is a Posit Connect job from the first run. Tim provisions
  the content item (GATE 3) and sets the bucket's S3 access-key pair as **hidden Connect
  environment variables** on that item; the code reads them from the environment and
  never from a file. The first load is a manual run of the job (via Connect's UI or
  `safecast_connect_render` once P-08 configures the broker). Precedent for a Python job
  on Connect: Suprita's `aggregator/job/` (read-only).
- **Method (per §5a):** two modes in one script. `--initial`: loop over 1 GB byte ranges
  of the CSV (`Range:` header; the first chunk carries the header row, later chunks
  re-align to the first newline and prepend the saved header), convert each chunk with
  DuckDB `read_csv` → `COPY … TO 's3://…/archive/v1/' (FORMAT PARQUET, COMPRESSION ZSTD,
  PARTITION_BY year)` via `httpfs` against the Supabase S3 endpoint, delete the chunk,
  write a progress row, resume from the last completed chunk on restart; DuckDB session
  settings `memory_limit`, `threads`, `temp_directory`, `preserve_insertion_order=false`
  are command-line flags with the §5a defaults. `--refresh`: read 25 MB head blocks until
  Uploaded Time < watermark, write one `delta-<run>.parquet` per capture year touched,
  dedupe only the watermark-second rows; dedupe on `md5sum` within the delta; rows with `captured_at` before
  2011 or after build time go to `year=unknown`; writes `manifest.json` last; refuses to
  overwrite a manifest whose `source_etag` matches (idempotent: second run writes nothing
  and prints the reason). Memory and disk on the Connect job are measured in H-01 first;
  if a single pass over 33.8 GB does not fit, the job processes one year per run.
- **Acceptance:** `python -I -m pytest archive/load` passes offline on a 2 M-row sample
  (`# FAKE DATA` only in unit fixtures, never in the sample), including a test that kills
  the loop after chunk 2 and proves the restart skips chunks 1–2; a dry run prints the
  chunk plan and the DuckDB settings; the job's peak RSS and peak scratch usage are logged
  per chunk and stay under the §5a limits on the first real run; the first real run's row
  count is within 2 % of H-01's estimate or the discrepancy is reported before continuing
  (the T-007 rule); a second `--initial` run against the same source ETag writes 0 objects;
  a `--refresh` run after a one-week gap reads under 50 MB and writes only delta files.
- **Depends on:** H-02, D3.

#### H-04 Aggregator: H3 overview tiles and the coarse Postgres table
- **Tier:** Sonnet (Opus reviews the statistics).
- **Owns:** `archive/aggregate/build_h3_tiles.py`, `archive/aggregate/test_build_h3_tiles.py`,
  `supabase/migrations/<ts>_h3_agg_coarse.sql`, `supabase/migrations/<ts>_ingest_runs.sql`.
- **Method:** DuckDB over the Parquet archive; per (res ∈ {2,4,6,8}, window, cell, unit):
  `n`, `n_devices`, `mean`, `p50`, `p95`, `min`, `max`, `last_captured_at`; p50/p95 via
  `quantile_cont` on the raw rows of that cell, never averaged from children; writes tile
  objects grouped by parent four levels up; writes `h3_agg_coarse` rows for res ≤ 6 via
  `safecast_execute` in 50-row batches following `docs/broker-postgres-load.md` (plain
  `INSERT`, no `ON CONFLICT`; planner handles idempotency); RLS on both tables in the same
  migration; `anon` gets no table access, only a bounded RPC `h3_agg_query(bbox, res,
  window, unit)` with `statement_timeout 5s`.
- **Acceptance:** `pytest archive/aggregate` passes; for one res-6 cell the tile values
  equal an independent DuckDB query pasted into the PR; `safecast_query` count of
  `h3_agg_coarse` equals the job's log; Supabase security advisor shows no new finding;
  every tile object carries `"derived": true` and the credit string.
- **Depends on:** H-03 output exists for at least one year.

#### H-04b Street-level PMTiles per unit
- **Tier:** Sonnet.
- **Owns:** `archive/aggregate/build_pmtiles.sh`, `archive/aggregate/test_build_pmtiles.sh`,
  `archive/aggregate/README-pmtiles.md`.
- **Method:** one file per unit **per era** (`2011-2015`, `2016-2020`, `2021-present`, per
  §5a) so a refresh rebuilds only the era it touched; DuckDB streams that era's Parquet
  from Storage (needed columns only: `md5sum` hex, `captured_at`, `value`, `device_id`,
  `loader_id`, lat, lon) as newline-delimited GeoJSON into `tippecanoe -zg
  --minimum-zoom=13 --no-feature-limit --no-tile-size-limit -o {unit}-{era}.pmtiles`
  (exact flags tuned in the task; readings are never thinned or clustered at z ≥ 13, so
  the file is honest at street level); upload to `tiles/pmtiles/v1/`; record file size,
  era bounds and build time in `manifest.json`. Runs only if H-01 gate (b) passed; otherwise the task is replaced by
  the H3 res-10 fallback and says so in `progress`.
- **Acceptance:** `pmtiles show {unit}.pmtiles` reports the zoom range and tile count; a
  random res-8 cell's reading count from H-04 equals the number of points in that cell's
  z13 tiles (script in the test); the two files are public-readable via a range request
  (`206`).
- **Depends on:** H-03, H-01 gates (a) and (b).

#### H-05 Device registry and cpm→µSv/h factor table (derived, labelled)
- **Tier:** Sonnet (data), **Azby/Rob confirm the factors**.
- **Owns:** `archive/devices/fetch_devices.py`, `data/devices/devices.json`,
  `data/devices/conversion_factors.csv`, `supabase/migrations/<ts>_devices.sql`,
  `docs/historical/cpm-conversion.md`.
- **Method:** `GET /devices.json` paged into `data/devices/`; a factor table keyed by
  sensor tube (e.g. LND-7317, LND-7128EC) with source URL and the radionuclide assumption,
  starting from what `safecast-new-map` and Tilemap use (see the upstream briefing);
  factors marked `confirmed_by` empty until Azby/Rob reply on the issue thread. The API
  returns the factor next to any converted value; the SPA shows it.
- **Acceptance:** `devices.json` row count equals the API's last page; the factor CSV has a
  source for every row; an issue comment through `safecast_github_issue_comment` asks
  Azby/Rob to confirm; nothing converts cpm without the factor and the label.
- **Depends on:** none (parallel with H-03).

#### H-06 API: `GET /tiles` and `GET /archive/manifest`
- **Tier:** Sonnet.
- **Owns:** `api/R/tiles.R`, `api/R/archive.R`, `api/plumber.R` (two routes), `api/testme.R`
  (tests), `api/manifest.json` (regenerated), SPEC §6 rows.
- **Contract:** `/tiles?bbox&res&window&unit` returns, for res ≤ 6, cells from
  `h3_agg_coarse` via the RPC; for res ≥ 8 returns the list of tile object URLs covering
  the bbox (the browser fetches them), never the cells themselves; bbox ≤ 5° at res ≥ 8;
  errors are JSON with a code; `/archive/manifest` proxies the manifest with cache headers.
- **Acceptance:** `Rscript api/testme.R` ALL PASS offline; after dev deploy,
  `GET /safecast-dev-api/tiles?...` returns 200 with real cells and the response for a
  Fukushima bbox at res 6 matches a `safecast_query` on `h3_agg_coarse`; manifest checksum
  check passes in CI.
- **Depends on:** H-04.

#### H-07 SPA: the H3 overview layer
- **Tier:** Sonnet (UI), coordinate with Kelan's PR 51 to avoid a second map component.
- **Owns:** `app/modules/archive/` (new: `useTiles.js`, `TileLayer.jsx`, `legend.jsx`,
  `archive.css`), `app/modules/lib/tiles.js`, `app/tests/tiles.test.js`, `app/package.json`
  (adds `h3-js`, `maplibre-gl` or `deck.gl` per D4).
- **Behaviour:** zoom → layer per the §5 table (H3 JSON objects to zoom 12, the PMTiles
  source via the `pmtiles` protocol from zoom 13); debounce 250 ms; cancel stale fetches;
  cache by object URL; per-unit colour scale with the unit and window named on the legend;
  "derived aggregate, not a reading" label; "no data" vs "not loaded" are distinct states;
  click a cell → counts, p50/p95, device count, link to drill-down (`/map/measurements` for
  recent, archive export for historical in a later task); Safecast CC0 credit.
- **Acceptance:** `cd app && npm test` and `npm run build` pass; a test renders from a
  committed real tile object to a cell count; browser check at phone width recorded in the
  PR with a screenshot; no `# FAKE DATA` in the rendering path.
- **Depends on:** H-04 tiles exist in Storage for at least Japan; H-06.

#### H-08 Benchmark and acceptance
- **Tier:** Sonnet.
- **Owns:** `archive/bench/bench.mjs`, `docs/historical/benchmarks-2026-11.md`.
- **Targets (from Kelan's plan, adopted):** viewport response ≤ 1 MB compressed; overview ≤
  2,000 cells; warm p95 < 1 s; cold p95 < 3 s; measured on the dev tier for Tokyo street,
  Fukushima prefecture, Japan national, world.
- **Acceptance:** the doc has p50/p95 per view with the command; misses are listed as
  follow-up tasks, never hidden.
- **Depends on:** H-06, H-07.

#### H-09 Monthly schedule, ingest_runs bookkeeping and runbook for the job
- **Tier:** Sonnet.
- **Owns:** `archive/job/schedule.md` (the Connect schedule settings a human applies),
  `archive/job/run.py` (the ingest_runs write and the skip-if-unchanged check only; the job
  scaffold itself is H-03's), `docs/historical/runbook-refresh.md`.
- **Behaviour:** on schedule, conditional GET on the CSV; if changed, H-03 `--refresh`
  (head of file only, ~100 MB/month), then H-04 for touched parent cells only, then H-04b
  for the touched era; writes an `ingest_runs` row (source ETag, bytes read, rows
  seen/inserted/rejected, peak RSS, duration, outcome) through the broker; quarterly runs
  the §5a reconciliation sample; fails loudly on any mismatch; never deletes the previous
  version until the new manifest validates.
- **Acceptance:** one scheduled run on Connect completes and its `ingest_runs` row is shown
  via `safecast_query`; GATE 2 preflight pasted; the GUID is pinned by a human.
- **Depends on:** H-03, H-04, D3.

#### H-10 Export and drill-down (N3)
- **Tier:** Sonnet. **Deferred** until H-07 is live; listed so the registry reserves names.
- **Owns:** `api/R/export.R`, `app/modules/archive/Export.jsx`.
- **Behaviour:** a bounded export (bbox ≤ 1°, ≤ 366 days, ≤ 100 k rows) run by DuckDB over
  the Parquet archive in the API process, returned as CSV with units, timestamps, device
  and loader ids, and the query echoed; the UI discloses limits.

---

## 8. Waves and dependencies

```mermaid
flowchart LR
  P01[P-01 ratify + registry] --> P02[P-02 hooks]
  P04[P-04 contract v2] --> P03[P-03 CI]
  P01 --> P05[P-05 skills]
  P06[P-06 stale facts]
  P07[P-07 handoff]
  H01[H-01 measure + 2 gates] --> H02[H-02 spec] --> H03[H-03 loader] --> H04[H-04 H3 tiles]
  H03 --> H04b[H-04b PMTiles]
  H05[H-05 devices] --> H07
  H04 --> H06[H-06 API] --> H07[H-07 SPA] --> H08[H-08 bench]
  H04b --> H07
  H03 --> H09[H-09 refresh job]
  H04 --> H09
  H04b --> H09
  H07 --> H10[H-10 export]
```

| Wave | Parallel units (disjoint owns) | Human gate before next wave |
|---|---|---|
| 0 (tonight) | P-04, P-06, P-07, H-01, H-05 | Tim reads the plan; decides D1–D4 |
| 1 | P-01 (draft), P-02, P-03, H-02 | Team ratifies SPEC §4 (T-003); Tim provisions the archive job item and sets its S3 variables (GATE 3, D3) |
| 2 | P-05, H-03 (first year), H-04 (one region), H-04b (one unit, one year) | Tim reviews the first Parquet partition, one hexagon tile, one PMTiles file |
| 3 | H-03 (all years), H-06, H-07 | GATE 1 code read; GATE 2 preflight for the dev deploy |
| 4 | H-08, H-09 | Tim provisions the job's Connect item (GATE 3) |
| later | H-10 | — |

---

## 9. Decisions that need Tim (bounded options, recommendation first)

**Decisions recorded 2026-10-22 (evening, after Tim read the phone briefing):**

- **D1 = (a) hybrid**, with one clarification Tim asked for: DuckDB is not an alternative
  to the hybrid, it is the hybrid's engine. In (a) DuckDB runs **offline**, in the monthly
  job, to dedupe the CSV, write the Parquet archive and compute every hexagon and PMTiles
  object; the browser then reads static files and no compute runs on a map pan. In (b)
  DuckDB runs **online**, inside the Plumber API, scanning Parquet on every pan. Same
  hosting bill, but (b) puts a single R process on Connect in the path of every user, pans
  take seconds, and a crisis-day spike queues behind it, which is the opposite of
  Safecast's "serve under distress" need. (a) still uses DuckDB online in one place where
  seconds are fine: bounded exports and provenance drill-down (H-10).
- **D2 = (a) one table, one API**, proposed to the team at the T-003 meeting.
- **D3 = (b) Connect job from day one.** Tim is away from his laptop and can set a hidden
  environment variable on a Connect content item, so the loader runs as a Connect job from
  the first load. Tim provisions the item (GATE 3) and sets the S3 key pair as a hidden
  Connect variable; the first load is a manual run of that job. This moves GATE 3 into
  wave 1 and folds the job scaffold into H-03; H-09 becomes "add the monthly schedule and
  the runbook". One check for the implementation session: `broker_whoami` lists
  `storage:sts:read` / `storage:sts:write` scopes with no tools yet; if research-mcp
  gains a tool that mints temporary S3 credentials, the job can use that instead of a
  long-lived key.
- **Next step = merge PR 52, then switch the session to Opus** to paste the contract
  blocks and run wave 0.
- **D4, D5, D6** stay at their recommended defaults (MapLibre; public read on `tiles/`
  only; only a human sets `done`); Tim did not object.

| # | Decision | Options | Recommendation |
|---|---|---|---|
| D1 | Historical storage architecture | (a) Hybrid: Parquet archive + H3 static tiles for zooms 0–12 + per-unit PMTiles for street level + coarse Postgres aggregates **(recommended; the comparison's top two scores combined)**; (b) Parquet archive + DuckDB inside the Plumber API for street level (fallback 1, slower pans, same cost); (c) Postgres-only for a Japan five-year subset on Small/Medium compute (Kelan's PR 47 target; $15–60/mo now, ~$110/mo at national scale) | (a), with (b) automatically if H-01's two gates fail. (c) only if the team cannot operate a file pipeline. |
| D2 | Reconciling the students' three paths | (a) `map_observations` becomes the canonical recent-data table, `measurements_slice` retires after Insights moves, Suprita's summaries move to Postgres + Plumber and the FastAPI item is retired **(recommended)**; (b) keep all three and register them; (c) stop everything until T-003 | (a), decided with the team in the T-003 meeting; this plan does not touch their files. |
| D3 | Where the S3 credential for binary Parquet uploads lives | (a) Tim runs the first load locally with a key pair in a gitignored `.env` **(recommended for v1)**; (b) a Connect scheduled job holds it as a hidden Connect variable (needed for H-09 anyway); (c) extend the broker's `safecast_storage_put` to accept binary | (a) then (b). The broker tool is text-only today; (c) is a research-mcp task, not a Safecast one. |
| D4 | Browser map library | (a) MapLibre GL + the `pmtiles` protocol for street level + `h3-js` polygons as a GeoJSON source for hexagons **(recommended; one library, PMTiles support built in)**; (b) deck.gl `H3HexagonLayer` + PMTiles layer (faster for 10⁵ cells, bigger bundle). Kelan's current map is Leaflet; either option replaces it in the archive module only, not in her slice map. | (a); revisit at H-08 if res-8 views stutter. |
| D5 | Public read on `tiles/` prefix only | (a) a Storage policy granting `anon` SELECT on objects under `tiles/` **(recommended; aggregates are derived public data)**; (b) all reads through the API | (a). This is the one RLS/Storage policy change in the plan; it touches no raw data. |
| D6 | Who may set `status: done` | (a) only a human, via `reviewed_by` **(recommended)**; (b) agents may, with CI enforcing `result` | (a). |

---

## 10. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Supabase Storage range requests or CDN caching of partial responses do not behave (the comparison's least-certain fact) | medium | high for street level | H-01 gate (a) tests it with one object before anything is built; fallback is DuckDB in the API (D1b) |
| `tippecanoe` / DuckDB H3 extension will not run on Connect or Windows | medium | medium | H-01 gate (b); fallback is H3 res-10 JSON objects or building on Tim's machine once a month |
| The initial load starves other apps on Connect (RAM or temp disk) | medium | high | §5a: 1 GB range chunks, DuckDB `memory_limit 1GB`, 2 threads, free-disk check before each chunk, resumable, night schedule; H-01 gate (c) measures the server first; fallback is running the one-time load off Connect |
| A scheduled job re-reads the whole 33.8 GB | low after §5a | medium | the refresh reads only the head until the upload watermark (~100 MB/month), verified by the H-03 acceptance test (under 50 MB after a one-week gap) |
| The Opus session's CONTRACT.yaml append conflicts with Kelan's six open PRs, which also append task blocks | high | low | both sides append at the end; resolve by keeping both blocks, never renumbering hers; pull `dev` immediately before the paste |
| Mixed detectors in a cpm hexagon mislead | high if ignored | high | per-unit records always; per-device-model stats after H-05; legend says "derived, counts of detector clicks" |
| The students' Oct 29 demo and this track collide on `app/` | medium | medium | H-07 owns only `app/modules/archive/`; the map host component stays Kelan's; wave 3 starts after the demo |
| Agents apply migrations before review again | medium | high | P-02 hook + P-04 `reviewed_by`; DDL requires an in-progress task |
| The broker's SQL guard rejects a needed statement shape | medium | low | Cici's load guide procedure; report the exact text, never rephrase |
| Supabase egress on tiles exceeds the Pro allowance under a crisis spike | low | medium | CDN caching headers; objects small; measure at H-08 |

---

## 11. Skills to add or change (proposals)

| Skill | Purpose | Source pattern |
|---|---|---|
| `/data-registry` | The canonical list of tables, buckets, routes; how to add a row; the hook that enforces it | scorecard "Platform facts" + this plan §6 |
| `/contract-ledger` | Check-out/check-in mechanics, `reviewed_by`, waves, tiers, the YAML lint | sixsigma `contract-ledger` |
| `/safecast-upstream-api` | The verified endpoint and field cheat sheet (Appendix A), the timeout trap, where md5sum does and does not exist | this session + the upstream briefing |
| `/archive-tier` | How the Parquet archive and H3 tiles are built, read and refreshed; DuckDB recipes | H-02/H-03/H-04 |
| `/end-of-turn-check` | The binary checklist in §12, run before every report | scorecard Stop hook, sixsigma `/checkin` |
| `/react-deliverable` | A UI deliverable is a tested module under `app/modules/`; HTML in `docs/` is a sketch | gap found in §3 |
| `/handoff` | Write `docs/HANDOFF-<date>.md` | scorecard |

`/supabase-connect` is rewritten (P-06), not added.

---

## 12. End-of-turn checklist (the true/false questions the agent asks itself)

To be enforced by the Stop hook (P-02) and repeated in `/superagent`. Every answer is yes or no.

1. Is the CONTRACT task I worked on `in_progress` with my name and today's date?
2. Did every table, bucket path or route I touched already exist in `docs/data-registry.md`?
3. Did I create any file under `aggregator/`, a `requirements.txt` naming `fastapi`, or an
   `*.html` under `docs/`? (yes = stop and explain)
4. Did I run the task's `definition_of_done` command and paste its real output?
5. Did I run `broker_whoami` before any broker write, and is builder off now?
6. Did I apply anything to the live database or Storage before its PR was reviewed? (yes =
   write it into `progress` as a deviation)
7. Is every number I reported dated and sourced to a command?
8. Did I mark every placeholder `# FAKE DATA` and every computed value "derived"?
9. Is Safecast credited (CC0, link) wherever a measurement or aggregate is shown?
10. Does my branch target `dev`, and did I stage explicit paths only?
11. Did I update `docs/HANDOFF-<date>.md`?
12. Did I finish inside the time box, or write a `progress` note at the limit?

---

## 13. Starting the implementation session (Opus)

After PR 52 merges into `dev`, switch the session model to Opus and paste this as the
first message:

> /superagent Read docs/historical/PLAN-2026-10-22-historical-data.md (all of it) and its
> four companions. Append the 18 blocks in docs/historical/contract-blocks.yaml to
> CONTRACT.yaml unchanged, on a feature branch cut from dev, as the first commit. Then run
> wave 0 (T-017, T-018, T-019, T-024, T-025) as parallel Sonnet subagents, one message,
> disjoint owns, 15-minute boxes. Opus units only for T-017's wording. Report each wave
> with a /mobile-prompt question. Do not start wave 1 until SPEC §4 is ratified by humans
> and Tim has provisioned the archive job's Connect item.

The orchestrator never implements a unit itself and never marks a task `done`; it sets
`pending_review` and names the human reviewer.

## Appendix A: the Safecast upstream data surface (verified 2026-10-22)

| Surface | URL | Shape | Has `md5sum`? | Has upload time? | Use for |
|---|---|---|---|---|---|
| Daily archive | `api.safecast.org/system/measurements.csv` / `.tar.gz` | 13 CSV columns: Captured Time, Latitude, Longitude, Value, Unit, Location Name, Device ID, MD5Sum, Height, Surface, Radiation, Uploaded Time, Loader ID; ordered by upload time desc; **full dump, not a delta** | yes | yes | the historical tier (this plan) |
| REST measurements | `GET /measurements.json` | 16 JSON fields (see §2); paged, `per_page` ≤ 100-ish; filters alone are fast; distance+time together time out | **no** | no (`captured_at` only) | recent data (students) |
| REST devices | `GET /devices.json` | id, manufacturer, model, sensor | — | — | H-05 device registry |
| REST drives (tracks) | `GET /bgeigie_imports.json` | id, user_id, source URL on S3 (`.LOG`), md5sum of the file, measurements_count, status, approved, name, cities, height, orientation | file-level | yes (`created_at`) | provenance "track id" that Azby asked for |
| Nine-city subset | `/system/imbrogno_export.tar.gz` | weekly, 23 MB | yes | yes | tests, fixtures |
| Realtime fixed sensors | `realtime.safecast.org/wp-content/uploads/devices.json` (what Tilemap's realtime layer reads) | per-device JSON | — | — | students' realtime tier; needs its own verification |
| Abandoned | `s3://safecast-opendata-public-us-east-1/` | 2019-01-01 → 2019-01-21 only | — | — | **do not use** |

Upstream `measurements` has 23 columns and 15 indexes (`db/structure.sql`); the export
projection is `cron/dump_measurements.sql`; the dump runs daily at 02:00 UTC
(`cron.yaml`). `unit` values seen: `cpm`, `usv`, `celcius`, `status`, `PM2.5 ug/m3`,
`PM10 ug/m3`, and (head of file, 2026-10-22) a unit literally named `211`. Rule: unknown
units are stored in the archive as published and never served or aggregated as radiation. The REST `id` and the CSV `MD5Sum` are different identities and are never
merged (Kelan's rule, adopted).

## Appendix B: CONTRACT.yaml blocks, ready to paste after approval

See [contract-blocks.yaml](contract-blocks.yaml) in this folder. Each block uses the v2
shape from P-04 (`tier`, `wave`, `track`, `reads`, `reviewed_by`). They are not in
`CONTRACT.yaml` yet; pasting them is the first act of the implementation session.
