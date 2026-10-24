#!/usr/bin/env python3
"""Offline test for export_summary_json.py. Uses FAKE readings: no network, no real data.

Run from the repository root:
  aggregator\\.venv\\Scripts\\python aggregator\\test_export_summary_json.py

Everything it writes goes to temporary folders that are deleted afterwards.
Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_summary_json as ex  # noqa: E402
import tokyo_aggregator as tk  # noqa: E402

LAST = datetime(2026, 10, 16, 7, 7, 3, tzinfo=timezone.utc)      # every device's newest reading
failures = []


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name + (f"   [{detail}]" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def fmt(when):
    return when.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def series(device, n, value_fn, id0, unit="cpm", lat=37.4947, lon=139.926, moving=False):
    """n readings, one every 5 minutes, the newest exactly at LAST."""
    rows = []
    for k in range(n):                       # k = 0 is the newest
        when = LAST - timedelta(minutes=5 * k)
        rows.append({"id": id0 + k, "device_id": device, "unit": unit, "value": float(value_fn(when, k)),
                     "captured_at": fmt(when),
                     "latitude": lat + (0.0001 * k if moving else 0.0), "longitude": lon + (0.0001 * k if moving else 0.0)})
    return rows


N30 = 288 * 30 + 24                          # a bit more than 30 days
CUT7 = LAST - timedelta(days=7)
H_FULL = (LAST - timedelta(days=2)).replace(minute=0, second=0)               # a complete hour (12 readings)
H_GAP = (LAST - timedelta(days=3)).replace(minute=0, second=0)                # an hour with no readings at all
D_SPARSE = (LAST - timedelta(days=5)).replace(hour=0, minute=0, second=0)     # a day with only 10 readings
D_FULL = (LAST - timedelta(days=10)).replace(hour=0, minute=0, second=0)      # a complete day (288 readings)


def build(scale12=1.0):
    rows = []
    cycle = series(11, N30, lambda t, k: 36 + (k % 5), 100_000)
    cycle = [r for r in cycle if not (H_GAP <= P(r["captured_at"]) < H_GAP + timedelta(hours=1))]
    kept_sparse, in_sparse = [], 0
    for r in sorted(cycle, key=lambda r: r["captured_at"]):                       # keep 10 readings of D_SPARSE
        t = P(r["captured_at"])
        if D_SPARSE <= t < D_SPARSE + timedelta(days=1):
            in_sparse += 1
            if in_sparse > 10:
                continue
        kept_sparse.append(r)
    rows += kept_sparse
    rows += series(12, N30, lambda t, k: (5 if t < CUT7 else 50) * scale12, 200_000, lat=37.4947)    # step change
    rows += series(13, 10, lambda t, k: 20 + k, 300_000, lat=35.0, lon=136.0)                       # sparse
    rows += series(14, 288, lambda t, k: 15 + (k % 3), 400_000, lat=34.0, lon=135.0, moving=True)   # moving
    rows += series(15, 288 * 2, lambda t, k: 12, 500_000, lat=31.8, lon=130.3)                      # only 2 days
    rows += series(15, 30, lambda t, k: 0.1, 600_000, unit="usv", lat=31.8, lon=130.3)              # another unit
    return pd.DataFrame(rows)


def P(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def pct(values, v):
    below = sum(1 for x in values if x < v)
    equal = sum(1 for x in values if x == v)
    return round(100.0 * (below + 0.5 * equal) / len(values), 1)


def median(values):
    s = sorted(values)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2


def strict_load(path):
    def refuse(token):
        raise ValueError(f"non-JSON number {token}")
    return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=refuse)


def go(outdir, files, sites, extra=()):
    tk.OUTPUT_DIR = outdir
    tk.fetch_page = lambda *a, **k: (_ for _ in ()).throw(AssertionError("a network function was called"))
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = ex.main(["--input", *[str(f) for f in files], "--sites", str(sites), *extra])
    return code, buffer.getvalue()


def newest(outdir, pattern):
    return sorted(outdir.rglob(pattern), key=lambda p: p.name)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main() -> int:
    tmp = [tempfile.TemporaryDirectory() for _ in range(6)]
    t_in, t_a, t_b, t_c, t_d, t_e = (Path(t.name) for t in tmp)
    try:
        data = build()
        f_all = t_in / "all.parquet"
        data.to_parquet(f_all, index=False)
        sites = t_in / "sites.json"
        sites.write_text(json.dumps({"sites": [
            {"site_id": "s1", "name": "Test town (approx.), site 1", "device_ids": [11, 12]},
            {"site_id": "s2", "name": "Other town (approx.)", "device_ids": [13]}]}), encoding="utf-8")

        print("== A: files, schema and strict JSON")
        code, out = go(t_a, [f_all], sites)
        check("exit 0", code == 0, out[-300:])
        root = t_a / sd_region() / "export"
        latest = strict_load(root / "latest.json")
        stamped = newest(t_a, "*.latest.json")
        check("one timestamped latest copy and the pointer exist", len(stamped) == 1 and (root / "latest.json").exists())
        check("pointer text equals the timestamped copy",
              (root / "latest.json").read_text(encoding="utf-8") == stamped[0].read_text(encoding="utf-8"))
        check("schema_version 1, credit and the never-compared note",
              latest["schema_version"] == 1 and "CC0" in latest["credit"] and "never compared" in latest["note"])
        check("devices listed in device_id order (not by value)", [d["device_id"] for d in latest["devices"]] == [11, 12, 13, 14, 15])
        check("only cpm is summarized; the usv rows are counted and left out",
              all(d["unit"] == "cpm" for d in latest["devices"]) and strict_load(newest(t_a, "*.export.json")[0])["rows_left_out_other_unit"] == 30)
        for path in list(t_a.rglob("*.json")):
            strict_load(path)
        check("every output .json file is strict JSON (no NaN)", True)
        card = {d["device_id"]: d for d in latest["devices"]}

        print("== B: own-history percentiles")
        rows11 = [(P(r["captured_at"]), r["value"]) for r in data.to_dict("records") if r["device_id"] == 11]
        lv = [v for t, v in rows11 if t == LAST][0]
        h7 = [v for t, v in rows11 if LAST - timedelta(days=7) <= t < LAST]
        h30 = [v for t, v in rows11 if LAST - timedelta(days=30) <= t < LAST]
        c11 = {h["window_label"]: h for h in card[11]["own_history"]}
        check("device 11 latest value and time", card[11]["latest"] == {"captured_at": "2026-10-16T07:07:03Z", "value": lv})
        check("device 11: percentile against its own last 7 days matches a hand calculation",
              c11["last 7 days"]["percentile_rank"] == pct(h7, lv) and c11["last 7 days"]["n_readings"] == len(h7))
        check("device 11: percentile against its own last 30 days matches a hand calculation",
              c11["last 30 days"]["percentile_rank"] == pct(h30, lv) and c11["last 30 days"]["n_readings"] == len(h30))
        check("device 11: the history median matches", c11["last 30 days"]["median_value"] == median(h30))
        c12 = {h["window_label"]: h for h in card[12]["own_history"]}
        rows12 = [(P(r["captured_at"]), r["value"]) for r in build().to_dict("records") if r["device_id"] == 12]
        h12_7 = [v for t, v in rows12 if LAST - timedelta(days=7) <= t < LAST]
        h12_30 = [v for t, v in rows12 if LAST - timedelta(days=30) <= t < LAST]
        check("device 12 (value 50 now, 5 before): 7-day percentile is 50.0 (ties) and 30-day is higher",
              c12["last 7 days"]["percentile_rank"] == 50.0 and c12["last 30 days"]["percentile_rank"] == pct(h12_30, 50.0)
              and c12["last 30 days"]["percentile_rank"] > 80, str((c12["last 7 days"]["percentile_rank"], c12["last 30 days"]["percentile_rank"])))
        in_window_incl_latest = sum(1 for t, v in rows12 if t >= LAST - timedelta(days=7))
        check("the latest reading is not part of its own history (n is one less than the readings in the window)",
              c12["last 7 days"]["n_readings"] == len(h12_7) == in_window_incl_latest - 1,
              f'{c12["last 7 days"]["n_readings"]} {len(h12_7)} {in_window_incl_latest}')
        c13 = card[13]["own_history"]
        check("device 13 (10 readings): not reliable, no percentile and no median in either window",
              all((not h["is_reliable"]) and h["percentile_rank"] is None and h["median_value"] is None for h in c13))
        c15 = card[15]["own_history"]
        check("device 15 (2 days of data): covers_full_window is false for 7 and 30 days; device 11 covers both",
              not c15[0]["covers_full_window"] and not c15[1]["covers_full_window"] and all(h["covers_full_window"] for h in card[11]["own_history"]))
        check("every own_history block has label, window start/end, n, flag",
              all({"window_label", "window_start", "window_end", "n_readings", "is_reliable"} <= set(h) for d in card.values() for h in d["own_history"]))

        print("== C: chart data")
        dev = {i: strict_load(newest(t_a, f"*.device-{i}.json")[0]) for i in (11, 12, 13, 14, 15)}
        d11 = dev[11]
        hp, dp = d11["hourly"]["points"], d11["daily"]["points"]
        check("hourly: 168 points, one hour apart, ending at the hour of the latest reading",
              len(hp) == 168 and hp[-1]["t"] == "2026-10-16T07:00:00Z"
              and all(P(hp[i + 1]["t"]) - P(hp[i]["t"]) == timedelta(hours=1) for i in range(167)))
        check("daily: 30 points on consecutive dates, ending on the date of the latest reading",
              len(dp) == 30 and dp[-1]["date"] == "2026-10-16"
              and all(P(dp[i + 1]["date"] + "T00:00:00Z") - P(dp[i]["date"] + "T00:00:00Z") == timedelta(days=1) for i in range(29)))
        full_hour = [v for t, v in rows11 if H_FULL <= t < H_FULL + timedelta(hours=1)]
        hh = next(p for p in hp if p["t"] == H_FULL.strftime("%Y-%m-%dT%H:%M:%SZ"))
        check("hourly: a full hour has n = 12 and the right median", hh["n"] == 12 and hh["median"] == median(full_hour) and hh["is_reliable"])
        gap = next(p for p in hp if p["t"] == H_GAP.strftime("%Y-%m-%dT%H:%M:%SZ"))
        check("hourly: an hour with no readings is present as n = 0, median null, not reliable (a gap, not a zero)",
              gap["n"] == 0 and gap["median"] is None and not gap["is_reliable"])
        check("hourly: only the hour holding the latest reading is partial (and it is not reliable: 2 readings)",
              [p["partial"] for p in hp].count(True) == 1 and hp[-1]["partial"] and hp[-1]["n"] == 2 and not hp[-1]["is_reliable"])
        full_day = [v for t, v in rows11 if D_FULL <= t < D_FULL + timedelta(days=1)]
        dd = next(p for p in dp if p["date"] == D_FULL.strftime("%Y-%m-%d"))
        check("daily: a full day has n = 288 and the right median, min and max",
              dd["n"] == 288 and (dd["median"], dd["min"], dd["max"]) == (median(full_day), min(full_day), max(full_day)) and dd["is_reliable"])
        sp = next(p for p in dp if p["date"] == D_SPARSE.strftime("%Y-%m-%d"))
        check("daily: a day with 10 readings is not reliable and its numbers are null",
              sp["n"] == 10 and not sp["is_reliable"] and sp["median"] is None and sp["min"] is None and sp["max"] is None)
        check("daily: only the date of the latest reading is partial", [p["partial"] for p in dp].count(True) == 1 and dp[-1]["partial"])
        for name in ("hourly", "daily"):
            b = d11[name]
            check(f"{name}: the block carries unit, window start/end and the minimum",
                  b["unit"] == "cpm" and b["window_start"] and b["window_end"] and b["min_readings"] in (6, 20))
        p13 = dev[13]["hourly"]["points"]
        reliable13 = [p for p in p13 if p["is_reliable"]]
        check("device 13 (10 readings) still gets the full 168-hour grid; only the hour with 8 readings is reliable, all others n = 0 or 2",
              len(p13) == 168 and len(reliable13) == 1 and reliable13[0]["n"] == 8 and reliable13[0]["t"] == "2026-10-16T06:00:00Z"
              and sorted({p["n"] for p in p13}) == [0, 2, 8], str(sorted({p["n"] for p in p13})))

        print("== D: sites, positions, and never comparing devices")
        check("mapped devices carry the site id and an (approx.) name",
              card[11]["site_id"] == "s1" and "(approx.)" in card[11]["site_name"] and card[13]["site_id"] == "s2")
        check("an unmapped device is an unnamed site", card[14]["site_id"] is None and "Unnamed" in card[14]["site_name"])
        check("sites list groups devices 11 and 12 and never merges their numbers",
              [s for s in latest["sites"] if s["site_id"] == "s1"][0]["device_ids"] == [11, 12])
        check("coordinates keep 6-decimal precision (37.4947 stays 37.4947, not 37.495; 139.926 stays 139.926)",
              card[11]["latitude"] == 37.4947 and card[11]["longitude"] == 139.926
              and card[13]["latitude"] == 35.0 and card[15]["latitude"] == 31.8, str((card[11]["latitude"], card[11]["longitude"])))
        check("position_fixed is true for fixed devices and false for the moving one",
              card[11]["position_fixed"] and card[13]["position_fixed"] and not card[14]["position_fixed"])
        def all_keys(node):
            if isinstance(node, dict):
                for k, v in node.items():
                    yield k
                    yield from all_keys(v)
            elif isinstance(node, list):
                for v in node:
                    yield from all_keys(v)
        keys = set(all_keys(latest)) | set(all_keys(dev[11]))
        check("no key anywhere ranks, totals or combines devices",
              not any(any(bad in k for bad in ("rank_among", "all_devices", "total", "combined", "across"))
                      for k in keys), str(sorted(keys)))
        write_parquet = t_in / "scaled.parquet"
        build(scale12=1000.0).to_parquet(write_parquet, index=False)
        code, _o = go(t_b, [write_parquet], sites)
        latest_b = strict_load(t_b / sd_region() / "export" / "latest.json")
        dev11_b = strict_load(newest(t_b, "*.device-11.json")[0])
        strip = lambda d: {k: v for k, v in d.items() if k not in ("generated_at", "chart_file")}
        check("scaling device 12's values 1000-fold changes nothing for device 11 or the others",
              all(strip(a) == strip(b) for a, b in zip(latest["devices"], latest_b["devices"]) if a["device_id"] != 12)
              and dev11_b["hourly"] == d11["hourly"] and dev11_b["daily"] == d11["daily"])
        check("device order is unchanged when values change", [d["device_id"] for d in latest_b["devices"]] == [11, 12, 13, 14, 15])

        print("== E: the pointer is the only overwrite")
        code, _o = go(t_c, [f_all], sites)
        before = {p: sha(p) for p in t_c.rglob("*") if p.is_file() and p.name != "latest.json"}
        pointer_before = (t_c / sd_region() / "export" / "latest.json").read_text(encoding="utf-8")
        code, _o = go(t_c, [write_parquet], sites)        # a second, different run in the same folder
        after = {p: sha(p) for p in t_c.rglob("*") if p.is_file() and p.name != "latest.json"}
        check("every file from run 1 is still there, byte for byte", all(p in after and after[p] == h for p, h in before.items()))
        check("run 2 added new, differently named files (2 timestamped latest copies now)", len(newest(t_c, "*.latest.json")) == 2 and len(after) > len(before))
        pointer_after = (t_c / sd_region() / "export" / "latest.json").read_text(encoding="utf-8")
        run2_latest = [p for p in set(after) - set(before) if p.name.endswith(".latest.json")]
        check("the pointer changed, and now equals run 2's own timestamped card file",
              pointer_after != pointer_before and len(run2_latest) == 1
              and pointer_after == run2_latest[0].read_text(encoding="utf-8"))
        log2 = [strict_load(p) for p in newest(t_c, "*.export.json")]
        check("the second run's log records the overwrite and the previous generated_at",
              any(l["pointer"]["overwritten"] and l["pointer"]["previous_generated_at"] for l in log2))
        check("the first run's log says the pointer was created", any(not l["pointer"]["overwritten"] for l in log2))
        check("the pointer's chart_file entries point at timestamped device files that exist",
              all((t_c / sd_region() / "export" / d["chart_file"]).exists() for d in json.loads(pointer_after)["devices"]))

        print("== F: the embed files for the demo HTML")
        embed = strict_load(newest(t_a, "*.embed.json")[0])
        tag = newest(t_a, "*.embed-script-tag.html")[0].read_text(encoding="utf-8")
        inner = tag[len('<script type="application/json" id="data-summary">'):-len("</script>\n")]
        check("embed: latest card plus charts for every device", embed["latest"]["devices"] and sorted(embed["charts"]) == ["11", "12", "13", "14", "15"])
        check("script tag file is a single <script> block", tag.startswith('<script type="application/json" id="data-summary">') and tag.endswith("</script>\n") and tag.count("</script>") == 1)
        check("no raw '<' inside the embedded JSON, and it parses back to the same document", "<" not in inner and json.loads(inner) == embed)
        check("sizes: each device file under 40 KB, embed under 200 KB",
              all(p.stat().st_size < 40_000 for p in t_a.rglob("*.device-*.json")) and newest(t_a, "*.embed.json")[0].stat().st_size < 200_000,
              str(sorted(p.stat().st_size for p in t_a.rglob("*.device-*.json"))))

        print("== G: settings and input checks")
        for label, extra, needle in [("--lookbacks 7,abc", ["--lookbacks", "7,abc"], "whole numbers"),
                                     ("--min-readings 0", ["--min-readings", "0"], "at least 1"),
                                     ("--hourly-days 0", ["--hourly-days", "0"], "between 1 and 31")]:
            code, out = go(t_d, [f_all], sites, extra)
            check(f"{label} is rejected (exit 2)", code == 2 and needle in out, out[-200:])
        code, out = go(t_d, [t_in / "nope.parquet"], sites)
        check("a missing input file is rejected (exit 2)", code == 2 and "no file matches" in out)
        code, out = go(t_d, [f_all], t_in / "nope.json")
        check("a missing sites file is rejected (exit 2)", code == 2 and "not found" in out)
        bad = t_in / "bad_sites.json"
        bad.write_text(json.dumps({"sites": [{"site_id": "x", "name": "Some town", "device_ids": [11]}]}), encoding="utf-8")
        code, out = go(t_d, [f_all], bad)
        check("a site name without (approx.) is rejected (exit 2)", code == 2 and "approx" in out)
        dup = t_in / "dup_sites.json"
        dup.write_text(json.dumps({"sites": [{"site_id": "x", "name": "A (approx.)", "device_ids": [11]},
                                             {"site_id": "y", "name": "B (approx.)", "device_ids": [11]}]}), encoding="utf-8")
        code, out = go(t_d, [f_all], dup)
        check("a device listed in two sites is rejected (exit 2)", code == 2 and "two sites" in out)
        check("rejected runs wrote nothing", not list(t_d.rglob("*.json")))
        code, out = go(t_e, [f_all], sites, ["--lookbacks", "3", "--hourly-days", "2", "--daily-days", "5", "--min-readings", "300"])
        e11 = strict_load(newest(t_e, "*.device-11.json")[0])
        check("settings change the output: 48 hourly points, 5 daily points, a 3-day window",
              len(e11["hourly"]["points"]) == 48 and len(e11["daily"]["points"]) == 5
              and strict_load(t_e / sd_region() / "export" / "latest.json")["devices"][0]["own_history"][0]["window_label"] == "last 3 days")
    finally:
        for t in tmp:
            t.cleanup()

    print()
    print("ALL PASS" if not failures else f"{len(failures)} FAILED: {failures}")
    return 0 if not failures else 1


def sd_region() -> str:
    return "aizuwakamatsu"


if __name__ == "__main__":
    sys.exit(main())
