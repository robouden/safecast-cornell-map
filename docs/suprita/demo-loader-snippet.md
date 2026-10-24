# Demo loader snippet and wording fixes (for Suprita to paste)

**Status: PROPOSAL / prototype help. Nothing here edits any file for you.** This page is for pasting into
your own copy of the prototype (`final-update-9th-october.html`). I did not touch that file.

**Update, Oct 16: this has now been applied, in a fuller form, to a COPY of the prototype:
`docs/suprita/_demo/prototype-aizuwakamatsu-oct16.html`** (your original in Downloads is untouched).
That copy was opened in a real headless browser and tested (see `session-notes-oct15.md`). The short
loader below is the earlier sketch; the version inside the copy draws the cards and charts itself, and
adds a Stations tab, a tour step, and the page-aware header and data chip. This page stays as the
reference for the field names and the wording fixes.

Data from Safecast (CC0 1.0), https://safecast.org

---

## 1. Put the data in the page

The exporter wrote a ready-made block. The newest one is:

`aggregator/output/aizuwakamatsu/export/2026-10-16/20261016T134300Z.embed-script-tag.html`
(about 56 KB; the file name has the time of the run, so use the newest `*.embed-script-tag.html`).

Open it in a text editor, copy **the whole content**, and paste it into the prototype as a new line right
after the three existing data blocks. In the Oct 9 file that is after line 438
(`<script type="application/json" id="data-recent">…</script>`) and before line 439
(`<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js">`):

```html
  <script type="application/json" id="data-recent">…existing…</script>
  <script type="application/json" id="data-summary">…pasted block…</script>      <!-- NEW -->
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
```

The pasted block is safe inside a page: every `<` in the data is already escaped, so it cannot end the
script early.

To refresh the demo later: run the aggregator tools again (see `aggregator/README.md`), then replace that one
block with the newest file's content.

## 2. What is inside `#data-summary`

```
{ schema_version, generated_at, credit, note,
  latest: { settings, sites[], devices[ { device_id, site_id, site_name, name_is_approximate,
            latitude, longitude, position_fixed, unit,
            latest:{ captured_at, value },
            own_history:[ { window_label, window_start, window_end, n_readings, median_value,
                            percentile_rank, is_reliable, covers_full_window } ×2 (7 and 30 days) ],
            data_window, chart_file } ] },
  charts: { "<device_id>": { unit, site_name,
            hourly:{ unit, window_start, window_end, min_readings, points:[ { t, n, median, is_reliable, partial } ×168 ] },
            daily: { unit, window_start, window_end, min_readings, points:[ { date, n, median, min, max, is_reliable, partial } ×30 ] } } } }
```

How the old prototype fields map:

| Prototype (wireframes) | Summary JSON |
|---|---|
| `name` | `site_name` (always says "(approx.)") |
| `unit` | `unit` (always `cpm` here) |
| `windowLabel` ("last 30 days") | `own_history[].window_label` ("last 7 days", "last 30 days") |
| `percentile` | `own_history[].percentile_rank` (against **this device's own** readings) |
| `readingCount` | `own_history[].n_readings` |
| `isReliable` | `own_history[].is_reliable` (and `is_reliable` on every chart point) |
| `asOf` | `latest.captured_at`, and `generated_at` for the file |
| `x, y` / lat, lon | `latitude`, `longitude`, plus `position_fixed` |

A `null` number means "not enough data": show the words, never a zero.

## 3. Loader (paste inside the existing `<script>`, near `loadSample()`)

```js
/* ───────── summary data: each device against its OWN past ───────── */
const SUMMARY = (() => {
  const el = document.getElementById('data-summary');
  if (!el) return null;
  try { return JSON.parse(el.textContent); }
  catch (e) { console.warn('data-summary could not be read', e); return null; }
})();

const utcLabel = iso => iso ? iso.replace('T', ' ').replace(/:\d\dZ$/, 'Z') : '';   // 2026-10-16 07:07Z

function summaryDevices() { return SUMMARY ? SUMMARY.latest.devices : []; }          // already in device_id order
function summaryChart(deviceId) { return SUMMARY ? SUMMARY.charts[String(deviceId)] : null; }

/* One sentence for one own_history entry. Never says "among other places". */
function historyLine(h) {
  if (!h.is_reliable) return 'Not enough data here (' + h.n_readings + ' earlier readings in the ' + h.window_label + ').';
  const short = h.covers_full_window ? '' : ' (this device has less data than that)';
  return 'Percentile ' + h.percentile_rank + ' compared with this device’s own ' + h.window_label + short;
}

/* A line for a chart: breaks at nulls so a gap stays a gap. Each chart uses its OWN range. */
function linePath(points, key, w, h) {
  const vals = points.map(p => p[key]).filter(v => v != null);
  if (!vals.length) return '';
  const lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals), span = (hi - lo) || 1;
  let d = '', pen = false;
  points.forEach((p, i) => {
    const v = p[key];
    if (v == null) { pen = false; return; }
    const x = (i / Math.max(points.length - 1, 1)) * w, y = h - ((v - lo) / span) * h;
    d += (pen ? 'L' : 'M') + x.toFixed(1) + ',' + y.toFixed(1);
    pen = true;
  });
  return d;
}

/* Cards + two small charts per device, into an empty element such as <section id="summary-panel"></section> */
function renderSummaryPanel(root) {
  if (!root) return;
  root.textContent = '';
  if (!SUMMARY) { root.textContent = 'Summary data not found.'; return; }
  summaryDevices().forEach(d => {
    const card = document.createElement('div'); card.className = 'card';
    const title = document.createElement('div'); title.textContent = d.site_name + ' · device ' + d.device_id;
    const latest = document.createElement('div');
    latest.textContent = d.latest.value + ' ' + d.unit + ' (counts per minute) at ' + utcLabel(d.latest.captured_at);
    card.appendChild(title); card.appendChild(latest);
    d.own_history.forEach(h => { const p = document.createElement('div'); p.textContent = historyLine(h); card.appendChild(p); });
    const ch = summaryChart(d.device_id);
    if (ch) {
      [['hourly', 'Hourly median, last 7 days'], ['daily', 'Daily median, last 30 days']].forEach(pair => {
        const b = ch[pair[0]], cap = document.createElement('div');
        cap.textContent = pair[1] + ' · ' + b.unit + ' · ' + utcLabel(b.window_start) + ' to ' + utcLabel(b.window_end);
        const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svg.setAttribute('viewBox', '0 0 300 60'); svg.setAttribute('width', '100%'); svg.setAttribute('role', 'img');
        svg.setAttribute('aria-label', pair[1] + ' for device ' + d.device_id);
        const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        path.setAttribute('d', linePath(b.points, 'median', 300, 60));
        path.setAttribute('fill', 'none'); path.setAttribute('stroke', 'currentColor'); path.setAttribute('stroke-width', '1.5');
        svg.appendChild(path); card.appendChild(cap); card.appendChild(svg);
      });
    }
    const credit = document.createElement('div');
    credit.textContent = 'Data from Safecast (CC0), safecast.org · saved ' + utcLabel(SUMMARY.generated_at) + ' · not a live feed. A comparison with this device’s own past, not a safety rating.';
    card.appendChild(credit);
    root.appendChild(card);
  });
}
```

To use it: add an empty `<section id="summary-panel"></section>` where you want the cards, and call
`renderSummaryPanel(document.getElementById('summary-panel'));` at the end of the prototype's `init()`.

Notes for when you style it:

- **Each chart scales on its own device's own range.** Do not put two devices on one shared axis.
- Charts with `partial: true` points (the hour and the day that contain the latest reading) should be drawn
  lighter or labeled "so far".
- A device with `position_fixed: false` is moving, so show it as a track, not a station pin.

## 4. Wording fixes

| Where | Old wording | New wording |
|---|---|---|
| `quick-check.html` line 481 and `map-wireframe.html` line 555 | "percentile among other places, last 30 days" | "percentile compared with this device's own last 30 days" (use `historyLine`) |
| `quick-check.html` line 344 | "Pick a place to see how its radiation readings compare to other places right now." | "Pick a station to see how its latest reading compares with that station's own past week and month." |
| `map-wireframe.html` line 375 | "Pin color = percentile rank, not dose" | "Pin color = percentile against that station's own past, not dose, and not a comparison between stations" |
| `map-wireframe.html` line 574 | "Tap another pin to compare a different place." | "Tap a pin to see that station." (the old line invites comparing stations) |
| unit pills, Oct 9 prototype lines 802, 1164, 1191 | "µSv/h approx." as the default | the summary files are **cpm only**. Show "cpm (counts per minute)". If the µSv/h toggle stays, label it "µSv/h approx. (cpm ÷ 334, derived)" and never mix the two in one comparison |
| `quick-check.html` footer, line 354 | "Demo uses sample numbers, not a live feed of real Safecast measurements." | "Real Safecast readings saved on <generated_at>. Not a live feed." (it is real data now) |
| low-data card, Oct 9 prototype ("Not enough data here") | keep | keep, driven by `is_reliable`; the minimum is 20 readings (a day or a history) and 6 (an hour) |
| Oct 9 prototype lines 1176 to 1177 ("has the highest typical value … and … the lowest") | compares areas | **do not apply to devices.** Replace with per-device sentences, or remove for the station view |
| Oct 9 prototype "Regional patterns", "highest typical values" (line 1220) | compares areas | same: leave out for the station view; a device is only ever compared with itself |
| Oct 9 prototype "Trend direction: first half versus second half" | one period | with these devices, use the 30-day view: the 7-day view once made device 101 look like it was drifting (50 to 46) when the month was flat (46 to 50) |
| place names | `location_name` | `site_name`, which already says "(approx.)" |

## 5. Rules to keep (they bind the demo too)

1. Never compare one device with another, and never rank or total devices.
2. Every number shows its unit and its time window.
3. Below the minimum readings, say "Not enough data here". Never show a zero or a guess.
4. cpm is a raw detector count, not a dose, and not a health judgment. No "safe" or "unsafe" wording.
5. Credit Safecast (CC0) and link safecast.org on every screen that shows a reading.
6. A converted value (µSv/h) is labeled as derived and approximate, never shown as a raw reading.
