# Changes in final-update-9th-october.html

Compared against the original "Quick Check" prototype spec (search bar,
map, pins by percentile, detail panel, legend, light/dark toggle only).
Source file: `C:\Users\User\Downloads\final-update-9th-october.html`.

## Data
- Uses the correct 3 files: `safecast_sample_2011to2016_1000rows_10km.json`,
  `2016to2021_1000rows_10km.json`, `2021to2026_1000rows_10km.json`
- Data embedded directly in the file (id, lat, lon, value, captured_at,
  device_id, user_id, import_id), not loaded externally at runtime
- Also attempts a live fetch to the real API first, falls back to embedded
  data if that fails
- Exact duplicate rows removed

## Navigation
- Three sections now instead of one: Explore Map, Measurement Insights,
  Download CSV

## Explore Map
- Real place search (OpenStreetMap), not just 5 fixed pins
- Citizen / Technical view toggle, now actually built, not just designed
- Unit toggle: µSv/h or CPM
- Coverage overlay, hatches map areas with too few measurements
- Sensor-location layer, toggleable separately from readings

## Measurement Insights (new page)
- Trend direction: Higher / Lower / Stable, first half of period vs. second
  half, this is the citizen "is it getting better or worse" case, now built
- Data coverage score: % of weeks in the window with data
- Monthly grid, measurement profile, range/variability, each a dropdown
- "Research extensions": regional patterns, highest typical values, period
  comparison, labeled "research aids, not conclusions"
- Auto-generated observation sentences, scoped to avoid overclaiming

## Download CSV (new page)
- Pick area, period, and exact columns
- Preview before downloading
- Nothing downloads until the button is pressed

## Theme and accessibility
- Three themes now: Light, Dark, Colorblind-safe (new)
- Real Leaflet map tiles, adjusted per theme, not the earlier wireframe
- Guided tour/walkthrough on first use

## "Not enough data" handling
- `MIN_MEASUREMENTS = 20` (editable in an EDIT tab), `GAP_MIN = 3` for map
  hatching
- Longer explanation: "This means there aren't enough measurements here
  for a reliable statistical comparison, not that the area is
  unmonitored. Individual measurements remain valid and visible."

## Visual style
- Modeled on Cici's own Measurement Insights prototype (background, white
  cards, green-to-navy ramp, slate coverage ramp, dark navy stats card),
  per a comment in the code

## Unchanged
- Percentile-based coloring, never raw dose
- No safe/unsafe language found
- Safecast + CC0 credit present
- `CPM_PER_USV = 334` kept as one named, editable constant
