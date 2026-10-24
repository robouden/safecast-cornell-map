# Quick Check — full rundown for a presentation

Paste this whole document into Claude and ask it to turn this into slides.
Everything here is real: real decisions, real data, real findings, nothing
invented. Flagged clearly wherever something is still a prototype, not a
finished product.

## 1. The project, one sentence

A quick-read tool for an ordinary citizen to see how a place's radiation
readings compare to other places right now, built on real Safecast data,
explicitly not a health or safety tool.

## 2. Why this exists

Safecast is citizen science: volunteers with Geiger counters, not a
government agency, produced this data. The existing Safecast map is built
for people who already understand radiation units. Most people aren't
that. The question: what if someone just wants a fast answer, "is this
place notable," without needing to learn cpm or microsieverts first.

**The planning angle:** where there's no data at all is often as meaningful
as where the numbers are high. Volunteer coverage tends to follow the same
patterns as other infrastructure gaps, richer, more connected places get
more coverage. A comparison tool quietly surfaces that too.

## 3. The one hard rule

This cannot be a health or safety tool. Confirmed directly by Safecast's
own stakeholder, Azby, to the team: avoid declaring something "safe" or
"not safe," but data-driven comparisons, like percentiles, are fine. Every
number on screen is a comparison, never a verdict, stated on screen itself.

## 4. The design decision

Three ways to frame the comparison were considered:
- **Spatial** (this place vs. other places right now) — chosen
- Temporal (this place vs. its own history) — safer, but doesn't fit "place
  vs. place," and useless for a never-checked location
- Baseline (vs. the whole global archive) — highest risk of sounding like
  an implied health verdict

**Chosen: spatial**, scoped to the same unit and a fixed recent time
window, labeled clearly as a comparison, never a rating.

## 5. The data model

Three tiers, raw → cleaned → summarized:
- **Raw:** landed exactly as Safecast gives it, untouched
- **Cleaned, split into three tables** (a real finding drove this split: a
  live pull returned device battery/temperature pings mixed in with actual
  radiation readings, so they're kept apart on purpose):
  - `devices` — one row per sensor
  - `readings` — one row per actual radiation reading
  - `device_status` — the battery/temperature pings
- **Summarized** (`area_recent_stats`) — one row per area, per time window:
  reading count, sensor count, mean/median/min/max, and the citizen-facing
  number, `percentile_rank` (0–100). Below a minimum reading count, the
  screen honestly says "not enough data here" instead of faking a number.

**Deliberately left out:** a `status_label` field ("Normal / Elevated") and
a health-explanation table. Cut on purpose, they would have reintroduced a
safety verdict.

## 6. Where the data actually comes from

Two different doors into the same real Safecast database:

| | REST API (used for every pull below) | Bulk export |
|---|---|---|
| Address | `api.safecast.org/measurements.json` | `api.safecast.org/system/measurements.tar.gz` |
| Size | Small, on-demand batches | All 268.3 million rows, 9.26 GB, confirmed live |
| Freshness | Live query against the real database | Regenerated once a day |
| Columns | 16 fields | 13 fields, a different 13 |
| Only it has | `id`, `user_id`, `sensor_id`, `station_id`, `channel_id` | `md5sum`, `surface`, `radiation`, `uploaded_at` |

Both read from the same real 23-column internal Safecast table. Neither
one alone shows everything.

## 7. What was actually pulled, real numbers

Real readings, filtered to `unit: cpm` only (radiation readings, not
device-status pings), pulled live from Safecast's public API, no login
needed, CC0 licensed. Five Japan cities each round: Tokyo, Fukushima,
Sendai, Iwaki, Osaka, plus one deliberately chosen low-coverage spot near
Tottori to test the "not enough data" case honestly.

Pulled across three real five-year windows: **2011–2016, 2016–2021,
2021–2026.**

**The standout finding:** Fukushima readings from 2011–2016 ranged as high
as **9,438 cpm**, compared to roughly 30–150 cpm everywhere else, every
other city, every other period. That's roughly 60–100x higher, genuine
historical evidence of the post-disaster contamination, not a data error
(verified directly against Safecast's live API).

**A second honest finding:** a location near Tottori returned **zero**
readings within a 500-meter radius across every time window tested. A real,
verified example of a place with no coverage at all, used on purpose to
make sure the "not enough data" state in the design isn't hypothetical.

**A technical finding worth a slide:** asking for a 10km radius around
Fukushima during its busiest period made Safecast's own server error out,
too much data for one request. The fix was request a smaller radius just
for that specific case, not for every place.

## 8. The prototype

Built in Open Design (the same tool a teammate, Cici, used earlier this
semester), hosted at a shareable link. Shows:
- A search bar to find a place
- A map with pins colored by percentile rank, never by raw dose, a single
  light-to-dark blue scale, never red/green/yellow, never a safe/unsafe
  color scheme
- Click a pin for a detail panel: the percentile number, a bar, the unit
  and time window labeled beside it, and the line "A comparison, not a
  safety rating"
- The honest "Not enough data here" state for low-coverage places
- A footer credit: "Data from Safecast (CC0)"

## 9. What's real right now vs. what's still ahead

Be direct about this in the presentation, it's a strength, not a weakness:

| Done | Not done yet |
|---|---|
| Real data pulled live from Safecast's API | That data loaded into the actual production database (still empty except a test table) |
| The three-tier data design written out in full | The real database migration that would build it (task T-004) |
| A working, clickable prototype | The full 268M-row archive decision (paused, waiting on the team's advisor) |
| The percentile idea validated against Safecast's own stakeholder guidance | A live, deployed, public version of the map |

## 10. One sentence to close on

This is a prototype built honestly on real Safecast data, not a finished
product, every number traced back to where it actually came from, and
every design choice traced back to an actual constraint, either Safecast's
own stakeholder guidance or a real limitation found while building it.
