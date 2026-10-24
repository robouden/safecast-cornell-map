# Where Safecast data comes from, and where we put it

Read this before you write an ingest script, pick a storage engine, or tell
someone "just load it into Postgres." Every number here was measured against
the live sources, not estimated, and carries its date: **2026-09-12** unless it
says **2026-10-22**. Re-measure before you trust them a year from now.

**Current plan and prices:** the historical-archive plan lives in
[`historical/`](historical/PLAN-2026-10-22-historical-data.md); the costed
storage options and the sources for every price below are in
[`historical/architecture-options.md`](historical/architecture-options.md).

The short version: **the archive is about 270 million rows** (268 M on 2026-09-12, ~270 M on 2026-10-22). That is large enough
that the storage choice is a real engineering decision with a real cost
attached, and small enough that one person can hold all of it. Both of the
options below are legitimate. Pick deliberately.

---

## 1. The sources

Three things get called "the Safecast data." They are not the same dataset and
mixing them up is the most common mistake here.

| Source | What it is | Status |
|---|---|---|
| `api.safecast.org/system/measurements.tar.gz` | The radiation measurement archive — bGeigie drives, fixed sensors, the whole history | **Live**, regenerated daily |
| `api.safecast.org/system/imbrogno_export.tar.gz` | Nine-city subset (Uppsala, Hong Kong, Seoul, Taipei, Amsterdam, Perth, Sydney, Honolulu, Munich) | **Live**, 23 MB (2026-09-12) |
| `s3://safecast-opendata-public-us-east-1/ingest/prd/s3raw/` | Hourly raw JSON from the *ingest* pipeline (Solarcast/Pointcast air **and** radiation) | **Abandoned** — holds only 2019-01-01 → 2019-01-21 (checked 2026-10-22) |

**Do not build on the S3 bucket.** It is public and it lists cleanly, which
makes it look alive; it stopped being written to in January 2019 and holds three
weeks of data. It is a different schema from the measurements archive
(`device_urn`, `when_captured`, `lnd_7128ec`, …) and answers a different
question. If you want current air-quality data, that comes from
`ingest.safecast.org`, which needs an account.

### The canonical archive

```
                                      2026-09-12      2026-10-22
measurements.tar.gz                   9.19 GB         9,276,246,032 bytes
measurements.csv                      33.45 GB        33,780,286,080 bytes
```

```
https://api.safecast.org/system/measurements.tar.gz
https://api.safecast.org/system/measurements.csv
```

The 2026-10-22 figures are from `curl -I`; `Last-Modified` was 2026-10-22 and
the server answers `Accept-Ranges: bytes`, so range requests work.

- **268.3 million rows on 2026-09-12** (measured: 33,452,041,368 bytes ÷ 125.0
  bytes/row, where the row width was sampled at four points across the file and
  came back 121–130 bytes every time). On **2026-10-22** the file is
  33,780,286,080 bytes, so **~270 M rows** (same 125 B/row estimate).
- Growth, measured 2026-10-22 from the head of the file: **~26,900 new rows/day**.
- Licence **CC0 1.0** — public domain. We still credit Safecast on every view;
  see the Data attribution rule in [CLAUDE.md](../CLAUDE.md).
- It is a **full dump, not a delta.** Every daily file contains the entire
  history. Incremental loading means "insert the rows we do not already have,"
  keyed on the MD5 — never "append the new file."
- Ordered by **Uploaded Time descending** (confirmed 2026-10-22), so the newest
  uploads are at the top of the file and 2011 is at the bottom.

### The 13 columns, and where they come from

The upstream table `public.measurements` has 23 columns. The public export
publishes 13 of them, via this projection — copied verbatim from
[`cron/dump_measurements.sql`](https://github.com/Safecast/safecastapi/blob/main/cron/dump_measurements.sql)
so the mapping stays auditable:

| Export column | Upstream column | Notes |
|---|---|---|
| Captured Time | `captured_at` | When the detector read. UTC, no zone in the file. |
| Latitude / Longitude | `ST_Y/ST_X(location)` | Upstream stores one `geography(Point,4326)` |
| Value | `value` | The reading, in `unit` |
| Unit | `unit` | `cpm` dominates; also `usv`, `celcius`, `status`, `PM2.5 ug/m3`, `PM10 ug/m3` |
| Location Name | `location_name` | Free text, ~12% populated |
| Device ID | `device_id` | ~75% populated — **absent on 2011–2013 imports** |
| MD5Sum | `md5sum` | Content hash. The idempotency key. |
| Height | `height` | Metres, ~40% populated |
| Surface / Radiation | `surface` / `radiation` | ~1% and ~0%. Effectively unused. |
| Uploaded Time | `created_at` | **Not** when it was measured — can lag by years |
| Loader ID | `measurement_import_id` | Which bulk import carried it, ~25% |

The other ten upstream columns (`id`, `user_id`, `updated_at`, `original_id`,
`expired_at`, `replaced_by`, `updated_by`, `devicetype_id`, `sensor_id`,
`station_id`, `channel_id`) are **not published**. We cannot populate them, so
we do not create them. A column that is always NULL is a lie about what we hold.

Two traps worth internalising before you write a query:

- **`uploaded_at` is not `captured_at`.** bGeigie logs are often uploaded in
  bulk months or years after the drive. Never use upload time as a proxy for
  when a reading was taken.
- **`device_id` is missing on the earliest data.** An inner join on it silently
  drops the entire Fukushima-era mobile survey. Use a left join, or filter
  explicitly and say so.

---

## 2. The two ways to store it

Both were measured on 2026-09-12 on the same 2,012,537 real rows pulled from four
eras of the live file, then scaled to the full 268.3 M.

### Option A — Parquet in Supabase Storage, queried with DuckDB

**7.3 GB** (2026-09-12) for the entire archive, zstd-compressed, partitioned by year.

Measured query times (2026-09-12; DuckDB, 4 threads, projected linearly to full scale):

| Query | Projected |
|---|---|
| Count by year | ~3.7 s |
| One month, one unit | ~1.4 s |
| One device, all time | ~1.0 s |
| Bounding box (greater Tokyo) | ~2.7 s |
| One year, with partition pruning | ~1.5 s |
| **Point lookup by MD5** | **~7.9 s** ← the weakness |

What this buys: the whole archive fits inside the 100 GB Storage already
included in the Pro plan, so it costs **nothing extra** (plan limits and prices: see `historical/architecture-options.md`), the database stays on
its current Micro instance, and analytical questions answer in seconds.

What it costs: there is **no index**, so a single-row lookup scans. There are no
writes, no `UPDATE`, no RLS, no PostgREST, no joins against our own tables. It is
an analytics tier, not an application database.

Compression detail, in case you are tempted to trim: the MD5 column alone is
4.6 GB of the 7.3. It is a random 16-byte hash and does not compress. Dropping it
gives you **2.7 GB** — but it is also the only way to deduplicate against the
daily full dump, so dropping it costs you idempotent loading. Storing it as a
raw 16-byte blob rather than 32 hex characters saves 0.5 GB.

### Option B — Postgres, in the SAFECAST Supabase project

**37 GB** (measured 2026-09-12) for the same rows, using the lean schema in
[`sql/001_safecast_measurements.sql`](../sql/001_safecast_measurements.sql):
29.1 GB heap + 8.0 GB of index.

That file is worth reading before you propose an alternative — it documents why
each shape decision was made. In brief: MD5 stored as `uuid` rather than
`varchar(255)` (saves 4.2 GB heap and 6.7 GB index, because an MD5 *is* 16 bytes);
BRIN rather than btree on the time columns (~1 MB per partition instead of
5.6 GB); partitioned by year; no PostGIS in the lean schema (PostGIS is installed on the project, see trap 3, but this table does not need it).

Mirroring upstream faithfully instead — all 23 columns, all 15 indexes,
`geography` + GiST — measured **131 GB** (2026-09-12). Do not do this. Upstream carries those
indexes because it serves a public write-heavy API; we do not.

**Compute is the part people get wrong.** Instance size caps disk throughput,
so it decides whether this is usable at all:

Prices as listed on the Supabase pricing page when the options doc was written (Large $110/month; Pro plan base $25/month, checked 2026-10-22 per `historical/architecture-options.md`); rows other than Large are from 2026-09-12.

| Instance | RAM | Disk I/O | Full scan of 29 GB | Monthly |
|---|---|---|---|---|
| Micro *(current)* | 1 GB | 11 MB/s | 45 min | $10 |
| Small | 2 GB | 22 MB/s | 23 min | $15 |
| Medium | 4 GB | 43 MB/s | 12 min | $60 |
| **Large** | 8 GB | 79 MB/s | 6 min | $110 |
| 4XL *(load only)* | 64 GB | 594 MB/s | 50 s | $1.32/hr |

Micro cannot do this. Beyond the scan times, building the 8 GB unique index on
268 M rows with `maintenance_work_mem` at 64 MB means a many-pass external sort
against 500 IOPS on a shared vCPU.

**Compute is billed hourly and changes in minutes, so do not pay all year for
the load.** Burst to 4XL for the four-to-six-hour bulk load — about **$6, once** —
then drop straight back to the steady tier.

---

## 3. Choosing

The question is not "which is better." It is **what is the access pattern.**

- Serving the public map, an API, row-level reads and writes, RLS, joins against
  our own tables → **Postgres**. This is what the product needs.
- Whole-archive statistics, cross-era comparisons, "every reading within this
  polygon since 2011", regenerating tiles or aggregates → **Parquet + DuckDB**,
  in seconds, for free.

**The recommended shape is both, and it is cheaper than either done badly:** keep
the full 268 M-row archive as Parquet in Storage as the analytical tier, and hold
in Postgres only what the application actually serves — recent data, aggregates,
and our own tables. That keeps the database small and the archive complete.

Committing to full-fidelity Postgres for all 268 M rows is a defensible choice,
but price it honestly: ~$117/month (Large + 60 GB disk; 2026-09-12 figures, with Large re-checked at $110/month on 2026-10-22), against ~$10/month for
the hybrid. Take that decision to Tim rather than assuming it.

### Three traps before you load anything

1. **Disk autoscaling will strand a bulk load.** Supabase grows the disk by 50%
   at 90% full, but allows only **four changes per rolling 24 hours**. From
   the 8 GB disk of 2026-09-12 that is 8 → 12 → 18 → 27 → 40 GB, quota gone, and at 95% the
   database flips to **read-only mid-load**. Pre-provision the disk.
2. **Disk size can never be reduced.** Only a project upgrade right-sizes it
   (1.2× the database, 8 GB floor), or migrating to a new project. It is a
   one-way door.
3. **PostGIS and pg_cron are installed** on the SAFECAST project — PostGIS
   3.3.7 and pg_cron 1.6.4 on Postgres 17.6, ~20 MB used (measured 2026-10-22 via
   `safecast_query`). The lean schema still does not need PostGIS, but it is
   available when the map work does; `spatial_ref_sys` in `public` is its table.

### Reproducing these numbers

Nothing above needs credentials or a bulk download. Range-request a few
megabytes of the live CSV, load them with DuckDB, write Parquet, and measure:

```bash
curl -r 15000000000-15062914559 \
  https://api.safecast.org/system/measurements.csv -o sample.csv
```

Drop the first and last partial lines, prepend the header, and go. Two million
real rows is plenty to size the whole archive to within a percent — that is
exactly how the figures on this page were produced. **Measure, then decide.**
