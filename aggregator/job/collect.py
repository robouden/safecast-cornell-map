"""Safecast collector for a scheduled Posit Connect job, version 1 (prototype, not ratified).

What it does, once per run (the notebook calls run_job):
  1. Asks the Safecast API for every cpm reading captured in the LAST 75 MINUTES, worldwide, in pages of 100.
     Time filter only: never a location filter together with a time filter (that combination times out).
  2. Keeps nothing between runs: no state file, no files written at all. Each run looks back the same 75 minutes,
     so the window always overlaps the previous hourly run. Repeats are removed by Safecast `id` inside the run.
  3. Excludes readings dated after the run start (+10 minutes of slack): old uploads with wrong device clocks.
  4. Keeps the readings inside a box around Japan, and counts them per device.
  5. Returns a run log (pages, rows, future-dated excluded, rows in the box, per-device counts) for the notebook.

Read-only: GET requests to the public Safecast API only. No credentials, no database, no bucket, no files.
Polite: a pause between pages, a page cap, a time cap, a request timeout, a few retries on server errors.
Data from Safecast (CC0 1.0), https://safecast.org. Standard library plus `requests` only.
"""
import time
from datetime import datetime, timedelta, timezone

import requests

API_URL = "https://api.safecast.org/measurements.json"
ATTRIBUTION = "Data from Safecast (CC0 1.0), https://safecast.org"
USER_AGENT = "safecast-aggregator-student-project/1.0 (Cornell MEng project; read-only GET; Connect job)"
JAPAN_BOX = {"lat_min": 24.0, "lat_max": 46.0, "lon_min": 122.0, "lon_max": 146.0}   # the same box as aggregator/tokyo_aggregator.py
TIME_FMT = "%Y-%m-%dT%H:%M:%SZ"
RETRY_PAUSES = (5, 15, 45)                      # seconds before retry 1, 2, 3
FUTURE_TOLERANCE = timedelta(minutes=10)        # dated later than run start + this = a bad device clock

DEFAULTS = {"window_minutes": 75, "unit": "cpm", "per_page": 100, "max_pages": 30, "max_minutes": 10.0,
            "pause_seconds": 2.0, "timeout_seconds": 60.0}


class FetchError(Exception):
    pass


def parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def classify_time(value, cutoff):
    """'ok', 'future' (dated after the cutoff) or 'bad' (missing or unreadable)."""
    try:
        return "future" if parse_time(value) > cutoff else "ok"
    except (AttributeError, TypeError, ValueError):
        return "bad"


def fetch_page(session, params, timeout, sleep=time.sleep, log=print):
    """GET one page; retry on timeouts and server errors; raise FetchError if it still fails. Returns (rows, seconds)."""
    last_error = "unknown error"
    for attempt in range(len(RETRY_PAUSES) + 1):
        started = time.monotonic()
        try:
            response = session.get(API_URL, params=params, timeout=timeout)
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list):
                    return data, time.monotonic() - started
                last_error = "unexpected response shape"
            elif response.status_code in (429, 500, 502, 503, 504):
                last_error = f"HTTP {response.status_code}"
            else:
                raise FetchError(f"HTTP {response.status_code} (not retried)")
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = type(exc).__name__
        except ValueError:
            last_error = "response was not valid JSON"
        if attempt < len(RETRY_PAUSES):
            log(f"    {last_error}; retry {attempt + 1}/{len(RETRY_PAUSES)} in {RETRY_PAUSES[attempt]}s")
            sleep(RETRY_PAUSES[attempt])
    raise FetchError(f"{last_error} after {len(RETRY_PAUSES)} retries")


def in_box(row, box):
    try:
        lat, lon = float(row["latitude"]), float(row["longitude"])
    except (KeyError, TypeError, ValueError):
        return False
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
        return False
    return box["lat_min"] <= lat <= box["lat_max"] and box["lon_min"] <= lon <= box["lon_max"]


def per_device(rows):
    """One entry per device_id in the box: reading count, the newest reading's time, value and unit, its position.
    The counts say how much data arrived. They are not a comparison between devices."""
    by = {}
    for r in rows:
        d = by.setdefault(r.get("device_id"), {"device_id": r.get("device_id"), "rows": 0, "newest": None})
        d["rows"] += 1
        if d["newest"] is None or r["captured_at"] > d["newest"]["captured_at"]:
            d["newest"] = r
    out = []
    for d in by.values():
        n = d["newest"]
        out.append({"device_id": d["device_id"], "rows": d["rows"], "newest_captured_at": n["captured_at"],
                    "newest_value": n.get("value"), "unit": n.get("unit"),
                    "latitude": n.get("latitude"), "longitude": n.get("longitude")})
    return sorted(out, key=lambda x: (-x["rows"], str(x["device_id"])))


def run_job(now=None, session=None, sleep=time.sleep, log=print, box=None, **overrides):
    """Do one run and return the run log as a dict. Never raises for a failed page: it stops and says so in `status`."""
    cfg = {**DEFAULTS, **overrides}
    box = box or JAPAN_BOX
    t0 = time.monotonic()
    run_start = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    window_start = run_start - timedelta(minutes=cfg["window_minutes"])
    future_cutoff = run_start + FUTURE_TOLERANCE
    captured_after, captured_before = window_start.strftime(TIME_FMT), run_start.strftime(TIME_FMT)
    session = session or requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    kept, pages, excluded_future, excluded_bad = [], [], 0, 0
    rows_returned, pages_failed, stop_reason, failure = 0, 0, "complete", None
    page, fetch_started, guard_hit = 1, time.monotonic(), False
    while True:
        if page > cfg["max_pages"]:
            stop_reason = "page cap"
            break
        if time.monotonic() - fetch_started >= cfg["max_minutes"] * 60:
            stop_reason = "time cap"
            break
        params = {"captured_after": captured_after, "captured_before": captured_before,
                  "unit": cfg["unit"], "per_page": cfg["per_page"], "page": page}
        try:
            rows, seconds = fetch_page(session, params, cfg["timeout_seconds"], sleep=sleep, log=log)
        except FetchError as exc:
            pages_failed += 1
            stop_reason, failure = "page failed", f"page {page}: {exc}"
            pages.append({"page": page, "rows": None, "seconds": None, "note": f"FAILED: {exc}"})
            log(f"  page {page}: FAILED ({exc})")
            break
        rows_returned += len(rows)
        future_here = bad_here = 0
        for r in rows:
            kind = classify_time(r.get("captured_at"), future_cutoff)
            if kind == "ok":
                kept.append(r)
            elif kind == "future":
                future_here += 1
            else:
                bad_here += 1
        excluded_future += future_here
        excluded_bad += bad_here
        note = f"{future_here} dated in the future, excluded" if future_here else ""
        pages.append({"page": page, "rows": len(rows), "seconds": round(seconds, 1), "note": note})
        log(f"  page {page}: {len(rows)} rows in {seconds:.1f}s" + (f" ({note})" if note else ""))
        if future_here:   # backup guard: the API should honour captured_before; if not, stop where the bad rows start
            guard_hit, stop_reason = True, "stopped at future-dated rows"
            break
        if len(rows) < cfg["per_page"]:
            break
        page += 1
        sleep(cfg["pause_seconds"])

    unique, seen = [], set()
    for r in kept:
        rid = r.get("id")
        if rid is None or rid in seen:
            continue
        seen.add(rid)
        unique.append(r)
    in_region = [r for r in unique if r.get("unit") == cfg["unit"] and in_box(r, box)]
    complete = stop_reason == "complete"
    return {
        "attribution": ATTRIBUTION, "status": "complete" if complete else "INCOMPLETE", "stop_reason": stop_reason,
        "failure": failure, "future_guard_hit": guard_hit,
        "run_start": run_start.strftime(TIME_FMT), "captured_after": captured_after, "captured_before": captured_before,
        "window_minutes": cfg["window_minutes"], "box": box, "unit": cfg["unit"],
        "max_pages": cfg["max_pages"], "max_minutes": cfg["max_minutes"], "pause_seconds": cfg["pause_seconds"],
        "pages": pages, "pages_ok": len([p for p in pages if p["rows"] is not None]), "pages_failed": pages_failed,
        "rows_returned": rows_returned, "excluded_future": excluded_future, "excluded_unreadable_time": excluded_bad,
        "rows_kept": len(kept), "repeats_removed": len(kept) - len(unique), "rows_unique": len(unique),
        "rows_in_box": len(in_region), "devices_in_box": len({r.get("device_id") for r in in_region}),
        "per_device": per_device(in_region), "seconds": round(time.monotonic() - t0, 1),
    }


if __name__ == "__main__":   # a quick local run: python collect.py
    import json
    result = run_job()
    print(json.dumps({k: v for k, v in result.items() if k not in ("pages", "per_device")}, indent=1))
    print(f"{len(result['per_device'])} devices in the box")
