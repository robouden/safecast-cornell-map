# The data architecture actually inside final-update-9th-october.html

This describes what's really implemented in the Oct 9 prototype file, read
directly from its code. It is a **client-side, in-browser** architecture,
everything happens in JavaScript in the visitor's own browser, there is no
real database behind it. This is different from, and simpler than, the
production tiered design in `03-data-structure.md` — noted explicitly at
the bottom.

## 1. Where the data comes from, in the file itself

Two sources, tried in order, exactly like we designed:

1. **Live attempt first**: `api.safecast.org/measurements.json`, Fukushima,
   10km, 9-second timeout. If it fails or times out, falls back.
2. **Embedded sample data**: three `<script>` blocks baked directly into
   the HTML file itself (`id="data-2011"`, `"data-2016"`, `"data-recent"`),
   one per period. No external file is loaded, the data travels inside the
   HTML file.

## 2. The row shape, as actually stored

Each embedded row is a compact array, not named fields:

```
[id, latitude, longitude, value_cpm, captured_at_epoch_seconds, device_id, user_id, measurement_import_id]
```

8 values per row. Exact duplicates were removed when the file was built.

## 3. The three periods, hard-coded

```
2021 to 2026   (p21)
2016 to 2021   (p16)
2011 to 2016   (p11)
```

Matches exactly the three real pulls from this session.

## 4. How a row becomes "a place"

Rows are grouped by a `region` field (the city name: Tokyo, Fukushima,
Sendai, Iwaki, Osaka). There is no separate `areas` table, the grouping
happens live, every time the page recalculates, by filtering the full row
list on `region === name`.

## 5. What's computed on the fly, nothing pre-stored

None of this is stored anywhere, it's recalculated in the browser every
time the page needs it:

- **Percentile rank** (`pctRank`) — binary search against a sorted array of
  values, either within one region or across everything loaded
- **Reliable flag** — `true` only if a place has at least `MIN_MEASUREMENTS`
  (20) readings in the current window
- **Mean, median, mode, P95, min, max** — computed per place, per window
- **Trend direction** — splits the period in half by time, compares the
  mean of the first half to the second half, labels it Higher / Lower /
  Stable
- **Data coverage score** — % of weeks in the window that have at least one
  reading
- **Source type** (mobile / fixed / not classified) — inferred from the
  data's own pattern, not a real column, there is no field in the source
  data that says this directly
- **µSv/h value** — `cpm ÷ 334`, one named constant (`CPM_PER_USV`), never
  hard-coded inline

## 6. What Download CSV actually exports

12 possible columns, a person picks which ones:

| Column | What it is |
|---|---|
| `place` | Area name |
| `period` | Which 5-year period |
| `captured_at` | ISO date/time |
| `latitude` / `longitude` | Decimal degrees |
| `value_cpm` | Raw value, as stored |
| `value_usv_h` | Derived, cpm ÷ 334, labeled "approx." |
| `source_type` | Inferred, explicitly labeled "inferred, not in the data" |
| `measurement_id` | Safecast's own row ID |
| `device_id` | Empty where the real data has no device ID |
| `track_id` | The upload batch ID (`measurement_import_id`) |
| `uploader_id` | Numeric user ID only, no names, none are in the data |

## 7. The governing constants, all named, all in one place

```
CPM_PER_USV = 334        // the only place the unit conversion is defined
GAP_MIN = 3               // fewer readings than this in a cell = "not enough data"
MIN_MEASUREMENTS = 20     // fewer than this for a place = no percentile shown
START_PLACE = 'Fukushima' // where the map opens
```

## How this differs from the production design

`03-data-structure.md` designs a real, persisted, tiered database: raw →
`devices`/`readings`/`device_status` → `area_recent_stats`, refreshed on a
schedule, read by an API. **None of that exists in this file.** This
prototype is a single HTML page that embeds a small sample of real data
and recalculates every statistic live, in the browser, each time. That's
correct and expected for a prototype, it proves the idea with real numbers
without needing the database work (`T-004`) to happen first. Moving this
from prototype to production means building the tiered design, not
expanding this file.
