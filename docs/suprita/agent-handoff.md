# Quick Check — handoff for the next agent session

Read this whole file before doing anything. It's the current real state, not
a plan, everything below either exists right now or is explicitly flagged
as not done yet.

## What this is

A prototype, built in Open Design, of a citizen-facing tool that shows how
a place's radiation readings compare to other places right now. Built on
real Safecast data. Explicitly, by direct instruction, **not a health or
safety tool** — no "safe/unsafe" language, no dose advice, ever.

## The live prototype

Open Design, hosted at:
https://od-d1c75e84-55db-4e2f-816b-a096e2cc0934-2gb3erdff-safecast1.vercel.app/

Has: search bar, map, pins colored by percentile (not dose), legend, a
click-for-detail side panel, light/dark toggle. Confirmed working as of
this session.

## The data files — USE THESE THREE ONLY

All in `Desktop\safecast-design\`, each one real data, pulled live from
Safecast's public API (`api.safecast.org/measurements.json`), 1000 readings
per area where available, 16 columns, 10km search radius (auto-dropped to
5km only for the specific area/period where 10km errored on Safecast's end):

- `safecast_sample_2011to2016_1000rows_10km.json`
- `safecast_sample_2016to2021_1000rows_10km.json`
- `safecast_sample_2021to2026_1000rows_10km.json`

Each covers 5 real Japan cities (Tokyo, Fukushima, Sendai, Iwaki, Osaka)
plus one deliberately low-coverage spot near Tottori (500m radius, verified
zero readings every period, used on purpose to test the "not enough data"
state honestly).

**Do not use any other file in that folder.** There are 9 other, older
files from earlier in this process (smaller row counts, fewer columns, a
redundant "2024plus" window). They're kept because of a standing
no-overwrite rule, not because they're current. If the Open Design
prototype is still pointed at an old file, that's a real next step, point
it at the three above instead.

## The columns in those files

```
id, user_id, value, unit, location_name, device_id, original_id,
measurement_import_id, captured_at, height, devicetype_id, sensor_id,
station_id, channel_id, latitude, longitude
```

All 16 fields the live REST API returns. Note: `md5sum`, `surface`,
`radiation`, and the true upload timestamp are NOT available from this API,
only from Safecast's separate bulk export file, a different data source
entirely.

## The data model this is building toward

Three tiers. Full detail in `docs/suprita/03-data-structure.md`:

1. **Raw** — landed exactly as given, untouched
2. **Cleaned**, split into `devices`, `readings`, `device_status` — the
   split matters because real pulls this session returned device
   battery/temperature pings mixed in with actual radiation readings;
   they're filtered apart (`unit = cpm` only kept)
3. **Summarized**, `area_recent_stats` — one row per area/unit/time window:
   `reading_count`, `sensor_count`, `mean_value`, `p50_value`, `min_value`,
   `max_value`, `percentile_rank` (0–100, the citizen-facing number),
   `is_reliable` (false below a minimum count, screen shows "not enough
   data here" instead of a number)

**Deliberately excluded, do not add back:** a `status_label` field
("Normal/Elevated") or any health-explanation text. Cut on direct
instruction from Safecast's stakeholder Azby, via Tim: avoid "safe/unsafe,"
percentile comparisons are fine.

## Hard rules to maintain in any further work

1. No safe/unsafe language, no health advice, no dose explanation, ever.
2. Never mix `cpm` and `µSv/h` in one comparison.
3. Always label the unit and the real time window next to any number.
4. Below the reliability threshold, say "not enough data," never guess.
5. Credit Safecast + CC0 on every screen that shows a measurement.
6. Never overwrite a data file. New version = new filename.
7. This repo's own rules still apply: never push to `main`, never commit
   secrets, nothing gets built outside a CONTRACT.yaml task.

## What's actually done vs. not

| Done | Not done |
|---|---|
| Real data pulled, 3 full 5-year periods, 16 columns | That data loaded into the real Supabase database (still empty, test table only) |
| Working clickable prototype in Open Design | The real database migration (CONTRACT.yaml task T-004) |
| Data structure fully designed and written up | The percentile calculation actually running against stored data |
| Design decision validated against real stakeholder guidance | A trend-over-time feature (citizen case 2, "is it getting better or worse") |
| | A coverage/reliability indicator shown as its own signal, not just buried in a number |
| | The full 268M-row archive decision (paused, waiting on Tim — task T-007) |

## Reference docs, all in `docs/suprita/`

- `01-user-cases.md` — who this is for, citizen vs. technical mode
- `02-pick-focus.md` — why spatial percentile over the other two options
- `03-data-structure.md` — the full schema, including Tim's and Azby's
  feedback folded in directly
- `talking-points.md` — a presentation script
- `presentation-rundown.md` — a fuller written version for building slides
- `_demo/data-architecture.html` — a visual diagram of all of the above,
  also published at: https://claude.ai/artifact/LvacfyouvWbXvySFjpzcef

## Suggested next steps, in order

1. Point the Open Design prototype at the three correct `_10km` files
   above, if it isn't already
2. Add the trend-over-time and coverage-signal features from the "not
   done" table
3. If presenting soon, use `presentation-rundown.md` as the source material
