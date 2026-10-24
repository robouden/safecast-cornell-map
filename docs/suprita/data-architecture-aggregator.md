# Data architecture for the Japan stations aggregator (Deliverable 2)

> **PROPOSAL, not ratified.** Suprita's draft for Cici, Kelan and Tim. It follows SPEC section 4
> (raw, canonical, aggregate) and changes none of it. Any table name below starts with `suprita_`
> until the team agrees on real names (T-003/T-004). Nothing here has been created in Supabase.
>
> Data from Safecast (CC0 1.0), https://safecast.org

## 1. What the system does, in one picture

```
 Safecast API (public, read-only GET)
        |
        |  every hour: "last 75 minutes, worldwide"  (never location + time together)
        v
 [1] HOURLY JOB (Connect, Python notebook)         <- built, deployed, saves nothing yet
        |  drop future-dated rows, drop repeats (by id), keep the Japan box
        v
 [2] RAW + CLEAN READINGS (bucket)                 <- NOT built: needs a storage-only key
        |
        |  per device, from its own history only
        v
 [3] SUMMARIES: latest card, hourly (7 days), daily (30 days)   <- built, run by hand
        |
        v
 [4] API (Connect, FastAPI, read-only)             <- built, deployed, serves a bundled snapshot
        |
        v
 [5] STATIONS PAGE (HTML prototype on Connect)     <- built, deployed
```

Boxes 2 and the arrow from 2 to 4 are the missing links. Everything else exists.

## 2. The three tiers, applied to this system

| Tier (SPEC section 4) | What it holds here | Where it lives | Status |
|---|---|---|---|
| **1. Raw** | Every row the API returned for the Japan box, all fields, never edited | Bucket `safecast`, one file per run | Not saved yet (job forgets each run) |
| **2. Canonical** | One cleaned `cpm` reading per Safecast `id`: no repeats, no future dates, one unit | Bucket (Parquet or CSV) now; Postgres only for a recent window, later | Built as local files by the backfill |
| **3. Aggregate** | Per device: latest reading, percentile against its own 7 and 30 days, hourly medians, daily medians and ranges | JSON files now (export schema v1); tables later | Built, run by hand |

Rules kept from SPEC: raw is never edited; the app and API read tiers 2 and 3 only; tier 3 can always
be rebuilt from tier 2; no aggregate mixes units (this system is `cpm` only); a correction is a new file.

## 3. Proposed storage layout (bucket `safecast`)

```
japan/raw/YYYY-MM-DD/HH-<run timestamp>.csv          tier 1, written by the hourly job
japan/readings/YYYY-MM-DD/<run timestamp>.csv        tier 2, cleaned, per run
japan/summary/YYYY-MM-DD/<run timestamp>.latest.json tier 3 pointer + per-device chart files
japan/summary/latest.json                            the ONE file overwritten each run (the pointer)
```

- Files are timestamped and never overwritten, except the pointer.
- The upload tool only sends UTF-8 text, so the bucket holds CSV and JSON. Parquet stays local until Tim
  allows binary uploads.
- The existing test upload (`tokyo/realtime/...`, 127 rows) stays where it is; nothing is deleted.

## 4. Proposed tables, if/when Postgres is used (names are placeholders)

| Table | One row is | Key | Tier |
|---|---|---|---|
| `suprita_devices` | one Safecast device: id, latitude, longitude, fixed or moving, first and last seen | `device_id` | 2 |
| `suprita_readings_recent` | one `cpm` reading, last 30 to 90 days only | Safecast `id` (unique) | 2 |
| `suprita_device_hourly` | one device-hour: readings count, median, min, max, `is_reliable` | `device_id` + hour | 3 |
| `suprita_device_daily` | one device-day: same columns | `device_id` + UTC day | 3 |
| `suprita_device_latest` | one device: newest value and time, percentile (7 and 30 days), counts | `device_id` | 3 |

Every table needs row-level security in the same migration that creates it (repo rule). No SQL is written
yet. If the team wants it, it goes in `aggregator/sql/` as a proposal.

## 5. Decisions that shape it (and why)

1. **Dedupe key is Safecast `id`, not `md5sum`.** SPEC says `md5sum`, but the live measurements API does not
   return it. This needs Tim's confirmation.
2. **Per-device summaries only.** A device is compared with its own past, never with another device.
3. **Reliability thresholds:** fewer than 20 readings in a day or a history window, or fewer than 6 in an hour
   (the 6 is awaiting team confirmation), shows "Not enough data", never a zero.
4. **Unit:** `cpm` end to end. A cpm to µSv/h conversion is only a labeled, derived value, and the factor depends
   on the detector and radionuclide (Azby and Rob's feedback), so it is not stored.
5. **No location + time query to the Safecast API** (it times out, 4 of 4 tests). The job fetches by time
   worldwide and clips; the backfill queries by device id and time.
6. **Recent versus historical:** Postgres holds only a recent window; the long archive stays as files, as
   `docs/data-architecture.md` recommends (the "both, not either" shape).

## 6. Sizes, from real runs

| Fact | Number | Source |
|---|---|---|
| Japan rows in a 75-minute window | 120, from 8 devices | first job run, Oct 16 |
| One fixed device | about one reading every 5 minutes, about 2,000 a week | 7 devices backfilled Oct 20 |
| 7 devices, 7 days | 11,883 readings | backfill Oct 20 |
| One mobile device (65002) | about one reading a minute, and moves while driving | Oct 16 sample |

Growth is small: even 100 fixed devices is about 29,000 rows a day. The 268-million-row archive is a separate
workflow and is not part of this system.

## 7. Known weak spots

- **A device can go quiet.** In the Oct 20 refresh the two Shiga devices (100121, 100122) last reported on
  Oct 17. The card shows the real time, but the page-level "newest reading" bar reports the newest device only.
  Per-device freshness should be an explicit field.
- **Mobile devices** (like 65002) change position, so "a fixed station" does not apply. They are left out of
  the stations page until the team decides how to show them.
- **Late uploads** with an old `captured_at` fall outside the 75-minute window and are missed by the hourly job.
- **Place names are hand-written** (`aggregator/sites.json`, all marked "approx."); Safecast's `location_name`
  is empty on these rows.

## 8. Questions for Tim, Cici and Kelan

1. Bucket layout in section 3: OK, and which path prefix is allowed above `realtime/`?
2. Storage-only key for the job, and a read key for the API: who provides them?
3. Is `md5sum` available from some endpoint, or is `id` the dedupe key for the live API?
4. Postgres now or later? If now, who writes the migration and enables `pg_cron`?
5. How long should tier 2 stay in Postgres (30 or 90 days)?
6. How should mobile devices and quiet devices be shown?
