#!/usr/bin/env python3
"""Safecast recent-readings aggregator (version 1).

PROPOSAL / prototype, not part of the ratified Safecast system. See
docs/suprita/proposed-contract-task.md.

What one run does:
  1. Fetch recent radiation readings (unit=cpm) from the public Safecast API,
     worldwide, in pages of 100. It sends a bounded time window only: captured_after
     (window start) and captured_before (the moment the run starts). It never combines
     a time filter with a location filter, because every such test call timed out.
  2. Save every NEW fetched row as raw data (never edited).
  3. Drop repeats by Safecast id (within the run and against earlier runs).
  4. Clip to a configurable box (default: Tokyo) and save that as Parquet + CSV.
  5. Write a run log.

It only ever sends read-only GET requests to the Safecast API, writes only inside
aggregator/output/, and touches no database and no bucket.

Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

API_URL = "https://api.safecast.org/measurements.json"
SOURCE_TAG = "api.safecast.org/measurements.json"
ATTRIBUTION = "Data from Safecast (CC0 1.0), https://safecast.org"
USER_AGENT = "safecast-aggregator-student-project/1.0 (Cornell MEng project; read-only GET)"

# The 16 fields the live API returns for each measurement.
FIELDS = [
    "id", "user_id", "value", "unit", "location_name", "device_id", "original_id",
    "measurement_import_id", "captured_at", "height", "devicetype_id", "sensor_id",
    "station_id", "channel_id", "latitude", "longitude",
]
INTEGER_LIKE = [
    "id", "user_id", "device_id", "original_id", "measurement_import_id",
    "sensor_id", "station_id", "channel_id",
]

# Named boxes. Tokyo is the default; Japan is for demos.
REGIONS = {
    "tokyo": {"lat_min": 35.53, "lat_max": 35.82, "lon_min": 139.56, "lon_max": 139.92},
    "japan": {"lat_min": 24.0, "lat_max": 46.0, "lon_min": 122.0, "lon_max": 146.0},
}
BOX_KEYS = ("lat_min", "lat_max", "lon_min", "lon_max")

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
TIME_FMT = "%Y-%m-%dT%H:%M:%SZ"
RETRY_PAUSES = (5, 15, 45)           # seconds to wait before retry 1, 2, 3
OVERLAP = timedelta(minutes=5)       # re-fetch this much before the saved window start
SEEN_KEEP = timedelta(minutes=30)    # remember ids this far back, to skip repeats next run
FUTURE_TOLERANCE = timedelta(minutes=10)  # dated later than run start + this = bad device clock


class FetchError(Exception):
    """A page could not be fetched even after retries."""


class ConfigError(Exception):
    """A setting is missing or invalid."""


def say(message: str = "") -> None:
    print(message, flush=True)


# ---------------------------------------------------------------- settings --

def load_dotenv(path: Path) -> None:
    """Tiny .env reader (KEY=VALUE lines). Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def parse_args(argv):
    p = argparse.ArgumentParser(
        description="Fetch recent Safecast cpm readings and clip them to a box. "
                    "Settings can also come from AGG_* variables in aggregator/.env.")
    p.add_argument("--region", help="name for the output folder; presets: tokyo (default), japan")
    p.add_argument("--lat-min", type=float)
    p.add_argument("--lat-max", type=float)
    p.add_argument("--lon-min", type=float)
    p.add_argument("--lon-max", type=float)
    p.add_argument("--window-hours", type=float, help="how far back to look (default 1)")
    p.add_argument("--ignore-state", action="store_true",
                   help="ignore the saved window start and look back --window-hours from now")
    p.add_argument("--max-pages", type=int, help="safety cap on pages per run (default 30)")
    p.add_argument("--max-minutes", type=float,
                   help="stop fetching after this many minutes (default 10)")
    return p.parse_args(argv)


def setting(cli_value, env_name, cast, default):
    if cli_value is not None:
        return cli_value
    raw = os.environ.get(env_name)
    if raw not in (None, ""):
        try:
            return cast(raw)
        except ValueError:
            raise ConfigError(f"{env_name} must be a {cast.__name__}, got {raw!r}")
    return default


def build_config(args) -> dict:
    region_given = args.region or os.environ.get("AGG_REGION") or None
    cli = {k: getattr(args, k) for k in BOX_KEYS}
    box_override = any(
        cli[k] is not None or os.environ.get("AGG_" + k.upper()) not in (None, "")
        for k in BOX_KEYS
    )
    name = region_given or ("custom" if box_override else "tokyo")
    if not re.fullmatch(r"[a-z0-9_-]+", name):
        raise ConfigError("region name may only use lowercase letters, digits, - and _")
    preset = REGIONS.get(name, {})

    box = {}
    for key in BOX_KEYS:
        value = setting(cli[key], "AGG_" + key.upper(), float, preset.get(key))
        if value is None:
            raise ConfigError(
                f"region {name!r} has no preset box: give all four of "
                "--lat-min --lat-max --lon-min --lon-max")
        box[key] = value
    if not (-90 <= box["lat_min"] < box["lat_max"] <= 90):
        raise ConfigError("latitude must satisfy -90 <= lat_min < lat_max <= 90")
    if not (-180 <= box["lon_min"] < box["lon_max"] <= 180):
        raise ConfigError("longitude must satisfy -180 <= lon_min < lon_max <= 180")

    cfg = {
        "region": name,
        "box": box,
        "window_hours": setting(args.window_hours, "AGG_WINDOW_HOURS", float, 1.0),
        "max_lookback_hours": setting(None, "AGG_MAX_LOOKBACK_HOURS", float, 24.0),
        "unit": setting(None, "AGG_UNIT", str, "cpm"),
        "per_page": setting(None, "AGG_PER_PAGE", int, 100),
        "max_pages": setting(args.max_pages, "AGG_MAX_PAGES", int, 30),
        "max_minutes": setting(args.max_minutes, "AGG_MAX_MINUTES", float, 10.0),
        "pause_seconds": setting(None, "AGG_PAUSE_SECONDS", float, 2.0),
        "timeout_seconds": setting(None, "AGG_TIMEOUT_SECONDS", float, 60.0),
        "ignore_state": bool(args.ignore_state),
    }
    if cfg["window_hours"] <= 0:
        raise ConfigError("window hours must be greater than 0")
    if not (1 <= cfg["per_page"] <= 1000):
        raise ConfigError("per_page must be between 1 and 1000")
    if cfg["max_pages"] < 1:
        raise ConfigError("max pages must be at least 1")
    if cfg["max_minutes"] <= 0:
        raise ConfigError("max minutes must be greater than 0")
    return cfg


# ------------------------------------------------------------------- state --

def state_path(region: str) -> Path:
    return OUTPUT_DIR / f"state_{region}.json"


def load_state(region: str):
    path = state_path(region)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        say(f"  warning: could not read {path.name}; starting without saved state")
        return None


def save_state(region: str, state: dict) -> None:
    path = state_path(region)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(path)


def parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def classify_time(value, cutoff: datetime) -> str:
    """'ok', 'future' (dated after cutoff, a bad device clock) or 'bad' (unreadable)."""
    try:
        return "future" if parse_time(value) > cutoff else "ok"
    except (AttributeError, TypeError, ValueError):
        return "bad"


# ------------------------------------------------------------------- fetch --

def fetch_page(session, params, timeout):
    """GET one page. Retries on timeouts and server errors; raises FetchError if it still fails."""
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
            pause = RETRY_PAUSES[attempt]
            say(f"    {last_error}; retry {attempt + 1}/{len(RETRY_PAUSES)} in {pause}s")
            time.sleep(pause)
    raise FetchError(f"{last_error} after {len(RETRY_PAUSES)} retries")


def in_time_order(rows) -> bool:
    """True if captured_at never goes backwards in the order rows were fetched."""
    previous = None
    for row in rows:
        current = row.get("captured_at")
        if current is None:
            continue
        if previous is not None and current < previous:
            return False
        previous = current
    return True


# ------------------------------------------------------------------ output --

def unique_path(path: Path) -> Path:
    """Never overwrite: add -2, -3 ... if the name is taken."""
    if not path.exists():
        return path
    n = 2
    while True:
        candidate = path.with_name(f"{path.stem}-{n}{path.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def to_frame(rows, ingested_at: str) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=FIELDS)
    for col in INTEGER_LIKE:
        try:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
        except (TypeError, ValueError):
            pass  # leave as-is rather than alter values
    df["ingested_at"] = ingested_at
    df["source"] = SOURCE_TAG
    return df


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(BASE_DIR.parent)).replace("\\", "/")
    except ValueError:
        return str(path)


# --------------------------------------------------------------------- run --

def run(cfg: dict) -> int:
    t0 = time.monotonic()
    run_start = datetime.now(timezone.utc)
    run_stamp = run_start.strftime("%Y%m%dT%H%M%SZ")
    run_date = run_start.strftime("%Y-%m-%d")
    box = cfg["box"]
    region = cfg["region"]

    # ---- decide the window start
    state = None if cfg["ignore_state"] else load_state(region)
    future_cutoff = run_start + FUTURE_TOLERANCE
    if state and state.get("last_captured_at"):
        try:
            if parse_time(state["last_captured_at"]) > future_cutoff:
                say("  warning: saved window start is in the future (a bad device clock "
                    "got saved); ignoring saved state")
                state = None
        except ValueError:
            say("  warning: saved window start is unreadable; ignoring saved state")
            state = None
    seen = dict(state["seen"]) if state and state.get("seen") else {}
    earliest = run_start - timedelta(hours=cfg["max_lookback_hours"])
    if state and state.get("last_captured_at"):
        window_start = parse_time(state["last_captured_at"]) - OVERLAP
        window_source = "saved state minus 5 minute overlap"
        if window_start < earliest:
            window_start = earliest
            window_source = f"saved state, capped at {cfg['max_lookback_hours']:g} h lookback"
    else:
        window_start = run_start - timedelta(hours=cfg["window_hours"])
        window_source = f"first run or --ignore-state: last {cfg['window_hours']:g} h"
    captured_after = window_start.strftime(TIME_FMT)
    captured_before = run_start.strftime(TIME_FMT)   # upper limit: nothing after the run starts

    say("Safecast aggregator, version 1 (prototype, not ratified)")
    say(f"  {ATTRIBUTION}")
    say(f"  region: {region}  box: lat {box['lat_min']}..{box['lat_max']}, "
        f"lon {box['lon_min']}..{box['lon_max']}")
    say(f"  window: captured_after {captured_after}  ({window_source})")
    say(f"          captured_before {captured_before}  (the moment this run started)")
    say(f"  unit: {cfg['unit']}   per page: {cfg['per_page']}   "
        f"max pages: {cfg['max_pages']}   max minutes: {cfg['max_minutes']:g}")
    say()

    # ---- fetch, globally, in pages (time filter only: no latitude/longitude/distance)
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    # The window is bounded: captured_after = window start, captured_before = run start.
    # (Test on 2026-10-16: with both, a 1-hour slice returned only rows inside it and none
    # dated in the future.) Old uploads from devices with wrong clocks are dated in the
    # future (Dec 2026 ... 2051); without an upper limit they sort AFTER every real
    # reading and flood the results. BACKUP GUARD, in case the API ever ignores
    # captured_before: keep rows up to run start + 10 min, and stop paging at the first
    # page that contains a later-dated row.
    fetched, excluded_times = [], []
    rows_returned, pages_ok, pages_failed = 0, 0, 0
    stopped_reason, failure_detail, stop_note = "complete", None, None
    order_violation = False
    fetch_started = time.monotonic()
    page = 1
    while True:
        if page > cfg["max_pages"]:
            stopped_reason, stop_note = "max_pages", f"hit the {cfg['max_pages']}-page cap"
            break
        if time.monotonic() - fetch_started > cfg["max_minutes"] * 60:
            stopped_reason, stop_note = "time_budget", f"hit the {cfg['max_minutes']:g}-minute limit"
            break
        params = {"captured_after": captured_after, "captured_before": captured_before,
                  "unit": cfg["unit"], "per_page": cfg["per_page"], "page": page}
        say(f"  page {page}: requesting ...")
        try:
            rows, seconds = fetch_page(session, params, cfg["timeout_seconds"])
        except FetchError as exc:
            pages_failed += 1
            stopped_reason, failure_detail = "page_failed", f"page {page}: {exc}"
            say(f"  page {page}: FAILED ({exc})")
            break
        pages_ok += 1
        rows_returned += len(rows)
        kept, hit_future = [], False
        for row in rows:
            if classify_time(row.get("captured_at"), future_cutoff) == "ok":
                kept.append(row)
                if hit_future:
                    order_violation = True   # a real row after a future one: order not as assumed
            else:
                hit_future = True
                excluded_times.append(row.get("captured_at"))
        fetched.extend(kept)
        say(f"  page {page}: {len(rows)} rows in {seconds:.1f}s"
            + (f" ({len(rows) - len(kept)} dated in the future or unreadable, excluded)"
               if hit_future else ""))
        if hit_future:
            stop_note = ("BACKUP GUARD: found rows dated in the future despite captured_before; "
                         "stopped paging there")
            break
        if len(rows) < cfg["per_page"]:
            break
        page += 1
        time.sleep(cfg["pause_seconds"])

    time_order_ok = in_time_order(fetched) and not order_violation
    rows_fetched = len(fetched)
    excluded_valid = [t for t in excluded_times if t]

    # ---- dedupe by Safecast id: within this run, then against earlier runs
    unique, ids_in_run = [], set()
    for row in fetched:
        rid = row.get("id")
        if rid is None or rid in ids_in_run:
            continue
        ids_in_run.add(rid)
        unique.append(row)
    dup_in_run = rows_fetched - len(unique)
    new_rows = [r for r in unique if str(r["id"]) not in seen]
    skipped_seen = len(unique) - len(new_rows)

    # ---- raw save (every new row, worldwide, not edited)
    ingested_at = run_start.strftime(TIME_FMT)
    raw_df = to_frame(new_rows, ingested_at)
    raw_path = unique_path(OUTPUT_DIR / "raw" / run_date / f"{run_stamp}.parquet")
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_df.to_parquet(raw_path, engine="pyarrow", index=False)

    # ---- clip to the box
    lat = pd.to_numeric(raw_df["latitude"], errors="coerce")
    lon = pd.to_numeric(raw_df["longitude"], errors="coerce")
    good_coords = (lat.notna() & lon.notna() & lat.between(-90, 90) & lon.between(-180, 180)
                   & ~((lat == 0) & (lon == 0)))
    in_box = (good_coords & lat.between(box["lat_min"], box["lat_max"])
              & lon.between(box["lon_min"], box["lon_max"]))
    is_unit = raw_df["unit"] == cfg["unit"]
    region_df = raw_df[in_box & is_unit].reset_index(drop=True)

    region_dir = OUTPUT_DIR / region / "realtime" / run_date
    region_dir.mkdir(parents=True, exist_ok=True)
    region_parquet = unique_path(region_dir / f"{run_stamp}.parquet")
    region_csv = region_parquet.with_suffix(".csv")
    region_df.to_parquet(region_parquet, engine="pyarrow", index=False)
    region_df.to_csv(region_csv, index=False, encoding="utf-8")

    # ---- decide whether the saved window start may move forward
    newest = max((r["captured_at"] for r in unique if r.get("captured_at")), default=None)
    advance = False
    new_watermark = None
    if stopped_reason == "complete":
        advance = True
        new_watermark = newest or run_start.strftime(TIME_FMT)
    elif time_order_ok and newest:
        advance = True          # an in-order prefix is safe to continue from
        new_watermark = newest
    if advance:
        cutoff = parse_time(new_watermark) - SEEN_KEEP
        seen_next = {k: v for k, v in seen.items() if v and parse_time(v) >= cutoff}
        for r in unique:
            if r.get("captured_at") and parse_time(r["captured_at"]) >= cutoff:
                seen_next[str(r["id"])] = r["captured_at"]
        save_state(region, {
            "last_captured_at": new_watermark,
            "seen": seen_next,
            "updated_at": run_start.strftime(TIME_FMT),
        })

    # ---- run log
    log = {
        "attribution": ATTRIBUTION,
        "status": "COMPLETE" if stopped_reason == "complete" else f"INCOMPLETE ({stopped_reason})",
        "run_started_utc": run_start.strftime(TIME_FMT),
        "seconds": round(time.monotonic() - t0, 1),
        "region": region,
        "box": box,
        "unit": cfg["unit"],
        "window_start_utc": captured_after,
        "window_end_utc": captured_before,
        "window_start_source": window_source,
        "pages_fetched": pages_ok,
        "pages_failed": pages_failed,
        "failure_detail": failure_detail,
        "stop_note": stop_note,
        "rows_returned_by_api": rows_returned,
        "rows_excluded_future_or_bad_time": len(excluded_times),
        "excluded_time_range": ([min(excluded_valid), max(excluded_valid)]
                                if excluded_valid else None),
        "rows_fetched_global": rows_fetched,
        "rows_duplicate_within_run": dup_in_run,
        "rows_skipped_seen_in_earlier_runs": skipped_seen,
        "raw_rows_written": int(len(raw_df)),
        "rows_with_bad_coordinates": int((~good_coords).sum()),
        "rows_not_matching_unit": int((~is_unit).sum()),
        "rows_in_box": int(len(region_df)),
        "pages_in_time_order": time_order_ok,
        "newest_captured_at": newest,
        "window_start_saved_for_next_run": new_watermark if advance else "not advanced",
        "files": {
            "raw_parquet": rel(raw_path),
            "region_parquet": rel(region_parquet),
            "region_csv": rel(region_csv),
        },
    }
    log_path = unique_path(region_parquet.with_suffix(".log.json"))   # same name stem as its Parquet/CSV
    log["files"]["run_log"] = rel(log_path)
    log_path.write_text(json.dumps(log, indent=2), encoding="utf-8")

    say()
    say("RUN LOG")
    for key, value in log.items():
        if key == "files":
            say("  files:")
            for name, path in value.items():
                say(f"    {name}: {path}")
        elif key == "box":
            say(f"  box: lat {value['lat_min']}..{value['lat_max']}, "
                f"lon {value['lon_min']}..{value['lon_max']}")
        else:
            say(f"  {key}: {value}")
    if len(region_df) == 0:
        say()
        say(f"  Note: 0 rows fell inside the {region} box in this window. "
            "That is a valid result, not an error.")
    return 0 if stopped_reason == "complete" else 1


def main(argv=None) -> int:
    load_dotenv(BASE_DIR / ".env")
    try:
        cfg = build_config(parse_args(argv))
    except ConfigError as exc:
        say(f"Setting problem: {exc}")
        return 2
    return run(cfg)


if __name__ == "__main__":
    sys.exit(main())
