#!/usr/bin/env python3
"""Offline test for summarize_devices.py. Uses FAKE readings: no network, no real data.

Run from the repository root:
  aggregator\\.venv\\Scripts\\python aggregator\\test_summarize_devices.py

Everything it writes goes to temporary folders that are deleted afterwards.
Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import contextlib
import io
import json
import math
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import summarize_devices as sd  # noqa: E402
import tokyo_aggregator as tk  # noqa: E402

failures = []


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name + (f"   [{detail}]" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def mk(device, unit, start, step_min, values, id0):
    rows = []
    for i, v in enumerate(values):
        when = start + timedelta(minutes=step_min * i)
        rows.append({"id": id0 + i, "device_id": device, "value": float(v), "unit": unit,
                     "captured_at": when.strftime("%Y-%m-%dT%H:%M:%S.000Z")})
    return rows


D1 = datetime(2026, 10, 10, 0, 0, tzinfo=timezone.utc)
D2 = datetime(2026, 10, 11, 0, 0, tzinfo=timezone.utc)


def build(scale_device2=1.0):
    rows = []
    rows += mk(1, "cpm", D1, 10, range(1, 26), 1000)                       # 25 readings on Oct 10
    rows += mk(1, "cpm", D2, 10, range(100, 110), 2000)                    # 10 readings on Oct 11
    rows += mk(1, "usv", D1, 60, [0.1, 0.2, 0.3], 2500)                    # another unit, same device
    rows += mk(2, "cpm", D1, 5, [v * scale_device2 for v in list(range(1, 30)) + [15]], 3000)   # latest = 15
    rows += mk(3, "cpm", D1, 5, range(10, 22), 4000)                       # only 12 readings
    rows += mk(4, "cpm", D1, 5, list(range(10, 35)) + [5], 5000)           # latest below all history
    rows += mk(5, "cpm", D1, 5, [7] * 25 + [7], 6000)                       # latest tied with all history
    return pd.DataFrame(rows)


def write_parquet(df, path):
    df.to_parquet(path, engine="pyarrow", index=False)


def go(outdir, files, extra=()):
    tk.OUTPUT_DIR = outdir
    tk.fetch_page = lambda *a, **k: (_ for _ in ()).throw(AssertionError("a network function was called"))
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = sd.main(["--input", *[str(f) for f in files], *extra])
    logs = sorted(outdir.rglob("*.summary.json"), key=lambda p: p.name)
    log = json.loads(logs[-1].read_text(encoding="utf-8")) if logs else None
    return code, log, buffer.getvalue(), logs


def table(outdir, name):
    files = sorted(outdir.rglob(f"*.{name}.parquet"))
    return pd.read_parquet(files[-1]), files


def row(df, **kw):
    mask = pd.Series(True, index=df.index)
    for k, v in kw.items():
        mask &= df[k] == v
    return df[mask]


def main() -> int:
    tmp = [tempfile.TemporaryDirectory() for _ in range(5)]
    t_in, t_out, t_out2, t_out3, t_out4 = (Path(t.name) for t in tmp)
    try:
        data = build()
        f_all = t_in / "all.parquet"
        write_parquet(data, f_all)

        print("== A: tables are correct")
        code, log, out, _ = go(t_out, [f_all])
        check("exit 0", code == 0)
        hourly, _f = table(t_out, "hourly")
        daily, _f = table(t_out, "daily")
        latest, _f = table(t_out, "latest")

        h = row(hourly, device_id=1, unit="cpm")
        h0 = row(h, window_start="2026-10-10T00:00:00Z")
        check("hourly: hour 0 median of 1..6 is 3.5, n = 6", float(h0["median_value"].iloc[0]) == 3.5 and int(h0["n_readings"].iloc[0]) == 6)
        check("hourly: hour 1 median of 7..12 is 9.5", float(row(h, window_start="2026-10-10T01:00:00Z")["median_value"].iloc[0]) == 9.5)
        h4 = row(h, window_start="2026-10-10T04:00:00Z")
        check("hourly: an hour with 1 reading is flagged and has no median",
              bool(h4["not_enough_data"].iloc[0]) and math.isnan(float(h4["median_value"].iloc[0])))
        check("hourly: window_end is exactly one hour after window_start",
              (pd.to_datetime(h["window_end"]) - pd.to_datetime(h["window_start"])).eq(pd.Timedelta(hours=1)).all())

        d1 = row(daily, device_id=1, unit="cpm")
        day1 = row(d1, window_start="2026-10-10T00:00:00Z").iloc[0]
        check("daily: 25 readings 1..25 give median 13, min 1, max 25, n 25, not flagged",
              (day1["median_value"], day1["min_value"], day1["max_value"], int(day1["n_readings"]), bool(day1["not_enough_data"])) == (13.0, 1.0, 25.0, 25, False))
        check("daily: coverage times are the first and last reading of the day",
              day1["first_reading"] == "2026-10-10T00:00:00Z" and day1["last_reading"] == "2026-10-10T04:00:00Z")
        day2 = row(d1, window_start="2026-10-11T00:00:00Z").iloc[0]
        check("daily: 10 readings are flagged not_enough_data and have no median/min/max",
              bool(day2["not_enough_data"]) and all(math.isnan(float(day2[c])) for c in ("median_value", "min_value", "max_value")))
        check("daily: window_end is one day after window_start",
              (pd.to_datetime(daily["window_end"]) - pd.to_datetime(daily["window_start"])).eq(pd.Timedelta(days=1)).all())

        print("== B: percentile of the latest reading against the device's OWN history")
        l1 = row(latest, device_id=1, unit="cpm").iloc[0]
        check("device 1: latest 109 is above all 34 earlier readings -> 100.0, history of 34",
              l1["latest_value"] == 109.0 and l1["percentile_rank"] == 100.0 and int(l1["n_history"]) == 34, str(dict(l1)))
        l2 = row(latest, device_id=2).iloc[0]
        check("device 2: latest 15 against history 1..29 -> (14 + 0.5) / 29 = 50.0",
              l2["latest_value"] == 15.0 and l2["percentile_rank"] == 50.0 and int(l2["n_history"]) == 29, str(dict(l2)))
        check("device 4: latest below every earlier reading -> 0.0", row(latest, device_id=4).iloc[0]["percentile_rank"] == 0.0)
        check("device 5: latest tied with every earlier reading -> 50.0", row(latest, device_id=5).iloc[0]["percentile_rank"] == 50.0)
        l3 = row(latest, device_id=3).iloc[0]
        check("device 3: 11 earlier readings is not enough data, so no percentile is computed",
              bool(l3["not_enough_data"]) and (l3["percentile_rank"] is None or math.isnan(float(l3["percentile_rank"]))))
        check("the latest reading is not in its own history (n_history = n - 1)", int(row(latest, device_id=5).iloc[0]["n_history"]) == 25)

        print("== C: units, windows, and never comparing devices")
        check("another unit is summarized separately, never mixed into cpm",
              len(row(latest, device_id=1)) == 2 and set(row(latest, device_id=1)["unit"]) == {"cpm", "usv"})
        usv = row(daily, device_id=1, unit="usv").iloc[0]
        check("the usv rows are flagged (3 readings) and do not change the cpm day", bool(usv["not_enough_data"]) and int(day1["n_readings"]) == 25)
        check("every row of every table has a unit", all(t["unit"].notna().all() for t in (hourly, daily, latest)))
        check("every hourly and daily row has window_start and window_end",
              all(t[c].notna().all() for t in (hourly, daily) for c in ("window_start", "window_end")))
        with_history = latest[latest["n_history"] > 0]
        check("every latest row has the time of the reading and its history window",
              latest["latest_captured_at"].notna().all() and with_history["history_window_start"].notna().all()
              and with_history["history_window_end"].notna().all())
        check("no output column ranks or totals across devices",
              not any(("rank_among" in c or "all_devices" in c or "total" in c) for t in (hourly, daily, latest) for c in t.columns))
        f_scaled = t_in / "scaled.parquet"
        write_parquet(build(scale_device2=1000.0), f_scaled)
        code, log2, out2, _ = go(t_out2, [f_scaled])
        hourly2, _f = table(t_out2, "hourly")
        daily2, _f = table(t_out2, "daily")
        latest2, _f = table(t_out2, "latest")
        same = lambda a, b: a[a.device_id != 2].reset_index(drop=True).equals(b[b.device_id != 2].reset_index(drop=True))
        check("changing device 2's values 1000-fold changes nothing for any other device",
              same(hourly, hourly2) and same(daily, daily2) and same(latest, latest2))
        check("the log states that devices are never compared", "never compared" in log["rule"])
        check("the log carries the Safecast CC0 credit", "Safecast" in log["attribution"] and "CC0" in log["attribution"])

        print("== D: inputs, settings and files")
        half1, half2 = data.iloc[: len(data) * 2 // 3], data.iloc[len(data) // 3:]     # overlapping halves
        f1, f2 = t_in / "p1.parquet", t_in / "p2.parquet"
        write_parquet(half1, f1)
        write_parquet(half2, f2)
        code, log3, out3, _ = go(t_out3, [f1, f2])
        check("overlapping input files are deduplicated by id",
              log3["rows_read"] > log3["rows_after_dedupe_by_id"] == len(data) and log3["rows_used"] == len(data),
              f'{log3["rows_read"]} {log3["rows_after_dedupe_by_id"]} {log3["rows_used"]}')
        hourly3, _f = table(t_out3, "hourly")
        check("results from two overlapping files equal results from one file", hourly3.reset_index(drop=True).equals(hourly.reset_index(drop=True)))
        code, log4, out4, logs = go(t_out, [f_all])
        files = sorted(t_out.rglob("*.parquet"))
        check("a second run in the same folder never overwrites (each table twice, all names unique)",
              len(files) == 6 and len({p.name for p in files}) == 6 and len(logs) == 2, str([p.name for p in files]))
        check("the three tables of one run have different names", len({Path(v["csv"]).name for k, v in log4["files"].items() if k != "log"}) == 3)
        code, _l, out5, _ = go(t_out2, [f_all], ["--min-readings", "0"])
        check("--min-readings 0 is rejected (exit 2)", code == 2 and "at least 1" in out5)
        code, _l, out6, _ = go(t_out2, [t_in / "nope.parquet"])
        check("a missing input file is rejected (exit 2)", code == 2 and "no file matches" in out6)
        code, log7, _o, _ = go(t_out4, [f_all], ["--min-readings", "30", "--min-readings-hourly", "5"])
        check("settings change the flags (30 readings: day 1 with 25 is now not enough data)",
              log7["per_device"]["1 (cpm)"]["days_not_enough_data"] == 2, str(log7["per_device"]["1 (cpm)"]))
    finally:
        for t in tmp:
            t.cleanup()

    print()
    print("ALL PASS" if not failures else f"{len(failures)} FAILED: {failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
