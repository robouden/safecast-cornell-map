# Measurements, October 2026 (CONTRACT T-024 / plan H-01)

Measured 2026-10-22 (Tim's evening) and 2026-10-23 UTC from Tim's Windows machine.
Data credit: Safecast measurements are CC0, https://safecast.org. Every figure here is a
measurement of a sample or a header, or is labelled as an estimate.

## Digest

The archive is 33,780,286,080 bytes, about 273 M rows, and a 2.2 M-row range sample
(four byte offsets, 140 s end to end) compresses to **28.7 Parquet bytes per row**, which
extrapolates linearly to about **7.8 GB** of ZSTD Parquet. H3 cell counts from the sample
are lower bounds (res 8: at least 40,450 cells and still growing about 26 % per 4x rows;
res 6, 4 and 2 are close to saturated), so tile object counts are "at least 1 / 21 / 121 /
727" for res 2 / 4 / 6 / 8. Gate (b) DuckDB `h3` passes locally; gate (a) is **PENDING**
(the signed-URL range call was blocked by the permission classifier, not failed); gate (c)
is **PENDING** a provisioned Connect item, with the public settings documentation showing
that per-content memory and CPU limits exist only under Kubernetes off-host execution.

## 1. Head-of-file facts (carried over, measured 2026-10-22 evening, not redone)

| Fact | Value | Command (from plan section 2) |
|---|---|---|
| CSV URL | `https://api.safecast.org/system/measurements.csv` | |
| Size | 33,780,286,080 bytes (33.45 GB on 2026-09-12) | `curl -I` |
| Range support | `206 Partial Content`, `Accept-Ranges: bytes`; 25 MB in 3.5 s | `curl -r 0-25000000` |
| Order | Uploaded Time descending (newest first) | head parse |
| Head sample | 202,371 rows, 123.5 bytes/row; first row uploaded 2026-10-22 02:00, last 2026-10-14 13:07 | |
| New rows | about 26,900 rows/day, 3.4 MB/day, 100 MB/month | |
| Units in head | cpm 92 %, usv 4.7 %, status 1.3 %, celcius 1.0 %, unit literally `211` 0.5 % | |
| device_id present | 48 % | |
| md5sum | all distinct in the head | |
| Late uploads | 3,840 head rows were captured in 2024 and uploaded that week | |

Re-checked 2026-10-23 00:2x UTC: a `Range: bytes=0-1500` read still returns the header and
rows uploaded 2026-10-22 02:00, so the head facts are current.

## 2. Profile table

Command (2026-10-23, venv Python 3.12.10, duckdb 2.0.0, pyarrow 26.0.0, h3 4.5.0):

```
archive/.venv/Scripts/python -I archive/profile/profile_archive.py --sample 2000000
```

Ran in 139.8 s (under the 6-minute limit, so the full 2 M was used). Offsets
0, 8e9, 17e9, 26e9, about 0.55 M whole rows each; 2,205,390 rows loaded (the byte margin
over-reads about 10 %). Verification run `--sample 200000` (218,958 rows) took 10.6 s.

| Measure | Value |
|---|---|
| rows loaded | 2,205,390 |
| uploaded_at range of sample | 2017-01-20 .. 2026-10-22 (the last 7.8 GB of the file is uploads before 2017) |
| rows with device_id | 35.6 % (head alone: 24 % in the 200 k run, 48 % in the evening head: varies by era) |
| distinct md5sum share | 99.277 % of all rows (2,189,453 distinct); **15,937 rows (0.72 %) have a missing or non-32-character md5sum**; no duplicate among the valid ones |
| rows with invalid lat/lon | 0 |
| units | cpm 93.34 %, status 4.02 %, celcius 1.09 %, usv 1.00 %, PM10 ug/m3 0.21 %, PM2.5 ug/m3 0.21 %, `211` 0.12 % |
| rows per capture year (sample) | 2000: 481; 2013: 20,671; 2014: 162,758; 2015: 96,358; 2016: 41,545; 2017: 272,373; 2018: 97,851; 2019: 402,097; 2021: 8,389; 2022: 11,204; 2023: 528,592; 2024: 3,840; 2026: 559,003; **2072: 8 and 2080: 220 (bad device clocks, must be quarantined)** |
| rows per res-8 cell | p50 8, p95 110, max 137,176 |
| Parquet, ZSTD, md5sum BLOB(16), sorted year then h3_r10 | 62.8 MB for 2,189,453 rows = **28.7 bytes/row** (26.5 to 29.8 for years with over 40 k rows) |

H3 (python `h3.latlng_to_cell` at res 8 and 10, parents by `cell_to_parent`; tile records
are the plan's `{h3, unit, n, n_devices, mean, p50, p95, min, max, last_captured_at}`
JSON, window `all`):

| res | cells at 25 % / 50 % / 100 % of sample | objects (distinct parent 4 levels up) | records (cell x unit) | bytes/record | mean bytes/object |
|---|---|---|---|---|---|
| 2 | 120 / 121 / 121 | 1 (all.json) | 152 | 163.8 | 24,905 |
| 4 | 712 / 723 / 727 | 21 (res-0 parents) | 768 | 161.7 | 5,914 |
| 6 | 5,217 / 5,463 / 5,591 | 121 (res-2 parents) | 5,643 | 161.1 | 7,513 |
| 8 | 31,989 / 36,903 / 40,450 | 727 (res-4 parents) | 40,518 | 159.3 | 8,879 |

Wall-clock per step: download 114.0 s (about 300 MB at roughly 2.6 MB/s from this
machine), CSV load 3.3 s, aggregates 0.3 s, H3 17.2 s, cell counts 0.6 s, tile record
sizing 1.2 s, Parquet write 3.1 s.

## 3. Extrapolation to the full archive (estimates, not measurements)

Rows: 33,780,286,080 B / 123.5 B per row = **about 273 M rows** (the sample's own
bytes-per-row agrees within a few percent).

| Quantity | Estimate | Basis and honesty |
|---|---|---|
| Parquet total | 273 M x 28.7 B = **about 7.8 GB** (plan said 7.5) | linear in rows; the md5sum BLOB (16 B) is incompressible and is about 55 % of the bytes |
| Parquet per capture year | sample share x 273 M x 28.7 B: 2023 about 1.8 GB, 2026 about 2.0 GB, 2019 about 1.4 GB, 2017 about 1.0 GB, 2014 about 0.6 GB (indicative only) | the four offsets are four narrow upload-time windows (each about 0.8 % of its quarter of the file), so year shares are weighted by where the offsets fell, not by true year totals; years 2020, 2025 and 2012 and earlier are absent from the sample. Do not budget per year from this table. |
| Res 2 cells | at least 121; saturated (+0.8 % for 4x rows); indicative about 125 | |
| Res 4 cells | at least 727 (+2 % for 4x); indicative about 800 | power law fitted to the 25 %-to-100 % growth (exponent 0.016) |
| Res 6 cells | at least 5,591 (+7 %); indicative about 7,100 | exponent 0.05 |
| Res 8 cells | **at least 40,450** (+26 %); indicative about 90,000 | exponent 0.17; clustered drive data makes this an order-of-magnitude figure only |
| Tile objects, window `all` | res 2: 1; res 4: at least 21 (cap 122); res 6: at least 121 (cap 5,882); res 8: at least 727 (cap 288,122, land-only will be a few thousand) | caps are the global H3 counts of res 0, 2 and 4 cells |
| Mean bytes per object | res 2 about 25 KB; res 4 about 6 KB; res 6 about 8 KB; res 8 about 9 KB in the sample, **likely 12 to 20 KB at full density** because each object gains children (up to 2,401 per object per unit x about 160 B) | worst-case dense object (Fukushima, Tokyo) not measured |
| Total tile bytes, window `all` | about 16 MB at res 8 (about 100 k records x 160 B), a few MB for the others | each extra window (`y2011` .. `y2026`, `recent5y`, about 18 in all) multiplies object count, not density |

Bias to remember: the CSV is ordered by Uploaded Time descending, so byte offsets sample
**upload periods** (offset 0 is 2023 to 2026 uploads, 26e9 is 2017 uploads), not capture
years, and each window is one contiguous stretch of uploads (a few bGeigie drives can
dominate it: max 137,176 rows in one res-8 cell). Late uploads put old captures in new
windows (the 3,840 rows captured in 2024). No cell count here may be read as a total.

Findings that change H-02 and H-03: (1) 0.72 % of sampled rows have no usable md5sum, so
the archive key cannot be md5sum alone for those rows (define a quarantine or a
surrogate); (2) capture years 2000, 2072 and 2080 exist (clock errors); (3) device_id
coverage differs a lot by era (24 % to 48 % in head windows, 35.6 % overall in the sample).

## 4. Gates

### Gate (a): Supabase Storage answers Range requests with 206 (and CDN cache)

Verdict: **PENDING** (not a FAIL). Selects no fallback yet.

- Object written: bucket `safecast`, path `tiles/_probe/range-probe.txt`, about 2 KB plain
  text, by `safecast_storage_put`. Writing it and minting a 300 s signed URL with
  `safecast_storage_sign` both succeeded.
- The `curl -sS -D - -o /dev/null -H "Range: bytes=0-99" "<signed url>"` call twice was
  **denied by the Claude Code auto-mode permission classifier** (reason given:
  "Credential Leakage", the signed URL is a bearer token inside a command line). It was not
  worked around. So there is no 206 result and no cache-header result yet.
- Public-object form, run with no credential:
  `curl -sS -D - -o /dev/null -H "Range: bytes=0-99" https://xnbyvefosvgdnvuxmhir.supabase.co/storage/v1/object/public/safecast/tiles/_probe/range-probe.txt`
  returned `HTTP/1.1 400 Bad Request`, body
  `{"statusCode":"404","error":"Bucket not found",...,"code":"NoSuchBucket"}`,
  `CF-Cache-Status: DYNAMIC`, `Server: cloudflare`, `sb-gateway-mode: direct`. That is the
  expected result for a private bucket (decision D5 grants public read later), and it
  shows Cloudflare is in front of Storage. CDN caching of public objects is **UNTESTED**
  pending D5.
- To finish: Tim (or an approved shell) mints a URL with `safecast_storage_sign`
  (`tiles/_probe/range-probe.txt`, `expires_in` 300) and runs the curl above twice in his
  own terminal, without pasting the URL anywhere. PASS = `HTTP/2 206` with a
  `Content-Range: bytes 0-99/...` header. If FAIL, plan section 5 falls back: street level
  becomes H3 res 10 JSON objects.

### Gate (b): tippecanoe and DuckDB `h3` run here and in a Connect job

Verdict: **local DuckDB h3 PASS; tippecanoe not available; Connect job PENDING** (Tim, GATE 3).

- DuckDB `INSTALL h3 FROM community; LOAD h3; SELECT h3_latlng_to_cell(35.68,139.76,8)`
  in duckdb 2.0.0 on Windows: loaded, returned `613322580471840767`, which equals
  python `h3.latlng_to_cell(35.68,139.76,8)` as an integer.
- `where tippecanoe`: "Could not find files". WSL2 Ubuntu exists (15.7 GB RAM, about
  950 GB free) and `which tippecanoe` there prints nothing, so tippecanoe is not installed;
  a source build in WSL was not attempted in this time box. Docker Desktop is installed
  (an image would be another route).
- `pip install pmtiles` resolves (pmtiles 3.8.1, dry run only). That package reads and
  writes the PMTiles container; it does not generate tiles from points, so it is not a
  tippecanoe replacement on its own.
- The Connect server runs Linux; whether `pip install h3 duckdb` and a `tippecanoe`
  binary run inside a Connect Python job is **PENDING** a provisioned throwaway item (Tim,
  GATE 3). Nothing was deployed.
- Fallback if tippecanoe is unavailable on Connect: build PMTiles on a machine Tim
  chooses (WSL or Docker above) and upload; if neither is acceptable, plan section 5
  falls back to DuckDB in the Plumber API over the spatially sorted Parquet.

### Gate (c): Connect safety (plan section 5a)

Verdict: **PENDING** (Tim, GATE 3 for free disk and RAM). Limits question answered from docs.

- `curl -sS https://connect.systems-apps.com/__api__/server_settings` (2026-10-23 00:25
  UTC): `HTTP/1.1 200 OK`, `Server: Posit Connect`, body `{}`. The unauthenticated
  endpoint exposes **no** version or execution fields, so the **server version is not
  known** and needs an authenticated call or Tim.
- Posit documentation (searched, summarised from search results, not read page by page):
  `Scheduler.MemoryLimit` and `Scheduler.CPULimit` (and requests and maxes) are applied as
  Kubernetes container limits only when Connect uses off-host execution on Kubernetes;
  with local execution the memory limit uses `setrlimit(RLIMIT_AS)` (virtual address
  space, which Python and DuckDB can exceed while using little RAM); unset or 0 means no
  limit. Max processes and `ScheduleConcurrency` (default 10 local, 20 off-host) are the
  other relevant settings. These are server configuration (an admin edits the config
  file), not per-job dashboard fields, as far as these results show. Sources:
  https://docs.posit.co/connect/admin/process-management/ ,
  https://docs.posit.co/connect/admin/appendix/configuration/ ,
  https://docs.posit.co/connect/admin/appendix/off-host/arch-overview/ .
- Free disk and RAM inside a scheduled Python job: **PENDING** a provisioned throwaway
  item that prints `shutil.disk_usage` and `/proc/meminfo` (Tim).
- Fallback selected for now: plan section 5a stands as written. If Tim cannot confirm a
  bound (Kubernetes off-host limits, or a measured 2 GB scratch and 1 GB RAM), the initial
  load runs on a machine he chooses (this laptop's sample rate is about 2.6 MB/s, so
  33.8 GB is roughly 3.6 hours of download) and only the incremental refresh (about 200 MB
  RAM, 100 MB/month) runs on Connect.

## 5. What is pending and on whom

| Item | Owner |
|---|---|
| Gate (a) two curl calls on a signed URL, run outside the classifier | Tim |
| Public caching test of `tiles/` | after decision D5 (Tim) |
| Gate (b) tippecanoe and `h3` inside a Connect job | Tim provisions a throwaway item (GATE 3) |
| Gate (c) Connect version, per-content limits, free disk and RAM | Tim |
| Quarantine rule for rows with missing md5sum and impossible capture years | H-02 author (T-026) |

Reproduce: `python -m venv archive/.venv`, `pip install -r archive/requirements.txt`,
then the command in section 2. The probe object `tiles/_probe/range-probe.txt` is the only
Storage object this task created and may be deleted after D5.
