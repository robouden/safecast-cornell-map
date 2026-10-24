# Scheduled collector job for Posit Connect (version 1, prototype, not ratified)

`safecast_job.ipynb` is a Jupyter notebook that Connect runs and renders on a schedule. Each run:

1. asks the public Safecast API for every `cpm` reading captured in the **last 75 minutes** (time filter only, pages of 100, a 2 s pause between pages, 30-page and 10-minute caps, 60 s request timeout, 3 retries on server errors);
2. removes readings dated in the future (devices with a wrong clock) and repeats (same Safecast `id`);
3. keeps readings inside a box around Japan and counts them per device;
4. shows the run log as the page: pages, rows returned, future-dated excluded, rows in the box, per-device counts, the page-by-page console log.

**Stateless and read-only.** No state file, no files written, no credentials, no database, no bucket. The 75-minute window overlaps an hourly schedule, so nothing is skipped. If a page keeps failing, the page says **RUN INCOMPLETE** and why. Counts are numbers of readings, not radiation values, and devices are never compared. Data from Safecast (CC0 1.0), https://safecast.org.

| File | What it is |
|---|---|
| `collect.py` | the collector (standard library + `requests`); `python collect.py` does one local run |
| `safecast_job.ipynb` | the notebook that runs it and renders the log (input cells hidden in the manifest) |
| `test_collect.py` | 19 offline checks (`python test_collect.py`), no network |
| `requirements.txt` | exact versions, frozen from `.venv/` where the notebook was run (gitignored) |
| `manifest.json` | what Connect receives (`jupyter-static`, Python `~=3.12.0`); generated locally, never in CI |

Local test of the rendered page: `.venv/Scripts/python -m nbconvert --to html --execute safecast_job.ipynb --output-dir <elsewhere>`.
Deploy: see `docs/suprita/session-notes-oct15.md` (a new Connect item, titled `safecast-aggregator-job-suprita`).
