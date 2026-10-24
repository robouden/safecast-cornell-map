#!/usr/bin/env python3
"""Per-device summaries of backfilled readings (reads saved files; makes NO requests).

PROPOSAL / prototype, not part of the ratified Safecast system.

For each device (and unit) it writes three tables:
  hourly : median cpm for each UTC hour
  daily  : median, min, max and count for each UTC day
  latest : the newest reading and its percentile against THAT DEVICE'S OWN earlier readings

Rules built in:
  * Every value carries its unit and its time window.
  * Devices are NEVER compared with each other (cpm is a raw detector count that differs between
    devices). There is no cross-device total, rank or average. A percentile only ever compares a
    device with its own past.
  * Units are never mixed: each unit is summarized separately.
  * Below the minimum number of readings the row is flagged not_enough_data and its numbers are
    left empty (a percentile is not computed). Nothing is guessed.

Percentile method: percentile_rank = 100 * (readings below the latest + half of the readings equal
to it) / (number of earlier readings). The latest reading itself is not in the history.

These are descriptive statistics of raw detector counts. They are not a health or safety measure.

Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import tokyo_aggregator as tk  # same folder: reuses paths, attribution and file-naming helpers

DEFAULT_REGION = "aizuwakamatsu"
REQUIRED = ["id", "device_id", "value", "unit", "captured_at"]


# ---------------------------------------------------------------- settings --

def parse_args(argv):
    p = argparse.ArgumentParser(
        description="Per-device hourly, daily and latest-reading summaries from saved backfill files.")
    p.add_argument("--input", nargs="+", required=True,
                   help="one or more backfill .parquet files (globs allowed)")
    p.add_argument("--region", default=DEFAULT_REGION, help="output folder name (default aizuwakamatsu)")
    p.add_argument("--min-readings", type=int, default=20,
                   help="fewer readings than this in a day, or in a device's history, = not enough data (default 20)")
    p.add_argument("--min-readings-hourly", type=int, default=6,
                   help="fewer readings than this in an hour = not enough data (default 6; "
                        "a 5-minute device gives about 12 an hour, so 20 would flag every hour)")
    return p.parse_args(argv)


def expand_inputs(items) -> list[Path]:
    paths: list[Path] = []
    for item in items:
        matches = sorted(glob.glob(item)) or ([item] if Path(item).exists() else [])
        if not matches:
            raise tk.ConfigError(f"no file matches {item!r}")
        paths.extend(Path(m) for m in matches)
    return list(dict.fromkeys(paths))


# -------------------------------------------------------------------- load --

def load(paths: list[Path]):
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
    return df.sort_values(["device_id", "unit", "t"]).reset_index(drop=True), rows_read, rows_after_dedupe


def stamp(series: pd.Series) -> pd.Series:
    return series.dt.strftime(tk.TIME_FMT)


# ------------------------------------------------------------------ tables --

def hourly_table(df: pd.DataFrame, min_n: int) -> pd.DataFrame:
    work = df.assign(window_start=df["t"].dt.floor("h"))
    out = (work.groupby(["device_id", "unit", "window_start"])["value"]
           .agg(n_readings="size", median_value="median").reset_index())
    out["window_end"] = out["window_start"] + pd.Timedelta(hours=1)
    out["not_enough_data"] = out["n_readings"] < min_n
    out.loc[out["not_enough_data"], "median_value"] = float("nan")
    out["window_start"], out["window_end"] = stamp(out["window_start"]), stamp(out["window_end"])
    return out[["device_id", "unit", "window_start", "window_end", "n_readings", "median_value", "not_enough_data"]]


def daily_table(df: pd.DataFrame, min_n: int) -> pd.DataFrame:
    work = df.assign(window_start=df["t"].dt.floor("D"))
    out = (work.groupby(["device_id", "unit", "window_start"])
           .agg(n_readings=("value", "size"), median_value=("value", "median"),
                min_value=("value", "min"), max_value=("value", "max"),
                first_reading=("t", "min"), last_reading=("t", "max")).reset_index())
    out["window_end"] = out["window_start"] + pd.Timedelta(days=1)
    out["not_enough_data"] = out["n_readings"] < min_n
    out.loc[out["not_enough_data"], ["median_value", "min_value", "max_value"]] = float("nan")
    for col in ("window_start", "window_end", "first_reading", "last_reading"):
        out[col] = stamp(out[col])
    return out[["device_id", "unit", "window_start", "window_end", "first_reading", "last_reading",
                "n_readings", "median_value", "min_value", "max_value", "not_enough_data"]]


def latest_table(df: pd.DataFrame, min_n: int) -> pd.DataFrame:
    rows = []
    for (device, unit), group in df.groupby(["device_id", "unit"]):
        group = group.sort_values("t")
        latest, history = group.iloc[-1], group.iloc[:-1]
        n_hist = len(history)
        enough = n_hist >= min_n
        pct = hist_median = None
        if enough:
            below = int((history["value"] < latest["value"]).sum())
            equal = int((history["value"] == latest["value"]).sum())
            pct = round(100.0 * (below + 0.5 * equal) / n_hist, 1)
            hist_median = float(history["value"].median())
        rows.append({
            "device_id": int(device), "unit": unit,
            "latest_captured_at": latest["t"].strftime(tk.TIME_FMT), "latest_value": float(latest["value"]),
            "history_window_start": history["t"].min().strftime(tk.TIME_FMT) if n_hist else None,
            "history_window_end": history["t"].max().strftime(tk.TIME_FMT) if n_hist else None,
            "n_history": n_hist, "history_median_value": hist_median,
            "percentile_rank": pct, "not_enough_data": not enough,
        })
    return pd.DataFrame(rows)


# -------------------------------------------------------------------- save --

def unique_stem(out_dir: Path, base: str) -> str:
    """A file-name stem no earlier summary used (adds -2, -3 ... on a same-second collision)."""
    stem, n = base, 1
    while (out_dir / f"{stem}.summary.json").exists():
        n += 1
        stem = f"{base}-{n}"
    return stem


def save_table(table: pd.DataFrame, base: Path) -> dict:
    # base is e.g. ".../<stem>.hourly"; add the extension as text (with_suffix would replace ".hourly")
    csv_path = tk.unique_path(Path(f"{base}.csv"))
    table.to_csv(csv_path, index=False, encoding="utf-8")
    parquet_path = tk.unique_path(Path(f"{base}.parquet"))
    table.to_parquet(parquet_path, engine="pyarrow", index=False)
    return {"csv": tk.rel(csv_path), "parquet": tk.rel(parquet_path)}


def none_if_nan(value):
    return None if value is None or (isinstance(value, float) and value != value) else value


def run(args) -> int:
    paths = expand_inputs(args.input)
    if args.min_readings < 1 or args.min_readings_hourly < 1:
        raise tk.ConfigError("the minimum number of readings must be at least 1")
    df, rows_read, rows_after = load(paths)
    if df.empty:
        raise tk.ConfigError("no usable readings in the input files")

    hourly = hourly_table(df, args.min_readings_hourly)
    daily = daily_table(df, args.min_readings)
    latest = latest_table(df, args.min_readings)

    now = datetime.now(timezone.utc)
    out_dir = tk.OUTPUT_DIR / args.region / "summary" / now.strftime("%Y-%m-%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = unique_stem(out_dir, now.strftime("%Y%m%dT%H%M%SZ"))
    log_path = out_dir / f"{stem}.summary.json"
    files = {name: save_table(table, out_dir / f"{stem}.{name}")
             for name, table in (("hourly", hourly), ("daily", daily), ("latest", latest))}

    per_device = {}
    for (device, unit), group in df.groupby(["device_id", "unit"]):
        key = f"{device} ({unit})"
        h = hourly[(hourly["device_id"] == device) & (hourly["unit"] == unit)]
        d = daily[(daily["device_id"] == device) & (daily["unit"] == unit)]
        lt = latest[(latest["device_id"] == device) & (latest["unit"] == unit)].iloc[0].to_dict()
        per_device[key] = {
            "unit": unit, "n_readings": int(len(group)),
            "window_start": group["t"].min().strftime(tk.TIME_FMT), "window_end": group["t"].max().strftime(tk.TIME_FMT),
            "hours": int(len(h)), "hours_not_enough_data": int(h["not_enough_data"].sum()),
            "days": int(len(d)), "days_not_enough_data": int(d["not_enough_data"].sum()),
            "latest": {k: none_if_nan(v) for k, v in lt.items()},
        }

    log = {
        "attribution": tk.ATTRIBUTION,
        "what": "per-device summaries of saved readings; no requests were made",
        "rule": "devices are never compared with each other; every value has a unit and a time window",
        "percentile_method": "100 * (earlier readings below the latest + half of those equal to it) / earlier readings; "
                             "the latest reading is not in its own history",
        "settings": {"min_readings": args.min_readings, "min_readings_hourly": args.min_readings_hourly,
                     "timezone": "UTC"},
        "inputs": [tk.rel(p.resolve()) for p in paths],
        "rows_read": rows_read, "rows_after_dedupe_by_id": rows_after, "rows_used": int(len(df)),
        "per_device": per_device, "files": files,
    }
    log["files"]["log"] = tk.rel(log_path)
    log_path.write_text(json.dumps(log, indent=2, default=str), encoding="utf-8")

    tk.say("DEVICE SUMMARIES (saved files only, no requests)")
    tk.say(f"  {tk.ATTRIBUTION}")
    tk.say("  Each device is summarized on its own; devices are never compared with each other.")
    tk.say(f"  rows read {rows_read}, after dedupe by id {rows_after}, used {len(df)}")
    for key, info in per_device.items():
        lt = info["latest"]
        pct = "not enough data" if lt["not_enough_data"] else f"{lt['percentile_rank']} (of {lt['n_history']} earlier readings)"
        tk.say(f"  device {key}: {info['n_readings']} readings, {info['window_start']} to {info['window_end']}")
        tk.say(f"     hours {info['hours']} ({info['hours_not_enough_data']} not enough data), "
               f"days {info['days']} ({info['days_not_enough_data']} not enough data)")
        tk.say(f"     latest {lt['latest_value']:g} {lt['unit']} at {lt['latest_captured_at']}; "
               f"percentile against its own history: {pct}")
    tk.say("  files:")
    for name, paths_ in files.items():
        tk.say(f"    {name}: {paths_ if isinstance(paths_, str) else paths_['csv']}")
    return 0


def main(argv=None) -> int:
    try:
        return run(parse_args(argv))
    except tk.ConfigError as exc:
        tk.say(f"Setting problem: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
