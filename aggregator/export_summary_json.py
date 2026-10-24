#!/usr/bin/env python3
"""Export per-device JSON for the demo (reads saved files; makes NO requests).

PROPOSAL / prototype, not part of the ratified Safecast system.

From saved backfill files it writes, for each device (fixed unit, default cpm):
  * a "latest" card: the newest reading, and its percentile against THAT DEVICE'S OWN earlier
    readings over the last 7 days and the last 30 days
  * chart data: hourly medians (last 7 days, every hour present, gaps shown as null) and
    daily median/min/max/count (last 30 UTC days)

Rules built in (and tested):
  * Every block carries its unit and its time window.
  * Devices are NEVER compared with each other: there is no field that spans devices.
  * Units are never mixed: only the chosen unit is summarized; other units are counted and left out.
  * Below the minimum number of readings the numbers are null and is_reliable is false.
  * Place names come from the hand-written aggregator/sites.json and must say "(approx.)".

Files (never overwritten, except the ONE pointer latest.json, by design):
  output/<region>/export/<date>/<run>.latest.json          the card file (timestamped copy)
  output/<region>/export/<date>/<run>.device-<id>.json     chart data per device
  output/<region>/export/<date>/<run>.embed.json           everything in one file
  output/<region>/export/<date>/<run>.embed-script-tag.html   paste-ready <script> block for the demo HTML
  output/<region>/export/<date>/<run>.export.json          the run log
  output/<region>/export/latest.json                       POINTER: overwritten each run with the newest card file

These are descriptive statistics of raw detector counts, not a health or safety measure.

Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import summarize_devices as sd   # reuses the input expansion and the percentile method
import tokyo_aggregator as tk    # paths, attribution, time format

SCHEMA_VERSION = 1
DEFAULT_SITES = tk.BASE_DIR / "sites.json"
NOTE = ("Each device is compared only with its own past; devices are never compared with each other. "
        "Values are raw detector counts (cpm, counts per minute), not a dose and not a health measure.")
REQUIRED = ["id", "device_id", "value", "unit", "captured_at", "latitude", "longitude"]
EMBED_ID = "data-summary"


# ---------------------------------------------------------------- settings --

def parse_args(argv):
    p = argparse.ArgumentParser(description="Export per-device JSON (latest card, own-history percentiles, "
                                            "hourly and daily chart data) from saved backfill files.")
    p.add_argument("--input", nargs="+", required=True, help="one or more backfill .parquet files (globs allowed)")
    p.add_argument("--region", default=sd.DEFAULT_REGION, help="output folder name (default aizuwakamatsu)")
    p.add_argument("--sites", default=str(DEFAULT_SITES), help="hand-written site names (default aggregator/sites.json)")
    p.add_argument("--unit", default="cpm", help="the one unit to summarize (default cpm)")
    p.add_argument("--lookbacks", default="7,30", help="comma-separated days for the own-history percentiles (default 7,30)")
    p.add_argument("--hourly-days", type=int, default=7, help="days of hourly chart data (default 7)")
    p.add_argument("--daily-days", type=int, default=30, help="days of daily chart data (default 30)")
    p.add_argument("--min-readings", type=int, default=20, help="fewer readings than this in a day or a history = not reliable (default 20)")
    p.add_argument("--min-readings-hourly", type=int, default=6, help="fewer readings than this in an hour = not reliable (default 6)")
    return p.parse_args(argv)


def check_settings(args) -> list[int]:
    try:
        lookbacks = [int(x) for x in str(args.lookbacks).split(",") if x.strip()]
    except ValueError:
        raise tk.ConfigError("--lookbacks must be whole numbers of days, like 7,30")
    if not lookbacks or any(d < 1 or d > 365 for d in lookbacks):
        raise tk.ConfigError("--lookbacks must be whole numbers of days between 1 and 365")
    if not (1 <= args.hourly_days <= 31):
        raise tk.ConfigError("--hourly-days must be between 1 and 31")
    if not (1 <= args.daily_days <= 90):
        raise tk.ConfigError("--daily-days must be between 1 and 90")
    if args.min_readings < 1 or args.min_readings_hourly < 1:
        raise tk.ConfigError("the minimum number of readings must be at least 1")
    return list(dict.fromkeys(lookbacks))


def load_sites(path: Path) -> dict[int, tuple[str, str]]:
    """device_id -> (site_id, site name). Every name must say '(approx.)'."""
    if not path.exists():
        raise tk.ConfigError(f"sites file not found: {path}")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        sites = doc["sites"]
    except (ValueError, KeyError, TypeError):
        raise tk.ConfigError(f"{path.name} is not valid: it needs a 'sites' list")
    mapping: dict[int, tuple[str, str]] = {}
    for site in sites:
        try:
            site_id, name, devices = str(site["site_id"]), str(site["name"]), [int(d) for d in site["device_ids"]]
        except (KeyError, TypeError, ValueError):
            raise tk.ConfigError(f"{path.name}: each site needs site_id, name and device_ids")
        if "approx" not in name.lower():
            raise tk.ConfigError(f"{path.name}: the name {name!r} must say (approx.) because it is not from Safecast")
        for device in devices:
            if device in mapping:
                raise tk.ConfigError(f"{path.name}: device {device} is listed in two sites")
            mapping[device] = (site_id, name)
    return mapping


# -------------------------------------------------------------------- load --

def load(paths: list[Path], unit: str):
    frames = []
    for path in paths:
        frame = pd.read_parquet(path)
        missing = [c for c in REQUIRED if c not in frame.columns]
        if missing:
            raise tk.ConfigError(f"{path.name} is missing columns: {', '.join(missing)}")
        frames.append(frame[REQUIRED])
    df = pd.concat(frames, ignore_index=True)
    rows_read = len(df)
    df = df.drop_duplicates("id")
    rows_after_dedupe = len(df)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["t"] = pd.to_datetime(df["captured_at"], utc=True, errors="coerce")
    df = df.dropna(subset=["value", "t", "device_id", "unit"]).copy()
    df["device_id"] = df["device_id"].astype(int)
    other_unit = int((df["unit"] != unit).sum())          # never mixed in: counted and left out
    df = df[df["unit"] == unit].sort_values(["device_id", "t", "id"]).reset_index(drop=True)
    return df, rows_read, rows_after_dedupe, other_unit


# --------------------------------------------------------------- numbers ----

def clean(x):
    """A JSON-safe number: None for missing, an int when whole, else rounded."""
    if x is None:
        return None
    try:
        if pd.isna(x):
            return None
    except (TypeError, ValueError):
        pass
    x = float(x)
    return int(x) if x.is_integer() else round(x, 3)


def coord(x):
    """A latitude or longitude, kept to 6 decimals (about 0.1 m). clean() would round to 3 (about 100 m)."""
    return None if x is None or pd.isna(x) else round(float(x), 6)


def iso(ts) -> str:
    return pd.Timestamp(ts).strftime(tk.TIME_FMT)


def own_history(group: pd.DataFrame, latest_t, latest_v: float, lookbacks: list[int], min_n: int) -> list[dict]:
    """Percentile of the latest reading against THIS device's own earlier readings, per lookback window."""
    earlier = group[group["t"] < latest_t]
    out = []
    for days in lookbacks:
        start = latest_t - pd.Timedelta(days=days)
        hist = earlier[earlier["t"] >= start]
        n = len(hist)
        reliable = n >= min_n
        pct = med = None
        if reliable:
            below = int((hist["value"] < latest_v).sum())
            equal = int((hist["value"] == latest_v).sum())
            pct = round(100.0 * (below + 0.5 * equal) / n, 1)
            med = clean(hist["value"].median())
        out.append({
            "window_label": f"last {days} days", "window_start": iso(start), "window_end": iso(latest_t),
            "n_readings": n, "median_value": med, "percentile_rank": pct, "is_reliable": reliable,
            "covers_full_window": bool(n and hist["t"].min() <= start + pd.Timedelta(hours=1)),
        })
    return out


def hourly_block(group: pd.DataFrame, latest_t, days: int, min_n: int, unit: str) -> dict:
    last_hour = latest_t.floor("h")
    grid = pd.date_range(end=last_hour, periods=days * 24, freq="h", tz="UTC")
    per = group.groupby(group["t"].dt.floor("h"))["value"].agg(n="size", med="median")
    points = []
    for hour in grid:
        n = int(per["n"].get(hour, 0))
        reliable = n >= min_n
        points.append({"t": iso(hour), "n": n, "median": clean(per["med"].get(hour)) if reliable else None,
                       "is_reliable": reliable, "partial": bool(hour + pd.Timedelta(hours=1) > latest_t)})
    return {"unit": unit, "window_start": iso(grid[0]), "window_end": iso(grid[-1] + pd.Timedelta(hours=1)),
            "min_readings": min_n, "points": points}


def daily_block(group: pd.DataFrame, latest_t, days: int, min_n: int, unit: str) -> dict:
    last_day = latest_t.floor("D")
    grid = pd.date_range(end=last_day, periods=days, freq="D", tz="UTC")
    per = group.groupby(group["t"].dt.floor("D"))["value"].agg(n="size", med="median", lo="min", hi="max")
    points = []
    for day in grid:
        n = int(per["n"].get(day, 0))
        reliable = n >= min_n
        points.append({"date": day.strftime("%Y-%m-%d"), "n": n,
                       "median": clean(per["med"].get(day)) if reliable else None,
                       "min": clean(per["lo"].get(day)) if reliable else None,
                       "max": clean(per["hi"].get(day)) if reliable else None,
                       "is_reliable": reliable, "partial": bool(day + pd.Timedelta(days=1) > latest_t)})
    return {"unit": unit, "window_start": iso(grid[0]), "window_end": iso(grid[-1] + pd.Timedelta(days=1)),
            "min_readings": min_n, "points": points}


# ------------------------------------------------------------------- files --

def dumps(obj, compact: bool) -> str:
    """Strict JSON (NaN is an error). '<' is escaped so the text is safe inside a <script> tag."""
    text = json.dumps(obj, allow_nan=False, ensure_ascii=True,
                      separators=(",", ":") if compact else None, indent=None if compact else 2)
    return text.replace("<", "\\u003c")


def unique_stem(out_dir: Path, base: str) -> str:
    stem, n = base, 1
    while (out_dir / f"{stem}.export.json").exists():
        n += 1
        stem = f"{base}-{n}"
    return stem


def write_new(path: Path, text: str) -> Path:
    """Write a file that must not exist yet (never overwrites)."""
    if path.exists():
        raise tk.ConfigError(f"refusing to overwrite {path.name}")
    path.write_text(text, encoding="utf-8")
    return path


def run(args) -> int:
    lookbacks = check_settings(args)
    paths = sd.expand_inputs(args.input)
    sites = load_sites(Path(args.sites))
    df, rows_read, rows_after, other_unit = load(paths, args.unit)
    if df.empty:
        raise tk.ConfigError(f"no usable {args.unit} readings in the input files")

    now = datetime.now(timezone.utc)
    generated_at = now.strftime(tk.TIME_FMT)
    export_root = tk.OUTPUT_DIR / args.region / "export"
    out_dir = export_root / now.strftime("%Y-%m-%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = unique_stem(out_dir, now.strftime("%Y%m%dT%H%M%SZ"))
    rel_dir = out_dir.name

    device_cards, device_docs = [], {}
    for device, group in df.groupby("device_id"):
        group = group.sort_values(["t", "id"]).reset_index(drop=True)
        last = group.iloc[-1]
        latest_t, latest_v = last["t"], float(last["value"])
        site_id, site_name = sites.get(int(device), (None, "Unnamed site (approx. position only)"))
        positions = group[["latitude", "longitude"]].round(6).drop_duplicates()
        fixed = len(positions) == 1
        card = {
            "device_id": int(device), "site_id": site_id, "site_name": site_name, "name_is_approximate": True,
            "latitude": coord(last["latitude"]), "longitude": coord(last["longitude"]),
            "position_fixed": bool(fixed), "unit": args.unit,
            "latest": {"captured_at": iso(latest_t), "value": clean(latest_v)},
            "own_history": own_history(group, latest_t, latest_v, lookbacks, args.min_readings),
            "data_window": {"first_reading": iso(group["t"].min()), "last_reading": iso(latest_t), "n_readings": int(len(group))},
            "chart_file": f"{rel_dir}/{stem}.device-{int(device)}.json",
        }
        device_cards.append(card)
        device_docs[int(device)] = {
            "schema_version": SCHEMA_VERSION, "generated_at": generated_at, "credit": tk.ATTRIBUTION, "note": NOTE,
            "device_id": int(device), "site_id": site_id, "site_name": site_name, "unit": args.unit,
            "hourly": hourly_block(group, latest_t, args.hourly_days, args.min_readings_hourly, args.unit),
            "daily": daily_block(group, latest_t, args.daily_days, args.min_readings, args.unit),
        }

    present = {c["device_id"] for c in device_cards}
    site_list = []
    for site_id in dict.fromkeys(sid for sid, _n in sites.values()):
        members = sorted(d for d, (sid, _n) in sites.items() if sid == site_id and d in present)
        if members:
            site_list.append({"site_id": site_id, "name": next(n for sid, n in sites.values() if sid == site_id),
                              "name_is_approximate": True, "device_ids": members})
    latest_doc = {
        "schema_version": SCHEMA_VERSION, "generated_at": generated_at, "credit": tk.ATTRIBUTION, "note": NOTE,
        "region": args.region,
        "settings": {"unit": args.unit, "lookbacks_days": lookbacks, "min_readings": args.min_readings,
                     "min_readings_hourly": args.min_readings_hourly, "hourly_days": args.hourly_days,
                     "daily_days": args.daily_days, "timezone": "UTC"},
        "sites": site_list, "devices": device_cards,
    }
    embed_doc = {"schema_version": SCHEMA_VERSION, "generated_at": generated_at, "credit": tk.ATTRIBUTION, "note": NOTE,
                 "latest": latest_doc, "charts": {str(d): doc for d, doc in device_docs.items()}}

    files = {}
    latest_text = dumps(latest_doc, compact=False)
    files["latest"] = tk.rel(write_new(out_dir / f"{stem}.latest.json", latest_text))
    for device, doc in device_docs.items():
        files[f"device-{device}"] = tk.rel(write_new(out_dir / f"{stem}.device-{device}.json", dumps(doc, compact=True)))
    embed_text = dumps(embed_doc, compact=True)
    files["embed"] = tk.rel(write_new(out_dir / f"{stem}.embed.json", embed_text))
    files["embed_script_tag"] = tk.rel(write_new(
        out_dir / f"{stem}.embed-script-tag.html",
        f'<script type="application/json" id="{EMBED_ID}">{embed_text}</script>\n'))

    # THE ONE deliberate overwrite: the small pointer file. Every timestamped copy above is kept.
    pointer = export_root / "latest.json"
    previous = None
    if pointer.exists():
        try:
            previous = json.loads(pointer.read_text(encoding="utf-8")).get("generated_at")
        except (OSError, ValueError):
            previous = "unreadable"
    tmp = pointer.with_name("latest.json.tmp")
    tmp.write_text(latest_text, encoding="utf-8")
    tmp.replace(pointer)

    log = {
        "attribution": tk.ATTRIBUTION, "what": "per-device JSON export from saved files; no requests were made",
        "rule": "devices are never compared with each other; every block has a unit and a time window",
        "generated_at": generated_at, "inputs": [tk.rel(p.resolve()) for p in paths],
        "rows_read": rows_read, "rows_after_dedupe_by_id": rows_after,
        "rows_left_out_other_unit": other_unit, "rows_used": int(len(df)),
        "devices": sorted(present), "files": files,
        "pointer": {"path": tk.rel(pointer), "overwritten": previous is not None, "previous_generated_at": previous,
                    "points_to": files["latest"]},
        "sizes_bytes": {name: (tk.BASE_DIR.parent / rel).stat().st_size for name, rel in files.items()},
    }
    log_path = write_new(out_dir / f"{stem}.export.json", dumps(log, compact=False))

    tk.say("JSON EXPORT (saved files only, no requests)")
    tk.say(f"  {tk.ATTRIBUTION}")
    tk.say("  Each device is summarized on its own; devices are never compared with each other.")
    tk.say(f"  rows read {rows_read}, after dedupe {rows_after}, other-unit rows left out {other_unit}, used {len(df)}")
    for card in device_cards:
        w = {h["window_label"]: h for h in card["own_history"]}
        parts = [f"{label}: {('not enough data' if not h['is_reliable'] else str(h['percentile_rank']) + ' (of ' + str(h['n_readings']) + ')')}"
                 for label, h in w.items()]
        tk.say(f"  device {card['device_id']} ({card['site_name']}): latest {card['latest']['value']} {args.unit} "
               f"at {card['latest']['captured_at']}; percentile against its own history -> " + "; ".join(parts))
    tk.say("  files:")
    for name, rel in files.items():
        tk.say(f"    {name}: {rel}  ({log['sizes_bytes'][name]} bytes)")
    tk.say(f"    run log: {tk.rel(log_path)}")
    tk.say(f"    pointer (overwritten each run, by design): {log['pointer']['path']}"
           + (f"  (previous run: {previous})" if previous else "  (first run: created)"))
    return 0


def main(argv=None) -> int:
    try:
        return run(parse_args(argv))
    except tk.ConfigError as exc:
        tk.say(f"Setting problem: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
