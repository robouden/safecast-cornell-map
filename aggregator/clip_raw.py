#!/usr/bin/env python3
"""Clip a SAVED raw file to a box, with no fetching.

PROPOSAL / prototype, not part of the ratified Safecast system.

Reads one raw Parquet file that tokyo_aggregator.py already saved, keeps the readings
inside a box, and writes Parquet + CSV + a log for that box, in the same layout the
aggregator uses. It never contacts Safecast or any other server.

Example (all of Japan, from a saved raw file):
  python aggregator/clip_raw.py --raw aggregator/output/raw/2026-10-16/<run>.parquet --region japan

Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import tokyo_aggregator as tk  # same folder: reuses presets, paths and file helpers


def parse_args(argv):
    p = argparse.ArgumentParser(description="Clip a saved raw file to a box (no fetching).")
    p.add_argument("--raw", required=True, help="path to a raw .parquet saved by tokyo_aggregator.py")
    p.add_argument("--region", required=True,
                   help="output folder name; presets: " + ", ".join(tk.REGIONS))
    for key in tk.BOX_KEYS:
        p.add_argument("--" + key.replace("_", "-"), type=float)
    p.add_argument("--unit", default="cpm", help="keep only this unit (default cpm)")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if not re.fullmatch(r"[a-z0-9_-]+", args.region):
        print("Setting problem: region name may only use lowercase letters, digits, - and _")
        return 2
    preset = tk.REGIONS.get(args.region, {})
    box = {}
    for key in tk.BOX_KEYS:
        value = getattr(args, key)
        if value is None:
            value = preset.get(key)
        if value is None:
            print(f"Setting problem: region {args.region!r} has no preset box; "
                  "give all four of --lat-min --lat-max --lon-min --lon-max")
            return 2
        box[key] = value
    if not (-90 <= box["lat_min"] < box["lat_max"] <= 90 and -180 <= box["lon_min"] < box["lon_max"] <= 180):
        print("Setting problem: the box edges are not valid latitudes/longitudes")
        return 2

    raw_path = Path(args.raw)
    if not raw_path.exists():
        print(f"Setting problem: {raw_path} does not exist")
        return 2
    raw = pd.read_parquet(raw_path)

    # Same rules as the aggregator: real coordinates, inside the box, the right unit.
    lat = pd.to_numeric(raw["latitude"], errors="coerce")
    lon = pd.to_numeric(raw["longitude"], errors="coerce")
    good_coords = (lat.notna() & lon.notna() & lat.between(-90, 90) & lon.between(-180, 180)
                   & ~((lat == 0) & (lon == 0)))
    in_box = (good_coords & lat.between(box["lat_min"], box["lat_max"])
              & lon.between(box["lon_min"], box["lon_max"]))
    is_unit = raw["unit"] == args.unit
    clipped = raw[in_box & is_unit].reset_index(drop=True)

    date_folder = raw_path.parent.name                      # YYYY-MM-DD, same as the raw file
    out_dir = tk.OUTPUT_DIR / args.region / "realtime" / date_folder
    out_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = tk.unique_path(out_dir / f"{raw_path.stem}.parquet")
    csv_path = parquet_path.with_suffix(".csv")
    clipped.to_parquet(parquet_path, engine="pyarrow", index=False)
    clipped.to_csv(csv_path, index=False, encoding="utf-8")

    times = clipped["captured_at"].dropna()
    log = {
        "attribution": tk.ATTRIBUTION,
        "what": "clipped from a saved raw file; nothing was fetched from Safecast",
        "fetched_from_safecast": False,
        "clipped_at_utc": datetime.now(timezone.utc).strftime(tk.TIME_FMT),
        "source_raw_file": tk.rel(raw_path.resolve()),
        "region": args.region,
        "box": box,
        "unit": args.unit,
        "rows_in_raw_file": int(len(raw)),
        "rows_with_bad_coordinates": int((~good_coords).sum()),
        "rows_not_matching_unit": int((~is_unit).sum()),
        "rows_in_box": int(len(clipped)),
        "captured_at_range_in_box": [times.min(), times.max()] if len(times) else None,
        "files": {"region_parquet": tk.rel(parquet_path), "region_csv": tk.rel(csv_path)},
    }
    log_path = tk.unique_path(parquet_path.with_suffix(".log.json"))   # same name stem as its Parquet/CSV
    log["files"]["run_log"] = tk.rel(log_path)
    log_path.write_text(json.dumps(log, indent=2), encoding="utf-8")

    print("CLIP LOG (no fetching)")
    for key, value in log.items():
        if key == "files":
            print("  files:")
            for name, path in value.items():
                print(f"    {name}: {path}")
        elif key == "box":
            print(f"  box: lat {value['lat_min']}..{value['lat_max']}, lon {value['lon_min']}..{value['lon_max']}")
        else:
            print(f"  {key}: {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
