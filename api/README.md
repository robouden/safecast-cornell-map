# safecast/api — R Plumber API

Minimal Plumber API deployed to Posit Connect as two content items:
`/safecast-api/` (prod, from `main`) and `/safecast-dev-api/` (dev, from `dev`).

## Routes

| Route | Payload |
| --- | --- |
| `GET /health` | `{status, time, r_version, deps}` |
| `GET /version` | `{app, version, r_version}` |
| `GET /measurements` | `{source, table, label, query, unit, count, truncated, measurements[], attribution}` (Storage source adds `coverage`; see below) — **T-008 dev slice, not yet deployed.** Radiation only: `unit` = `cpm` (default) or `usv`, as published, one unit per response. Reads Supabase only; `400 invalid_query` / `400 unsupported_unit`, `503 supabase_unavailable`. See [`ingest/slice/README.md`](../ingest/slice/README.md). |

## `GET /measurements` sources — `MEASUREMENTS_SOURCE`

| Value | Reads | Status |
| --- | --- | --- |
| *unset* or `supabase_db` | `public.measurements_slice_query()` (T-008 table) | Default. Function not yet applied to Supabase, so this answers `503 supabase_unavailable` today. |
| `supabase_storage` | Realtime snapshot CSVs in the private Storage bucket | **SPEC §6.1 proposal, not ratified.** Opt-in for local development. Blocked live (see below). |
| anything else | nothing | `503 source_misconfigured` |

No source falls back to another, to the Safecast API, or to a bundled file.
Parameters, validation, bounds, unit rules and the 8 measurement fields are the
same for both sources.

### Storage source

Code: `R/measurements_storage.R`. Contract changes **for this source only**:
`source` is `"supabase_storage"`, `table` is `null`, `label` differs, and a
`coverage` object is added. No React code consumed `/measurements` when this
was written (checked `app/` on 2026-10-16).

- **Scope is configured, never inferred.** Set exactly one of
  `SUPABASE_STORAGE_OBJECTS` (comma-separated, verified object paths) or
  `SUPABASE_STORAGE_PREFIX` (listed with pagination, recursing into folders).
  Every object in scope is searched on every request (from an in-process cache
  when unchanged). Folder dates and ingestion lag are **not** used to skip
  objects, so `captured_at` is the only time filter.
- **Results cover only the searched objects.** `coverage` names the bucket,
  every object searched, rows read / rejected (by reason) / merged, conflicts,
  the `captured_at` range present in scope, and `complete_for_scope`. It never
  claims coverage of all Safecast measurements in the window.
- **Duplicates.** `id` is Safecast's measurement id (the REST API `id`; equals
  `original_id` in the inspected snapshot). Same `id` + same 8 fields across
  objects → served once. Same `id`, different fields → **conflict**: no variant
  is served, every variant is listed in `coverage.conflicts` with its object.
- **Bounds.** ≤ `SUPABASE_STORAGE_MAX_OBJECTS` objects (default 50, hard cap
  200), ≤ 10 MB per object, ≤ 100 MB per request, ≤ 20 list calls, 25 s budget.
  Over a bound → `503 storage_scope_too_large`; a failed list or download →
  `503 storage_unavailable`. Never a partial answer.
- **Dropped on read:** `user_id` and every column other than the 8 output
  fields. `captured_at` is returned to the second, as the DB source does
  (Safecast's snapshot timestamps carry `.000`).
- **Ordering:** `captured_at`, then `id`, ascending (same as the DB function).

**Live access is blocked (verified 2026-10-16, read-only).** Bucket `safecast`
is private (the public object endpoint answers `Bucket not found`), and
`storage.objects` has RLS on with **zero policies**, so the publishable key
(role `anon`) can neither list nor download. The broker can sign objects
server-side, but the API cannot use the broker. Serving this source needs a
ratified `SELECT` policy on `storage.objects` for this bucket, or another
approved read path. This branch does not change any policy.

With a real publishable key configured locally (2026-10-16), the key
**authenticates** (an invalid control key gets `403 Invalid Compact JWS`; the
real key gets past auth), but Storage shows `anon` nothing: listing `safecast`
returns `200` with 0 entries — exactly what a nonexistent bucket returns —
bucket metadata is `Bucket not found`, and downloads are `Object not found`.
The full object path (the folder above `realtime/`) is therefore **unverified**.

**What has and has not been tested.** Offline: `Rscript api/testme.R` passes
(synthetic `# FAKE DATA` fixtures). Local reference CSV: the parser and payload,
fed the downloaded snapshot through a stub, match an independent read of that
file exactly (ids, order, values, `device_id`, `height`, no `user_id`). That
CSV is not in this repo and is not a runtime source. **Live:** no successful
read from Supabase Storage yet.

### Local configuration

Put these in `~/.Renviron` (on Windows, `C:\Users\<you>\.Renviron`) — **outside
the repo**; `.Renviron` is also gitignored. Never paste the key into chat or a
commit. Use the **publishable** (or legacy anon) key only, never a secret or
service-role key. On Connect, the same names go in the content item's *Vars*
panel.

```
SUPABASE_URL=https://xnbyvefosvgdnvuxmhir.supabase.co
SUPABASE_PUBLISHABLE_KEY=<publishable key from the Supabase dashboard>
# Optional: Storage source (SPEC §6.1 proposal)
MEASUREMENTS_SOURCE=supabase_storage
SUPABASE_STORAGE_BUCKET=safecast
SUPABASE_STORAGE_OBJECTS=<parent>/realtime/2026-10-16/20261016T060147Z.csv
# or, instead of OBJECTS:  SUPABASE_STORAGE_PREFIX=<parent>/realtime
# SUPABASE_STORAGE_MAX_OBJECTS=50
```

`<parent>` is the folder above `realtime/`. It is **not yet verified**: the
object is not at `realtime/...` in the bucket root, and the reader role cannot
list Storage. Copy the full path from the dashboard before using it.

## Layout

```
api/
  plumber.R       thin routing shell — library(plumber), source R/, 3 routes
  R/health.R      plain functions, no plumber import
  R/measurements.R  GET /measurements logic; Supabase via the publishable key
  R/measurements_storage.R  Storage source + MEASUREMENTS_SOURCE selection (SPEC 6.1 proposal)
  testme.R        source R/ and assert the payloads (no server, no port)
  runme.R         local run on http://127.0.0.1:8000
  manifestme.R    rsconnect::writeManifest(appMode = "api")
  deployme.R      one-off manual deploy (rsconnect::deployAPI)
  manifest.json   COMMITTED environment fingerprint — see below
```

`plumber.R` stays thin on purpose: everything testable lives in `R/` as plain
functions, so `testme.R` exercises the logic without starting a server.

## Commands

```bash
Rscript api/testme.R        # gate 1 — must pass before any deploy
Rscript api/runme.R         # local server on :8000
curl http://127.0.0.1:8000/health
Rscript api/manifestme.R    # regenerate manifest.json, then COMMIT it
Rscript api/deployme.R      # deliberate manual deploy (needs CONNECT_* env)
```

## The manifest is committed and never generated in CI

`api/manifest.json` is an environment fingerprint of the machine that wrote it
— R version, every package and its exact build. CI **verifies** it against
`api/R/` on disk and refuses to deploy a stale one; CI **never** regenerates
it. A manifest missing an `R/` helper deploys green and then 500s on every
endpoint that sources the omitted file, which is the failure mode the
manifest-sync guard in `.github/workflows/deploy-api-plumber.yml` exists to
catch. See `posit-dlc/core/03-manifest-hygiene.md`.

So: **every time you add a file to `api/R/` or change a dependency, run
`Rscript api/manifestme.R` and commit the regenerated manifest in the same
commit.**

`manifestme.R` passes `appMode = "api"` explicitly rather than trusting
autodetection — appmode is baked into the manifest, and a misdetected folder
gets launched the wrong way by Connect.

## Status

Generated on 2026-09-11 by the T-011 scaffold.

- `Rscript api/testme.R` — **8 assertions, ALL PASS** on R 4.5.2.
- `Rscript api/manifestme.R` — **run successfully** on this machine; rsconnect
  captured 37 dependencies and wrote `api/manifest.json`. It is committed as
  generated, not hand-written.
- Tim should still re-run `Rscript api/manifestme.R` once on his own machine
  before the first production deploy if his R library differs from the one that
  produced this manifest — Connect restores the environment the manifest
  describes, so a fingerprint from the wrong machine is a slow, confusing
  install failure rather than a fast one.

Not done here: nothing was deployed, no content was provisioned, and no GUID in
this repo is real. See `scripts/README.md`.

## Credentials

None live in this directory, and none ever will. `CONNECT_SERVER` and
`CONNECT_API_KEY` come from the environment or a gitignored `.env` at the
moment of use. Runtime configuration for the deployed API (database URLs, keys)
is set on the Connect content item itself, not in the repo and not in a
workflow file.
