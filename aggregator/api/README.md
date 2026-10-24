# Cornell Safecast Aggregator API (version 1)

> **Prototype. Not ratified. Not deployed.** This is Suprita's own folder. Nothing here is an official
> CONTRACT task, and nothing in this folder deploys anything. Read-only: `GET` only.

Recent radiation readings from a few [Safecast](https://safecast.org) devices near Aizuwakamatsu,
Fukushima, summarized per device. **Data from Safecast (CC0 1.0).**

Version 1 serves a **saved snapshot bundled inside this folder** (`data/`). It needs **no credentials**,
no database and no bucket, and it never contacts Safecast. It is **not a live feed**: `/health` says when
the snapshot was made.

## The rules every response follows

- **Every value carries its unit and its time window.** The unit is always `cpm` (counts per minute): a raw
  detector count, **not a dose and not a health measure**.
- **Devices are never compared with each other.** A percentile only compares a device's newest reading with
  that same device's own earlier readings. Nothing ranks, totals or averages across devices. Two devices at one
  site are different detectors, and their counts are not comparable.
- **"Not enough data here":** when `is_reliable` is `false`, the number fields are `null`. Show those words;
  never a zero or a guess.
- **Place names are approximate**, hand-written from coordinates, and always say "(approx.)". The API refuses to
  start serving data whose names don't.
- Times are UTC.

## Endpoints

| Route | What |
|---|---|
| `GET /health` | `status`, `version`, `data_generated_at` (when the snapshot was made), `newest_reading_at`, `snapshot_age_hours` (how old the snapshot file is), `newest_reading_age_hours` (how old the newest reading in it is; this is how old the data really is), `device_count`. Answers 503 if the bundled data is missing or breaks a rule. |
| `GET /sites` | Sites with their approximate names and each device's position, plus `unnamed_devices`. |
| `GET /latest` | One card per device (in `device_id` order, not ranked): the newest reading with its unit and time, and its percentile against **that device's own** last 7 and last 30 days, each with unit, window, number of readings and `is_reliable`. |
| `GET /devices/{device_id}/hourly` | That device's hourly typical (median) values for the last 7 days (168 points). |
| `GET /devices/{device_id}/daily` | That device's daily median, lowest and highest values for the last 30 UTC days (30 points). |

An unknown `device_id` gives 404 (it lists the known ids); a non-integer or non-positive id gives 422.
`GET /` redirects to `/docs`. CORS is open (`*`, no credentials) so a page such as the HTML prototype can call it.

## Run it locally

From the repository root, in PowerShell:

```powershell
aggregator\.venv\Scripts\python -m pip install -r aggregator\api\requirements.txt
aggregator\.venv\Scripts\python -m uvicorn app:app --app-dir aggregator\api --host 127.0.0.1 --port 8010
```

Then open **http://127.0.0.1:8010/docs** (interactive documentation) or, for example,
http://127.0.0.1:8010/latest. Port 8010 avoids the repo's R API, which uses 8000. Stop it with Ctrl+C.
`--host 127.0.0.1` keeps it reachable from this computer only.

Settings (both optional): `API_DATA_DIR` (a different data folder) and `API_CORS_ORIGINS` (comma-separated
origins instead of `*`).

## Refresh the data

The data comes from `aggregator/export_summary_json.py`. To bring the newest export into this folder, then restart
the API:

```powershell
aggregator\.venv\Scripts\python aggregator\api\sync_data.py
```

It copies `latest.json` (the pointer, the one file overwritten on purpose) and the chart files it names, keeps
the same layout, and **never overwrites a timestamped file**: an identical file is skipped, a different file with
the same name stops the copy. Old snapshots stay in `data/` until you remove them.

## Tests

No network, no credentials, no running server needed. Needs the packages in `requirements.txt` and
`requirements-dev.txt`:

```powershell
aggregator\.venv\Scripts\python -m pip install -r aggregator\api\requirements-dev.txt
aggregator\.venv\Scripts\python aggregator\api\test_api.py
```

The tests print one harmless warning: this version of Starlette says that using `httpx` with its test client is
deprecated and suggests `httpx2`. It does not affect the results; switching is a later clean-up, not done here.

## Files

| File | What |
|---|---|
| `app.py` | the thin FastAPI routes (entry point `app:app`) |
| `store.py` | the logic: load, check and shape the data (no web framework in it) |
| `models.py` | response models, which also make `/docs` readable |
| `sync_data.py` | copy the newest export into `data/` |
| `data/` | the bundled snapshot: `latest.json` and the chart files it names |
| `test_api.py` | the offline tests |

## Not done, on purpose

- **No deployment.** Putting this on Posit Connect would need a human to create the content item (no automation
  invents a GUID), a manifest generated on a developer machine, the pinned `requirements.txt` and `.python-version`
  already in this folder, a preflight confirmation of the target, and a health check afterwards (`/health`). See
  `docs/suprita/posit-connect-plan.md`.
- No live data, no database, no bucket, no credentials, no routes that write or compare devices.
