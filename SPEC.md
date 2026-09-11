# Safecast Map + Dashboard — System Specification

**This file is the source of truth.** Where SPEC.md and an implementation
disagree, the SPEC is right and the code is the bug — fix the code or propose
a SPEC change in the same PR, never let them drift silently. Work happens
against tasks in [`CONTRACT.yaml`](CONTRACT.yaml); the process is
[`/super-agent`](.claude/skills/super-agent/SKILL.md).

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

## 4. Data model — **PROPOSAL, to be ratified by the team in week 1 (T-003)**

A three-tier model: raw is never edited, canonical is what the app reads, and
aggregates are what make the map fast.

| Tier | Table (proposed) | Contents | Written by |
|---|---|---|---|
| **1 — raw** | `raw_measurements` | Upstream rows, columns as landed, `md5sum` unique, plus `ingested_at` and `source` (`api` / `csv` / `s3`). Append-only. | the ingest job only |
| **2 — canonical** | `measurements` | One typed, validated, deduplicated row per real measurement: `id`, `captured_at timestamptz`, `lat`, `lon`, `value numeric`, `unit`, `device_id`, `height`, `surface`, `radiation`, `location_name`, `md5sum`, `raw_id`. Bad coordinates and unparseable times are rejected here, with the reason recorded. | a transform from tier 1 |
| **3 — aggregate** | `tiles_<zoom>` / `measurement_stats` | Pre-computed spatial bins and dashboard summaries: cell, time bucket, unit, count, mean, min, max, p95. This is what the map and dashboard actually query. | a refresh job from tier 2 |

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

Open questions for the ratification conversation: PostGIS or plain
`lat`/`lon` + B-tree? Materialized views or real tables for tier 3? Do we store
a converted µSv/h column, or convert at read time? Whichever way the team goes,
**the answer is written into this section** and that is the decision.

## 5. Ingest — **PROPOSAL, to be ratified with §4**

1. **Backfill** once from the bulk CSV or the S3 Open Data bucket into tier 1.
2. **Incremental** pulls from the REST API for recent readings, on a schedule.
3. Every ingest run is idempotent (`md5sum`) and records what it did: source,
   window, rows seen, rows inserted, rows rejected and why.
4. Ingest writes **only** tier 1. Promotion to tier 2 and refresh of tier 3 are
   separate, separately re-runnable steps.
5. Ingest runs through the broker's write tools or as a Connect job — never
   from a laptop holding a database password.

## 6. Plumber API contract — **PROPOSAL except `/health`**

| Route | Purpose | Status |
|---|---|---|
| `GET /health` | Liveness + dependency check. The deploy-verify gate. | **required, v1** |
| `GET /tiles` | Aggregate bins for a bounding box + zoom + time window + unit | proposed |
| `GET /stats` | Dashboard summaries for a filter set | proposed |
| `GET /devices` | Distinct devices with coverage windows | proposed |

- `GET /health` returns 200 with a JSON body that names the API, its version,
  and whether its dependencies resolved. It is the only thing that proves a
  deploy is live.
- Domain logic lives in `api/R/*.R` as plain functions with **no plumber
  imports**; `api/plumber.R` is thin routes. Tests in `api/testme.R`.
- Every route that takes a bounding box or a time window **validates and bounds
  it** — an unbounded query against the full archive is a bug, not a feature.
- Errors are JSON with a machine-readable code and a human sentence.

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
