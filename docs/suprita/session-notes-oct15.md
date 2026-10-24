# Session notes — Safecast API test calls (Oct 15–16, 2026)

Notes for Suprita's own reference. All calls were read-only `GET` requests to
`https://api.safecast.org/measurements.json`. Nothing was written to Safecast, to
Supabase, or to any bucket. Times below are UTC. Data credit: Safecast (CC0),
https://safecast.org.

Test centre: central Tokyo, lat 35.675, lon 139.74. The `distance` parameter is in
**metres** (so `5000` = 5 km).

## The four tests that combined a location circle with a time filter (all failed)

| # | Circle | Units | Rows asked | Sort | Time filter | Result |
|---|---|---|---|---|---|---|
| 1 | 20 km | all units | 1000 per page | none | last 24 h | HTTP 500, after 41 s, no data |
| 2 | 20 km | cpm only | 100 per page | none | last 24 h | HTTP 500, after 41 s, no data |
| 3 | 5 km | cpm only | 100 per page | `order=id asc` | last 24 h | HTTP 504 (gateway time-out), after 60 s, no data |
| 4 | 5 km | cpm only | 100 per page | none | last 24 h | HTTP 500, after 55 s, no data |

## Probe 5: location only, no time filter (worked)

| # | Circle | Units | Rows asked | Sort | Time filter | Result |
|---|---|---|---|---|---|---|
| 5 | 5 km | cpm only | 100 per page | none | none | **HTTP 200 in 4 s, 100 rows** |

What the 100 rows showed (saved at `aggregator/output/probe_5km_nodate_cpm.json`):

- `captured_at` ranged from 2013-01-25 to 2026-06-18.
- Safecast's **default order is arbitrary** when you filter by location only. The rows are
  not in order by `id` and not in order by `captured_at`. The first row was from 2019, the
  last from 2013.
- Every row was `cpm`, and every position fell inside the Tokyo box (lat 35.667–35.710,
  lon 139.690–139.782).
- The newest row in this sample was 2026-06-18. That is only the newest of 100 arbitrary
  rows, not necessarily the newest reading in the circle.

## Probe 6: time only, no location filter (worked)

| # | Location | Units | Rows asked | Sort | Time filter | Result |
|---|---|---|---|---|---|---|
| 6 | none (global) | cpm only | 100 per page | none | last 1 h | **HTTP 200 in 1.5 s, 100 rows** |

What the 100 rows showed (saved at `aggregator/output/probe_timeonly_1h_cpm.json`):

- `captured_at` ran from 04:05:41 to 04:15:22 UTC on 2026-10-16, about 10 minutes. The
  query ran at about 05:05 UTC, so the hour holds more pages.
- Rows came back **oldest first by `captured_at`** (not by `id`). One sample, so likely
  rather than guaranteed.
- **0 of the 100 rows fell in the Tokyo box.** The rows are global (lat 31.8–59.4,
  lon −121.9–139.9). 15 were in the wider Japan area, 17 were from Germany and 8 from
  the Netherlands (by place name; 75 had no place name).
- I guessed from this sample that 100 rows per 10 minutes would mean about 600 rows
  (about 6 pages) per hour globally. The first aggregator run made that look badly wrong, but
  a later look inside the saved data showed the guess was about right for real readings. See
  the two runs below.

## What we learned

1. **The time filter alone is fast, and the location circle alone is fast. Every call that
   combined them failed** (4 of 4, at both 20 km and 5 km). Shrinking the circle did not
   help and removing the sort did not help. This is a strong pattern across six calls, not
   a proven cause.
2. **The fixed sort order was dropped from the plan.** It did not fix the timeouts, and
   the default order depends on the query (arbitrary for location-only, oldest-first for
   time-only).
3. **We still do not know whether Tokyo had any readings in the last 24 hours.** The
   first hour sample had none in the box, and the newest Tokyo-circle reading seen so far
   is from June 2026, so a "no Tokyo rows this hour" run is likely and must count as
   valid, not as an error.
4. **Design change:** the aggregator becomes an hourly job that fetches the last hour
   globally in pages (no location filter), keeps everything as raw data, and clips to
   Tokyo for the Tokyo output.

## Open decisions

- Whether a rarely-updating Tokyo feed is enough for the demo, or whether a different
  source is needed (the question for Tim in `proposed-contract-task.md`).
- Confirm the oldest-first order holds on later pages, and measure the real rows per
  hour. Both are checked by the first aggregator run.

## First aggregator run (default settings): stopped early, nothing saved

Window: `captured_after` 2026-10-16T04:23:04Z (1 hour back), `unit=cpm`, 100 rows per page,
no location filter, 2 s pause between pages. I stopped it by hand after more than 10 minutes.

- It had fetched **169 full pages (16,900+ rows)** with no failures, and page 170 was still
  in flight. The last page was still full, so the hour held more than 16,900 rows.
- Page times: under 1 s for most of pages 1 to 153; 2 to 5 s for pages 154 to 164; 12 to
  15 s for pages 165 and 166; **34 to 37 s for pages 167 to 169.** Deep paging gets slower.
- I stopped it so it would not keep loading Safecast's volunteer-run server. The script
  writes its files and run log only at the end, so **no run log and no output files exist**,
  and the saved window start was not moved.
- **Cause found afterwards (second run, below): almost all of those rows were dated in the
  future, not real recent readings.** My first explanation, that the rate rises later in the
  hour, was wrong.

## Second run: last 6 minutes, capped at 10 pages (worked, and explained the first run)

Command: `--window-hours 0.1 --max-pages 10 --ignore-state`. Window start 05:42:58Z. 10 pages of
100 rows, all fast (0.2 to 1.5 s), 25.7 s in total. Status INCOMPLETE (page cap). 1000 rows
returned, 996 unique, 0 in the Tokyo box. Files are in `aggregator/output/` (raw, tokyo, run log).

Looking inside the saved file (locally, no new requests):

- **Only 75 of the 996 rows were real recent readings** (captured 05:42:59 to 05:49:04). That is
  about 12 a minute, roughly 750 an hour, so the first guess of about 600 an hour was about right.
- **The other 921 rows were dated in the future**, from 2026-12-24 to 2051-04-01, from 16
  volunteer accounts. They are old uploads (ids 26 million to 230 million) from devices with
  wrong clocks. They sort after all the real rows, and `captured_after` has no upper limit, so
  they flood the results. That is what made the first run page through 169+ pages. Deep paging
  is also what made the later pages slow.
- **29 of the 75 real readings were inside the Japan box and 0 inside the Tokyo box.**
- A bug in my script: it saved the newest reading time (the 2051 one) as the window start for
  the next run, which would have made every later run fetch nothing. I renamed that state file
  to `state_tokyo.poisoned-2051-first-run.json` (kept, not deleted).

**Fixes made to the script** (tested against a fake API, no network): readings dated more than 10
minutes after the run starts are excluded and counted; paging stops at the first page that
contains one; the saved window start only uses real readings; a saved window start in the future
is ignored with a warning; the default page cap is now 30 and there is a 10-minute time limit.
Test scratch folders named `_selftest*` in `aggregator/output/` can be deleted.

## Third run: verification of the fixed script (worked)

Defaults (Tokyo box, last 1 hour), window start 05:01:47Z. **COMPLETE in 16.2 s, 7 pages,
0 failed.** Safecast returned 700 rows. 91 were dated 2026-12-24 (future) and were excluded, and
paging stopped there. **609 real readings** were saved as raw (about 600 an hour, matching the
early estimate). **0 were inside the Tokyo box.** Saved window start for the next run:
06:02:00Z.

## Japan clip from the saved raw file (no fetching)

`clip_raw.py` cut the same raw file to the Japan box (lat 24 to 46, lon 122 to 146): **127 of the
609 readings**, all cpm, captured 05:02:42Z to 06:01:21Z. The log records
`fetched_from_safecast: false`. Files are in `aggregator/output/japan/realtime/2026-10-16/`.

## Where the 127 Japan readings come from (saved file only, no Safecast calls)

**8 devices, 4 sites, 2 volunteer accounts.** `location_name` was empty on every row. The place
names below are my rough reading of the latitude and longitude (no map service was used), so
check them on a map before they go on a slide.

| Rough place | Lat, lon | Devices | Readings | cpm range | Notes |
|---|---|---|---|---|---|
| Eastern Nara Prefecture, near the Mie border (roughly the Soni / Mitsue villages) | 34.494, 136.181 | 1 (65002) | 47 (37%) | 24 to 52 | A mobile detector: parked (a reading every 5 minutes) until about 05:40, then on a drive with a new position every 5 to 10 seconds (34.483 to 34.504, 136.163 to 136.194). |
| Aizuwakamatsu, Fukushima Prefecture | 37.4947, 139.926 and 37.4932, 139.933 | 3 (101, 100361, 100362) | 36 (28%) | 10 to 52 | Fixed. About 200 km north of Tokyo. |
| Hikone, Shiga Prefecture (east shore of Lake Biwa) | 35.2683, 136.2493 | 2 (100121, 100122) | 22 (17%) | 0 to 20 | Fixed. Device 100121 reported exactly 0 cpm on all 11 readings. |
| Satsumasendai area, Kagoshima Prefecture | 31.8332, 130.3019 | 2 (100221, 100222) | 22 (17%) | 11 to 31 | Fixed. |

What this shows:

- **Nothing is in or near Tokyo.** The closest site is Aizuwakamatsu.
- **Three of the four sites are fixed.** Every reading has identical coordinates, devices come
  in pairs at one site, and each device reports about 11 to 12 times an hour (roughly every
  5 minutes). The Nara/Mie device is a mobile detector (parked, then driving).
- **Devices at the same site read differently** (at Aizuwakamatsu, device 100362 had a median of
  13 cpm and 100361 a median of 36.5 cpm). cpm is a raw detector count, so do not compare it
  between devices.
- **This is one hour of data.** It does not show whether these sites report all day.
- Readings per 10 minutes of the hour: 9, 16, 16, 15, 47, 21, 3. The 47 is the Nara/Mie device.

Demo options: show the four sites as "live sites in Japan", or pick one. Aizuwakamatsu has the
most devices at one fixed site (3) with steady readings.

## Demo layer and city (decisions for tomorrow)

- **What "live in Japan" means right now.** In the hour we captured, the live Japan readings came
  from **4 sites and 8 devices**. Three of the sites are fixed stations (identical coordinates on
  every reading). The fourth (near the Nara/Mie border, device 65002) is **not** fixed: it sat
  at 34.482657, 136.163205 with a reading every 5 minutes until about 05:40, then moved along a
  path with a new position every 5 to 10 seconds, which is a drive. So the **live layer is
  station pins** (3 fixed sites, 7 devices), plus one mobile track. Area comparisons ("how does this place compare with others") need
  **historical or drive data**, not this live feed.
- **Suggested demo city: Aizuwakamatsu, Fukushima Prefecture** (3 devices at one fixed site,
  steady readings). Tim has not agreed yet; it is ask 8 in `proposed-contract-task.md`.
- **Do not compare cpm between devices.** cpm is a raw detector count, and two devices at the
  same site read differently (13 versus 36.5 median at Aizuwakamatsu).
- **One Hikone device (100121) read exactly 0 cpm on all 11 readings in the hour we saw**, which
  looks faulty or like an unused channel. That is not confirmed, and we only saw one hour, so
  "always reads 0" is not yet shown.

## Tests (a), (b), (c): planned, then run on 2026-10-16 (results in the next section)

Run one at a time, one Safecast call each, results saved in `aggregator/output/`.

- **(a) A one-day slice with `captured_after` plus `captured_before`.** Does the upper limit work,
  and how many pages does a day take? Worldwide, `unit=cpm`, 100 per page, with a small page cap.
- **(b) The Aizuwakamatsu devices (101, 100361, 100362) by `device_id`, with `captured_after` = 7
  days ago.** Do they report steadily? `device_id` plus a time filter is untested, and a
  location filter plus a time filter timed out every time, so watch for the same failure.
- **(c) One small test of the `since` filter.** My research agent's reading of the upstream code
  was that `since` filters on `updated_at` (when a row was last changed on Safecast), not on
  `captured_at`. That is unconfirmed. If true, it would catch recently uploaded drives, and might
  also return old rows that were edited.

## Results of tests (a), (b), (c) (one Safecast call each; all read-only)

| Test | Request | Result |
|---|---|---|
| **(a) Time slice** | `captured_after` = 24 h ago, `captured_before` = 23 h ago, `unit=cpm`, 100 per page, no location | **HTTP 200 in 1.0 s, 100 rows (full page).** All 100 inside the hour asked for, none outside, **0 future-dated.** Oldest first. All `cpm`, 24 devices worldwide. The 100 rows span 13 minutes (06:38:43 to 06:52:05 on Oct 15), so the hour has more pages. |
| **(b) Device** | `device_id` = 100361 (Aizuwakamatsu), `captured_after` = 7 days ago, `captured_before` = now, `unit=cpm`, 100 per page | **HTTP 200 in 1.3 s, 100 rows (full page)**, all device 100361, all at 37.494708, 139.92604. Range **2026-10-09 06:43:42 to 15:14:13** (oldest first, so only the first ~8.5 h of the week). One reading every 303 s (a single 607 s gap = one missed reading). cpm 31 to 76, median 37. |
| **(c) `since`** | `since` = 1 h ago, `unit=cpm`, 100 per page, no location | **HTTP 200 in 1.3 s, 100 rows (full page).** `captured_at` 05:38:13 to 05:46:48 on Oct 16, against a `since` of 05:39:15: **no old dates**, 3 rows captured up to about a minute before the cutoff. 0 future-dated. **Not sorted** by `captured_at` or `id`. 26 devices. No `updated_at` in the rows. |

Saved files: `test_a_slice_24h_to_23h_20261016T063835Z.json`, `test_b_device100361_7days_20261016T063858Z.json`,
`test_c_since_1h_20261016T063915Z.json` (all in `aggregator/output/`, gitignored).

What this means:

- **`captured_before` works,** so the hourly job can use a bounded window (`captured_after` plus
  `captured_before` = the run start). That keeps future-dated rows out in the first place. The
  "stop at the first future-dated row" guard in the script can stay as a backup.
- **A device filter plus a time window is fast.** So per-station history is cheap: one fixed
  device at one reading per 5 minutes is about 2,000 readings (roughly 21 pages) per week.
  That is the route to a "this station versus its own past" comparison.
- **Every call that combined a location with a time filter failed; every other combination
  tried (location alone, time alone, time plus `captured_before`, device plus time, `since`
  alone) answered its first page in about 1 to 4 s.** Very deep paging was the exception: pages
  past about 150 slowed to 30+ s in the first run.
- **`since` is still unresolved.** The first page had no old dates, so there is no evidence yet
  that it returns recently uploaded drives. One unsorted page cannot settle it. To settle it we
  would need a known late upload, or more pages.
- **Rough volume:** 100 rows covered 13 minutes in test (a), about 450 an hour worldwide. One
  sample from one hour on one day.

## Aggregator change: a bounded window (`captured_before`)

After test (a), the aggregator now asks for `captured_after` (window start) **and**
`captured_before` (the moment the run starts). The future-date check stays as a **backup guard**:
if the API ever returned rows dated more than 10 minutes ahead, they are excluded, paging stops
there, and the run log says "BACKUP GUARD". The log also records `window_end_utc`.

- **Checked against a fake API (no network), in a temporary folder: 26 of 26 checks passed.**
  They cover: a normal bounded run (both limits sent, no location parameters, stops on the
  short page, 140 rows kept, 47 in the Tokyo box); the backup guard (60 future rows excluded,
  window start still a 2026 time); a second run reusing the saved state (repeats skipped);
  a poisoned 2051 state file (ignored with a warning); and `clip_raw.py` (nothing fetched).
- **A naming quirk was found and fixed:** two runs in the same second used to name the log
  `….log-2.json` next to `…-2.parquet`. The log now takes its name from its Parquet, in both
  `tokyo_aggregator.py` and `clip_raw.py`.
- **Real run with the new window (default Tokyo box, one run, with Suprita's OK): worked.**
  Window `captured_after` 05:57:00Z (saved start minus 5 min) to `captured_before` 06:46:27Z (the run
  start). **COMPLETE in 11.9 s, 5 pages (100, 100, 100, 100, 76), 0 failed.** Safecast returned 476 rows;
  **0 were dated in the future** and the backup guard did not fire. 48 were repeats from the
  earlier run's overlap and were skipped, so **428 new rows** were saved as raw. **0 rows in the
  Tokyo box** (a valid result). Checked locally afterwards: ids unique, all `cpm`, `captured_at`
  06:01:46Z to 06:46:22Z (nothing before the window start or after the run start), and the
  Tokyo Parquet reads back with 0 rows. Rate: 476 rows in about 49.5 minutes, roughly 575 an hour,
  which matches the early estimate.
- **The same 8 devices reported again.** 79 of the 428 new rows are inside the Japan box, from
  devices 101, 65002, 100121, 100122, 100221, 100222, 100361 and 100362. So the Aizuwakamatsu
  devices (101, 100361, 100362) kept reporting in a second window about 45 minutes later.

## Aizuwakamatsu backfill script: built, tested offline, and run once (result in the next section)

`aggregator/backfill_devices.py` pulls the history of devices 101, 100361 and 100362
(`device_id` + `captured_after` + `captured_before` + `unit=cpm`, 100 per page), days as a setting
(default 7, at most 60), a 2 s pause between requests, a 30-page cap per device and a 15-minute
limit for the run. It saves Parquet + CSV + a run log like the aggregator and never sends a
location filter. `--plan` prints the plan and makes no requests.

**The plan (printed by `--plan`, no network):**

| | |
|---|---|
| Devices | 101, 100361, 100362 |
| Window | the last 7 days |
| Expected rows per device | about 2,016 (7 days at one reading per 300 s) |
| Expected rows in total | about 6,048 |
| Requests per device | 21 (the last page is short, which ends the loop); cap 30 |
| **Total requests** | **63** (a device with missing readings needs fewer, so 60 to 63) |
| Rough time | about 218 s (about 1.5 s a request plus the 2 s pauses) |

Assumptions behind those numbers: device 100361 reported every 303 s in test (b); devices 101
and 100362 sent about 12 readings an hour in the Japan hour we saw. The pace for 101 and 100362
over a whole week is **not measured**. Deep pages (offset 2,000) have not been tried with a
device filter, so the later pages might be slower than the 1.3 s seen on page 1 in test (b). The
page cap and the time limit protect against that. For comparison, one hourly aggregator run is
5 to 8 requests, so this is a one-off of about 60.

**Tested offline with a fake API: 33 of 33 checks pass** (`aggregator/test_backfill_devices.py`):
plan mode makes no requests; bad settings are rejected; a normal run makes the right requests
(device filter and both time limits, never a location), pauses between them, drops another
device's row and a future-dated row, finds a planted 6-reading gap, saves Parquet/CSV/log that
agree and never overwrites; a page cap stops each device early while the run continues; a failed
page on one device keeps its earlier rows and the other devices still complete; and the
run's time limit stops the run with partial rows saved. (Its first run of the test caught my own
wrong expectation: a device with a hole needs 20 pages, not 21, so that run made 62 requests.)

## Backfill run: Aizuwakamatsu devices, last 7 days (real run, with Suprita's OK)

Run at 2026-10-16 06:58:12Z. Window `captured_after` 2026-10-09T06:58:12Z to `captured_before`
2026-10-16T06:58:12Z. **COMPLETE: 60 requests (plan 63), 139.3 s, 0 failed, no retries.**

| Device | Rows kept | Last page | Median gap | Readings a day | Missing vs expected | Longest gap | cpm min / median / max |
|---|---|---|---|---|---|---|---|
| 101 | 1,985 | 85 rows | 300 s | 283.6 | about 31 (1.5%) | 20 min | 36 / 47 / 60 |
| 100361 | 1,972 | 72 rows | 303 s | 281.7 | about 25 (1.3%) | 30 min | 29 / 38 / 82 |
| 100362 | 1,975 | 75 rows | 303 s | 282.1 | about 22 (1.1%) | 25 min | 9 / 14 / 294 |
| **All** | **5,932** | | | | | | |

- **Close to the plan:** 5,932 rows against about 6,048 expected (98%), and 60 requests against 63.
- **Deep pages were as fast as page 1:** 0.1 to 1.7 s each, page 20 included. The device filter plus
  a bounded window did not slow down with depth, unlike the location-based and unbounded calls.
- **Data checks (done locally afterwards):** ids unique; all `cpm`; no rows from another device;
  none dated in the future; one fixed position per device; pages in time order; partial first and
  last days (Oct 9 starts at 06:58Z, Oct 16 stops at 06:57Z), about 280 readings on each full day.
- **Gaps:** 11 or 12 gaps per device longer than twice the median, each 10 to 30 minutes. **Four
  gaps hit all three devices together** (about Oct 9 10:07Z, Oct 10 09:28Z, Oct 11 14:29Z and
  Oct 14 16:21Z) and several more hit two of them. That points to something shared (the site's
  connection or power, or Safecast's receiving side), but the cause is unknown.
- **Matching one-reading spikes.** Devices 100361 and 100362 (the two at the same site) both
  jumped for exactly one reading, and fell back to normal at the next reading five minutes later,
  at the same five times: Oct 9 12:07Z (76 and 294), Oct 10 22:54Z (69 and 75), Oct 12 09:01Z
  (62 and 61), Oct 15 01:27Z (77 and 75) and Oct 15 04:29Z (82 and 75). Device 100362 also had a
  single 61 on Oct 9 07:03Z with no match. Device 101 showed no spike (its maximum was 60). The
  cause is unknown. cpm is a raw detector count, so these should not be shown as an alert or
  as a radiation level, and a demo should say they are unexplained.
- **A baseline is now possible:** each device's own normal range over a week (100361: 99% of
  readings at or below 46 cpm; 100362: 99% at or below 25 cpm). Compare a device with its own
  past, never with another device's cpm.
- Files: `aggregator/output/aizuwakamatsu/backfill/2026-10-16/20261016T065812Z.parquet`, `.csv`
  and `.log.json` (gitignored).

## Per-device summaries (`summarize_devices.py`): built, tested, run on the 7-day file

Reads saved files only (no requests). For each device and unit: hourly median cpm; daily median,
min, max and count; and the latest reading's **percentile against that device's own earlier
readings**. Every row has `unit`, `window_start` and `window_end`. Devices are never compared with
each other (no cross-device total, average or rank), and units are never mixed. Under the minimum
number of readings, a row is flagged `not_enough_data` and its numbers are left empty: **under 20
readings for a day or a device's history** (`--min-readings`), and **under 6 for an hour**
(`--min-readings-hourly`). I set the hourly limit lower than your 20 on purpose: a device reporting
every 5 minutes gives about 12 readings an hour, so 20 would flag every hour. It is a setting.
Percentile method: 100 x (earlier readings below the latest + half of those equal to it) / earlier
readings, with the latest reading left out of its own history.

- **Offline test with fake data: 31 of 31 checks pass** (`aggregator/test_summarize_devices.py`):
  hand-checkable medians, min and max; a day of 10 readings flagged with empty numbers; percentiles
  of 100.0, 50.0, 0.0 and 50.0 for known cases; a device with 11 earlier readings gets no percentile;
  a second unit is kept separate; changing one device's values 1,000-fold changes nothing for any
  other device; overlapping input files are deduplicated by id; nothing is overwritten; no network.
  (Its first run caught two naming bugs in my own script and one bug in my test, all fixed.)
- **Run on the existing 7-day file only** (5,932 rows, none removed as repeats), output in
  `aggregator/output/aizuwakamatsu/summary/2026-10-16/20261016T072903Z.*`:

| Device | Hours | Days | Daily median range over the week | Latest reading | Percentile against its own 1,970+ earlier readings |
|---|---|---|---|---|---|
| 101 | 168, none flagged | 8, none flagged | 46 to 50 cpm | 43 cpm at 06:57Z | 9.7 |
| 100361 | 169, 1 flagged | 8, none flagged | 37 to 39 cpm | 44 cpm at 06:56Z | 96.9 |
| 100362 | 169, 1 flagged | 8, none flagged | 13 to 14 cpm (it was 14 on all but the last day, 13) | 12 cpm at 06:56Z | 17.2 |

  Each row is that device against itself only; the rows are not to be read against each other.
  The one flagged hour on two devices is the partial first hour of Oct 9 (06:00Z, a single reading).
  Device 101's daily median went from 50 (Oct 10) to 46 (Oct 16), which looked like a drift, but
  the 30-day summary below shows it is ordinary day-to-day variation (46 to 50 all month). A percentile of 96.9 means the latest reading is high for that device's own week
  (its week ran 29 to 82 cpm with a median of 38); it is not an alert.

## 30-day backfill run and 30-day summaries (real run, with Suprita's OK)

Run at 2026-10-16 07:10:12Z with `--days 30 --max-pages 90 --max-minutes 25` (the default caps would
have stopped each device at about 10.5 days). Window `captured_after` 2026-09-16T07:10:12Z to
`captured_before` 2026-10-16T07:10:12Z.

**COMPLETE in 1,238.7 s (20.6 min), 256 requests (plan 261), 25,504 rows (98.4% of about 25,920).**
One request hit an HTTP 502, was retried once after 5 s and succeeded; no page failed.

| Device | Rows kept | First reading | Median gap | Gaps over 2x median |
|---|---|---|---|---|
| 101 | 8,553 | 2026-09-16 07:10Z | 300 s | 36 |
| 100361 | 8,475 | 2026-09-16 07:12Z | 303 s | 40 |
| 100362 | 8,476 | 2026-09-16 07:12Z | 303 s | 36 |

- **All three devices have the full 30 days**, so none started reporting later than Sept 16.
- **It took twice my estimate (about 10 min), and the slowdown was not simply page depth.** Median
  page time was 0.7 s (fastest 0.1 s, slowest 44.2 s). Devices 101 and 100361 stayed fast at every
  depth (mean 0.4 to 1.7 s). The 28 slow pages (over 5 s) were all device 100362's, mostly pages 41
  to 60 (mean 22 s, up to 44 s), and device 100362 was fetched last. That looks like a temporary
  server slowdown during the end of the run. It is not proven, because the device and the time of
  day are mixed up in this run. The hourly job only fetches a few shallow pages, so it should not
  meet this.
- **The 30-day file agrees exactly with the 7-day file taken 12 minutes earlier.** All 5,932
  earlier ids are present with identical values, capture times and device ids (0 differences), and
  no older row appeared inside the old window; 6 new rows were captured after the 7-day run began.
  That is a short check, but for these fixed stations nothing changed after the fact.
- Files: `aggregator/output/aizuwakamatsu/backfill/2026-10-16/20261016T071012Z.*` (gitignored).

**Summaries on the 30-day file** (`.../summary/2026-10-16/20261016T073152Z.*`). Each device is
against itself only; the rows are not to be read against each other.

| Device | Days | Daily median over the month | Latest reading | Percentile against its own 8,400+ earlier readings |
|---|---|---|---|---|
| 101 | 31, none flagged | 46 to 50 cpm | 39 cpm at 07:07Z | 0.5 |
| 100361 | 31, none flagged | 37 to 43 cpm (Sept 28 was the high day, 43) | 36 cpm at 07:07Z | 21.2 |
| 100362 | 31, none flagged | 13 to 15 cpm (Sept 28 was 15) | 13 cpm at 07:07Z | 35.9 |

- One hour per device is flagged `not_enough_data`: the partial first hour (a single reading).
- Device 101's latest reading is at the 0.5th percentile of its own month: 39 cpm is at the low end
  of its usual 36 to 60 range (month median 48). It is not a drift (its daily medians are flat) and
  not an alert; it just shows that a percentile against one's own history moves around within the
  normal range.
- Both Pointcast devices at the site (100361 and 100362) had their highest daily median on the
  same day, Sept 28. Cause unknown. The month's largest single readings were 115 cpm (100361) and
  294 cpm (100362, Oct 9, the matching-spike event from the 7-day run).

## Demo JSON export (`export_summary_json.py`): built, tested offline, run on the 30-day file

Decisions made by Suprita: overwrite **one** small pointer `latest.json` while keeping every
timestamped copy; use a hand-written `sites.json` with "(approx.)" names; embed the JSON in the demo
HTML (no bucket or Connect needed for the demo).

- **What it writes** (`aggregator/output/aizuwakamatsu/export/`): per device a card (newest reading
  and its percentile against that device's own last 7 and 30 days) and chart data (168 hourly
  points for 7 days with every hour present, gaps as null; 30 daily points with median, min, max and
  count), plus one combined `embed.json`, a paste-ready `embed-script-tag.html`, and a run log.
  Strict JSON (no NaN); every block has a unit and a time window; no field spans devices.
- **Offline test with fake data: 54 of 54 checks pass** (`aggregator/test_export_summary_json.py`).
  They include hand-calculated percentiles for two windows, a 30-day step change (the 7-day and 30-day
  percentiles differ as they should), a missing hour (n = 0, null, not a zero), a day with 10 readings
  (null), the unreliable sparse device, a moving device, an unnamed device, a second unit left out,
  that scaling one device 1,000-fold changes nothing for the others, that **the pointer is the only
  file ever overwritten** (every earlier file is byte-identical after a second run), and that bad
  settings, a missing sites file, a name without "(approx.)" and a device in two sites are rejected.
- **A bug the real run caught, which my tests had missed:** the first real export rounded latitude
  and longitude to 3 decimals (37.494708 became 37.495, about 100 m off). Fixed (6 decimals) and a
  precision check added. The first export set (`20261016T134028Z.*`) is still on disk with the
  rounded positions and is **superseded** by `20261016T134300Z.*`; nothing generated was deleted.
- **Result on the 30-day file** (25,504 rows, saved files only, no requests): 3 devices, files of
  about 17.6 KB each per device, 5 KB cards, 56 KB embed. Percentiles against each device's own
  past: device 101 latest 39 cpm, 0.7 (7 days) and 0.5 (30 days); device 100361 latest 36 cpm, 23.1
  and 21.2; device 100362 latest 13 cpm, 35.6 and 35.9. The two windows agree closely because the
  devices are steady. Hourly: 168 points per device, 167 reliable, the last (partial) hour has 2
  readings and is not reliable. Daily: 30 points, all 30 reliable, the last is partial. No empty
  hours in the last 7 days.
- **For the demo:** paste `*.embed-script-tag.html` into the prototype and use the loader in
  `docs/suprita/demo-loader-snippet.md` (not yet run in the prototype).

## Prototype copy with a Stations page: `docs/suprita/_demo/prototype-aizuwakamatsu-oct16.html`

A **copy** of the Oct 9 prototype (`C:\Users\User\Downloads\final-update-9th-october.html`), with
the snippet doc applied to the copy only. **The original is untouched: its SHA-256 was
`2e4c2f63…a463d` before, after the copy, and after every patch.** All edits to the copy were made with
a patch script kept in a temp folder (not in the repo) that stops unless each replacement matches
exactly the expected number of times.

- **What changed in the copy:**
  - a new first tab **Stations**, the landing page once the guide ends (the older Explore Map,
    Insights and CSV pages are unchanged and still use the older Tokyo/Fukushima sample)
  - the saved export embedded as `<script type="application/json" id="data-summary">` (from export
    `20261016T134300Z`, after the three existing data blocks)
  - the loader and renderer: three cards (devices 101, 100361, 100362), each with the newest reading,
    the percentile against that device's own last 7 days and last 30 days (side by side), an hourly chart
    (7 days) and a daily median-and-range chart (30 days), each on its own scale
  - the header title, the top-bar data chip and the notice bar follow the page; a Stations step in the
    guide (now 14 steps); the page title; the two wording fixes that label converted µSv/h as derived
- **Your design rules, checked:**
  - unit and time window on every number: the unit and window are on each card, percentile row, tag, chart
    axis and caption
  - "Not enough data here" whenever a value is not reliable: tested with deliberately weakened data
    (a history with 5 readings shows "Only 5 earlier readings… no number is shown", ten unreliable hours
    draw as gaps, an all-unreliable daily chart shows "Not enough data here: no day…")
  - **no red or green**: the new CSS and JavaScript use no colour values at all, only the page's own
    tokens; checked by scan and by eye in light and dark
  - **no safe/unsafe wording**: none in the new text (scan of the new pieces: zero hits). The copy still
    has 7 occurrences of the word "safety" that are **in your original** ("A comparison, not a safety
    rating", "Measurement summary, not a safety assessment"). They are negations and I did not change
    them; say the word and I will reword them in the copy
  - devices are never compared: each card says so, and the two devices at site A carry a note that their
    counts are not comparable
- **Tested** in headless Edge (a real browser) on a temporary test copy, with the network blocked except the
  Leaflet library so the page could not call Safecast: the Stations page renders 3 cards and 6 charts with
  **no JavaScript errors**; Map, Insights and CSV pages still work and the data chip returns to the
  older sample's text when you leave Stations; the guide's step 2 is the Stations step and finishing it
  lands on Stations; light, dark and colour-safe modes all run without errors.
- **Not tested:** a normal online browser (the map page's own live call to Safecast and the map tile
  servers, as in your original), narrow or phone-width screens, keyboard-only use and screen readers,
  printing, and browsers other than Edge. The colour-safe mode was checked by running it, not by eye.
- **Rough edge left:** the daily chart caption's window ends
  at the end of the last UTC day (2026-10-17 00:00Z), with an open circle marking the day still in
  progress. Opening the file online makes the map page call the live Safecast API and the tile servers,
  exactly as your original does; the Stations page itself uses only the embedded data.
- **Wording audit and the last guide step (Oct 16, on Suprita's request).** Suprita decided that the
  "not a safety rating" disclaimers are deliberate and stay. Audit of the copy, whole words only:
  "safety" appears 7 times (lines 573, 955, 1204, 1313, 1316, 1358, 1450), every one a negation
  ("A comparison, not a safety rating", "not a safety assessment", "no area-wide, trend or safety
  claims" in a code comment, "not … safety ratings"); "safe" appears only in the colour-mode name
  "Colour-safe"; "risk" only in "is not a risk classification". **Nothing implied safe or unsafe, so no
  wording was changed.** The last guide step used to say "Now choose any area … Pick any area from this
  list" although finishing lands on Stations. It now reads "That is the tour … Press Finish to go to the
  Stations tab. This list picks an area on Explore Map, for the older map sample …". Tested end to end in
  headless Edge: step 14 of 14 shows the new text, Finish ends the guide and lands on Stations, no errors.
- **To refresh the Stations data later:** re-run `export_summary_json.py` and replace the content of the
  `data-summary` block with the newest `*.embed-script-tag.html`.

## Cornell Safecast Aggregator API: `aggregator/api/` (built, tested, run locally, NOT deployed)

Python with FastAPI. Version 1 serves the saved export files **bundled inside the folder**
(`data/latest.json` plus the three device chart files, snapshot generated 2026-10-16T13:43:00Z). **No
credentials, no database, no bucket, no network.** Read-only: GET only.

- **Endpoints:** `GET /health` (status, version, `data_generated_at`, newest reading time,
  `snapshot_age_hours` and `newest_reading_age_hours`, device count); `GET /sites` (approximate place names and each device's position); `GET /latest` (per device:
  the newest reading and its percentile against that device's own last 7 and last 30 days);
  `GET /devices/{id}/hourly` (168 points) and `/daily` (30 points). `GET /` redirects to `/docs`.
- **Rules built in and tested:** every value sits in a block with its unit (always cpm) and time window;
  devices are never compared (one-device views, independent cards in `device_id` order, no key that ranks or
  totals, and scaling one device 1,000-fold changes nothing for the others); "not enough data" passes through
  as `is_reliable: false` with null numbers; place names must say "(approx.)" or the API refuses to serve;
  CORS is open (`*`, no credentials, preflight for GET only) so the HTML prototype can call it, or limited with
  `API_CORS_ORIGINS`.
- **Tests: 76 of 76 checks pass** (`aggregator/api/test_api.py`, no network): the real bundled data endpoint
  by endpoint; the numbers equal the data files exactly; CORS (including a page opened from a file); POST,
  PUT, PATCH and DELETE refused (405); exactly the five documented routes; nine kinds of broken data folder
  (missing file, name without approx., a `chart_file` leaving the folder, NaN, unit mismatch, duplicate device,
  wrong schema version, window with no end) each answer 503 with the reason; a scan that no source file mentions
  a credential or imports a network client; and `sync_data.py` (never overwrites a timestamped file; the pointer
  is the only overwrite). One harmless Starlette deprecation warning about `httpx` appears.
- **Run locally for real:** started with `uvicorn` on `127.0.0.1:8010` only (confirmed listening on loopback,
  not on the network). Called with curl: `/health` 200, `/sites`, `/latest`, hourly (168 points) and daily
  (30 points); the numbers match the earlier export (for example device 100361: latest 36 cpm, percentile 23.1
  over 7 days and 21.2 over 30 days); CORS headers present for `http://localhost:5173` and for a null origin;
  unknown device 404, `abc` 422, POST 405, `/docs` 200, `/` redirects to `/docs`.
- **Packages installed (with Suprita's OK) into `aggregator/.venv`:** fastapi 0.143.3, uvicorn 0.54.0,
  starlette 1.8.0, pydantic 2.14.1 and their dependencies, plus httpx 0.28.1 for the tests; pinned with `==`
  in `requirements.txt` and `requirements-dev.txt`; `.python-version` is 3.12.
- **Local address:** http://127.0.0.1:8010/docs
- **Not done:** no deployment (that needs a human to create the Connect item, a manifest made on a developer
  machine, and the gates in `docs/suprita/posit-connect-plan.md`); the prototype page does not call the API yet;
  the bundled data is a snapshot, refreshed by running `export_summary_json.py` then `api/sync_data.py` and
  restarting.

## Upload: the Japan CSV is in the bucket (verified)

With Suprita's OK, the Japan CSV from the verification run was uploaded through the research-mcp
broker (`safecast_storage_put`, builder token, one write) to bucket `safecast` at
`japan/realtime/2026-10-16/20261016T060147Z.csv`. No Safecast calls were made for this.

- **Checked with a fresh signed URL** (reader token, 2-minute life): HTTP 200, 19,983 bytes,
  **127 data rows plus the header**, and a SHA-256 hash identical to the local file.
- **Line endings differ on purpose:** the local file uses Windows line endings, the uploaded copy
  uses plain ones. The hashes match once the local one is normalized.
- The bucket cannot be listed with the reader token, so I could not check that the name was
  unused beforehand; it carries a unique run timestamp.
- Only the Japan CSV was uploaded. The Tokyo CSV (0 rows) and the raw file were not.

## Housekeeping

- A verification copy of the uploaded file was saved as
  `aggregator/output/_uploadcheck_20261016T060147Z.csv` (gitignored). It can be deleted.

- During the run I briefly saved one error response to a temp file in the repo's top
  folder, outside the allowed folders. I deleted it right away. `git status` afterwards
  showed only new files under `docs/suprita/` and `aggregator/`.

## Prototype: Stations tab reads from the API (Oct 16)

In `docs/suprita/_demo/prototype-aizuwakamatsu-oct16.html` (the copy; the Downloads original is untouched):

- On load the Stations tab asks the API at `http://127.0.0.1:8010` (`/health`, `/latest`, then each device's `/hourly` and `/daily`). Another address can be tried with `?api=<url>` on the page address.
- It is all or nothing: if any call fails, times out (5 s), returns the wrong shape, or the snapshot time differs between calls, the page uses the snapshot embedded in the file instead.
- A bar on the Stations page and the top-right chip say **"Live from API"** or **"Embedded snapshot"** (or "Checking the API…"), and show the newest reading's age: `newest_reading_age_hours` from `/health` when the API is the source, and the same figure worked out in the browser when it is not. The bar says the API serves a saved snapshot, not a live feed. When on the fallback, it shows why and a "Try the API again" button.
- Tested in headless Edge: API running (Live from API, 3 cards, 6 charts, 7.8 h); nothing listening (Embedded, retry button shown); HTTP 404 path; a fake server answering with the wrong shape; retry after the API became reachable (switches to Live from API); Map, Insights, CSV and the guide still load with no JS errors.
- Note: the API must be started by hand (`uvicorn app:app --app-dir aggregator/api --host 127.0.0.1 --port 8010`); on a different computer the fallback shows.

## Connect TLS error on `rsconnect add` (Oct 16)

**Symptom:** `rsconnect add --server https://connect.systems-apps.com` fails with `[SSL: CERTIFICATE_VERIFY_FAILED] certificate has expired`, while the browser is fine. VPN off, certifi 2026.7.22.

**Diagnosis (no API key used, no verification disabled; the chain was only read):**
- System clock: correct (Windows time matched Google's server `Date` header to the second, UTC 2026-10-16 15:14).
- The server sends 4 certificates, none expired, and the same chain on 5 of 5 connections:
  1. `connect.systems-apps.com`, Let's Encrypt `YE2`, Sep 27 to Dec 26, 2026
  2. `YE2`, issued by `Root YE`, Sep 3, 2025 to Sep 2, 2028
  3. `Root YE`, issued by `ISRG Root X2`, May 13, 2026 to Sep 2, 2032
  4. `ISRG Root X2` (cross-signed by `ISRG Root X1`), May 13, 2026 to Sep 2, 2032
- `openssl` verifies the chain against certifi's list (OK), and Python `requests` and `ssl` with certifi connect (HTTP 200).
- The same Python `ssl.create_default_context()` using the Windows store fails with "certificate has expired". The Windows store holds 273 roots, including an `ISRG Root X2` that expired on Sep 15, 2025 (certifi's copy runs to 2040) and an old `DST Root CA X3` (expired 2021). rsconnect uses that default context, so it trusts the stale copy.
- No env override (`SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`, proxies) is set.

**Cause:** a stale root in this Windows machine's trust store, not an expired server certificate or an expired intermediate.

**Safe fix:** `--cacert` with certifi's bundle (checking stays ON). Tested with a dummy key: TLS passed and Connect answered "Invalid API key", nothing was saved. The command is in the reply and goes in your own PowerShell; the key still goes through the hidden prompt.

**Does Tim's admin need to act?** Not for this. Optional: stop sending the cross-signed `ISRG Root X2` in the chain so Windows machines with the same stale root (teammates, CI runners) are not caught. Logged as a BLOCKER in `update-for-tim-oct16.md` (only for Windows deploys without the fix).

**Update (Oct 16, later): resolved.** The cause was my laptop's stale Windows root certificate (an expired `ISRG Root X2` in the Windows store). Fixed by `rsconnect add --cacert <certifi cacert.pem>` with checking on; the server is registered under the nickname `safecast-connect` (the key stays in rsconnect's own profile file, never in the repo or chat). Open item, optional: Tim's admin could stop sending the cross-signed `ISRG Root X2` in the chain so other Windows deployers (teammates, CI) do not hit it. The bullet in `update-for-tim-oct16.md` is now marked resolved.

## Preparing the API's Connect deploy (Oct 16)

- Server (read-only `rsconnect details`): Posit Connect 2026.01.0, **Python 3.12.4 is the only version installed**. The manifest requires `~=3.12.0`, so 3.12.4 satisfies it (laptop has 3.12.10; Connect uses its own 3.12.4 and installs the pinned packages).
- `aggregator/api/manifest.json` generated locally (appmode `python-fastapi`, entrypoint `app:app`) from a clean staging copy so only 9 files are listed: `app.py`, `models.py`, `store.py`, `requirements.txt`, `.python-version`, `data/latest.json`, and the three `data/2026-10-16/*.device-*.json`. Left out: tests, dev requirements, `sync_data.py`, README, caches, `.venv`, any `.env`. All 9 checksums verified; `posit-dlc/scripts/check-manifest.sh` passes. Fingerprint: locale `English_India.1252`, pip 25.0.1 (a Windows laptop; fine for a hand deploy from this one machine, never regenerate in CI).
- Never use the GUIDs in `connect-target.yaml`: they are Tim's safecast items. This item is new, titled `safecast-aggregator-api-suprita`, created by Suprita's own command (no `--app-id`).
- New Connect content starts restricted to its owner; "logged-in users only" is set in the Connect UI (Access panel), since `rsconnect deploy` has no access flag.
- Gates: GATE 1 (human reads the code) and GATE 2 (human confirms the target) pending; GATE 3 (keep or delete) after verification.

## Scheduled job v1: `aggregator/job/` (Oct 16)

- **Format:** Jupyter notebook (`jupyter-static`), not Quarto. Server check (read-only `rsconnect details`): Connect 2026.01.0 with Python 3.12.4. Whether Quarto is installed could not be checked without calling the API with the key, which I do not use; a notebook avoids needing it. **Unverified until the first deploy:** that Connect can render a Jupyter notebook (it needs Jupyter on the server). If the deploy fails on that, the fix is a server-side question for Tim.
- **What it does:** last 75 minutes, worldwide, time filter only, 2 s pauses, 30-page / 10-minute caps, retries 5/15/45 s; excludes future-dated rows; dedupes by id; clips to the Japan box (lat 24 to 46, lon 122 to 146); counts per device. Stateless: no state file, no files, no credentials, no bucket.
- **Tests:** `test_collect.py` (19 offline checks, all pass). One real run: 7 to 8 pages, 699 to 700 rows in about 17 s, 0 future-dated, 118 rows in the box from 8 devices. The notebook executed and rendered to HTML locally (outside the repo); the committed notebook has no outputs.
- **Packages:** a separate venv `aggregator/job/.venv` (gitignored, created with Suprita's OK) holds `requests` + `nbconvert`, `ipykernel`, `nbformat`; `requirements.txt` is its exact freeze (53 pins, no Windows-only package except pure-Python `colorama`).
- **Manifest:** `aggregator/job/manifest.json` lists `safecast_job.ipynb`, `collect.py`, `requirements.txt` (checksums verified, `check-manifest.sh` passes).

## Prototype on Connect as a static item (Oct 16)

- `docs/suprita/_demo/prototype-aizuwakamatsu-oct16.html` (the copy) now picks its API address in order: `?api=<url>` if given; when served from `connect.systems-apps.com`, the API item on the same server (`/content/<API item GUID>`, same origin so the visitor's Connect login is sent) and then the local API; elsewhere the local API (`http://127.0.0.1:8010`). If none gives usable data, the embedded snapshot is shown, and the bar says so and lists the addresses tried. A reply that is a login page instead of data is reported as "not data (not logged in to Connect?)".
- Tested in headless Edge from a file: local API up (Live from API, 3 cards, 6 charts, no JS errors), API unreachable (Embedded snapshot, retry button), and the Map, Insights and CSV tabs still load. **Not tested:** the page served from the real Connect host (a fake-host test was skipped on purpose).
- `docs/suprita/_demo/connect-static/` holds an identical copy named `index.html` plus a `manifest.json` (`static`, `primary_html: index.html`, one file, checksum verified; no secrets). rsconnect 1.31.1 has no `write-manifest html`, so the manifest was made with rsconnect's own `make_html_manifest` helper. If the prototype changes, copy it over `index.html` and rewrite the checksum.
- The API item is logged-in only, so a logged-out visitor sees the snapshot; the page itself is a new item to keep logged-in only too.
