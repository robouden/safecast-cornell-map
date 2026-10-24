# Data structure for the quick-read comparison tool

Based on SPEC.md section 4 (the three-tier model) and section 5 (ingest
rules). This is a proposal for the tier-3 piece this use case needs. SPEC
section 4 already says row counts, bin sizes, and zoom levels are
deliberately left open until measured against real data (task T-006), so
this fills in that open part for this one use case. It does not change
tiers 1 or 2, which SPEC already defines.

## What this use case actually needs

The citizen quick-read asks one question: "how does this place compare to
other places right now." That needs, for a given place and a given moment:

1. a summary value for this place (not raw points, an aggregate)
2. summary values for enough other places to rank against
3. all of it in the same unit, in the same recent time window

That is exactly what tier 3 is for. Tiers 1 and 2 stay as SPEC already has
them.

## Tier 1 (raw) and tier 2 (canonical): unchanged

Using SPEC's own definitions, no changes:

- `raw_measurements`: landed columns, `md5sum` unique, `ingested_at`,
  `source`. Append-only.
- `measurements`: `id`, `captured_at`, `lat`, `lon`, `value`, `unit`,
  `device_id`, `height`, `surface`, `radiation`, `location_name`,
  `md5sum`, `raw_id`. One validated row per real measurement.

This use case reads from `measurements` (tier 2) to build its tier-3
summary. It never reads tier 1, per SPEC rule 2 in section 4.

## Update: splitting tier 2 into devices, readings, and device status

A fuller pass at this design (looking at both citizen and technical use
cases together, see 01-user-cases.md) splits the single `measurements`
table into three, matching something confirmed against real Safecast data:
a live pull near Fukushima returned rows where `unit` was `status`, not a
radiation reading at all, just a battery/temperature ping from the device.
Mixing those into one table makes "is this sensor working" and "what did
this sensor read" the same query when they're really two different
questions.

- **`devices`**: one row per sensor. `device_id`, `sensor_type`
  (continuous / one-time), `latitude`, `longitude`, `place_name`,
  `first_seen`, `last_seen`. Answers technical-mode case 4, "is this sensor
  working."
- **`readings`**: one row per actual radiation reading (tier 2, the
  `unit = cpm` rows only). `device_id`, `captured_at`, `latitude`,
  `longitude`, `cpm`, `usvh` (cpm ÷ 334, a derived column, labeled as
  derived per SPEC section 9). This is what `area_recent_stats` below is
  built from.
- **`device_status`**: the battery/temperature pings, kept separate so
  they never get counted as radiation data. `device_id`, `captured_at`,
  `battery`, `temperature`.

This is a refinement of tier 2, not a change to tier 1 or to the tier
boundary rules. `readings` and `device_status` are both still canonical,
validated, deduplicated tier-2 data, just split by what kind of row it is.

## Tier 3 (aggregate): the new piece, proposed

### Table: `area_recent_stats`

One row per (area, unit, time window). Rebuildable from tier 2 at any time,
per SPEC rule 3, "aggregates are derived and disposable."

| Column | Type | Meaning |
|---|---|---|
| `area_id` | text | spatial bin identifier, see "picking the bin size" below |
| `unit` | text | the unit this row's stats are in, never mixed with another unit |
| `window_start` | timestamptz | start of the recent time window |
| `window_end` | timestamptz | end of the recent time window |
| `reading_count` | integer | how many `readings` rows went into this row |
| `sensor_count` | integer | how many distinct devices contributed, from `devices` |
| `mean_value` | numeric | average value in this area, this window, this unit |
| `p50_value` | numeric | median, more robust to outliers than mean |
| `min_value` | numeric | lowest value in the window |
| `max_value` | numeric | highest value in the window |
| `percentile_rank` | numeric | this area's `mean_value` rank among all areas, same unit, same window, 0 to 100 |
| `is_reliable` | boolean | false when `reading_count` is below a minimum threshold, see below |
| `computed_at` | timestamptz | when this row was last refreshed |

A companion `areas` table (`area_id`, `name`, `geometry`, `land_use_zone`)
holds the display name and shape for each area, resolving the "place name
for display" problem noted below. `land_use_zone` supports technical-mode
case 7 and comes from outside data (city/national zoning), a later phase,
not part of the citizen-mode build.

### What was deliberately left out: `status_label` and `health_info`

An earlier pass at this design added a `status_label` column (values like
"Normal / Elevated / Check advisory") and a `health_info` table with plain-
language explanations of what a reading means for the reader. Both are cut
from this design on purpose: SPEC.md section 10 rules out health advice
without a SPEC change, and Azby (Safecast's own stakeholder) told Tim
directly to avoid declaring something "safe" or "not safe." `percentile_rank`
stays the only citizen-facing number, and it stays a comparison, never a
label that reads as a verdict.

### Why `percentile_rank` is stored, not computed live

The citizen-facing number is the percentile. Storing it at refresh time
means the API and the SPA never compute a live rank across the whole
archive on every page load, which SPEC section 6 requires anyway
(every route must validate and bound its query, an unbounded scan is a
bug).

### Why `is_reliable` exists

SPEC's own data notes say coverage is uneven: `device_id` missing on about
25 percent of rows, some regions barely covered at all. A percentile built
from 2 readings is not a real percentile. A minimum `reading_count`
threshold (exact number to be set once real coverage is measured, same
spirit as T-006) keeps the tool from showing a confident-looking number
built on almost nothing. Below the threshold, the UI shows "not enough data
here" instead of a number. This is also the direct design answer to the
"can't be a health monitoring tool" instruction: a sparse, misleading
number is exactly the kind of thing that gets mistaken for a verdict.

## Picking the bin size for `area_id`

Three options, same tradeoff SPEC already names in section 4 as open:

- **Administrative areas** (city, county, region): easiest to explain to a
  citizen ("your county"), but boundaries do not line up with how data
  density actually varies.
- **Fixed grid cells** (a geohash or lat/lon bin at a chosen zoom): matches
  SPEC's own `tiles_<zoom>` naming, consistent size, but less intuitive to
  a citizen than a place name.
- **Hybrid**: grid cells under the hood, labeled with a place name for
  display. More build work, best of both for this specific audience.

Recommendation: start with fixed grid cells for the data layer, since
that's what SPEC's tier-3 naming already assumes, and resolve the place
name for display as a separate, later lookup. Don't block the data
structure decision on the display problem.

## How this gets built, per SPEC section 5

1. Ingest writes only tier 1 (unchanged).
2. A transform job promotes tier 1 to tier 2, deduped on `md5sum`
   (unchanged).
3. A refresh job rebuilds `area_recent_stats` from tier 2: group by
   `area_id` and `unit` for the chosen window, compute the stats above,
   compute `percentile_rank` by ranking areas against each other, write the
   row. This job must be fully re-runnable with no manual step, per SPEC
   rule 3.
4. The API's `/stats`-style route (SPEC section 6, currently proposed)
   reads only `area_recent_stats`, never tier 1 or 2 directly, and only
   returns bounded, validated queries.

## Direct answers to Tim's week-2 feedback (issue #36)

Tim asked four specific questions. Answering each against this design:

### 1. "What's the meaningful unit of analysis, monitor-hour? monitor-minute?"

This exposed a real gap, not yet handled. As drafted, `area_recent_stats.mean_value`
would be a straight average of raw `readings` rows in an area and window.
That's wrong if devices report at different frequencies: a device that
reports every minute would silently dominate the average over a device
that reports once a day, even though they're each "one sensor's opinion."

**Fix: add a `device_period_stats` step between `readings` and
`area_recent_stats`.** One row per device, per hour (or whatever period is
chosen): `device_id`, `period_start`, `avg_value`, `reading_count`. Then
`area_recent_stats` averages *those* rows, not raw readings, so every
device-hour counts equally regardless of how chatty that device is. This
answers Tim's question directly: the unit of analysis is the device-hour,
not the individual reading.

### 2. "How do we handle the scale, hot tier, pg_cron vs storage object?"

`area_recent_stats` is the hot tier Tim is describing. The serving
mechanism: Supabase includes pg_cron (confirmed in Tim's own storage notes),
so a cron job re-running on a fixed schedule recomputes `device_period_stats`
then `area_recent_stats` from `readings`. This should run as an actual
pg_cron job in Supabase, not a manual script someone remembers to run.

### 3. "What views will we support, points, grids, how big, clustering?"

This design answers "points vs grids" with grids, the `area_id` fixed-grid
approach. That's also the direct fix for the clustering problem Tim flagged:
clustering only becomes a hard rendering problem when raw points are sent to
the browser and clustered client-side. Citizen mode never does that, points
are pre-aggregated into grid cells server-side before anything reaches the
map. Exact grid size is still open, see below, needs real data to pick
correctly.

### 4. "SAFECAST needs consistent views for any location on Earth"

This is the reason fixed grid cells were recommended over administrative
boundaries earlier in this doc. Administrative boundaries (cities, counties)
exist unevenly and differently by country; a fixed-size grid works the same
way anywhere on Earth, which is exactly what "consistent views everywhere"
requires.

## Two more notes from Azby (Safecast), not yet folded in

**Staleness isn't the same everywhere.** Azby's point: a 2023 reading in
Pennsylvania is still a good approximation of 2026, because stable places
barely change. A January 2026 reading in Chernobyl would not approximate
2026 Chernobyl, because volatile places can change fast. This means a single
fixed time window (say, "last 30 days") for every area is stricter than it
needs to be for stable places, and possibly not strict enough for volatile
ones. Not building this now, but worth writing down: `area_recent_stats`
could eventually use a per-area window length instead of one global
constant, if the team decides it's worth the complexity. Flagging as a
future refinement, not a v1 requirement.

**Comparing Safecast data against government sources was named as a real
want.** Azby said people often ask for this. It's out of scope for this
build (SPEC.md section 10 doesn't mention it, and it's a new data source,
not a UI change), but it's worth a line in the charter as a known future
ask, not something the team is missing by accident.

Also confirmed directly by Azby: geographic granularity is the team's call
("do what makes sense"), consistent with leaving the exact grid size open
above rather than guessing a number without data.

## Still open, for the SPEC ratification conversation (T-003)

- Exact bin size / zoom level for `area_id` (needs real data to measure
  against, same as SPEC section 4 point 6)
- The minimum `reading_count` threshold for `is_reliable`
- The exact recent time window length (a week, 30 days, something else)
- Whether `area_recent_stats` needs PostGIS or works fine with plain
  lat/lon bins, same open question SPEC section 4 already lists

---

Next: step 4, the open design write-up for this use case.
