#!/usr/bin/env python3
"""Backfill the recent history of a few fixed devices (default: the three Aizuwakamatsu ones).

PROPOSAL / prototype, not part of the ratified Safecast system.

For each device it asks the public Safecast API for that device's readings between
captured_after (run start minus --days) and captured_before (the run start), one page of
100 at a time, with a polite pause between requests, and saves everything like the
aggregator does: Parquet + CSV + a run log under aggregator/output/<region>/backfill/.

Tests on 2026-10-16 showed device_id + a bounded time window answers in about 1 to 1.5 s a
page. It NEVER sends a location filter together with a time filter (that timed out every
time). It only sends read-only GET requests.

  --plan   prints the number of requests and the expected rows, makes NO requests, and stops.

Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

import tokyo_aggregator as tk  # same folder: reuses the fetch, retry and save helpers

DEFAULT_DEVICES = (101, 100361, 100362)   # the three fixed devices at Aizuwakamatsu, Fukushima
DEFAULT_REGION = "aizuwakamatsu"
MAX_DAYS = 60                             # a typo guard: more than this needs a deliberate code change
SECONDS_PER_REQUEST = 1.5                 # observed 0.2 to 1.7 s per page in the tests (plan only)


# ---------------------------------------------------------------- settings --

def parse_devices(text) -> list[int]:
    ids = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        if not re.fullmatch(r"\d+", part):
            raise tk.ConfigError(f"device id {part!r} is not a whole number")
        ids.append(int(part))
    if not ids:
        raise tk.ConfigError("give at least one device id")
    return list(dict.fromkeys(ids))   # drop repeats, keep order


def parse_args(argv):
    p = argparse.ArgumentParser(
        description="Backfill a few devices' recent history from Safecast (read-only). "
                    "Shared settings (AGG_PER_PAGE, AGG_PAUSE_SECONDS, AGG_TIMEOUT_SECONDS, AGG_UNIT) "
                    "can also come from aggregator/.env.")
    p.add_argument("--devices", help="comma-separated device ids (default 101,100361,100362)")
    p.add_argument("--days", type=float, help="how many days back (default 7)")
    p.add_argument("--region", help="output folder name (default aizuwakamatsu)")
    p.add_argument("--max-pages", type=int, help="page cap PER DEVICE (default 30)")
    p.add_argument("--max-minutes", type=float, help="stop the whole run after this many minutes (default 15)")
    p.add_argument("--assume-interval-seconds", type=float,
                   help="used only for the plan: seconds between a device's readings (default 300)")
    p.add_argument("--plan", action="store_true",
                   help="print the plan (requests, expected rows) and stop; makes NO requests")
    return p.parse_args(argv)


def build_config(args) -> dict:
    devices = parse_devices(tk.setting(args.devices, "AGG_BACKFILL_DEVICES", str,
                                       ",".join(str(d) for d in DEFAULT_DEVICES)))
    region = tk.setting(args.region, "AGG_BACKFILL_REGION", str, DEFAULT_REGION)
    if not re.fullmatch(r"[a-z0-9_-]+", region):
        raise tk.ConfigError("region name may only use lowercase letters, digits, - and _")
    cfg = {
        "devices": devices,
        "region": region,
        "days": tk.setting(args.days, "AGG_BACKFILL_DAYS", float, 7.0),
        "unit": tk.setting(None, "AGG_UNIT", str, "cpm"),
        "per_page": tk.setting(None, "AGG_PER_PAGE", int, 100),
        "max_pages": tk.setting(args.max_pages, "AGG_BACKFILL_MAX_PAGES", int, 30),
        "max_minutes": tk.setting(args.max_minutes, "AGG_BACKFILL_MAX_MINUTES", float, 15.0),
        "pause_seconds": tk.setting(None, "AGG_PAUSE_SECONDS", float, 2.0),
        "timeout_seconds": tk.setting(None, "AGG_TIMEOUT_SECONDS", float, 60.0),
        "assume_interval": tk.setting(args.assume_interval_seconds, "AGG_BACKFILL_INTERVAL", float, 300.0),
        "plan_only": bool(args.plan),
    }
    if not (0 < cfg["days"] <= MAX_DAYS):
        raise tk.ConfigError(f"days must be more than 0 and at most {MAX_DAYS}")
    if not (1 <= cfg["per_page"] <= 1000):
        raise tk.ConfigError("per_page must be between 1 and 1000")
    if cfg["max_pages"] < 1 or cfg["max_minutes"] <= 0 or cfg["assume_interval"] <= 0:
        raise tk.ConfigError("max pages, max minutes and the assumed interval must be positive")
    return cfg


# -------------------------------------------------------------------- plan --

def make_plan(cfg: dict) -> dict:
    """Numbers for the plan. The rows-per-device figure is an ASSUMPTION (see assume_interval)."""
    rows = round(cfg["days"] * 86400 / cfg["assume_interval"])
    pages_needed = rows // cfg["per_page"] + 1        # the last page is short or empty, which ends the loop
    pages = min(pages_needed, cfg["max_pages"])
    requests_total = pages * len(cfg["devices"])
    pauses = max(requests_total - 1, 0) * cfg["pause_seconds"]
    return {
        "devices": cfg["devices"], "days": cfg["days"], "assumed_interval_s": cfg["assume_interval"],
        "rows_per_device": rows, "pages_needed_per_device": pages_needed, "pages_per_device": pages,
        "capped": pages_needed > cfg["max_pages"], "requests_total": requests_total,
        "rows_total": rows * len(cfg["devices"]),
        "seconds_estimate": round(requests_total * SECONDS_PER_REQUEST + pauses),
    }


def print_plan(cfg: dict) -> None:
    plan = make_plan(cfg)
    tk.say("BACKFILL PLAN (no requests are made in plan mode)")
    tk.say(f"  {tk.ATTRIBUTION}")
    tk.say(f"  devices: {', '.join(str(d) for d in plan['devices'])}   window: the last {plan['days']:g} days")
    tk.say(f"  unit: {cfg['unit']}   per page: {cfg['per_page']}   pause between requests: {cfg['pause_seconds']:g} s")
    tk.say(f"  assumed reading interval: {plan['assumed_interval_s']:g} s "
           "(observed: 303 s for device 100361; about 12 an hour for 101 and 100362)")
    tk.say(f"  expected rows per device: about {plan['rows_per_device']}   total: about {plan['rows_total']}")
    tk.say(f"  requests per device: {plan['pages_per_device']} (page cap {cfg['max_pages']})   "
           f"TOTAL requests: {plan['requests_total']}")
    tk.say(f"  rough time: about {plan['seconds_estimate']} s "
           f"(about {SECONDS_PER_REQUEST:g} s per request plus the pauses); time limit {cfg['max_minutes']:g} min")
    if plan["capped"]:
        tk.say(f"  WARNING: {plan['pages_needed_per_device']} pages per device are needed but the cap is "
               f"{cfg['max_pages']}, so each device would stop early. Raise --max-pages on purpose, or lower --days.")
    tk.say("  All requests would be read-only GETs: device_id + captured_after + captured_before + unit,")
    tk.say("  with no location filter. Results are saved under "
           f"aggregator/output/{cfg['region']}/backfill/<date>/.")


# --------------------------------------------------------------------- run --

def device_stats(rows: list[dict], days: float) -> dict:
    """Summary of one device's kept rows (sorted by capture time)."""
    times = sorted(tk.parse_time(r["captured_at"]) for r in rows)
    gaps = [(times[i + 1] - times[i]).total_seconds() for i in range(len(times) - 1)]
    out = {"first_captured_at": rows[0]["captured_at"] if rows else None,
           "last_captured_at": rows[-1]["captured_at"] if rows else None}
    if gaps:
        median = statistics.median(gaps)
        out.update({
            "median_seconds_between_readings": median,
            "largest_gap_seconds": max(gaps),
            "gaps_longer_than_2x_median": sum(1 for g in gaps if g > 2 * median),
        })
    out["readings_per_day"] = round(len(rows) / days, 1) if days else None
    out["distinct_positions"] = len({(r.get("latitude"), r.get("longitude")) for r in rows})
    out["cpm_min_median_max"] = ([min(r["value"] for r in rows), statistics.median(r["value"] for r in rows),
                                  max(r["value"] for r in rows)] if rows else None)
    return out


def run(cfg: dict) -> int:
    t0 = time.monotonic()
    run_start = datetime.now(timezone.utc)
    run_stamp = run_start.strftime("%Y%m%dT%H%M%SZ")
    run_date = run_start.strftime("%Y-%m-%d")
    window_start = run_start - timedelta(days=cfg["days"])
    captured_after = window_start.strftime(tk.TIME_FMT)
    captured_before = run_start.strftime(tk.TIME_FMT)
    future_cutoff = run_start + tk.FUTURE_TOLERANCE

    plan = make_plan(cfg)
    tk.say("Safecast device backfill (prototype, not ratified)")
    tk.say(f"  {tk.ATTRIBUTION}")
    tk.say(f"  devices: {', '.join(str(d) for d in cfg['devices'])}   region folder: {cfg['region']}")
    tk.say(f"  window: captured_after {captured_after}")
    tk.say(f"          captured_before {captured_before}  (the moment this run started)")
    tk.say(f"  plan: about {plan['requests_total']} requests, about {plan['rows_total']} rows "
           f"(an assumption); page cap {cfg['max_pages']} per device; time limit {cfg['max_minutes']:g} min")
    tk.say()

    session = requests.Session()
    session.headers["User-Agent"] = tk.USER_AGENT
    kept_rows: list[dict] = []
    per_device: dict[str, dict] = {}
    all_complete = True
    requests_made = 0
    out_of_time = False

    for index, device in enumerate(cfg["devices"]):
        key = str(device)
        if out_of_time:
            per_device[key] = {"status": "not_started", "stop_note": "the run's time limit was already reached"}
            all_complete = False
            continue
        fetched: list[dict] = []
        excluded_times: list = []
        rows_returned = other_device = pages_ok = 0
        stop, stop_note, failure = "complete", None, None
        page = 1
        while True:
            if page > cfg["max_pages"]:
                stop, stop_note = "max_pages", f"hit the {cfg['max_pages']}-page cap"
                break
            if time.monotonic() - t0 > cfg["max_minutes"] * 60:
                stop, stop_note = "time_budget", f"hit the {cfg['max_minutes']:g}-minute limit"
                out_of_time = True
                break
            params = {"device_id": device, "captured_after": captured_after,
                      "captured_before": captured_before, "unit": cfg["unit"],
                      "per_page": cfg["per_page"], "page": page}
            tk.say(f"  device {device} page {page}: requesting ...")
            requests_made += 1
            try:
                rows, seconds = tk.fetch_page(session, params, cfg["timeout_seconds"])
            except tk.FetchError as exc:
                stop, failure = "page_failed", f"page {page}: {exc}"
                tk.say(f"  device {device} page {page}: FAILED ({exc})")
                break
            pages_ok += 1
            rows_returned += len(rows)
            for row in rows:
                if row.get("device_id") != device:
                    other_device += 1          # the API returned another device's row: never keep it
                elif tk.classify_time(row.get("captured_at"), future_cutoff) != "ok":
                    excluded_times.append(row.get("captured_at"))   # backup guard: future or unreadable time
                else:
                    fetched.append(row)
            tk.say(f"  device {device} page {page}: {len(rows)} rows in {seconds:.1f}s")
            if len(rows) < cfg["per_page"]:
                break
            page += 1
            time.sleep(cfg["pause_seconds"])

        # dedupe by Safecast id, then summarize
        seen_ids, unique = set(), []
        for row in fetched:
            if row["id"] not in seen_ids:
                seen_ids.add(row["id"])
                unique.append(row)
        unique.sort(key=lambda r: r["captured_at"])
        info = {
            "status": "complete" if stop == "complete" else f"INCOMPLETE ({stop})",
            "stop_note": stop_note, "failure_detail": failure,
            "pages_fetched": pages_ok, "rows_returned_by_api": rows_returned,
            "rows_from_another_device_excluded": other_device,
            "rows_excluded_future_or_bad_time": len(excluded_times),
            "rows_duplicate": len(fetched) - len(unique), "rows_kept": len(unique),
            "pages_in_time_order": tk.in_time_order(fetched),
        }
        info.update(device_stats(unique, cfg["days"]))
        per_device[key] = info
        kept_rows.extend(unique)
        if stop != "complete":
            all_complete = False
        tk.say(f"  device {device}: {info['status']}, {len(unique)} rows kept")
        if index < len(cfg["devices"]) - 1 and not out_of_time:
            time.sleep(cfg["pause_seconds"])

    # ---- save, like the aggregator: Parquet + CSV + run log, never overwriting
    ingested_at = run_start.strftime(tk.TIME_FMT)
    frame = tk.to_frame(kept_rows, ingested_at)
    if len(frame):
        frame = frame.sort_values(["device_id", "captured_at"]).reset_index(drop=True)
    out_dir = tk.OUTPUT_DIR / cfg["region"] / "backfill" / run_date
    out_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = tk.unique_path(out_dir / f"{run_stamp}.parquet")
    csv_path = parquet_path.with_suffix(".csv")
    frame.to_parquet(parquet_path, engine="pyarrow", index=False)
    frame.to_csv(csv_path, index=False, encoding="utf-8")

    log = {
        "attribution": tk.ATTRIBUTION,
        "status": "COMPLETE" if all_complete else "INCOMPLETE (see devices)",
        "run_started_utc": captured_before,
        "seconds": round(time.monotonic() - t0, 1),
        "region": cfg["region"], "devices": cfg["devices"], "unit": cfg["unit"],
        "window_start_utc": captured_after, "window_end_utc": captured_before,
        "days": cfg["days"], "requests_made": requests_made,
        "plan_requests_estimate": plan["requests_total"], "plan_rows_estimate": plan["rows_total"],
        "rows_kept_total": int(len(frame)), "per_device": per_device,
        "files": {"parquet": tk.rel(parquet_path), "csv": tk.rel(csv_path)},
    }
    log_path = tk.unique_path(parquet_path.with_suffix(".log.json"))
    log["files"]["run_log"] = tk.rel(log_path)
    log_path.write_text(json.dumps(log, indent=2, default=str), encoding="utf-8")

    tk.say()
    tk.say("BACKFILL LOG")
    for name in ("status", "seconds", "requests_made", "plan_requests_estimate", "rows_kept_total",
                 "plan_rows_estimate"):
        tk.say(f"  {name}: {log[name]}")
    for dev, info in per_device.items():
        tk.say(f"  device {dev}: {info.get('status')}, rows kept {info.get('rows_kept', 0)}, "
               f"{info.get('first_captured_at')} -> {info.get('last_captured_at')}, "
               f"median gap {info.get('median_seconds_between_readings')} s, "
               f"gaps over 2x median {info.get('gaps_longer_than_2x_median')}")
    tk.say("  files:")
    for name, path in log["files"].items():
        tk.say(f"    {name}: {path}")
    return 0 if all_complete else 1


def main(argv=None) -> int:
    tk.load_dotenv(tk.BASE_DIR / ".env")
    try:
        cfg = build_config(parse_args(argv))
    except tk.ConfigError as exc:
        tk.say(f"Setting problem: {exc}")
        return 2
    if cfg["plan_only"]:
        print_plan(cfg)
        return 0
    return run(cfg)


if __name__ == "__main__":
    sys.exit(main())
