# Picking the focus: what does the quick-read number compare against

User type is settled: a citizen who wants a quick glance, not a report, not
a health verdict. What's left to decide is what the comparison is relative
to. Three real options.

## Option A: Spatial, this place vs other places right now

"This area reads higher than X% of other areas right now."

Pros:
- Matches the original idea most directly ("99% higher than this other
  place")
- Surfaces coverage gaps, which ties into the planning angle (where is
  there data, where is there not, does that track other inequities)
- One clear comparison, easy to show as a single bar or percentile

Cons:
- Different regions have very different baseline natural radiation levels
  because of local geology, so a straight percentile across regions can
  make a naturally high-background place look alarming for no real reason
- Needs same unit and a defined, recent time window across all comparison
  points, or the comparison is meaningless (SPEC section 2.1 rule: never
  mix units)
- Coverage is uneven (SPEC: device_id missing on ~25% of rows, some regions
  barely covered), so "other places" might mean very few, stale, or
  unevenly distributed readings

## Option B: Temporal, this place vs its own history

"This area reads higher than it usually does."

Pros:
- Self-referential, so it sidesteps the geology problem in Option A, no
  cross-region apples to oranges issue
- Naturally safe framing, it describes change, not a health judgment
- Fits the local-resident use case well ("has anything changed here")

Cons:
- Needs enough historical readings at that one location to mean anything;
  many places have thin or one-time coverage
- Less useful for the curious-public case of "I want to check somewhere I
  have never been," since there's no "usual" to compare to yet
- Says nothing about the planning / coverage-gap angle

## Option C: Baseline, this place vs a global reference

"This area reads higher than X% of all Safecast readings everywhere."

Pros:
- One well-defined, always-available reference, computable from the whole
  archive regardless of local history
- Simple to explain in one sentence

Cons:
- Highest risk of reading as an implied health verdict even if the label
  says otherwise. A number like "99th percentile" sounds alarming on its
  face, and the product was told explicitly not to be a health tool
- Mixes together wildly different real-world contexts (naturally
  high-background regions, post-incident areas, normal urban readings) into
  one ranking, which is the least honest of the three

## Recommendation

**Option A (spatial), scoped carefully: same unit, a recent fixed time
window, and framed as a coverage/comparison signal, not a safety signal.**

Reasons:
- It is the one that actually matches what was asked for
- It is also the one that best serves the planning angle: a visible
  mismatch between two places can be about data coverage as much as actual
  levels, which is itself a useful thing for a citizen or an advocate to
  notice
- Option C carries real risk of looking like a health tool by accident.
  Option B is safer but doesn't fit "compare to this other place," which
  was the actual ask

Caveat to carry into the design: label this clearly as a relative data
comparison, not a safety rating, and show the time window and unit right
next to the number so it never looks like an absolute verdict.

---

Next: step 3, the data structure for this use case, based on SPEC.md
sections 4 and 5.
