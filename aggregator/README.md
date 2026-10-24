# Safecast recent-readings aggregator (version 1)

> **Prototype. Not ratified.** This is Suprita's own folder. Nothing here is an official
> CONTRACT task or part of the ratified design. The proposal for Tim, Kelan and Cici is in
> [`docs/suprita/proposed-contract-task.md`](../docs/suprita/proposed-contract-task.md).

**Data credit: all readings come from [Safecast](https://safecast.org), published under
CC0 1.0 (public domain). Data from Safecast (CC0), https://safecast.org.** Safecast does not
endorse this student project. Any file produced here that holds readings is a copy of Safecast
data, cleaned and clipped. It is not a derived or converted value.

## What it does, in plain language

Safecast volunteers upload radiation readings all day. Each run of this script:

1. **Asks Safecast for recent readings, worldwide**, a hundred at a time ("pages"), keeping only
   `cpm` readings. (cpm = counts per minute, the raw click count of a Geiger counter. It is a
   detector count, not a dose.)
2. **Saves every new reading as raw data**, exactly as received, never edited.
3. **Removes repeats.** Each reading has a Safecast `id`; the script keeps one copy of each id,
   including across runs.
4. **Cuts out a box** (a "bounding box": a minimum and maximum latitude and longitude). The
   default box is Tokyo.
5. **Saves the box's readings** as a Parquet file and a CSV file, and writes a run log with
   the real counts.

It does not touch the database, any bucket, or the Safecast API beyond read-only `GET`
requests. It writes only inside `aggregator/output/`.

Why it fetches worldwide instead of asking for "Tokyo only": in testing, every request that
combined a location filter with a time filter timed out (HTTP 500 or 504 after 41 to 60
seconds), while each filter alone answered in seconds. See
[`docs/suprita/session-notes-oct15.md`](../docs/suprita/session-notes-oct15.md).

**The time window has an upper limit.** Some old uploads from devices with wrong clocks are
dated anywhere from December 2026 to the year 2051. Safecast returns results oldest first, so
these come after every real recent reading, and a time filter with no upper limit would page
through thousands of them. So the script asks for readings captured between the window start
and the moment the run starts (`captured_after` and `captured_before`). A test on 2026-10-16
showed that a 1-hour slice asked for this way returned only rows inside the hour, with none
dated in the future.

**Backup check.** If the API ever ignored the upper limit, the script still keeps only
readings up to 10 minutes after the run starts, stops paging at the first page that contains a
later-dated reading, and counts what it skipped in the run log (the log says "BACKUP GUARD").

## Setup (once)

You need Python 3.11 or newer. From the repository root, in PowerShell:

```powershell
python -m venv aggregator\.venv
aggregator\.venv\Scripts\python -m pip install -r aggregator\requirements.txt
```

The first line makes a private "virtual environment" (a folder holding this project's packages
so your system Python stays untouched). The second downloads three packages: `requests`
(talks to the API), `pandas` (tables) and `pyarrow` (writes Parquet).

## Run it

Defaults: the Tokyo box, the last 1 hour.

```powershell
aggregator\.venv\Scripts\python aggregator\tokyo_aggregator.py
```

All of Japan, for a demo (lat 24 to 46, lon 122 to 146):

```powershell
aggregator\.venv\Scripts\python aggregator\tokyo_aggregator.py --region japan --ignore-state
```

Any box and window you like:

```powershell
aggregator\.venv\Scripts\python aggregator\tokyo_aggregator.py --lat-min 34 --lat-max 36 --lon-min 135 --lon-max 140 --window-hours 3 --ignore-state
```

| Setting | Flag | `.env` name | Default |
|---|---|---|---|
| Output folder / preset box (`tokyo`, `japan`) | `--region` | `AGG_REGION` | `tokyo` |
| Box edges | `--lat-min --lat-max --lon-min --lon-max` | `AGG_LAT_MIN` ... | Tokyo: 35.53 to 35.82, 139.56 to 139.92 |
| Hours to look back (first run) | `--window-hours` | `AGG_WINDOW_HOURS` | 1 |
| Ignore the saved window start | `--ignore-state` | | off |
| Page cap per run | `--max-pages` | `AGG_MAX_PAGES` | 30 |
| Time limit per run (minutes) | `--max-minutes` | `AGG_MAX_MINUTES` | 10 |
| Longest allowed lookback | | `AGG_MAX_LOOKBACK_HOURS` | 24 |

Copy `.env.example` to `.env` to change defaults. No keys or passwords are needed.

**The saved window start.** After a complete run, the script remembers the newest reading time
in `output/state_<region>.json`. The next run starts 5 minutes before that, so nothing is missed
at the edge, and skips ids it already saved. Each region keeps its own memory. Use
`--ignore-state` to look back the full `--window-hours` instead (use it when switching to a
bigger box for a demo). If a page fails, the saved start is not moved unless the pages so far
were in time order, so the next run picks the gap up.

## Clip a saved file to another box (no fetching)

`clip_raw.py` reads a raw file that the aggregator already saved and cuts out a different box.
It makes **no requests to Safecast or anywhere else**, so you can make a Japan file from a Tokyo
run without asking Safecast again:

```powershell
aggregator\.venv\Scripts\python aggregator\clip_raw.py --raw aggregator\output\raw\2026-10-16\<run>.parquet --region japan
```

- `--region` is the output folder name. `tokyo` and `japan` have preset boxes; for anything else
  give all four of `--lat-min --lat-max --lon-min --lon-max`.
- It applies the same rules as the aggregator (real coordinates, inside the box, `cpm` only).
- It writes `<region>/realtime/<date>/<run>.parquet`, `.csv` and `.log.json` under `output/`,
  never overwrites an existing file, and the log says `fetched_from_safecast: false` and names
  the raw file it came from.

## Backfill a few devices' recent history (`backfill_devices.py`)

For station-style questions ("how has this fixed device been reading this week?"), this script
pulls the history of specific devices. Default: the three fixed Aizuwakamatsu devices (101,
100361, 100362) over the last 7 days. For each device it asks Safecast for that `device_id`
between `captured_after` (run start minus the number of days) and `captured_before` (the run
start), 100 rows at a time, with a pause between requests. It never sends a location filter
(a location plus a time filter timed out every time in testing).

**Look at the plan first. This makes no requests:**

```powershell
aggregator\.venv\Scripts\python aggregator\backfill_devices.py --plan
```

Then, only when you are ready (it sends about 60 read-only requests):

```powershell
aggregator\.venv\Scripts\python aggregator\backfill_devices.py
```

| Setting | Flag | `.env` name | Default |
|---|---|---|---|
| Device ids | `--devices 101,100361,100362` | `AGG_BACKFILL_DEVICES` | 101,100361,100362 |
| Days back | `--days` | `AGG_BACKFILL_DAYS` | 7 (at most 60) |
| Output folder | `--region` | `AGG_BACKFILL_REGION` | `aizuwakamatsu` |
| Page cap per device | `--max-pages` | `AGG_BACKFILL_MAX_PAGES` | 30 |
| Time limit for the whole run (minutes) | `--max-minutes` | `AGG_BACKFILL_MAX_MINUTES` | 15 |
| Pause between requests (seconds) | | `AGG_PAUSE_SECONDS` | 2 |
| Reading interval assumed by `--plan` (seconds) | `--assume-interval-seconds` | `AGG_BACKFILL_INTERVAL` | 300 |

It saves `output/<region>/backfill/<date>/<run>.parquet`, `.csv` and `.log.json`, never
overwriting. The log has, for each device: pages, rows kept, first and last capture time, the
median gap between readings, the largest gap, and how many gaps are longer than twice the median
(missing readings). A device that fails part-way keeps what it got, the other devices still run,
and the run reports `INCOMPLETE`. Rows from any other device, and rows dated in the future, are
excluded and counted.

The offline test uses a fake API, makes no requests, and writes only to temporary folders:

```powershell
aggregator\.venv\Scripts\python aggregator\test_backfill_devices.py
```

## Per-device summaries (`summarize_devices.py`)

Reads saved backfill files (it makes **no requests**) and writes, for each device and unit:
an **hourly** median cpm; a **daily** median, min, max and count; and the **latest** reading with
its **percentile against that same device's own earlier readings**.

```powershell
aggregator\.venv\Scripts\python aggregator\summarize_devices.py --input aggregator\output\aizuwakamatsu\backfill\<date>\<run>.parquet
```

Rules built in (and tested):

- **Every value has its unit and its time window** (`unit`, `window_start`, `window_end`; for the
  latest reading, its capture time and the window of the history it is compared with).
- **Devices are never compared with each other.** cpm is a raw detector count, and two devices at
  one site read differently. There is no cross-device total, average or rank. A percentile only
  ever compares a device with its own past.
- **Units are never mixed.** Each unit is summarized separately.
- **"Not enough data" instead of a guess.** A day or a device history with fewer than 20 readings
  (`--min-readings`), or an hour with fewer than 6 (`--min-readings-hourly`), gets
  `not_enough_data = True` and its numbers are left empty. The hourly minimum is lower because a
  device reporting every 5 minutes gives only about 12 readings an hour, so a limit of 20 would flag
  every hour.
- **Percentile method:** 100 x (earlier readings below the latest + half of those equal to it) /
  (number of earlier readings). The latest reading is not part of its own history.
- These are descriptive statistics of raw counts, not a health or safety measure.

Output: `output/<region>/summary/<date>/<run>.hourly|daily|latest.csv` (plus `.parquet`) and a
`<run>.summary.json` log, never overwriting. Offline test (fake data, 31 checks):

```powershell
aggregator\.venv\Scripts\python aggregator\test_summarize_devices.py
```

## JSON export for the demo (`export_summary_json.py`)

Turns saved backfill files into small JSON files a web page can read. Like the summarizer, it
**makes no requests**.

```powershell
aggregator\.venv\Scripts\python aggregator\export_summary_json.py --input aggregator\output\aizuwakamatsu\backfill\<date>\<run>.parquet
```

For each device it writes a **card** (the newest reading and its percentile against that same
device's own last 7 days and last 30 days) and **chart data** (hourly medians for the last 7 days,
with every hour present so a gap shows as a gap; daily median, min, max and count for the last 30
UTC days). Every block carries its unit and its time window; devices are never compared with each
other; only one unit (default cpm) is summarized; below the minimum readings the numbers are `null`
and `is_reliable` is false. Place names come from the hand-written `sites.json` and must say
"(approx.)", because Safecast's `location_name` is empty on these readings.

Files, under `output/<region>/export/`:

| File | What |
|---|---|
| `<date>/<run>.latest.json` | the cards (timestamped copy, kept) |
| `<date>/<run>.device-<id>.json` | chart data for one device (kept) |
| `<date>/<run>.embed.json` | cards and charts in one file (kept) |
| `<date>/<run>.embed-script-tag.html` | the same, as a paste-ready `<script type="application/json" id="data-summary">` block for the demo page (kept) |
| `<date>/<run>.export.json` | the run log (kept) |
| **`latest.json`** | **the one pointer file, overwritten on purpose each run** with the newest cards; its `chart_file` entries name the timestamped device files |

Nothing else is ever overwritten. How to put the data into the prototype page, and the wording
fixes, are in `docs/suprita/demo-loader-snippet.md`. Offline test (fake data, 54 checks):

```powershell
aggregator\.venv\Scripts\python aggregator\test_export_summary_json.py
```

Settings: `--lookbacks 7,30`, `--hourly-days 7`, `--daily-days 30`, `--min-readings 20`,
`--min-readings-hourly 6`, `--unit cpm`, `--sites`, `--region`.

## What you get

```
aggregator/output/
  raw/YYYY-MM-DD/<run>.parquet                     every NEW reading fetched, worldwide
  <region>/realtime/YYYY-MM-DD/<run>.parquet       the readings inside the box
  <region>/realtime/YYYY-MM-DD/<run>.csv           the same rows as text (the file that could be uploaded)
  <region>/realtime/YYYY-MM-DD/<run>.log.json      the run log
  state_<region>.json                              the saved window start
```

Each file name is a UTC timestamp, and existing files are never overwritten. Rows carry the 16
Safecast fields plus `ingested_at` and `source`.

The run log reports pages fetched and failed, rows fetched, repeats removed, rows in the box,
and whether pages came back in time order. A run with **zero rows in the box is a valid
result**, not an error: Tokyo may simply have no new readings in that window.

## Not in version 1

Database tables, uploading to a bucket, hourly scheduling on Posit Connect, the historical
archive, the map. Uploading a file to the `safecast` bucket will happen only after Suprita
approves it, through the research-mcp broker.

## Known limits

- Real volume is modest: a 6-minute test window held 75 real readings (about 12 a minute,
  roughly 750 an hour). That is one sample, not a guarantee. The very first run looked huge
  (169+ pages) only because it was paging through future-dated readings, which are now skipped.
- A catch-up after a long gap is capped at 30 pages or 10 minutes per run. The saved window
  start moves forward only as far as was fetched, so the next run continues from there.
- The order of results (oldest first) was seen in one sample and is checked on every run.
- Readings uploaded late with an old capture time can be missed by an hourly window.
- `captured_before` was tested once (a 1-hour slice) and worked, and is now used. The cap is
  still one sample, so the backup check stays.
