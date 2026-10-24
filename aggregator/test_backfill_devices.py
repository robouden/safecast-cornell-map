#!/usr/bin/env python3
"""Offline test for backfill_devices.py. Uses a FAKE Safecast API: no network, no real data.

Run from the repository root:
  aggregator\\.venv\\Scripts\\python aggregator\\test_backfill_devices.py

Everything it writes goes to temporary folders that are deleted afterwards.
Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backfill_devices as bf  # noqa: E402
import tokyo_aggregator as tk  # noqa: E402

DEVICES = (101, 100361, 100362)
now = datetime.now(timezone.utc)


def P(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def fmt(when):
    return when.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def row(rid, device, when, lat=37.4947, lon=139.926):
    return {"id": rid, "user_id": 9, "value": 30.0 + (rid % 7), "unit": "cpm", "location_name": None,
            "device_id": device, "original_id": None, "measurement_import_id": None,
            "captured_at": fmt(when), "height": 219.0, "devicetype_id": "Pointcast V1", "sensor_id": None,
            "station_id": None, "channel_id": None, "latitude": lat, "longitude": lon}


# 2000 readings per device, one every 300 s, ending about 17 minutes ago
data = {}
for k, dev in enumerate(DEVICES):
    start = now - timedelta(days=7) + timedelta(seconds=60)
    data[dev] = [row(5_000_000 + k * 10_000 + i, dev, start + timedelta(seconds=300 * i)) for i in range(2000)]
del data[100361][1000:1006]                                   # a 6-reading hole in device 100361
rogue = row(7_000_001, 999, now - timedelta(days=3))          # another device's row inside 101's results
future = row(7_000_002, 100362, datetime(2051, 4, 1, tzinfo=timezone.utc))   # a future-dated row

calls, sleeps = [], []


def make_fake(fail_on=None, include_future=True):
    def fake(session, params, timeout):
        calls.append(dict(params))
        dev = params["device_id"]
        after, before = P(params["captured_after"]), P(params["captured_before"])
        pool = [r for r in data[dev] if after <= P(r["captured_at"]) <= before]
        if dev == 101:
            pool = pool + [rogue]
        if dev == 100362 and include_future:
            pool = pool + [future]            # ignores captured_before on purpose
        pool.sort(key=lambda r: r["captured_at"])
        if fail_on and (dev, params["page"]) == fail_on:
            raise tk.FetchError("HTTP 500 after 3 retries")
        start = (params["page"] - 1) * params["per_page"]
        return pool[start:start + params["per_page"]], 0.01
    return fake


failures = []


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name + (f"   [{detail}]" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def go(outdir, argv=(), fake=None):
    calls.clear()
    sleeps.clear()
    tk.OUTPUT_DIR = outdir
    tk.fetch_page = fake or make_fake()
    tk.time.sleep = lambda seconds: sleeps.append(seconds)
    before = set(outdir.rglob("*.log.json"))
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = bf.main(list(argv))
    new = sorted(set(outdir.rglob("*.log.json")) - before)
    log = json.loads(new[0].read_text(encoding="utf-8")) if new else None
    return code, log, buffer.getvalue(), (new[0] if new else None)


def no_network(*args, **kwargs):
    raise AssertionError("a network function was called")


def main() -> int:
    tmp = [tempfile.TemporaryDirectory() for _ in range(5)]
    t1, t2, t3, t4, t5 = (Path(t.name) for t in tmp)
    try:
        print("== F1: --plan makes no requests, and bad settings are rejected")
        code, log, out, _ = go(t1, ["--plan"], fake=no_network)
        check("exit 0, no requests, no files", code == 0 and not calls and not list(t1.rglob("*")))
        check("plan says 63 requests and about 6048 rows", "TOTAL requests: 63" in out and "about 6048" in out)
        code, log, out, _ = go(t1, ["--plan", "--max-pages", "5"], fake=no_network)
        check("plan warns when the page cap is too low", "WARNING" in out and "TOTAL requests: 15" in out)
        code, log, out, _ = go(t1, ["--days", "0"], fake=no_network)
        check("days = 0 rejected (exit 2)", code == 2 and "Setting problem" in out)
        code, log, out, _ = go(t1, ["--devices", "101,abc"], fake=no_network)
        check("bad device id rejected (exit 2)", code == 2 and "not a whole number" in out)

        print("== F2: normal run, 3 devices x 7 days")
        code, log, out, logp = go(t2)
        # devices 101 and 100362 each return 2001 rows (21 pages); 100361 has a 6-row hole, 1994 rows (20 pages)
        check("62 requests made (21 + 20 + 21) and logged", len(calls) == 62 and log["requests_made"] == 62, str(len(calls)))
        check("requests per device are 21, 20, 21",
              [sum(1 for c in calls if c["device_id"] == dev) for dev in DEVICES] == [21, 20, 21])
        check("every request has device_id, captured_after, captured_before, unit",
              all({"device_id", "captured_after", "captured_before", "unit"} <= set(c) for c in calls))
        check("never any location parameters", all(not ({"latitude", "longitude", "distance"} & set(c)) for c in calls))
        check("captured_before is after captured_after", all(P(c["captured_before"]) > P(c["captured_after"]) for c in calls))
        check("devices requested in order 101, 100361, 100362",
              [c["device_id"] for c in calls][0] == 101 and [c["device_id"] for c in calls][21] == 100361
              and [c["device_id"] for c in calls][-1] == 100362)
        # 20 + 19 + 20 pauses between pages, plus 2 between devices = 61
        check("polite 2 s pause after every full page and between devices", sleeps.count(2.0) == 61, str(len(sleeps)))
        check("status COMPLETE, exit 0", code == 0 and log["status"] == "COMPLETE")
        d = log["per_device"]
        check("device 101: 2000 kept, other device's row excluded",
              d["101"]["rows_kept"] == 2000 and d["101"]["rows_from_another_device_excluded"] == 1)
        check("device 100362: 2000 kept, future row excluded by the backup guard",
              d["100362"]["rows_kept"] == 2000 and d["100362"]["rows_excluded_future_or_bad_time"] == 1)
        check("device 100361: 1994 kept (6 missing)", d["100361"]["rows_kept"] == 1994, str(d["100361"]["rows_kept"]))
        check("gap found on 100361 (about 7 x 300 s), none on 101",
              d["100361"]["gaps_longer_than_2x_median"] == 1 and abs(d["100361"]["largest_gap_seconds"] - 2100) < 1
              and d["101"]["gaps_longer_than_2x_median"] == 0)
        check("median gap is 300 s", d["101"]["median_seconds_between_readings"] == 300)
        check("one fixed position per device", all(d[k]["distinct_positions"] == 1 for k in d))
        check("pages in time order for all devices", all(d[k]["pages_in_time_order"] for k in d))
        check("rows_kept_total = 5994", log["rows_kept_total"] == 5994, str(log["rows_kept_total"]))
        parquet = logp.with_name(logp.name.replace(".log.json", ".parquet"))
        csv = parquet.with_suffix(".csv")
        check("Parquet, CSV and log share one name stem", parquet.exists() and csv.exists())
        frame = pd.read_parquet(parquet)
        check("Parquet: 5994 unique ids, all cpm, only the 3 devices",
              len(frame) == 5994 and frame["id"].is_unique and set(frame["unit"]) == {"cpm"}
              and set(frame["device_id"].astype(int)) == set(DEVICES))
        check("CSV: header + 5994 rows", sum(1 for _ in open(csv, encoding="utf-8")) == 5995)
        check("attribution in the log", "Safecast" in log["attribution"] and "CC0" in log["attribution"])
        code2, log2, _, logp2 = go(t2)
        check("a second run never overwrites (different file name)", logp2 is not None and logp2 != logp)

        print("== F3: the page cap stops each device early, the run continues")
        code, log, out, _ = go(t3, ["--max-pages", "5"])
        check("15 requests, exit 1, INCOMPLETE", len(calls) == 15 and code == 1 and log["status"].startswith("INCOMPLETE"), f"{len(calls)}, {code}")
        check("each device says max_pages with 500 rows",
              all("max_pages" in log["per_device"][k]["status"] and log["per_device"][k]["rows_kept"] == 500 for k in log["per_device"]))

        print("== F4: a failed page on one device does not stop the others")
        code, log, out, _ = go(t4, fake=make_fake(fail_on=(100361, 3), include_future=False))
        d = log["per_device"]
        check("exit 1", code == 1)
        check("device 100361: page_failed, keeps the 200 rows from pages 1-2",
              "page_failed" in d["100361"]["status"] and d["100361"]["rows_kept"] == 200 and "page 3" in d["100361"]["failure_detail"])
        check("devices 101 and 100362 still completed",
              d["101"]["status"] == "complete" and d["100362"]["status"] == "complete" and d["100362"]["rows_kept"] == 2000)

        print("== F5: the run's time limit")
        ticks = iter(range(0, 10_000_000, 30))
        real_monotonic = tk.time.monotonic
        tk.time.monotonic = lambda: next(ticks)
        try:
            code, log, out, _ = go(t5, ["--max-minutes", "1"])
        finally:
            tk.time.monotonic = real_monotonic
        d = log["per_device"]
        check("device 101 stopped by the time limit, the other two not started",
              "time_budget" in d["101"]["status"] and d["100361"]["status"] == "not_started"
              and d["100362"]["status"] == "not_started", str({k: v["status"] for k, v in d.items()}))
        check("exit 1 and the partial rows were still saved", code == 1 and log["rows_kept_total"] > 0 and list(t5.rglob("*.parquet")))
    finally:
        for t in tmp:
            t.cleanup()

    print()
    print("ALL PASS" if not failures else f"{len(failures)} FAILED: {failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
