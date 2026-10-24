"""Offline checks for collect.py (no network). Run: python test_collect.py"""
import os, sys, tempfile
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect

NOW = datetime(2026, 10, 16, 15, 0, 0, tzinfo=timezone.utc)
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok: fails.append(name)

def row(i, dev=101, lat=37.49, lon=139.93, minutes_ago=5, unit="cpm", value=40, t=None):
    return {"id": i, "device_id": dev, "latitude": lat, "longitude": lon, "unit": unit, "value": value,
            "captured_at": t or (NOW - timedelta(minutes=minutes_ago)).strftime(collect.TIME_FMT)}

class Resp:
    def __init__(self, code, data): self.status_code, self._d = code, data
    def json(self):
        if isinstance(self._d, Exception): raise self._d
        return self._d

class FakeSession:
    def __init__(self, pages, fail_page=None, code=500):
        self.pages, self.calls, self.headers, self.fail_page, self.code = pages, [], {}, fail_page, code
    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params), timeout))
        if self.fail_page == params["page"]: return Resp(self.code, [])
        i = params["page"] - 1
        return Resp(200, self.pages[i] if i < len(self.pages) else [])

sleeps, logs = [], []
def go(session, **kw):
    sleeps.clear(); logs.clear()
    return collect.run_job(now=NOW, session=session, sleep=sleeps.append, log=logs.append, **kw)

before = set(os.listdir(os.getcwd()))
# 1. two full pages then a short one, repeats and out-of-box rows
p1 = [row(i) for i in range(1, 101)]
p2 = [row(i) for i in range(101, 201)]; p2[0] = row(1)              # a repeat of id 1 on the next page
p3 = [row(300, dev=555, lat=35.68, lon=139.69), row(301, lat=51.5, lon=-0.1), row(302, unit="usv"), row(303, lat=0, lon=0)]
s = FakeSession([p1, p2, p3]); r = go(s)
check("three pages fetched, status complete", r["pages_ok"] == 3 and r["status"] == "complete" and r["stop_reason"] == "complete", str(r["pages"]))
check("rows returned = 204", r["rows_returned"] == 204, r["rows_returned"])
check("the repeat of id 1 is removed", r["repeats_removed"] == 1 and r["rows_unique"] == 203, (r["repeats_removed"], r["rows_unique"]))
check("rows in the Japan box: 199 on device 101 + 1 in Tokyo; London, a usv row and (0,0) excluded", r["rows_in_box"] == 200, r["rows_in_box"])
check("per-device counts", {d["device_id"]: d["rows"] for d in r["per_device"]} == {101: 199, 555: 1}, str(r["per_device"]))
check("a pause between pages (2 pauses for 3 pages)", sleeps == [2.0, 2.0], str(sleeps))
check("window is the last 75 minutes ending at run start",
      r["captured_after"] == "2026-10-16T13:45:00Z" and r["captured_before"] == "2026-10-16T15:00:00Z", (r["captured_after"], r["captured_before"]))
# 2. what is sent to the API
ok_params = all(set(c[1]) == {"captured_after", "captured_before", "unit", "per_page", "page"} for c in s.calls)
check("every request is a GET to the Safecast measurements URL with time + unit + paging only (no latitude/longitude/distance)",
      ok_params and all(c[0] == collect.API_URL for c in s.calls) and all(c[2] == 60.0 for c in s.calls))
check("the request identifies itself with a User-Agent", "Cornell" in s.headers.get("User-Agent", ""))
# 3. future-dated rows
fut = [row(1, minutes_ago=5), row(2, t="2051-01-01T00:00:00Z"), row(3, t="2026-12-01T00:00:00Z"), row(4, t="garbage")]
r = go(FakeSession([fut]))
check("future-dated rows are excluded and counted; unreadable time counted separately",
      r["excluded_future"] == 2 and r["excluded_unreadable_time"] == 1 and r["rows_kept"] == 1, str((r["excluded_future"], r["excluded_unreadable_time"], r["rows_kept"])))
r = go(FakeSession([[row(i) for i in range(1, 100)] + [row(999, t="2049-05-05T00:00:00Z")], p1]))
check("backup guard: stops paging at a page with future-dated rows, marks the run incomplete", r["future_guard_hit"] and r["pages_ok"] == 1 and r["status"] == "INCOMPLETE", str(r["pages"]))
# 4. failures and caps
r = go(FakeSession([p1], fail_page=2))
check("a page that keeps failing stops the run, which says INCOMPLETE and keeps page 1",
      r["status"] == "INCOMPLETE" and r["stop_reason"] == "page failed" and r["pages_failed"] == 1 and r["rows_in_box"] == 100 and "page 2" in r["failure"], str(r["failure"]))
check("it retried 3 times with growing pauses before giving up (5, 15, 45 s)", [x for x in sleeps if x != 2.0] == [5, 15, 45], str(sleeps))
r = go(FakeSession([p1], fail_page=1, code=404))
check("an HTTP 404 is not retried", r["status"] == "INCOMPLETE" and "not retried" in r["failure"] and 5 not in sleeps, str(r["failure"]))
r = go(FakeSession([p1] * 10), max_pages=3)
check("the page cap stops the run and says so", r["pages_ok"] == 3 and r["stop_reason"] == "page cap" and r["status"] == "INCOMPLETE", str(r["stop_reason"]))
r = go(FakeSession([p1] * 10), max_minutes=0)
check("the time cap stops the run before any request", r["pages_ok"] == 0 and r["stop_reason"] == "time cap", str(r["stop_reason"]))
r = go(FakeSession([]))
check("an empty window is a valid, complete run with zero rows", r["status"] == "complete" and r["rows_in_box"] == 0 and r["per_device"] == [], str(r["status"]))
# 5. no files, no state
check("no files were written anywhere in the working folder", set(os.listdir(os.getcwd())) == before)
src = open(collect.__file__, encoding="utf-8").read()
import re
check("the source has no file writes, credentials, database or bucket code",
      not re.search(r"open\(|\.write\(|environ|getenv|supabase|boto|psycopg|\.post\(|\.put\(|\.delete\(", src))
print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
