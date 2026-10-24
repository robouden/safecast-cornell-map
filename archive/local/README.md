# archive/local: full-archive build and exact profile (CONTRACT T-024, reopened)

`build_local.py` turns the Safecast measurements CSV into the year-partitioned Parquet
archive of [archive-spec.md](../../docs/historical/archive-spec.md) and profiles it exactly,
on this machine only. It uploads nothing, writes no database and holds no credential.
Data credit: Safecast (CC0), https://safecast.org.

Data root (outside the repo and outside CrashPlan's backup set): `%LOCALAPPDATA%\safecast-data\`,
resolved from the `LOCALAPPDATA` environment variable. Layout: `raw\` (download, extracted
CSV), `archive\` (full-run output), `sample\` and `sample-out\` (tests). Never write under
the old `safecast-data` folder in the home directory (backed up by CrashPlan).

## Full-run commands (PowerShell, from the repo root; about 34 GB for the CSV)

```powershell
$S = "$env:LOCALAPPDATA\safecast-data"
archive/.venv/Scripts/python -I archive/local/build_local.py extract --src "$S\raw\measurements.tar.gz" --out "$S\raw"
archive/.venv/Scripts/python -I archive/local/build_local.py build   --csv "$S\raw\measurements-out.csv" --out "$S\archive" --memory 3GB --threads 4
archive/.venv/Scripts/python -I archive/local/build_local.py profile --archive "$S\archive" --report "$S\archive\profile-report.md"
```

All paths default to those under `%LOCALAPPDATA%\safecast-data`, so the flags may be omitted.
Run the three in order; `build` refuses a non-empty `archive\archive\v1` or `stage` (move or delete the
old run yourself).

## What `build` does

1. Self-test: recomputes the surrogate `row_key` of the `quarantine-row.example.json` fixture
   (`a7ae49711f574082f997b8400284432e`) and a valid-uppercase-md5 case; aborts if they differ.
2. Pass 1: one scan of the CSV (all columns read as VARCHAR, `ignore_errors` + `store_rejects`),
   derive `row_key`, typed columns, `h3_r10`, `quality_flags` and quarantine `reasons`, write a
   ZSTD level-1 staging Parquet partitioned by capture year (`part=0` is quarantine).
3. Wrong-field-count lines (from the CSV reader's rejects) go to
   `archive/v1/quarantine/wrong_field_count-00000.parquet` (own schema: `raw_line`, `line_number`,
   `row_key` = MD5 of the domain-prefixed line, `reason`, `reasons`, `run_id`, `source_chunk`).
4. Pass 2, one year at a time: dedupe on `row_key` (keep the first by `uploaded_at`; the window
   function runs only if `count(*) <> count(DISTINCT row_key)`), sort by `h3_r10, captured_at`,
   write `archive/v1/year=YYYY/chunk-00000.parquet` (ZSTD 3, row groups 131072, `safecast.*`
   key-value metadata). Quarantine goes to `archive/v1/quarantine/chunk-00000.parquet`.
5. Writes `build-log.json` beside `archive\` (counts, reconciliation, per-step seconds, peak RSS).
   Staging and `tmp\` are deleted at the end (`--keep-stage` keeps staging).

Deviations from the spec, deliberate for a local run: one file per year (no 1 GB source-range
chunks); no manifest, no `run_id` folder, no sha256 (the loader, T-027, writes those); naive CSV
timestamps are read as UTC (`SET TimeZone='UTC'`); `height`, `device_id`, `loader_id` that do not
parse as an integer become NULL. Dedupe is per capture year; `profile` checks across all years.

## Guards

| Guard | Rule |
|---|---|
| Disk floor | free space on the data drive never drops below **200 GB**. `extract` refuses unless `free - expected CSV (34 GB) >= 200 GB`, re-checks every 2 GB and refuses a member larger than the headroom. `build` refuses unless `free - 45 GB (--need-gb) >= 200 GB`. |
| Watchdog | during `build` a thread polls free disk every 2 s; below **203 GB** it interrupts DuckDB and the run stops with an error naming the step. |
| Spill cap | DuckDB `max_temp_directory_size` is 40 GB; temp is `<out>\tmp`. |
| RAM | `memory_limit` 3GB (default), `threads` 4 (default, refused above 4), `preserve_insertion_order=false`. Python adds roughly 100 to 300 MB. Raise nothing while other work is running. |
| Peak RSS | logged per step (Windows peak working set via ctypes, no extra package). |
| No side effects | no network (except `INSTALL h3 FROM community`, once), no upload, no database, no git. |

## What `profile` reports

Exact counts: total, kept, quarantined by reason (first reason and any reason), per capture year
(rows, Parquet bytes, B/row, device_id share, md5 valid/missing/malformed), per unit, duplicate
`row_key` over all years (must be 0), radiation-only (cpm, usv; no `negative_value`) H3 cells at
res 2/4/6/8 for window `all` with tile-object counts and records per object (max, mean) and
estimated JSON bytes (160 B per record), timed DuckDB queries (count by year, Tokyo bbox with and
without an `h3_r10` range, Fukushima 10 km bbox in 2024, one device), and a side-by-side table
against the estimates in [measurements-2026-10.md](../../docs/historical/measurements-2026-10.md).

## `manifest_local.py`: the manifest for the local archive (CONTRACT T-035)

Writes `archive/v1/runs/<run_id>/manifest.json` first and `archive/v1/manifest.json` last, from the
files on disk plus `build-log.json` and `raw\source-headers.txt`. It uploads nothing, writes no
database and never touches a Parquet file.

```powershell
$S = "$env:LOCALAPPDATA\safecast-data"
archive/.venv/Scripts/python -I archive/local/manifest_local.py --archive "$S\archive\archive\v1" --build-log "$S\archive\build-log.json" --source-headers "$S\raw\source-headers.txt" --out "$S\archive\archive\v1"
python -I archive/fixtures/validate.py --manifest "$S\archive\archive\v1\manifest.json"
```

Per object it records path, bytes, streamed sha256, rows and min/max `captured_at` and `uploaded_at`
(quarantine files: rows only, their timestamps are raw text). The upload watermark is the largest
`uploaded_at` over the year files, compared with the largest parseable raw `uploaded_at` in quarantine
(spec: every row read); the larger wins. `duplicate_row_keys` is re-computed (the 32-bucket distinct
check from `profile`), and the run stops without writing if it is not 0 or if rows on disk disagree
with the build log. Counts and run id come from `build-log.json`; ETag, Last-Modified and
Content-Length (of the upstream tarball) come from `source-headers.txt`. What a local build cannot
provide (semver `loader_version`, an end time, the source URL in the headers file, compacted objects)
is stated in the manifest's `_note` field rather than invented. DuckDB runs at 3GB and 4 threads.

## `upload.py`: copy a local tree into Supabase Storage (CONTRACT T-037)

Uploads through the Supabase S3 endpoint with `boto3` (pinned in `archive/requirements.txt`).
Credentials are read only from `SAFECAST_S3_KEY_ID` and `SAFECAST_S3_SECRET` (optional
`SAFECAST_S3_REGION`, default `us-east-1`; `SAFECAST_S3_ENDPOINT`, default the project's
`.../storage/v1/s3`) in the environment or `--env-file`; the script prints only
`credentials: loaded from <source>`. Never put the values in the repo, a log or chat.

```powershell
$S = "$env:LOCALAPPDATA\safecast-data\archive\archive\v1"
archive/.venv/Scripts/python -I archive/local/upload.py --dry-run --src $S --bucket safecast --prefix archive/v1/
archive/.venv/Scripts/python -I archive/local/upload.py --test-only --bucket safecast --env-file C:\path\to\.env
archive/.venv/Scripts/python -I archive/local/upload.py --cleanup-test --bucket safecast --env-file C:\path\to\.env
archive/.venv/Scripts/python -I archive/local/upload.py --src $S --bucket safecast --prefix archive/v1/ --env-file C:\path\to\.env --workers 4
```

- Skip rule: an object is skipped when the remote `Content-Length` equals the local size and the
  remote metadata `sha256` equals the local sha256 (so a rerun resumes).
- Order: everything else first, then any `manifest.json` / `index.json`, and those only if every
  earlier object succeeded.
- Cache-Control: `index.json`/`manifest.json` and anything else mutable (quarantine) get
  `public, max-age=60`; objects under `b<run_id>/`, `archive/v1/year=*/` and
  `archive/v1/runs/<run_id>/` get `public, max-age=31536000, immutable`.
- Multipart above 32 MB (32 MB parts, 4 parallel). The endpoint answered HTTP 413 to a 64 MB part.
- **Size ceiling, measured 2026-10-23:** a 50 MB object uploads, a 52 MB object does not, whatever the
  part size. The project's Storage "Upload file size limit" must be raised in the dashboard before
  the 16 Parquet year files (100 MB to 1.2 GB each) can go up. `--dry-run` warns about this.
- `--test-only` writes three generated objects under `<bucket>/_upload-test/`, downloads them,
  compares sha256 and prints the headers; `--cleanup-test` deletes exactly those three keys.
  `--test-big-mb` shrinks the multipart object (default 70).
- Log: `%LOCALAPPDATA%\safecast-data\upload-logs\upload-<UTC time>.json` (path, bytes, seconds, result).

## `split_years.py`: year files to chunks under the Storage object limit (CONTRACT T-035/T-039)

The Supabase project rejects objects above about 50 MB (HTTP 413). `split_years.py` re-writes each
`year=YYYY/chunk-00000.parquet` as `chunk-00000`, `chunk-00001`, ... of at most `--max-mb` (default 45)
under a new root; archive-spec.md section 4 already allows many `chunk-NNNNN.parquet` per year. It reads
the source tree and never modifies it, uploads nothing and touches no database.

```powershell
$S = "$env:LOCALAPPDATA\safecast-data"
archive/.venv/Scripts/python -I archive/local/split_years.py --src "$S\archive\archive\v1" --out "$S\archive-split\v1" --max-mb 45
archive/.venv/Scripts/python -I archive/local/manifest_local.py --archive "$S\archive-split\v1" --out "$S\archive-split\v1" --build-log "$S\archive\build-log.json" --source-headers "$S\raw\source-headers.txt"
python -I archive/fixtures/validate.py --manifest "$S\archive-split\v1\manifest.json"
archive/.venv/Scripts/python -I archive/local/upload.py --dry-run --src "$S\archive-split\v1" --bucket safecast --prefix archive/v1/
```

- **Method.** DuckDB 2.0's `COPY ... FILE_SIZE_BYTES 45000000` overshoots (50.17 MB on `year=2011`), so the
  default is fixed row-count chunks: `rows_per_chunk` from the year's bytes per row at 85% of the cap, read
  with `file_row_number` ranges; a chunk that still lands above the cap is halved and re-written.
  `--try-file-size-bytes` tries `FILE_SIZE_BYTES` first. ZSTD level 3, row groups of 131,072 rows.
- **Order and metadata.** There is no re-sort: the scan keeps insertion order, so rows leave in the
  source's `(h3_r10, captured_at)` order. The script then checks that order inside every chunk and across
  chunk boundaries, that rows split equal rows in the source, that no chunk is over 50 MB, and that the
  `safecast.*` key-value metadata (copied with `KV_METADATA`) matches the source. Any failure aborts.
- `quarantine/` is copied unchanged. A year that is already split and verifies is skipped, so a re-run
  resumes. Free space on the data drive must stay above 200 GB. DuckDB runs at 3GB and 4 threads.
- Measured 2026-10-23: 16 year files (11,480,196,905 B) became 348 chunks (11,480,808,900 B, largest
  37.5 MB) in 12 minutes; the manifest over them takes about 11 minutes (the duplicate-key check).
