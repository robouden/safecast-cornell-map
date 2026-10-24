"""Fetch the Safecast device registry (GET /devices.json, paged) into data/devices/devices.json.

Run:  python -I archive/devices/fetch_devices.py
Stdlib only. Stops at the first empty page. Writes devices sorted by id.
Data: Safecast (CC0 1.0), https://safecast.org
"""
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://api.safecast.org/devices.json"
MAX_PAGES = 500  # safety stop; the registry is a few hundred rows
OUT = Path(__file__).resolve().parents[2] / "data" / "devices" / "devices.json"
ATTRIBUTION = "Data: Safecast (CC0 1.0), https://safecast.org"


def get_page(page, retries=3):
    url = f"{BASE}?page={page}"
    req = urllib.request.Request(url, headers={"User-Agent": "safecast-fraser-labs-devices/1.0", "Accept": "application/json"})
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # network or JSON error
            print(f"page {page} attempt {attempt}/{retries} failed: {exc}", file=sys.stderr)
            if attempt == retries:
                raise
            time.sleep(2 * attempt)


def main():
    devices = {}
    pages = 0
    page = 1
    while page <= MAX_PAGES:
        rows = get_page(page)
        if not isinstance(rows, list):
            sys.exit(f"page {page}: expected a JSON list, got {type(rows).__name__}")
        if not rows:
            break
        pages += 1
        for r in rows:
            devices[r["id"]] = {k: r.get(k) for k in ("id", "manufacturer", "model", "sensor")}
        print(f"page {page}: {len(rows)} rows")
        page += 1
        time.sleep(0.5)
    else:
        sys.exit(f"stopped at MAX_PAGES={MAX_PAGES} without an empty page; refusing to write a partial file")

    out = {
        "source": BASE,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pages": pages,
        "count": len(devices),
        "attribution": ATTRIBUTION,
        "devices": [devices[k] for k in sorted(devices)],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"pages={pages} count={out['count']} -> {OUT}")


if __name__ == "__main__":
    main()
