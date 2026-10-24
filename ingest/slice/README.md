# T-008 dev slice — one day of real readings, one read-only route

> **LIMITED DEVELOPMENT SLICE.** One UTC day (2024-01-15, end exclusive) of
> Safecast REST API records within **10 km of 37.42, 141.03** — the 9 October
> prototype's "Fukushima" start place and its `LIVE_URL` query. 828 records
> (556 `cpm`, 272 `status`, 13 devices). It is **not** coverage of the Safecast
> archive and must not be presented as such.
>
> Data: [Safecast](https://safecast.org), CC0 1.0. Values and units are stored
> **as published**: no unit conversion and no inferred stations.
> **`user_id` is removed** before anything enters this repo or the table
> (SPEC §7.6: no people-shaped identifiers except GitHub handles).

## Status

| Piece | State |
|---|---|
| Raw response + query record, SQL batches, migration, API route, tests | **Implemented and committed on `feature/d2-backend-slice-Cici`** |
| Migration and load in Supabase (SAFECAST) | **Not applied.** Tested only against a throwaway local Postgres 17 |
| `GET /measurements` on Posit Connect | **Not deployed.** `api/manifest.json` regenerated 2026-10-20 (lists both `R/measurements*.R`); deploy still needs the steps below |
| Route in `SPEC.md` §6 | Listed as a T-008 dev slice; the data model in §4 is still a proposal (T-003) |

## Units: radiation only, one unit per response

Of the 828 records, **272 have unit `status`**. These are device status
values, not radiation. They are kept in the raw file and in the table as
provenance, but **`GET /measurements` never returns them**:

- `unit` defaults to `cpm`. The only other accepted value is `usv`. Both are
  returned exactly as published, never converted.
- Any other unit (`status`, `celcius`, PM units, …) returns
  `400 unsupported_unit`.
- Every response holds exactly one unit (the top-level `unit` field), so its
  rows can be aggregated without mixing units.
- The database function `measurements_slice_query()` enforces the same rule,
  so a direct call with the publishable key cannot read `status` rows either.
- This slice has no `usv` rows, so `unit=usv` returns `count: 0` here.

## Query parameters are parsed strictly

- `start` / `end` must be **exactly** `YYYY-MM-DD` or `YYYY-MM-DDTHH:MM:SSZ`
  (UTC; `end` is exclusive). Offsets (`+09:00`), a missing `Z`, fractional
  seconds, surrounding spaces, trailing text and impossible dates or times are
  `400 invalid_query`. Nothing is guessed or truncated.
- `limit` must be digits only, from 1 to 5000 (default 500). `1.5`, `1e3`,
  `+5`, `0x10` and ` 10` are `400 invalid_query`.

## What is where

| Path | What |
|---|---|
| `data/slices/fukushima-10km-2024-01-15/raw/page-001.json` | The API response with **only `user_id` removed**; every other byte as Safecast sent it |
| `data/slices/fukushima-10km-2024-01-15/raw/query.json` | Exact URL(s), HTTP status, attempts, fetch time, record counts; `upstream_sha256` of the original bytes and `sha256` of the committed file |
| `ingest/slice/redact.R` | The `user_id` redaction, used by `fetch_slice.R` (the original bytes are never written to disk) |
| `ingest/slice/redact_committed_raw.R` | One-time script that redacted the first fetch; a no-op now |
| `data/slices/fukushima-10km-2024-01-15/load/insert-*.sql` | Generated `insert … on conflict (id) do nothing` batches |
| `data/slices/fukushima-10km-2024-01-15/load/summary.json`, `rejects.csv` | Counts by unit; rejected rows with reason (0 for this slice) |
| `supabase/migrations/20261009000000_measurements_slice.sql` | Table, RLS, policies, the one public read function |
| `api/R/measurements.R`, `api/plumber.R` | `GET /measurements` |

The unitless rows embedded in the HTML prototypes are **not** used: without
`unit`, a value cannot be interpreted.

## Access model (why there is no public-read policy)

The SPA calls the Plumber API, and only the API calls Supabase, so the public
needs no direct table access.

| Role | Table | `measurements_slice_query()` |
|---|---|---|
| `anon`, `authenticated` | nothing (privileges revoked, no policies) | `anon`: EXECUTE (cpm/usv only); `authenticated`: none |
| `safecast_mcp_write` (builder token) | INSERT + SELECT (SELECT is needed by `on conflict`) | — |
| `safecast_mcp_read` (reader token) | SELECT, for cross-checks | EXECUTE |

The API holds only the **publishable** key, which is public by design. Anyone
with that key can call the function, but only within its bounds: a bbox of
at most 5° × 5°, at most 366 days, at most 5001 rows per call, and
radiation units only. There is no
service-role key and no database password anywhere.

## Local checks — no cloud credentials needed

Run from the repo root:

```bash
Rscript api/testme.R                          # 92 offline API tests (stub instead of Supabase)
Rscript ingest/slice/build_insert_sql.R       # rebuild SQL from the committed raw file
Rscript ingest/slice/check_sql_matches_raw.R  # every SQL row == what Safecast published; no user_id anywhere
git diff --exit-code data/slices/             # rebuilt SQL is identical to the committed SQL
```

Optional: run the migration and load against a throwaway Postgres 17 in Docker.
This mirrors the SAFECAST roles; it is local only and touches no cloud
service.

```bash
docker run -d --name t008-pg -e POSTGRES_PASSWORD=local-throwaway \
  -v "$PWD":/repo:ro postgres:17
docker exec t008-pg psql -U postgres -c "
  create role anon nologin; create role authenticated nologin;
  create role safecast_mcp_read login; create role safecast_mcp_write login;
  create role safecast_mcp_ddl login;
  grant usage on schema public to anon, authenticated, safecast_mcp_read, safecast_mcp_write;
  grant usage, create on schema public to safecast_mcp_ddl;"
docker exec t008-pg psql -U safecast_mcp_ddl -d postgres -v ON_ERROR_STOP=1 \
  -f /repo/supabase/migrations/20261009000000_measurements_slice.sql
for f in data/slices/fukushima-10km-2024-01-15/load/insert-*.sql; do
  docker exec t008-pg psql -U safecast_mcp_write -d postgres -v ON_ERROR_STOP=1 -f "/repo/$f"
done                                          # run twice: second pass prints INSERT 0 0
docker exec t008-pg psql -U postgres -c "set role anon; select count(*) from public.measurements_slice"  # permission denied
docker rm -f t008-pg
```

On Git Bash for Windows, prefix the `docker exec` lines with
`MSYS_NO_PATHCONV=1` so `/repo/...` is not rewritten into a Windows path.

Run the API locally:

```bash
Rscript api/runme.R                           # http://127.0.0.1:8000
curl "http://127.0.0.1:8000/measurements?min_lat=37.3&min_lon=140.9&max_lat=37.6&max_lon=141.2&start=2024-01-15&end=2024-01-16&unit=cpm&limit=5"
```

With no Supabase settings the route answers `503 supabase_unavailable`, by
design. To read the real table, put the two values in `~/.Renviron` (never in
this repo):

```
SUPABASE_URL=https://xnbyvefosvgdnvuxmhir.supabase.co
SUPABASE_PUBLISHABLE_KEY=<publishable key from the Supabase dashboard>
```

## Provenance without `user_id`

To confirm the committed page is Safecast's response minus `user_id`: refetch
the URL in `query.json`, check its sha256 against `upstream_sha256`, and run it
through `redact_response()` from `redact.R`. The result has the recorded
`sha2## Before deploying: the manifest

`api/manifest.json` was regenerated on 2026-10-20 with `Rscript api/manifestme.R`
(rsconnect 1.11.2, R 4.5.2). It lists all nine API files, including
`R/measurements.R` and `R/measurements_storage.R`, with `appmode: api`, 36 CRAN
packages, and checksums that match the committed (LF) files, i.e. what CI
bundles. Regenerate it again after ANY change to a file in `api/`: on Windows,
first make sure the working copy has LF line endings (`.gitattributes` sets
`eol=lf`; an old CRLF checkout gives checksums that differ from CI's bundle).

The deploy target needs `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` set in
its Connect *Vars* panel, and a human approves the deploy (posit-dlc GATE 2).

`MEASUREMENTS_SOURCE` must be **unset or `supabase_db`** on the deploy target.
Before and after a deploy, check its effective value in the content's *Vars*
panel, and confirm a live `GET /measurements` answers with
`"source": "supabase"` and `"table": "public.measurements_slice"`. The SPA's
Measurement Insights page refuses any other source (`source_mismatch`), so a
wrong value shows as an error rather than as someone else's data.

_URL` and `SUPABASE_PUBLISHABLE_KEY` set in its
Connect *Vars* panel.

## Cloud steps — each one needs explicit human approval

1. Switch on your **builder** token, then apply the migration with `safecast_ddl`.
2. Apply `load/insert-001.sql` through `insert-005.sql` with `safecast_execute`.
   Expect 828 rows inserted. Run them again: expect 0.
3. Switch back to **reader**. Check `safecast_query`:
   `select count(*), count(*) filter (where unit='cpm') from public.measurements_slice` → `828, 556`.
   The 272 `status` rows are expected in the table; they are not served.
4. Run the Supabase security advisors and fix anything new.

### What actually happened (2026-10-20)

- **Migration: applied, but not through `safecast_ddl`.** `safecast_ddl`
  accepts one statement per call and refused the file ("cannot insert multiple
  commands into a prepared statement"; nothing was created). Cici then ran the
  committed file, unchanged, in the Supabase SQL Editor of project
  `xnbyvefosvgdnvuxmhir` (role `postgres`). Read-only checks afterwards: table,
  3 indexes, function, RLS on, the 3 migration policies, and grants all as the
  file defines (anon/authenticated: no table privileges; `safecast_mcp_write`:
  INSERT, SELECT). Function body identical to the file except CRLF line
  endings. Objects are owned by `postgres`, not `safecast_mcp_ddl`.
- **Added by the database, not by this migration:** event trigger
  `rmcp_broker_policies` adds policies `rmcp_broker_read` (SELECT,
  `safecast_mcp_read`) and `rmcp_broker_write` (ALL, `safecast_mcp_write`) to
  every new table, and `safecast_mcp_ddl` received SELECT/INSERT/UPDATE/DELETE.
  Effective access is unchanged (no UPDATE/DELETE privilege for the write role;
  no policy for the ddl role), but these are not in any migration file.
- **Load: not done.** `safecast_execute` refused a single fingerprint-guarded
  `INSERT ... SELECT` twice with "write tool: DDL is not permitted", once
  starting with `WITH` and once starting with `INSERT INTO ... (cols) WITH`.
  Nothing was written (count 0 after each). A third, approved test sent ONE
  verified row in exactly the committed format (`insert ... values (...) on
  conflict (id) do nothing`, columns and values from `load/insert-001.sql`, no
  comment, no `WITH`): refused with the same error, count 0 before and after.
  So the tool currently refuses the load format this repo generates. Which
  statement shapes it accepts is a question for the broker maintainer; no other
  shapes were tried.
- **Storage test (separate from the Measurement Insights source).** One new
  object, uploaded with `safecast_storage_put` (builder token, one write) after
  `safecast_storage_sign` confirmed the path did not exist (`NoSuchKey`):
  `safecast/t009-storage-test/2026-10-20/fukushima-10km-2024-01-15-cpm-first10.csv`,
  `text/csv`, 4,794 bytes, SHA-256
  `9cf7393020d8774d543ae2cb4efe53511f549bcd70c087d0321cdf00cbd4d364`: the first
  10 `cpm` rows by id of this slice, with fetch URL, fetch time, raw file path,
  raw SHA-256 and the Safecast CC0 credit on every row. Broker read (reader
  token, signed URL): HTTP 200, same SHA-256, 10/10 rows equal the raw records.
  Publishable key (role `anon`, as the API reads Storage): object download
  `NoSuchKey`, public URL `NoSuchBucket`, prefix list `[]`, sign `NoSuchKey`.
  So the bucket works for the broker, and is not readable by the app's key.
  The test object was left in place; no policy or other object was touched.
- **Write-guard diagnostic (2026-10-20, approved, two probes only).** Both
  insert one row with `source = 'diagnostic'`, which the table's CHECK
  (`source = 'api'`) rejects, so neither can store a row. They differ only in
  a trailing `on conflict (id) do nothing`:
  - P0 `insert into public.measurements_slice (id, captured_at, latitude,
    longitude, value, unit, source, fetch_query, raw_file, fetched_at) values
    (-1, '2024-01-15T00:00:00Z', 0, 0, 0, 'cpm', 'diagnostic', 'diagnostic',
    'diagnostic', '2024-01-15T00:00:00Z')` returned the DATABASE error
    `new row for relation "measurements_slice" violates check constraint
    "measurements_slice_source_check"`: it passed the broker and reached
    Postgres. Count 0 after.
  - P3 = P0 + ` on conflict (id) do nothing` returned `write tool: DDL is not
    permitted` (broker refusal). Count 0 after.
  - What this shows: adding the ON CONFLICT clause is what moves the same
    INSERT from "reaches the database" to "refused by the broker". It does not
    show which part of the clause the guard matches. Separately, in a few
    read-only controls the reader tool refused a SELECT whose text contained
    the word `insert` inside a string literal, and appeared to match whole
    words only (observed behavior, not the guard's full rules).
- **First row loaded through the broker (2026-10-20).** Row 233959791, copied
  from `load/insert-001.sql` with only `on conflict (id) do nothing` removed,
  returned `{"rows_affected":1}` from `safecast_execute` (builder token). All
  14 written fields equal the official record, and its fingerprint
  (`edfd6ad1fae16ef19ae43f1aa0eee7c0`) matches the one computed locally. This
  also verifies the write role's INSERT grant and RLS insert policy.

## Loading through the broker: `plan_missing_load.R`

The generic method, the verified broker behavior and the error taxonomy are in
[docs/broker-postgres-load.md](../../docs/broker-postgres-load.md); this
section is the slice-specific part.

Because `safecast_execute` refuses the committed files' `ON CONFLICT` clause,
the load runs one small batch at a time, and idempotency is done by reading
the table first instead of by the database:

1. Reader token: run the query printed by
   `Rscript ingest/slice/plan_missing_load.R --state-sql` and save its answer
   as `state.json` (`ids`, `n`, `fp`).
2. `Rscript ingest/slice/plan_missing_load.R state.json 50 <out_dir>` stops
   (exit 1) if the table holds any id outside this slice or if the loaded rows'
   fingerprint differs from the slice; otherwise it writes the next batch of up
   to 50 MISSING rows as one plain `INSERT ... VALUES` and prints the batch
   fingerprint and the expected count and fingerprint after it.
3. Builder token: send that file once with `safecast_execute`.
4. Reader token: re-run step 1 and compare `n` and `fp` with the expected
   values. Any difference, error or refusal stops the load.
5. Repeat until step 2 reports "nothing missing". A second full run then
   writes no SQL and adds no rows.

Differences from the original method (definition of done unchanged):

| | Original (`load/insert-*.sql`) | Broker path |
|---|---|---|
| Statement | `INSERT ... VALUES ... ON CONFLICT (id) DO NOTHING` | `INSERT ... VALUES` (no ON CONFLICT) |
| Rows per statement | up to 200 | up to 50 |
| Row literals | as generated | byte for byte the committed ones |
| Re-run | the database skips existing ids | the planner skips existing ids after checking their fingerprint; it emits nothing when complete |
| Unknown or changed rows in the table | silently left as they are | the planner stops |
| A concurrent write of the same id | skipped | primary-key error; treated as a stop, never as success |

The batch text is passed to the tool by the agent, so it is checked AFTER the
write (count and fingerprint). The write role has no UPDATE or DELETE, so a
wrong row could not be fixed through the broker; a mismatch stops the load for
a human decision.

### Load run (2026-10-20)

17 batches (16 x 50 + 27) through `safecast_execute` with the builder token,
after the single verified row. Every batch returned `rows_affected` equal to
its size, and after every batch a reader query returned exactly the `n` and
`fp` the planner expected. Final state, reader token:

- 828 rows: 556 `cpm`, 272 `status`, no other unit; one `fetch_query`, one
  `raw_file`, one `fetched_at`, one `source`; captured 2024-01-15 00:00:29 to
  23:59:52 UTC.
- Whole-table fingerprint `5ff5b80de26eabe196764c1d84853137`, equal to the one
  computed from the committed raw page.
- `measurements_slice_query(...,'cpm',5001)` returns 556 rows; `'usv'` returns 0.
- Planner re-run on the final state: "nothing missing", no SQL written.
- Local end to end (real API with `.Renviron`, Vite proxy): `GET /measurements`
  answers from `public.measurements_slice`; per-device n, mean, median, min and
  max match an independent computation from the raw page for the full day,
  06-12 and 18-24 UTC; the SPA source guard passes on the real metadata.
- **Verified live with 0 rows:** with the publishable key, a direct table read
  is HTTP 401 (42501), `measurements_slice_query` answers HTTP 200, and
  `unit=status` is HTTP 400 (22023). The local API using `.Renviron` answers
  `GET /measurements` with HTTP 200, `source` `supabase`, table
  `public.measurements_slice`, the expected label, and `count` 0.

## How to know an API answer came from Supabase

The `"source": "supabase"` field is a label, not proof; a mock returns it too.
The proof has three parts:

1. **No fallback exists.** The route has no local data path. Unset
   `SUPABASE_URL` and the same request returns 503.
2. **Counts and ids match the table.** For the same filter, compare the API's
   `count` and first ids with
   `safecast_query: select count(*) from public.measurements_slice_query(37.3,140.9,37.6,141.2,'2024-01-15','2024-01-16','cpm',5001)`.
3. **Changes show up.** A row that exists only in Supabase appears in the API
   response; a filter that matches nothing in Supabase returns `count: 0`.
