# PROPOSAL, not ratified — Tokyo real-time aggregator (v1)

> **Status: PROPOSAL, not ratified.** Nothing in this file is an official
> CONTRACT.yaml task or SPEC.md change. It is written here, in Suprita's own
> folder, so Tim, Kelan, or Cici can review it and — if they agree — add it to
> `CONTRACT.yaml` and `SPEC.md` themselves. Until then, the work it describes is
> a prototype, not a ratified part of the system.
>
> Author: Suprita (with a coding agent). Branch: `feature/tokyo-api-suprita`.
> Date: 2026-10-16 (revised after the API probes; see `session-notes-oct15.md`).

All measurement data comes from [Safecast](https://safecast.org), published under
CC0 1.0. We credit Safecast on every view and file that shows a reading.

---

## 1. Why this exists

Tim's guidance (meeting, week of 2026-10-12):

- Serve **one city — Tokyo — well**, starting with **real-time** data, so Safecast
  (Azby, Rob) can validate it.
- Keep the Safecast API untouched; everything downstream can change.
- Real-time and historical data are separate workflows.
- Rule of thumb: **storage buckets for fetch-and-show; database tables only for
  data that needs frequent querying.**
- Start with **one worker job**, deployed to Posit Connect via GitHub Action.

## 2. What v1 is (and is not)

**v1 is a file pipeline, not a database pipeline.** It fetches recent radiation
readings from the public Safecast API, keeps them as raw data, clips them to Tokyo,
and saves files. It creates **no database tables**, because:

- `pg_cron` (the database's built-in scheduler) is **not installed** on the
  SAFECAST project — confirmed with `select extname from pg_extension`.
- The team's tables (T-003 schema, T-004 migration) are **not ratified or built
  yet** — `public` holds only the broker's two test tables.

What the aggregator does, as an hourly job:

1. **Fetch the recent window globally, in pages,** from
   `GET https://api.safecast.org/measurements.json` with `captured_after` and
   `captured_before` (the run start), `unit=cpm`, `per_page=100`, and **no latitude/longitude/distance**. Every test
   that combined a location circle with a time filter timed out; a time filter
   alone answered in 1.5 s. Retries with growing pauses. The window starts at the
   newest reading saved by the last successful run (minus 5 minutes of overlap), or
   1 hour ago on the first run.
2. **Keep everything as raw data:** every fetched row, worldwide, saved locally and
   never edited.
3. **Dedupe by Safecast `id`.**
4. **Clip to the Tokyo box** (lat 35.53–35.82, lon 139.56–139.92). A run with zero
   Tokyo rows is valid and logged as such.
5. **Save** Parquet + CSV of the Tokyo rows locally under
   `aggregator/output/tokyo/realtime/YYYY-MM-DD/`, plus a run log (pages fetched and
   failed, rows fetched globally, rows in box, rows after dedupe, window start/end).
6. **Upload** the Tokyo CSV to Storage bucket `safecast` under
   `tokyo/realtime/YYYY-MM-DD/` — only after Suprita approves, via the research-mcp
   broker tool `safecast_storage_put`.

Not in v1: database tables, hourly scheduling on Connect, the historical archive
(T-007), the React map, the Plumber API.

## 3. Proposed CONTRACT.yaml task block (copy-paste candidate)

```yaml
  - id: T-XXX   # placeholder — assign the next free id when adding
    title: Tokyo real-time aggregator v1 — fetch recent global readings, clip to Tokyo, save to Storage
    status: todo
    owner: "Suprita"
    started_at: ""
    blocked_on: ""
    owns:
      - aggregator/
      - docs/suprita/
    definition_of_done: >
      Running "python aggregator/tokyo_aggregator.py" from a clean checkout of a
      feature branch cut from dev fetches Safecast readings captured since the
      saved window start (1 hour ago on the first run) from
      https://api.safecast.org/measurements.json with captured_after,
      captured_before (the run start) and unit=cpm, in pages of 100 and with no
      latitude/longitude/distance filter.
      It excludes readings dated more than 10 minutes in the future (counted in the run
      log) and saves every other fetched row as a raw Parquet file under
      aggregator/output/raw/, then writes the rows inside the Tokyo box (lat
      35.53-35.82, lon 139.56-139.92) as a Parquet file and a CSV file of the same
      rows under aggregator/output/tokyo/realtime/YYYY-MM-DD/, plus a run log. The
      run log states pages fetched, pages failed, rows fetched globally, rows inside
      the box, and rows after dedupe by id — measured, not estimated. Reading the
      Tokyo Parquet back shows the same row count as the log, every
      latitude/longitude inside the box, unique ids, and unit = cpm on every row;
      zero Tokyo rows is a valid result if the log says so. Running it a second time
      adds no duplicate ids. The Tokyo CSV is uploaded to Storage bucket "safecast"
      at tokyo/realtime/YYYY-MM-DD/<run>.csv through research-mcp
      safecast_storage_put (builder token on for that one write), and
      safecast_storage_sign returns a URL whose content has the same row count.
      No existing repo file is modified; no database table is created. Safecast
      (CC0, safecast.org) is credited in aggregator/README.md.
    progress: ""
    result: ""
```

## 4. Proposed SPEC.md §4/§5 notes (for whoever ratifies)

- **Real-time ingest v1 lands files, not tables.** It sits beside the three-tier
  model, not inside it. When tables exist, these files become the input to tier 1.
- **Dedupe key for live-API ingest is the Safecast `id`, not `md5sum`.** SPEC §4/§5
  name `md5sum` as the idempotency key, but the live REST API
  (`/measurements.json`) does not return `md5sum` — only the bulk export does. A
  tier-1 table fed by the REST API needs `id` as its key (or both, with `md5sum`
  nullable). **This needs a decision before T-004.**
- **The API's `distance` parameter is in metres** (upstream
  `Measurement.nearby_to` uses PostGIS `ST_DWithin` on a geography column). There is
  no bounding-box parameter. All four test calls on 2026-10-16 that combined a
  circle with a time filter (`captured_after`) failed (HTTP 500/504 after 41–60 s, at
  both 20 km and 5 km), while a 5 km circle alone answered in 4 s and a time filter
  alone (last hour, global) answered in 1.5 s. So ingest fetches by time globally and
  clips to Tokyo on our side. See `session-notes-oct15.md`.
- **Validation: readings dated in the future exist upstream.** In a 6-minute test, 921 of
  996 rows returned by a `captured_after` query were dated between 2026-12-24 and 2051-04-01
  (old uploads from 16 accounts with wrong device clocks). Tier-2 validation should reject
  `captured_at` later than the ingest time, with the reason recorded (SPEC §4 already
  rejects unparseable times; this adds future times).
- **Any future tables from this work are prefixed `suprita_`** and marked
  not-yet-ratified until promoted.

## 5. Asks for Tim

1. **Enable `pg_cron`** on the SAFECAST project (not installed today), so a later
   version can schedule summaries inside the database.
2. **Binary uploads through the broker.** `safecast_storage_put` accepts UTF-8 text
   only, so Parquet can't be uploaded today. v1 uploads CSV instead. Can the broker
   accept binary (Parquet), or should CSV be the bucket format?
3. **Bucket listing for the reader token.** The reader role is denied on the
   `storage` schema, so we can't list buckets or check which objects exist. Is
   `safecast` the right bucket, and can reader see it?
4. **How the deployed API reads the database.** Still undecided in the docs: the
   broker roles are for agents only and the service-role key is banned. Needed
   before the Plumber API serves any data.
5. **Python for a worker job. ANSWERED:** Tim confirmed that Python or R are both fine,
   and Suprita chose Python. (The glossary's "use this, not that" table is R-first, so this is
   a recorded exception.) Still open: which Python versions does the Connect server offer,
   and is Quarto or Jupyter installed?
6. **Connect content item for the hourly job** (later, not v1): a human must
   provision it; automation never creates Connect content or invents a GUID.
7. **Is Safecast's `captured_after` filter known to be slow when combined with a
   location filter?** In our tests every location+time call timed out (HTTP 500/504
   after 41–60 s), while each filter alone was fast. Is there a better recent-data
   source for a single city, for example a realtime device feed or the daily dump?
   And is a global time-only fetch acceptable load for their server? Real recent
   readings run at about 750 an hour worldwide (one 6-minute sample), but a time filter
   with no upper limit also returns old uploads dated in the future (Dec 2026 to 2051,
   from devices with wrong clocks), which made a first test page through 169+ pages. We
   now stop at the first future-dated reading. Is there a lighter way to get recent
   readings for one city? (We tested `captured_before`: a 1-hour slice with it returned only
   rows inside the hour and none future-dated. Is it the supported way to cap a window?)
8. **Can the MVP demo city be Aizuwakamatsu, Fukushima instead of Tokyo?** In the one hour we
   captured, the Tokyo box had no live readings, while Aizuwakamatsu had 3 devices at one fixed
   site reporting steadily (36 readings). The other live Japan sites were Hikone (Shiga),
   Satsumasendai (Kagoshima) and a mobile detector (on a drive) near the Nara/Mie border.
9. **Should the hourly job use `captured_after` or `since`?** `captured_after` returns readings
   *taken* recently, which is mostly fixed stations; a drive uploaded a week later is missed.
   `since` returns readings *added* recently, including uploaded drives (my reading of the
   upstream code is that it filters on `updated_at`), but may also return old rows that were
   edited. One test (`since` = 1 hour ago) answered in 1.3 s with readings captured within
   about a minute of the cutoff and no old dates on its first page, so it is still
   unconfirmed whether `since` catches late uploads. Which fits the demo?
