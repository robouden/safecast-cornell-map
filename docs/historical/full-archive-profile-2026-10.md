# Full-archive local profile, 2026-10-23 (CONTRACT T-024)

Built on Tim's laptop from the complete daily export (measurements.tar.gz, 9,276,246,032 bytes; CSV 33,780,286,080 bytes) with `archive/local/build_local.py`, DuckDB capped at 3 GB and 4 threads, data under %LOCALAPPDATA%\safecast-data (outside CrashPlan's backup), free disk never below 350.8 GB. Build 3.8 h (pass 1 CSV parsing + row_key + H3: 2.6 h), peak RSS 4.3 GB; profile 291 s. Nothing was uploaded or written to a database.

## What the real data changed

- **H3 cell counts were underestimated by 18 to 60 times.** The 2.2 M-row sample saw 40,450 res-8 cells; the archive has 2,445,341. Res-8 tiles are 31,209 objects per window, not about 727. Res 2 (one object) and 25 res-8 objects exceed the 256 KB budget.
- **Parquet is 11.48 GB (42.8 B/row), not 7.8 GB.** Year files sorted by H3 compress worse than the sample predicted. Still well inside the 100 GB Storage allowance.
- **Units are messier than any sample showed:** `microsievert` 30,094, ` cpm` (leading space) 10,043, `CPM` 2,355, `Cpm` 56, `nSv/h` 1,388, `uSv/h` 569, `usv/hr` 43, `uSv/hr` 11. The current allowlist `lower(trim(unit)) IN ('cpm','usv')` catches the cpm spellings but not the dose-rate spellings.
- **Quarantine is 350,684 rows (0.13 %)**, led by 121,648 rows captured before 2011-03-01 and 85,978 unparseable values. Duplicate row_key after dedupe: **0** (406 removed).
- **Row count matches September:** 268,742,851 rows (kept + quarantined), against 268.3 M then; the 273 M estimate from file size per row was high.
- **Local query speed on the Parquet:** Tokyo bbox over all years 0.5 to 0.7 s (11.8 M cpm rows), Fukushima 10 km in 2024 0.04 s, one device all time 0.1 to 0.2 s. These are local-disk timings; reads over HTTP from Storage will be slower and are not yet measured.

---

# Local archive profile (exact)

Archive: `%LOCALAPPDATA%\safecast-data\archive\archive\v1`. Generated 2026-10-23 05:40 UTC. Every number below is a count or a timing of the files on disk, not an estimate, except the right-hand column of the comparison table and the JSON-size column (160 B per record, an estimate). Data credit: Safecast (CC0), https://safecast.org.

## 1. Totals

| measure | value |
|---|---|
| rows read from CSV (build log) | 268,743,257 |
| kept (in year= partitions) | 268,392,167 |
| quarantined (typed rows) | 350,684 |
| quarantined (wrong_field_count lines) | 0 |
| deduplicated away (build log) | 406 |
| Parquet bytes, archive | 11,480,196,905 (11.480 GB) |
| bytes per kept row | 42.77 |

Reconciliation: read 268,743,257 = kept 268,392,167 + quarantined 350,684 + deduped 406 -> OK


## 2. Quarantine by reason

| reason | rows (first reason) | rows (any reason) |
|---|---|---|
| captured_before_2011_03_01 | 121,648 | 121,648 |
| unparseable_value | 85,978 | 85,978 |
| null_island | 67,662 | 88,359 |
| captured_after_upload | 41,286 | 41,286 |
| unparseable_captured_at | 29,745 | 29,745 |
| unparseable_latlon | 4,365 | 4,365 |


## 3. Per capture year

| year | rows | Parquet bytes | B/row | device_id present | md5 valid | md5 missing | md5 malformed |
|---|---|---|---|---|---|---|---|
| 2011 | 2,118,024 | 100,750,284 | 47.6 | 0.0 % | 2,118,024 | 0 | 0 |
| 2012 | 3,599,674 | 162,922,826 | 45.3 | 0.6 % | 3,586,923 | 12,751 | 0 |
| 2013 | 10,122,700 | 441,389,263 | 43.6 | 0.6 % | 10,017,547 | 105,153 | 0 |
| 2014 | 11,661,087 | 510,112,530 | 43.7 | 10.0 % | 11,634,756 | 26,331 | 0 |
| 2015 | 15,961,349 | 692,876,456 | 43.4 | 22.1 % | 15,932,023 | 29,326 | 0 |
| 2016 | 17,948,355 | 781,291,655 | 43.5 | 28.3 % | 17,887,295 | 61,060 | 0 |
| 2017 | 25,684,249 | 1,100,037,905 | 42.8 | 39.4 % | 25,513,076 | 171,173 | 0 |
| 2018 | 27,847,029 | 1,176,998,322 | 42.3 | 50.6 % | 27,464,964 | 382,065 | 0 |
| 2019 | 24,258,850 | 1,026,409,399 | 42.3 | 50.2 % | 23,822,448 | 436,402 | 0 |
| 2020 | 19,060,754 | 811,117,345 | 42.6 | 57.1 % | 19,022,375 | 38,379 | 0 |
| 2021 | 20,230,597 | 861,112,729 | 42.6 | 50.3 % | 20,129,022 | 101,575 | 0 |
| 2022 | 18,934,192 | 806,466,913 | 42.6 | 52.1 % | 18,919,126 | 15,066 | 0 |
| 2023 | 19,166,492 | 806,577,630 | 42.1 | 66.4 % | 19,114,504 | 51,988 | 0 |
| 2024 | 25,835,786 | 1,088,029,402 | 42.1 | 74.9 % | 25,753,306 | 82,480 | 0 |
| 2025 | 16,530,619 | 701,861,262 | 42.5 | 64.7 % | 16,022,213 | 508,406 | 0 |
| 2026 | 9,432,410 | 412,242,984 | 43.7 | 52.0 % | 9,425,613 | 6,797 | 0 |


## 4. Per unit (stored exactly as published)

| unit | rows | share |
|---|---|---|
| cpm | 244,362,952 | 91.047 % |
| status | 16,552,866 | 6.167 % |
| celcius | 5,309,652 | 1.978 % |
| usv | 1,036,279 | 0.386 % |
| PM2.5 ug/m3 | 393,631 | 0.147 % |
| PM10 ug/m3 | 391,219 | 0.146 % |
| 211 | 285,388 | 0.106 % |
| microsievert | 30,094 | 0.011 % |
|  cpm | 10,043 | 0.004 % |
| 1 | 8,892 | 0.003 % |
| CPM | 2,355 | 0.001 % |
| nSv/h | 1,388 | 0.001 % |
| DeviceType2 | 1,363 | 0.001 % |
| PM1 | 1,356 | 0.001 % |
| PM10 | 1,089 | 0.000 % |
| HUMD% | 1,046 | 0.000 % |
| TEMPC | 961 | 0.000 % |
| PM2.5 | 814 | 0.000 % |
| uSv/h | 569 | 0.000 % |
| Cpm | 56 | 0.000 % |
| DeviceType1 | 45 | 0.000 % |
| usv/hr | 43 | 0.000 % |
| 0 | 15 | 0.000 % |
| uSv | 14 | 0.000 % |
| NOXppm | 12 | 0.000 % |
| uSv/hr | 11 | 0.000 % |
| PM2.5 ug/m3  | 5 | 0.000 % |
| pm2.5 | 4 | 0.000 % |
| Inspector | 3 | 0.000 % |
| RSSI | 2 | 0.000 % |


## 5. md5sum and duplicates

| measure | value |
|---|---|
| md5sum valid (stored as BLOB) | 266,363,215 |
| md5sum missing (empty; surrogate key) | 2,028,952 |
| md5sum malformed (surrogate key) | 0 |
| surrogate share | 0.7560 % |
| duplicate row_key over all year= files (count(*) - count(DISTINCT row_key)) | **0** (224 s) |


## 6. H3 aggregates, window `all`, radiation units only (cpm, usv)

Inputs: allowlisted unit (`lower(trim(unit)) IN ('cpm','usv')`), no `negative_value` flag. A record is one (cell, unit). Objects: res 2 is one `all-cells` object; res 4/6/8 have one object per parent four levels up. Estimated JSON bytes = records x 160 (estimate; 256 KB budget = 1,638 records).

Radiation rows aggregated: 245,411,443 (grouping step 7 s).

| res | non-empty cells | records (cell x unit) | tile objects | max records/object | mean records/object | max est. bytes | mean est. bytes | objects over 256 KB |
|---|---|---|---|---|---|---|---|---|
| 2 | 2,142 | 2,354 | 1 | 2,354 | 2,354.0 | 376,640 | 376,640 | 1 |
| 4 | 31,209 | 31,690 | 98 | 2,112 | 323.4 | 337,920 | 51,739 | 2 |
| 6 | 338,849 | 339,914 | 2,142 | 2,257 | 158.7 | 361,120 | 25,390 | 10 |
| 8 | 2,445,341 | 2,448,720 | 31,209 | 2,196 | 78.5 | 351,360 | 12,554 | 25 |


## 7. Timed DuckDB queries against the Parquet

memory_limit 3GB, threads 4. Each query is run twice; the second run benefits from the OS file cache.

| query | first run (s) | second run (s) | result |
|---|---|---|---|
| count by capture year (all rows) | 10.23 | 12.24 | 16 rows |
| Tokyo bbox (35.53-35.82, 139.56-139.92), all years, cpm count (lat/lon predicate) | 0.70 | 0.53 | (11834585,) |
| Tokyo bbox, same count with an h3_r10 BETWEEN range ahead of the lat/lon predicate | 0.55 | 0.53 | 11,834,585 (equals plain count: True) |
| Fukushima 10 km bbox (37.331-37.511, 140.919-141.146), 2024, all units count | 0.04 | 0.04 | (321338,) |
| one device, all time: busiest device (id 224, 6,625,013 rows) | 0.19 | 0.19 | (6625013, '2022-06-14 07:54:16+00', '2025-01-18 01:42:48+00', 15.137892106777752) |
| one device, all time: typical device (100th busiest) (id 4841, 525,599 rows) | 0.09 | 0.09 | (525599, '2022-12-01 19:33:11+00', '2024-04-16 15:32:59+00', 25.685416068143205) |


## 8. Side by side with the sample estimates (measurements-2026-10.md)

| measure | sample estimate | exact (this archive) |
|---|---|---|
| rows (kept + quarantined) | about 273 M (33.78 GB / 123.5 B) | 268,742,851 |
| Parquet bytes per row | 28.7 B/row | 42.8 |
| Parquet total | about 7.8 GB | 11.48 GB |
| device_id present | 35.6 % (24 to 48 % by era) | 46.5 % |
| md5 missing or malformed | 0.72 % | 0.756 % |
| unit `cpm` share | 93.34 % | 91.047 % |
| unit `status` share | 4.02 % | 6.167 % |
| unit `celcius` share | 1.09 % | 1.978 % |
| unit `usv` share | 1.00 % | 0.386 % |
| unit `PM10 ug/m3` share | 0.21 % | 0.146 % |
| unit `PM2.5 ug/m3` share | 0.21 % | 0.147 % |
| unit `211` share | 0.12 % | 0.106 % |
| units not in the sample | none | microsievert (30,094),  cpm (10,043), 1 (8,892), CPM (2,355), nSv/h (1,388), DeviceType2 (1,363), PM1 (1,356), PM10 (1,089) |
| res 2 non-empty cells | at least 121; about 125 | 2,142 |
| res 2 tile objects (window all) | 1 | 1 |
| res 2 mean est. KB/object | 25 (12 to 20 expected at full density) | 376.6 |
| res 4 non-empty cells | at least 727; about 800 | 31,209 |
| res 4 tile objects (window all) | at least 21 (cap 122) | 98 |
| res 4 mean est. KB/object | 6 (12 to 20 expected at full density) | 51.7 |
| res 6 non-empty cells | at least 5,591; about 7,100 | 338,849 |
| res 6 tile objects (window all) | at least 121 (cap 5,882) | 2,142 |
| res 6 mean est. KB/object | 8 (12 to 20 expected at full density) | 25.4 |
| res 8 non-empty cells | at least 40,450; about 90,000 | 2,445,341 |
| res 8 tile objects (window all) | at least 727 (cap 288,122) | 31,209 |
| res 8 mean est. KB/object | 9 (12 to 20 expected at full density) | 12.6 |
| bad device clocks (captured_after_upload) | 228 of 2.2 M in sample (2072: 8, 2080: 220) | 41,286 |
| captured before 2011-03-01 | 481 in sample (year 2000) | 121,648 |


Profile wall time 291 s; peak RSS 694 MB.

Data: Safecast (CC0), https://safecast.org. Counts of raw readings in their native units; none is converted.
