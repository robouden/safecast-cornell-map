#!/usr/bin/env python3
"""Offline tests for the Cornell Safecast Aggregator API. No network, no credentials, no real server needed.

Run from the repository root (needs the packages in requirements.txt and requirements-dev.txt):
  aggregator\\.venv\\Scripts\\python aggregator\\api\\test_api.py

Everything it writes goes to temporary folders that are deleted afterwards.
Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from fastapi.testclient import TestClient  # noqa: E402

import app as api_app  # noqa: E402
import store  # noqa: E402
import sync_data  # noqa: E402

REAL = HERE / "data"
failures = []


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name + (f"   [{detail}]" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def strict(resp):
    def refuse(token):
        raise ValueError(f"non-JSON number {token}")
    return json.loads(resp.text, parse_constant=refuse)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, doc):
    Path(path).write_text(json.dumps(doc), encoding="utf-8")


def make_copy(tmp: Path) -> Path:
    dst = tmp / "data"
    shutil.copytree(REAL, dst)
    return dst


def edit(data: Path, fn):
    doc = read(data / "latest.json")
    fn(doc)
    write(data / "latest.json", doc)


def walk(node):
    if isinstance(node, dict):
        for k, v in node.items():
            yield k, v
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def client_for(data, **kw):
    return TestClient(api_app.create_app(data_dir=data, **kw))


def main() -> int:
    tmps = [tempfile.TemporaryDirectory() for _ in range(12)]
    T = [Path(t.name) for t in tmps]
    try:
        real = read(REAL / "latest.json")
        ids = sorted(d["device_id"] for d in real["devices"])
        c = client_for(REAL)

        print("== A: the real bundled data")
        r = c.get("/health")
        h = strict(r)
        check("/health: 200, status ok, version, device count", r.status_code == 200 and h["status"] == "ok" and h["version"] == store.__version__ and h["device_count"] == len(ids))
        check("/health: data_generated_at equals the snapshot's generated_at", h["data_generated_at"] == real["generated_at"])
        check("/health: newest_reading_at is the newest captured_at (freshness only)", h["newest_reading_at"] == max(d["latest"]["captured_at"] for d in real["devices"]))
        check("/health: the note says it is not a live feed", "not a live feed" in h["note"])
        check("/health: data_age_hours is gone; snapshot_age_hours and newest_reading_age_hours are numbers", "data_age_hours" not in h
              and all(isinstance(h[k], (int, float)) and h[k] >= 0 for k in ("snapshot_age_hours", "newest_reading_age_hours")))
        check("/health: the newest reading is at least as old as the snapshot (the readings cannot be newer than the file)",
              h["newest_reading_age_hours"] >= h["snapshot_age_hours"], str((h["snapshot_age_hours"], h["newest_reading_age_hours"])))
        from datetime import datetime, timezone
        fixed = datetime(2026, 10, 16, 21, 43, 0, tzinfo=timezone.utc)           # 8 hours after the snapshot
        hf = store.load_bundle(REAL).health(now=fixed)
        gen = datetime.fromisoformat(real["generated_at"].replace("Z", "+00:00"))
        newest_at = datetime.fromisoformat(h["newest_reading_at"].replace("Z", "+00:00"))
        check("/health arithmetic at a fixed 'now': snapshot age counts from data_generated_at",
              hf["snapshot_age_hours"] == round((fixed - gen).total_seconds() / 3600, 1), str(hf["snapshot_age_hours"]))
        check("/health arithmetic at a fixed 'now': newest-reading age counts from newest_reading_at (not from the snapshot)",
              hf["newest_reading_age_hours"] == round((fixed - newest_at).total_seconds() / 3600, 1)
              and hf["newest_reading_age_hours"] > hf["snapshot_age_hours"], str(hf))
        check("/health: the two ages differ by exactly the gap between the newest reading and the snapshot",
              abs((hf["newest_reading_age_hours"] - hf["snapshot_age_hours"]) - (gen - newest_at).total_seconds() / 3600) < 0.11)

        r = c.get("/sites")
        s = strict(r)
        check("/sites: 200 with at least one site", r.status_code == 200 and len(s["sites"]) >= 1)
        check("/sites: every name says (approx.) and name_is_approximate is true",
              all("(approx.)" in x["name"] and x["name_is_approximate"] is True for x in s["sites"]), str([x["name"] for x in s["sites"]]))
        check("/sites: site membership matches the data file",
              {x["site_id"]: sorted(d["device_id"] for d in x["devices"]) for x in s["sites"]} == {x["site_id"]: sorted(x["device_ids"]) for x in real["sites"]})
        check("/sites: devices carry position, fixed flag and unit", all({"latitude", "longitude", "position_fixed", "unit"} <= set(d) for x in s["sites"] for d in x["devices"]))
        check("/sites: credit and the never-compared note", "CC0" in s["credit"] and "never compared" in s["note"])

        r = c.get("/latest")
        lt = strict(r)
        check("/latest: 200, one card per device in device_id order, not ranked", r.status_code == 200 and [d["device_id"] for d in lt["devices"]] == ids)
        check("/latest: the newest reading carries its unit and time", all(d["latest"]["unit"] == "cpm" and d["latest"]["captured_at"] for d in lt["devices"]))
        check("/latest: every own-history window carries a unit and its time window, for 7 and 30 days",
              all(len(d["own_history"]) == 2 and all(h["unit"] == "cpm" and h["window_start"] and h["window_end"] for h in d["own_history"]) for d in lt["devices"])
              and {h["window_label"] for d in lt["devices"] for h in d["own_history"]} == {"last 7 days", "last 30 days"})
        by_id = {d["device_id"]: d for d in real["devices"]}
        check("/latest: percentiles, counts and medians equal the data file exactly",
              all((a["percentile_rank"], a["n_readings"], a["median_value"], a["is_reliable"]) == (b["percentile_rank"], b["n_readings"], b["median_value"], b["is_reliable"])
                  for d in lt["devices"] for a, b in zip(d["own_history"], by_id[d["device_id"]]["own_history"])))
        check("/latest: the internal chart_file name is not exposed", all("chart_file" not in d for d in lt["devices"]))
        check("/latest: credit, the never-compared note and approximate names", "Safecast" in lt["credit"] and "never compared" in lt["note"]
              and all("(approx.)" in d["site_name"] and d["name_is_approximate"] for d in lt["devices"]))
        banned = ("rank_among", "all_devices", "total", "combined", "across", "average", "mean_of_devices")
        keys = {k for k, _ in walk(lt)} | {k for k, _ in walk(s)}
        check("no key in /latest or /sites ranks, totals or combines devices", not any(any(b in k for b in banned) for k in keys), str(sorted(keys)))

        for kind, npoints in (("hourly", 168), ("daily", 30)):
            ok_all, eq_all, own_all, null_ok, blocks = True, True, True, True, True
            for i in ids:
                resp = c.get(f"/devices/{i}/{kind}")
                body = strict(resp)
                doc = read(sorted(REAL.rglob(f"*.device-{i}.json"))[-1])
                ok_all &= resp.status_code == 200 and len(body["points"]) == npoints
                eq_all &= body["points"] == doc[kind]["points"]
                own_all &= [v for k, v in walk(body) if k == "device_id"] == [i]
                null_ok &= all((p["is_reliable"] or p["median"] is None) and (kind == "hourly" or p["is_reliable"] or (p["min"] is None and p["max"] is None)) for p in body["points"])
                blocks &= body["unit"] == "cpm" and bool(body["window_start"]) and bool(body["window_end"]) and body["min_readings"] > 0 and "(approx.)" in body["site_name"] and "never compared" in body["note"]
            check(f"/devices/<id>/{kind}: 200 and {npoints} points for every device", ok_all)
            check(f"/devices/<id>/{kind}: the points equal the bundled chart file exactly", eq_all)
            check(f"/devices/<id>/{kind}: the response mentions only that one device", own_all)
            check(f"/devices/<id>/{kind}: unit, window, minimum and approximate name are present", blocks)
            check(f"/devices/<id>/{kind}: a point that is not reliable has null numbers (never a zero)", null_ok)
        hp = strict(c.get(f"/devices/{ids[0]}/hourly"))["points"]
        check("hourly: only the hour in progress is partial", [p["partial"] for p in hp].count(True) == 1 and hp[-1]["partial"])
        r = c.get("/devices/7/hourly")
        check("an unknown device id gives 404 and names the known ids", r.status_code == 404 and str(ids[0]) in r.json()["detail"])
        check("a device id that is not a whole number gives 422", c.get("/devices/abc/daily").status_code == 422)
        check("device id 0 and negative ids give 422", c.get("/devices/0/daily").status_code == 422 and c.get("/devices/-5/daily").status_code == 422)

        print("== B: 'not enough data' passes through as nulls, nothing is invented")
        dB = make_copy(T[0])
        def weaken(doc):
            h = doc["devices"][0]["own_history"][0]
            h.update({"is_reliable": False, "percentile_rank": None, "median_value": None, "n_readings": 5})
        edit(dB, weaken)
        cb = client_for(dB)
        got = strict(cb.get("/latest"))["devices"][0]["own_history"][0]
        check("an unreliable window is served as is_reliable false with null percentile and median",
              got["is_reliable"] is False and got["percentile_rank"] is None and got["median_value"] is None and got["n_readings"] == 5)

        print("== C: CORS, so the HTML prototype can call the API")
        r = c.get("/latest", headers={"Origin": "http://localhost:5173"})
        check("a page on another origin may read it (Access-Control-Allow-Origin: *)", r.headers.get("access-control-allow-origin") == "*")
        r = c.get("/latest", headers={"Origin": "null"})
        check("a page opened from a file (origin null) may read it", r.headers.get("access-control-allow-origin") == "*")
        check("no credentials are allowed (no cookies or logins involved)", "access-control-allow-credentials" not in r.headers)
        r = c.options("/latest", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
        check("a preflight for GET is answered 200 with GET allowed", r.status_code == 200 and "GET" in r.headers.get("access-control-allow-methods", ""))
        r = c.options("/latest", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
        check("a preflight asking for POST is refused", r.status_code == 400)
        cr = client_for(REAL, cors_origins=["https://demo.example"])
        check("with one allowed origin: that origin is allowed",
              cr.get("/latest", headers={"Origin": "https://demo.example"}).headers.get("access-control-allow-origin") == "https://demo.example")
        check("with one allowed origin: another origin gets no CORS header",
              "access-control-allow-origin" not in cr.get("/latest", headers={"Origin": "https://other.example"}).headers)
        old = os.environ.get("API_CORS_ORIGINS")
        os.environ["API_CORS_ORIGINS"] = "https://one.example, https://two.example"
        try:
            ce = TestClient(api_app.create_app(data_dir=REAL))
            check("API_CORS_ORIGINS sets the allowed origins (comma separated)",
                  ce.get("/latest", headers={"Origin": "https://two.example"}).headers.get("access-control-allow-origin") == "https://two.example"
                  and "access-control-allow-origin" not in ce.get("/latest", headers={"Origin": "https://three.example"}).headers)
        finally:
            if old is None:
                os.environ.pop("API_CORS_ORIGINS", None)
            else:
                os.environ["API_CORS_ORIGINS"] = old

        print("== D: read-only, and the documentation")
        routes = ["/health", "/sites", "/latest", f"/devices/{ids[0]}/hourly", f"/devices/{ids[0]}/daily"]
        check("POST, PUT, PATCH and DELETE are refused on every route (405)",
              all(c.request(m, p).status_code == 405 for p in routes for m in ("POST", "PUT", "PATCH", "DELETE")))
        oa = strict(c.get("/openapi.json"))
        check("the API is titled Cornell Safecast Aggregator API", oa["info"]["title"] == "Cornell Safecast Aggregator API")
        check("exactly the five documented routes exist, each GET only",
              set(oa["paths"]) == {"/health", "/sites", "/latest", "/devices/{device_id}/hourly", "/devices/{device_id}/daily"}
              and all(set(v) == {"get"} for v in oa["paths"].values()), str(sorted(oa["paths"])))
        check("the description states the rules (unit, never compared, not enough data, approximate, UTC)",
              all(w in oa["info"]["description"] for w in ("unit", "never compared", "Not enough data", "approximate", "UTC", "CC0")))
        r = c.get("/docs")
        check("/docs is served as a web page", r.status_code == 200 and "text/html" in r.headers["content-type"] and "swagger" in r.text.lower())
        r = c.get("/", follow_redirects=False)
        check("/ sends you to docs by a RELATIVE address (stays under Connect's path prefix)",
              r.status_code in (302, 307) and r.headers["location"] == "docs", r.headers.get("location", ""))
        r = c.get("/", follow_redirects=True)
        check("following the redirect from / lands on the docs page", r.status_code == 200 and str(r.url).endswith("/docs") and "swagger" in r.text.lower())
        check("the docs page loads openapi.json relatively, not from the site root",
              "url: 'openapi.json'" in r.text and "url: '/openapi.json'" not in r.text)

        print("== E: broken data is refused with a 503, not served")
        cases = {}
        d1 = make_copy(T[1]); (d1 / "latest.json").unlink(); cases["latest.json is missing"] = (d1, "not found")
        d2 = make_copy(T[2]); edit(d2, lambda doc: doc["devices"][0].update(site_name="Aizuwakamatsu, Fukushima")); cases["a place name without approx."] = (d2, "approx")
        d3 = make_copy(T[3]); edit(d3, lambda doc: doc["devices"][0].update(chart_file="../latest.json")); cases["a chart_file that leaves the folder"] = (d3, "inside the data folder")
        d4 = make_copy(T[4]); txt = (d4 / "latest.json").read_text(encoding="utf-8"); (d4 / "latest.json").write_text(txt.replace('"percentile_rank": ', '"percentile_rank": NaN, "x": ', 1), encoding="utf-8"); cases["NaN in the JSON"] = (d4, "valid JSON")
        d5 = make_copy(T[5]); sorted(d5.rglob("*.device-101.json"))[-1].unlink(); cases["a chart file is missing"] = (d5, "not found")
        d6 = make_copy(T[6]); edit(d6, lambda doc: doc["devices"][0].update(unit="usv")); cases["a unit that disagrees with its chart"] = (d6, "units do not agree")
        d7 = make_copy(T[7]); edit(d7, lambda doc: doc["devices"].append(copy.deepcopy(doc["devices"][0]))); cases["a device listed twice"] = (d7, "listed twice")
        d8 = make_copy(T[8]); edit(d8, lambda doc: doc.update(schema_version=99)); cases["an unexpected schema_version"] = (d8, "schema_version")
        d9 = make_copy(T[9]); edit(d9, lambda doc: doc["devices"][0]["own_history"][0].pop("window_end")); cases["a window with no end"] = (d9, "time window")
        for label, (dd, needle) in cases.items():
            cc = client_for(dd)
            hr, lr = cc.get("/health"), cc.get("/latest")
            check(f"{label}: /health and /latest answer 503 and say why",
                  hr.status_code == 503 and hr.json()["status"] == "error" and lr.status_code == 503 and needle in (hr.json().get("detail", "") + lr.json().get("detail", "")),
                  f"{hr.status_code} {hr.text[:160]}")
        cc = client_for(d1)
        check("with broken data every data route is 503 but /docs still works",
              all(cc.get(p).status_code == 503 for p in ("/sites", "/latest", f"/devices/{ids[0]}/hourly", f"/devices/{ids[0]}/daily")) and cc.get("/docs").status_code == 200)

        print("== F: one device never affects another")
        dF = make_copy(T[10])
        victim = ids[-1]
        def scale(doc):
            for d in doc["devices"]:
                if d["device_id"] == victim:
                    d["latest"]["value"] = d["latest"]["value"] * 1000
                    for h in d["own_history"]:
                        h["median_value"] = h["median_value"] * 1000 if h["median_value"] is not None else None
        edit(dF, scale)
        chart = sorted(dF.rglob(f"*.device-{victim}.json"))[-1]; cdoc = read(chart)
        for kind in ("hourly", "daily"):
            for p in cdoc[kind]["points"]:
                if p["median"] is not None:
                    p["median"] *= 1000
        write(chart, cdoc)
        cf = client_for(dF)
        a, b = strict(c.get("/latest"))["devices"], strict(cf.get("/latest"))["devices"]
        check("scaling one device 1,000-fold changes its own card", [x for x in b if x["device_id"] == victim][0]["latest"]["value"] != [x for x in a if x["device_id"] == victim][0]["latest"]["value"])
        check("...and changes nothing in the other devices' cards", [x for x in a if x["device_id"] != victim] == [x for x in b if x["device_id"] != victim])
        others = [i for i in ids if i != victim]
        check("...nor in their hourly and daily series", all(strict(c.get(f"/devices/{i}/{k}")) == strict(cf.get(f"/devices/{i}/{k}")) for i in others for k in ("hourly", "daily")))

        print("== G: no credentials, no network, nothing secret")
        src = {p.name: p.read_text(encoding="utf-8") for p in HERE.glob("*.py") if not p.name.startswith("test_")}
        cred = re.compile(r"supabase|boto3?|service[_-]?role|password|secret|api[_-]?key|bearer|authorization", re.I)
        netw = re.compile(r"^\s*(import|from)\s+(requests|urllib|http\.client|socket|httpx|aiohttp)\b", re.M)
        check("no source file mentions a database, bucket or credential", not any(cred.search(t) for t in src.values()), str([n for n, t in src.items() if cred.search(t)]))
        check("no source file imports a network client", not any(netw.search(t) for t in src.values()), str([n for n, t in src.items() if netw.search(t)]))
        env_keys = set(re.findall(r"os\.environ(?:\.get)?\(\s*[\"'](\w+)[\"']", "\n".join(src.values())))
        check("the only settings read from the environment are API_DATA_DIR and API_CORS_ORIGINS", env_keys == {"API_DATA_DIR", "API_CORS_ORIGINS"}, str(env_keys))
        saved = {k: os.environ.pop(k) for k in ("API_DATA_DIR", "API_CORS_ORIGINS") if k in os.environ}
        try:
            fresh = TestClient(api_app.create_app())
            check("with no environment settings at all the API starts and serves the bundled data", fresh.get("/health").status_code == 200)
        finally:
            os.environ.update(saved)

        print("== H: sync_data.py")
        export = T[11] / "export"
        shutil.copytree(REAL, export)
        data = T[11] / "api_data"
        res = sync_data.sync(export, data)
        check("first sync copies every chart file and the pointer", len(res["copied"]) == len(ids) and (data / "latest.json").exists())
        check("the synced folder loads and passes the API's checks", store.load_bundle(data).device_ids == ids)
        before = {p.name: p.read_bytes() for p in data.rglob("*.json")}
        res2 = sync_data.sync(export, data)
        check("a second sync skips identical chart files and rewrites the pointer", len(res2["skipped_identical"]) == len(ids) and not res2["copied"])
        new_dir = export / "2026-10-17"
        new_dir.mkdir()
        ptr = read(export / "latest.json")
        for card in ptr["devices"]:
            old = export / card["chart_file"]
            new = new_dir / old.name.replace("20261016T134300Z", "20261017T090000Z")
            doc = read(old); doc["generated_at"] = "2026-10-17T09:00:00Z"; write(new, doc)
            card["chart_file"] = f"2026-10-17/{new.name}"
        ptr["generated_at"] = "2026-10-17T09:00:00Z"
        write(export / "latest.json", ptr)
        res3 = sync_data.sync(export, data)
        after = {p.name: p.read_bytes() for p in data.rglob("*.json")}
        check("a newer export adds new timestamped files and leaves every old file byte-identical",
              len(res3["copied"]) == len(ids) and all(after[n] == b for n, b in before.items() if n != "latest.json"))
        check("the pointer now names the newer files", read(data / "latest.json")["generated_at"] == "2026-10-17T09:00:00Z" and store.load_bundle(data).latest["generated_at"] == "2026-10-17T09:00:00Z")
        victim_file = next((data / "2026-10-17").glob("*device-101.json"))
        victim_file.write_text("{}", encoding="utf-8")
        pointer_before = (data / "latest.json").read_bytes()
        try:
            sync_data.sync(export, data)
            refused = False
        except sync_data.SyncError as exc:
            refused = "refusing to overwrite" in str(exc)
        check("a different file with an existing name is refused, and nothing else is changed", refused and (data / "latest.json").read_bytes() == pointer_before)
        empty = T[11] / "empty_data"
        bad_export = T[11] / "bad_export"
        shutil.copytree(REAL, bad_export)
        sorted(bad_export.rglob("*device-101.json"))[-1].unlink()
        try:
            sync_data.sync(bad_export, empty)
            missing_refused = False
        except sync_data.SyncError as exc:
            missing_refused = "missing" in str(exc)
        check("a missing chart file stops the sync before anything is written", missing_refused and not empty.exists())
        trav = T[11] / "trav_export"
        shutil.copytree(REAL, trav)
        ptr2 = read(trav / "latest.json"); ptr2["devices"][0]["chart_file"] = "../x.json"; write(trav / "latest.json", ptr2)
        try:
            sync_data.sync(trav, T[11] / "trav_data")
            trav_refused = False
        except sync_data.SyncError:
            trav_refused = True
        check("a chart_file that leaves the folder is refused", trav_refused)
        check("main() returns exit code 2 on a sync problem", sync_data.main(["--export", str(T[11] / "nope"), "--data", str(T[11] / "x")]) == 2)
    finally:
        for t in tmps:
            t.cleanup()

    print()
    print("ALL PASS" if not failures else f"{len(failures)} FAILED: {failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
