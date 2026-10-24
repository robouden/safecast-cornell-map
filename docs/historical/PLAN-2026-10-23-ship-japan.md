# Plan: ship the historical archive to the bucket, Japan first

**Status:** PLAN, written 2026-10-23 morning for Tim to approve and an Opus orchestrator to run
with Sonnet subagents. Nothing below is implemented. Companion to
[PLAN-2026-10-22-historical-data.md](PLAN-2026-10-22-historical-data.md) (the architecture),
[archive-spec.md](archive-spec.md) (the layout) and
[full-archive-profile-2026-10.md](full-archive-profile-2026-10.md) (the real numbers).

## 1. Where things actually stand (verified this morning)

| Question | Answer | How verified |
|---|---|---|
| Is the full archive built? | **Yes, locally.** 268,392,167 rows kept in 16 year files, 11.48 GB Parquet, 0 duplicate keys, under `%LOCALAPPDATA%\safecast-data\archive\archive\v1\` on Tim's laptop (outside CrashPlan). | `du`, `build-log.json`, profile report |
| Is any of it in the Supabase bucket? | **No.** The only object this track wrote is `tiles/_probe/range-probe.txt` (2 KB). `archive/v1/manifest.json` does not exist in the bucket. | `safecast_storage_sign` on both paths: NoSuchKey vs signed |
| Does the local archive carry its metadata? | **Not yet.** The spec's `manifest.json` (object list, sha256, row counts, upload watermark, source ETag) has not been generated; the Parquet files themselves are spec-shaped (`chunk-00000.parquet` per year, `row_key`, `quality_flags`, sorted by H3). | `ls`; archive-spec §4 |
| Why nothing uploaded? | The broker's `safecast_storage_put` is **text-only**; binary Parquet needs an S3 access-key pair for the bucket, which only Tim can create (decision D3). Nobody created one yet. | AGENTS.md broker table; last night's D3 |
| Are the skills, hooks, registry on `dev`? | **Yes.** PR 53 merged (contract v2, registry, hooks, CI check, /superagent upgrade). Students' agents get them on their next pull. | `git log origin/dev` |
| Profile, build script, versioned-tile spec? | In **PR 54, open, checks green, not merged.** | `gh pr view 54` |
| PostGIS / pg_cron | present (3.3.7 / 1.6.4), as Tim said. | `safecast_query` on `pg_extension` |
| Decisions pending | D7 res-8 windows, D8 dose-unit spellings, D9 public bucket vs policy, D10 apply device migration, D11 merge PR 54. Last night's question was cut off before Tim answered. | this plan §5 |

**What Tim can tell the students today, truthfully:** the data model and layout are specified and
on `dev`; the whole 268 M-row archive has been built and verified on a laptop; the hooks and
`/superagent` now stop an agent from inventing a table or an HTML wireframe; the first upload
happens as soon as the S3 key exists, and the hexagon tiles for Japan can land in the bucket
through the broker even before that.

## 2. What it will cost (Supabase Pro, prices from the pricing page accessed 2026-10-22)

Pro includes 100 GB Storage and 250 GB egress per month; beyond that about $0.021 per GB-month
of storage and $0.09 per GB of egress. Estimates below are from the real profile; PMTiles is
the one unbuilt piece.

| Object set | Size | Basis |
|---|---|---|
| `archive/v1/` Parquet, 16 years + quarantine | **11.5 GB** | measured |
| H3 tiles, res 2/4/6, all 18 windows | ~1.1 GB | 1 + 98 + 2,142 objects per window × measured mean bytes |
| H3 tiles, res 8, `all` + `recent5y` only (D7a) | ~0.8 GB | 31,209 objects × 12.6 KB × 2 |
| H3 tiles, res 8, all 18 windows (D7c) | ~7 GB | same × 18 |
| PMTiles, 2 units × 3 eras | **4–8 GB, UNVERIFIED** | 245 M points; measured after the first build |
| **Total, recommended shape** | **~18–22 GB** | well inside the 100 GB included: **$0/month extra** |
| Each monthly refresh (versioned build folders kept) | +~2 GB tiles, +0.1 GB deltas | ~+24 GB/year until a human prunes old builds (GATE 3) |
| Egress | a Japan browsing session fetches ~2–5 MB of tiles | 250 GB included ≈ 50,000–100,000 sessions/month before overage |

Upload time from Tim's laptop is the unknown: the download ran at 1.3–3.6 MB/s; at 3 MB/s the
11.5 GB archive takes ~65 minutes, the tiles ~10 minutes.

## 3. Japan example numbers (from the local archive, this morning)

Queried 2026-10-23 with DuckDB (3 GB, 4 threads) against the local Parquet; every query under
8 s. "Japan" = bounding box lat 24–46, lon 122–146. Places are a ~10 km box around the point;
`p50 cpm` is the median raw count per minute across all detectors, **not** a dose and not
comparable across detector models.

| Measure | Value |
|---|---|
| Japan rows by unit | cpm **99,167,681** · status 12,674,486 · celcius 4,220,660 · usv 33,455 · microsievert 113 |
| Share of the whole archive that is Japan cpm | 40 % |
| Japan cpm by year (rows / devices with an id) | 2011 2.03 M / 0 · 2012 3.15 M / 1 · 2013 8.17 M / 13 · 2014 7.48 M / 32 · 2015 8.02 M / 39 · 2016 7.18 M / 60 · 2017 8.19 M / 77 · 2018 8.69 M / 83 · 2019 6.57 M / 114 · 2020 5.45 M / 86 · 2021 4.98 M / 83 · 2022 5.06 M / 71 (2023–2026 in the JSON) |
| Non-empty H3 cells in Japan (cpm + usv) | res 4 **1,170** · res 6 **21,856** · res 8 **252,404** |
| Tokyo Station, 10 km | 6,951,905 cpm rows · 78 devices with an id · 2011-04-23 → 2026-10-12 · p50 28 cpm |
| Fukushima Daiichi, 10 km | 4,086,846 · 30 devices · 2011-09-16 → 2026-03-31 · p50 58 cpm |
| Aizuwakamatsu, 10 km | 4,506,197 · 9 devices · 2011-05-22 → 2026-10-21 · p50 39 cpm |
| Osaka, 10 km | 571,344 · 4 devices · 2011-12-04 → 2026-10-14 · p50 37 cpm |
| Hiroshima, 10 km | 162,810 · 0 devices with an id (all bGeigie drives) · 2012-01-12 → 2025-04-13 · p50 41 cpm |
| Sapporo, 10 km | 173,156 · 0 devices with an id · 2011-12-19 → 2026-02-04 · p50 33 cpm |
| Tokyo bbox, 2024 only, res-8 cells with cpm | 148 |

Reading: the Japan `all` tile set at res 2/4/6 is tiny (~1 + ~20 + ~360 objects), which is why S-05
can push it through the broker today; res 8 for Japan alone is ~3,100 objects (one per res-4
parent) and waits for the S3 key. The 2011–2013 Japan rows have almost no `device_id`, so
per-device statistics for the Fukushima era are impossible and the tiles must say so
(`n_device_null`).

## 4. Tasks, in two waves

Conventions as in the main plan: Sonnet implements, Opus reviews; 15-minute boxes; disjoint
`owns`; check out before writing, check in as `pending_review`; nothing of the students' is
touched; data stays under `%LOCALAPPDATA%\safecast-data\` and never under the home folder's
backed-up tree; free disk on C: never below 200 GB; no credential in any file or log.

### Wave A — runs now, in parallel, no S3 key needed

#### S-01 Tim, 5 minutes, from the phone or dashboard
1. Supabase dashboard → Project Settings → Storage → **S3 access keys → New** (name it
   `safecast-archive-upload`). Put the id and secret in the repo-root `.env` (gitignored) as
   `SAFECAST_S3_KEY_ID`, `SAFECAST_S3_SECRET`; the endpoint is
   `https://xnbyvefosvgdnvuxmhir.storage.supabase.co/storage/v1/s3`, region `us-east-1` unless
   the dashboard says otherwise (`SAFECAST_S3_REGION`). Names only ever appear in the repo.
2. Create a **public bucket `safecast-tiles`** (D9a) in the dashboard, or approve D9b.
3. Answer D7, D8, D10, D11 (§5).

#### S-02 Manifest for the local archive
- **Tier:** Sonnet. **Owns:** `archive/local/manifest_local.py`, `archive/local/README.md` (one section).
- **Reads:** archive-spec §4 (manifest), `archive/fixtures/manifest.schema.json` and
  `manifest.example.json`, `archive/local/build_local.py` (run id and log), `raw/source-headers.txt`
  (ETag and Last-Modified of the source).
- **Does:** writes `archive/v1/manifest.json` and `archive/v1/runs/<run_id>/manifest.json` under the
  local archive root from the files on disk: per object path, bytes, sha256, rows, min/max
  `captured_at`; upload watermark = max `uploaded_at` over all rows (DuckDB, bucketed if needed);
  quarantine counts by reason; `duplicate_row_keys: 0` from the profile; loader version; source
  URL, ETag, Last-Modified. Parquet key-value metadata `source_namespace=safecast_csv` is added
  only if it can be done without rewriting the files (otherwise recorded in the manifest only).
- **Accept:** `python -I archive/fixtures/validate.py --manifest <path>` (extend the validator with
  that flag) says valid; sha256 of two random objects re-computed by `certutil -hashfile` match;
  row totals equal the profile's 268,392,167.

#### S-03 H3 tile builder
- **Tier:** Sonnet (Opus reviews the statistics). **Owns:** `archive/tiles/build_h3_tiles.py`,
  `archive/tiles/test_build_h3_tiles.py`, `archive/tiles/README.md`.
- **Reads:** archive-spec §5 (records, windows, `b<run_id>/` paths, index.json), `archive/fixtures/`
  (tile and index schemas), profile §6 (cell counts), this plan §5 for D7 and D8.
- **Does:** DuckDB over the local Parquet; per (res, window, cell, unit): `n`, `n_devices`,
  `n_device_null`, `mean`, `p50`, `p95`, `min`, `max`, `last_captured_at`, from the raw rows of the
  cell (never averaged from children); radiation units via the D8 normalisation map (original
  spelling kept in the archive; normalised unit in the tile); windows per D7; objects grouped by
  parent four levels up; `derived: true`, credit once per object; cell ids as 15-char hex;
  writes `tiles/h3/v1/b<run_id>/...` and `tiles/h3/v1/index.json` locally under
  `%LOCALAPPDATA%\safecast-data\tiles\`; flags `over_budget` above 256 KB; `--bbox` flag so the
  first run is Japan only (24–46, 122–146) and finishes in minutes; `--windows` flag.
- **Accept:** `pytest archive/tiles` passes on a fixture; every written object validates against
  `tile.schema.json`, the index against `index.schema.json`; for one res-6 Japan cell the `n`
  and `p50` equal an independent DuckDB query pasted in the report; the Japan `all` run reports
  object counts and total bytes per resolution.

#### S-04 Uploader (S3) with dry run
- **Tier:** Sonnet. **Owns:** `archive/local/upload.py`, `archive/requirements.txt` (append `boto3`).
- **Does:** `boto3` client against the Supabase S3 endpoint, credentials from the environment
  variables named in S-01 (fails closed if missing; never echoes them); `--src <local dir>
  --bucket <name> --prefix <p> --dry-run`; multipart for files over 64 MB; 4 parallel uploads;
  skips objects whose remote size and sha256 (stored as object metadata `x-amz-meta-sha256`)
  already match; sets `Cache-Control: public, max-age=31536000, immutable` on `b<run_id>/` tile
  paths and `max-age=60` on `index.json` and `manifest.json`; writes an upload log (path, bytes,
  seconds, result) to the data root; lists the prefix afterwards and prints count and bytes.
- **Accept:** dry run on the local archive prints the plan (16 Parquet + quarantine + manifest)
  with total bytes; with the key present (after S-01), a 3-object test upload to
  `safecast/_upload-test/` round-trips (download, sha256 equal), then those 3 objects are
  deleted by the script's `--cleanup-test` and nothing else; no credential in the log.

#### S-05 Japan tiles through the broker today (fallback that needs no S3 key)
- **Tier:** Sonnet, **builder token**, one in_progress task (this one) so the hooks allow it.
- **Owns:** bucket objects under `safecast/tiles/h3/v1/b<run_id>/` and `safecast/tiles/h3/v1/index.json`
  only; `docs/historical/drafts/broker-put-log.md`.
- **Does:** gate first: put ONE 300 KB JSON object with `safecast_storage_put` and read it back via
  `safecast_storage_sign` (byte-equal). If it passes, push the S-03 Japan `all`-window objects for
  res 2, 4, 6 (expected ~1 + ~15 + ~300 objects, ~10–20 MB) and the index. Res 8 waits for S3.
- **Accept:** the gate result (size limit found, if any) recorded; a signed URL of one res-6 tile
  downloads and validates against `tile.schema.json`; counts pasted. If the gate fails at 300 KB,
  record the limit and stop; S-07 covers it after S-01.

### Wave B — after S-01 (the S3 key and the bucket decision)

#### S-06 Upload the archive and manifest
- **Tier:** Sonnet operates `upload.py`; Opus checks the listing. **Owns:** bucket prefix `safecast/archive/v1/`.
- **Does:** `upload.py --src <local archive/v1> --bucket safecast --prefix archive/v1/` (manifest
  uploaded last, after every Parquet object verifies); run from Tim's laptop, nightly if the link is
  slow; resumable (the skip rule).
- **Accept:** S3 listing shows 16 year objects + quarantine + `runs/<run_id>/manifest.json` +
  `manifest.json`, bytes equal to local; `safecast_storage_sign archive/v1/manifest.json` returns
  a URL and the JSON validates; a DuckDB `read_parquet` over one signed year URL returns the
  profile's row count for that year (this is the "students can read it" proof); time and MB/s recorded.

#### S-07 Upload tiles to the public bucket and run the range/CDN gate
- **Tier:** Sonnet. **Owns:** bucket `safecast-tiles` (all prefixes), `docs/historical/measurements-2026-10.md` (gate (a) row only).
- **Does:** `upload.py` for the S-03 output (world, per D7) into `safecast-tiles/h3/v1/...`, index
  last; then the deferred gate (a): two `curl -sI -H "Range: bytes=0-99"` on a public tile URL,
  recording status (expect 206) and `cf-cache-status` on the second call; if the public URL is
  not cached, note it and fall back to full-object fetches (tiles are small).
- **Accept:** index.json fetchable anonymously; gate (a) recorded PASS/FAIL with headers; object
  count and bytes match local.

#### S-08 Students' read guide and registry rows
- **Tier:** Sonnet. **Owns:** `docs/historical/README.md` (new), `docs/data-registry.md`
  (rows for `safecast-tiles`, `archive/v1/runs/`, `archive/v1/quarantine/` status → live), SPEC §4
  (one line: unit normalisation per D8).
- **Does:** one page: what exists, where (bucket, prefix, build id), how to read the Parquet
  from R (`arrow`/`duckdb` via a signed URL from `safecast_storage_sign`) and Python, the tile
  URL grammar and the index pointer, what "derived" means, the quarantine rules, the Safecast
  CC0 credit. Links the spec and profile rather than repeating them.
- **Accept:** the R and Python snippets run against the real bucket and print the 2024 row
  count; registry yaml block parses; CI check passes.

#### S-09 Apply the device migration and load the rows (approved by Tim last night, held until he saw the data)
- **Tier:** Sonnet, builder token. **Owns:** `public.devices`, `public.conversion_factors` (new tables only), `data/devices/load/` (generated INSERT batches).
- **Does:** `safecast_ddl` one statement per call with the confirm step; load 285 + 33 rows via
  `safecast_execute` in 50-row plain INSERT batches per `docs/broker-postgres-load.md`; verify counts.
- **Accept:** `safecast_query` counts 285 and 33; RLS on both; advisors (if reachable) clean;
  T-025 → `pending_review`. Blocked until D10 is "apply".

#### S-10 Minimal React archive layer (first slice of T-031)
- **Tier:** Sonnet. **Owns:** `app/modules/archive/`, `app/modules/lib/tiles.js`, `app/tests/tiles.test.js`, `app/package.json` (deps only).
- **Does:** MapLibre GL map (D4) that fetches `safecast-tiles/h3/v1/index.json`, picks res 4 or 6
  from zoom, draws hexagons via `h3-js` as a GeoJSON source coloured by per-unit `p50` with the
  unit and window on the legend and "derived aggregate, not a reading" text; Japan default view;
  no fallback data; Safecast CC0 credit. Does not touch Kelan's map component or Insights.
- **Accept:** `npm test`, `npm run build`; a test renders one committed real tile object to a
  feature count; screenshot at phone width in the PR.

#### S-11 Merge PR 54, record, hand off
- **Tier:** Opus. **Owns:** `CONTRACT.yaml`, `docs/HANDOFF-2026-10-23.md`.
- **Does:** merge PR 54 (D11); check in S-02…S-10 as `pending_review`; write the handoff with
  the bucket state (counts, bytes, build id), what is live, what is not, and the students'
  entry point (S-08).

### Dependency graph

```mermaid
flowchart LR
  S01[S-01 Tim: S3 key, bucket, decisions] --> S06[S-06 upload archive]
  S01 --> S07[S-07 upload tiles + CDN gate]
  S02[S-02 manifest] --> S06
  S03[S-03 H3 tiles] --> S05[S-05 Japan tiles via broker]
  S03 --> S07
  S04[S-04 uploader] --> S06
  S04 --> S07
  S06 --> S08[S-08 read guide + registry]
  S07 --> S08
  S07 --> S10[S-10 React layer]
  S01 --> S09[S-09 devices migration]
  S08 --> S11[S-11 merge, handoff]
  S09 --> S11
  S10 --> S11
```

Wave A (S-02, S-03, S-04, S-05) can start the moment Tim approves this plan, with D7 and D8
defaulted to the recommendations if he has not answered. Wave B waits on S-01.

## 5. Decisions for Tim (recommendation first)

**Decided 2026-10-23 morning (mobile prompt):** S-01 done (S3 key created and stored in the gitignored repo-root `.env` as `SAFECAST_S3_KEY_ID` / `SAFECAST_S3_SECRET`; `SAFECAST_S3_REGION` and `SAFECAST_S3_ENDPOINT` are not set, so the uploader defaults to the project endpoint `https://xnbyvefosvgdnvuxmhir.storage.supabase.co/storage/v1/s3` and discovers the region from the first response; public bucket `safecast-tiles` created and confirmed to exist). D7 (a) `all` + `recent5y` at res 8. D8 (a) normalise dose spellings, labelled. D9 (a) public bucket `safecast-tiles`. D10 (a) apply the device migration. D11 (a) merge PR 54. Wave A approved to start now.

| # | Decision | Options | Recommendation |
|---|---|---|---|
| D7 | Res-8 (city zoom) tile windows | (a) `all` + `recent5y` only (~62 k objects, ~0.8 GB); per-year views stop at res 6 **(recommended)**; (b) res 8 inside PMTiles by window; (c) all 18 windows (~560 k objects, ~7 GB) | (a) |
| D8 | Dose-rate spellings | (a) normalise `microsievert`, `uSv/h`, `usv/hr`, `uSv/hr` → `usv`; `nSv/h` → `usv` ÷ 1000 (derived, labelled); bare `uSv` excluded as ambiguous **(recommended)**; (b) strict `usv` only (loses ~32 k dose readings) | (a); original spelling always kept in the archive |
| D9 | How the browser reads tiles | (a) new **public bucket `safecast-tiles`** **(recommended)**: bucket-level public read, no policy on the private bucket, CDN-cached; (b) a Storage policy granting anon read under `tiles/` in `safecast` | (a) |
| D10 | Device migration + 318 rows | (a) apply now through the broker **(recommended; approved last night, held for the data)**; (b) keep holding | (a) |
| D11 | PR 54 | (a) merge now **(recommended; docs and scripts only, checks green)**; (b) wait | (a) |

## 6. Risks and open questions

- **Upload bandwidth** from the laptop is unmeasured; if under 1 MB/s the archive upload takes
  over 3 hours. Mitigation: start with tiles (small) and Japan; let the archive upload run overnight.
- **Broker text-put size limit** is unknown; S-05 tests 300 KB before pushing anything.
- **Over-budget tiles:** res 2 `all` (377 KB) and 25 res-8 objects exceed 256 KB; flagged in the
  index, served anyway (gzip on the CDN will roughly quarter them). Splitting rule deferred to the spec's next revision.
- **PMTiles** remains unbuilt; `tippecanoe` runs in WSL2 or Docker on the laptop (both present).
  Street level is a wave-C item; the hexagons give the students the map today.
- **A build folder on the laptop is the only copy** of the archive until S-06 completes. The raw
  CSV (34 GB) can be deleted after S-06 to recover disk; the tarball (9.3 GB) is the re-buildable source.
- Needs Tim's approval: the S3 key (S-01), the public bucket (D9), applying DDL (D10), merging (D11).
