# Users, with a planning lens

Safecast is citizen science: volunteers with Geiger counters, not a
government agency, produced this data. The planning question is not "what
is the radiation level." It is **who gets to produce trusted knowledge
about a place, who sees it, and what gap does citizen data fill that
official monitoring does not.**

The product itself is settled: a quick-read scale for an ordinary citizen,
one glance, not a report, not a health verdict. The users below are the
people that quick-read tool actually serves or affects.

## The primary user: a citizen checking a place, at a glance

Who: someone who wants a fast read on a place, their neighborhood, a place
in the news, somewhere they are thinking of visiting or moving to.

What they are deciding: nothing formal. They want a quick sense of "is this
place notable compared to others," not a number to act on.

What they need: one number or bar, easy to read in seconds, clearly labeled
as a relative comparison and not a safety rating. No raw data browsing, no
export, no jargon.

This is the one to design for first. The rest below are why it matters and
who else touches it.

## Why this matters, in planning terms

1. **Coverage gaps track inequity, the same way other infrastructure gaps
   do.** Where citizen volunteers drive or carry devices is not random. Rich,
   connected, already-engaged places get more coverage. A quick-read tool
   that compares "this place vs other places" will quietly also be showing
   where there is no data at all, which is itself a planning signal.

2. **Citizen data fills gaps official monitoring leaves, especially where
   trust in official data is low.** Near a former incident site, or in a
   place where residents don't trust the agency reporting, volunteer data is
   sometimes the only independent source. A quick-read tool is the lowest
   friction way for a non-expert to actually see that independent source.

3. **A relative scale, done carelessly, can look like a health verdict by
   accident.** This was the explicit instruction: no health monitoring tool,
   at all. The planning risk is that a simple bar or percentile reads as "safe
   or not safe" even when the label says otherwise. Design has to work against
   that misreading, not just disclaim it once.

## Other people who touch this, even though the citizen is the design target

- **A resettlement decision maker** (official or household) near a
  formerly evacuated area. They don't use this tool to decide anything
  formally, but a quick public read of "this area vs others" shapes public
  opinion around resettlement, even informally.

- **A community organizer or environmental justice advocate** who points
  at the tool to argue a neighborhood is under-monitored or shows up
  differently than it should. The tool doesn't need a feature for them, but
  it needs to hold up to that kind of scrutiny: clear time window, clear
  unit, clear comparison set.

- **A local planner doing land use or siting review** who might get asked
  by a resident "have you seen the Safecast map," even if they don't rely on
  it formally. It needs to be credible enough not to get dismissed, and
  humble enough not to be mistaken for an official reading.

- **A journalist** covering a place in the news, who will screenshot
  whatever the tool shows. The labeling has to survive being taken out of
  context, because it will be.

## What this is explicitly not

No dose modeling, no health advice, no "safe or not safe" framing, no
raw-data reporting interface. Confirmed directly: it can't be a health
monitoring tool at all. If a future version needs any of that, it starts as
a SPEC.md change, not a feature add.

---

## Update: the sketch actually has two user groups, not one

Looking at the fuller sketch, the design splits into two modes with very
different needs. Citizen mode is the one this project designs for first
(above). Technical mode is a second audience, worth naming even though it's
not the build priority right now.

### Citizen mode (area level, recent, plain language)

1. **"Is my area normal right now?"** A resident searches their town and
   gets a reading and a one-line summary.
2. **"Is it getting better or worse?"** Someone deciding whether to return,
   move, or farm looks at a trend over months or years.
3. **"What does this number mean for me?"** A worried person wants this
   explained in plain terms.

Case 3 is the one that needs a hard guardrail. "What does this mean for me"
is a short step away from health advice, which this product is explicitly
not allowed to give. The answer stays a comparison ("here's how this
compares to other places or to its own history"), never a verdict on
whether a number is safe.

### Technical mode (device level, exact, detailed)

4. **"Is this sensor working?"** Safecast staff check last-seen time and
   battery, a device health question, not a radiation question.
5. **"Is this spike real?"** A volunteer or researcher compares one reading
   against nearby sensors to judge how extreme it actually is.
6. **"Give me the raw data."** A researcher exports readings for a study.
7. **"What's around this sensor?"** A planner looks at land use and zoning
   next to readings, a second, later planning angle beyond coverage gaps.

### What each case actually needs, spatially and over time

This answers the granularity question directly:

| Use case | Spatial grain | Time grain |
|---|---|---|
| 1. Is my area normal | Neighborhood / grid cell | Last 24 hours |
| 2. Better or worse | Neighborhood / city | Monthly or yearly |
| 3. What it means | Neighborhood | Latest |
| 4. Sensor working | Single device | Minutes |
| 5. Is the spike real | Device + nearby devices | Last few hours |
| 6. Raw data | Any | Every reading |
| 7. Land use | Zone / parcel | Latest or yearly |

Citizen mode lives entirely in the pre-summarized "warm" tier (see
03-data-structure.md). Technical mode needs the raw, device-level tiers.
This project's demo and current scope is citizen mode only.

---

Next: step 2 already picked the comparison type (spatial, same place vs
other places right now, see 02-pick-focus.md). Step 3 is the data structure
for this, based on SPEC.md sections 4 and 5.
