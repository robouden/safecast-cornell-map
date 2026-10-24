# Talking points for presenting the quick-read map idea

Short script. Read it out loud once before presenting so it feels natural,
not memorized word for word.

## 1. The problem (30 seconds)

Safecast has radiation data from volunteers all over the world, Geiger
counters, not a government agency. The current map is built for people who
already understand radiation units and want to dig into raw numbers. That's
not most people.

My question: what if an ordinary person, not an expert, just wants a quick
answer, "is this place notable," without needing to understand cpm or
microsieverts first.

## 2. Who I designed for (30 seconds)

A citizen checking a place at a glance. Not a researcher, not an emergency
responder. Someone who wants one number or one bar, readable in seconds.

I also looked at this from a planning angle: where there's no data at all is
often as meaningful as where the numbers are high, because volunteer
coverage tends to follow the same patterns as other kinds of inequality,
richer and more connected places get more coverage.

## 3. The one hard rule (30 seconds)

This can't be a health or safety tool. That came directly from Safecast's
own team, not just my guess, a stakeholder named Azby told Tim directly:
avoid declaring something "safe" or "not safe", but data driven comparisons,
like percentiles, are fine.

So every number on screen is a comparison, never a verdict. I say that out
loud, and it's also written directly on the screen.

## 4. The demo (1-2 minutes, show it live)

Open the map link. Walk through:
- Search bar at top, you can look up a place
- Pins on the map, color shows how this place compares to others right now,
  not a safety color, lighter means lower, darker blue means higher
- Click a pin, see the detail: a percentile number, a bar, and the label
  underneath, "a comparison, not a safety rating"
- Click the Mongolia pin specifically, show what happens when there isn't
  enough data, it says so honestly instead of making up a number

## 5. What's real vs what's a placeholder (be upfront, 15 seconds)

The numbers are sample data for this demo, clearly labeled as such on
screen. The database behind the real app doesn't have data loaded yet,
that's still ahead for the team. What I'm showing is the idea and the
interaction, not live numbers.

## 6. What I'd need to build it for real (15 seconds)

A table that stores one summary number per area, per time window, pulling
from the real measurements once they're loaded. I already wrote up that
design, it's called `area_recent_stats` in my notes.

---

If someone asks a hard question and you don't know the answer, it's fine to
say: "that's still an open question for the team, I flagged it rather than
guessing." That's true and it's a fine answer.
