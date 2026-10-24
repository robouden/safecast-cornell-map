# Update for Tim, Oct 16 — ready to paste into the GitHub issue

**Notes for Suprita (not part of the message):**

- Paste everything below the line `=== PASTE FROM HERE ===`.
- This is a message you post by hand, so it carries no signature. If you would rather have it posted by the agent (signed, with a dry run first), that goes through `safecast_github_issue_comment`, which works with your reader token (it has the issues scope).
- No NetIDs, emails or keys appear below. Numbers are from the run logs and notes in `docs/suprita/session-notes-oct15.md`.

=== PASTE FROM HERE ===

**Suprita: update, Oct 16** (@timothyfraser)

All three pieces are now on Connect: **API, hourly job, prototype.** The work is on branch `feature/tokyo-api-suprita` (pushed; draft PR into `dev` next), new files only (`aggregator/` and `docs/suprita/`), nothing existing edited.

## What moved

- **API on Connect:** https://connect.systems-apps.com/content/d44650ea-bbae-48d7-83a9-ff1f1ad57806/ (FastAPI, Python 3.12, logged-in access only). Read-only, serves a bundled snapshot of the three Aizuwakamatsu devices. `/` redirects to `/docs`; `/health` and `/docs` verified live in the browser.
- **Hourly job on Connect:** https://connect.systems-apps.com/content/5817be2f-d125-4cd8-a165-b8d377fd1dbb/ (Jupyter, `safecast-aggregator-job-suprita`, scheduled hourly). Looks back 75 minutes with no state file, clips to Japan and renders the run log. First run complete in 15.4 s: 701 readings, 0 future-dated, 120 in Japan from 8 devices. Read-only; saves nothing yet.
- **Prototype on Connect as a static page:** https://connect.systems-apps.com/content/4edc7611-3aa4-46f3-bee7-a896c9bb7987/ . The Stations tab reads the API and says **"Live from API"** or **"Embedded snapshot"**, with the newest reading's age (`newest_reading_age_hours`). The embedded snapshot is the fallback when the API cannot be reached.
- **Language: Python** (confirmed with you). The collector fetches recent `cpm` readings worldwide in pages of 100 with a bounded window (`captured_after` + `captured_before`), dedupes by Safecast `id`, and clips to a box. Real run, last hour: 5 pages in 11.9 s, 476 rows, 0 future-dated. A Japan clip of an earlier run: 127 of 609 readings, 8 devices, 4 sites (that CSV is in the `safecast` bucket under `japan/realtime/2026-10-16/`).
- **Backfill of the three Aizuwakamatsu devices (101, 100361, 100362):** 30 days, **25,504 rows (98.4% of the ~25,920 expected)**, all 31 days present for every device, 256 requests in 20.6 min, no failed pages.
- **Per-device summaries:** hourly medians, daily median/min/max/count, and the newest reading's percentile against **that device's own history**. Units and time windows on every number, "Not enough data here" when a window is too thin, devices never compared. Exported as small JSON; this is what the API serves.
- **A lesson from the data:** the 7-day view made device 101 look like it was drifting down (daily median 50 to 46); the 30-day view shows 46 to 50 all month. One week is too short to call a trend, so the cards show 7 and 30 days side by side.
- **Docs for you to react to:** a proposed CONTRACT task, SPEC notes and a plan for the job on Connect, all labeled "PROPOSAL, not ratified".

## Found

- **Safecast API:** every call that combined a location filter with a time filter failed (4 of 4, HTTP 500/504). The job fetches by time, worldwide, and clips on our side.
- **Future-dated readings:** in one 6-minute test, 921 of 996 rows were dated Dec 2026 to 2051 (wrong device clocks). The upper time limit fixes it.
- **No live readings in Tokyo** (0 in two runs). Japan's live layer is 4 sites; three are fixed stations (Aizuwakamatsu, Hikone, Satsumasendai), so I used Aizuwakamatsu.
- **Shared gaps and spikes:** each device has 11 to 12 gaps of 10 to 30 minutes (1.1 to 1.5% missing); four hit all three devices at once. The two devices at one site jumped for exactly one reading at five matching times. Causes unknown; not presented as alerts.
- **SPEC gap for T-004:** SPEC keys on `md5sum`, but the REST API does not return it, so ingest dedupes on `id`. Needs a decision before the tier-1 table.
- **The job does not feed the API yet.** It saves nothing, so the API still serves the bundled snapshot. Closing that loop needs a storage key (question 1).
- **Windows certificate issue, fixed:** `rsconnect add` failed with "certificate has expired" because my laptop's Windows store holds an `ISRG Root X2` that expired in Sep 2025. The server is fine. Fixed with `rsconnect add --cacert <certifi's cacert.pem>`, checking stays on. Optional: stop sending the cross-signed `ISRG Root X2` in the server's chain so other Windows deployers do not hit it.
- **Connect license:** the banner says it expires around Oct 31, right after the Oct 29 demo.

## Questions

1. **Storage-only key for the job:** can I get one, set as a Connect Var on the job, so it can save each run to the bucket?
2. **Read key for the API:** how should the API read the saved files from the bucket (a read-only key as a Var on the API item, or a broker token)?
3. **Public API:** OK to make the API public so the prototype can read it? Today it is logged-in only, so a logged-out visitor sees the snapshot.
4. **Demo city:** OK to use **Aizuwakamatsu, Fukushima** (3 fixed devices, about every 5 minutes) instead of Tokyo?
5. **Hourly filter:** `captured_after` (readings taken recently, mostly fixed stations) or `since` (readings added recently, including uploaded drives)? My one `since` test was inconclusive.
6. **`pg_cron`:** can it be enabled?
7. **HTML vs React for D2:** is the HTML prototype OK, or should the UI move to React?
8. **Summaries:** per-device (what I built, each device against its own past) or grid-cell (a map of cells)? Grid cells would mix devices, which is why I did not start there.
9. **Threshold:** the "not enough data" limit is 20 readings for a day or a history, but I set it to **6 for an hour** (a device reporting every 5 minutes gives about 12 an hour). Is 6 OK?
10. **Small items:** who adds a new deploy workflow and the GUIDs to `.github/workflows/` and `connect-target.yaml` (I am not editing existing files; I can hand over a draft)? Is about 6 read-only requests an hour fine for Safecast's server? Will the license be renewed before the demo matters?

## Next steps

1. Push the branch and open a **draft PR into `dev`**.
2. Upload the week, month and summary files to the bucket.
3. Connect **job to bucket to API** once the keys exist (questions 1 and 2).
4. Coordinate the **Postgres tiers with Cici**.

Full detail: `docs/suprita/proposed-contract-task.md`, `docs/suprita/posit-connect-plan.md`, `docs/suprita/session-notes-oct15.md`.
