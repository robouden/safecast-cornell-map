r"""Write current.json and b<current_build>/parents.json beside an existing tiles index.json.

One-off for builds made before the builder wrote these files (CONTRACT T-043, plan unit M-01).
Data credit: Safecast (CC0), https://safecast.org. The values in the files are derived aggregates.

Reads  : <v1>/index.json  (default %LOCALAPPDATA%/safecast-data/tiles/h3/v1/index.json)
Writes : <v1>/b<current_build>/parents.json, then <v1>/current.json (reusing build_h3_tiles.py)
Upload : --upload --env-file <path> sends exactly those two objects to bucket safecast-tiles under
         tiles/h3/v1/, parents.json first and current.json last. Credentials are read inside the
         process from the env file by archive/local/upload.py and are never printed.
         --dry-run prints keys, sizes and headers only (no credentials read, no network).

Run (PowerShell, repo root):
  archive/.venv/Scripts/python -I archive/tiles/make_pointer_from_index.py
  archive/.venv/Scripts/python -I archive/tiles/make_pointer_from_index.py --upload --dry-run --env-file C:\path\.env
  archive/.venv/Scripts/python -I archive/tiles/make_pointer_from_index.py --upload --env-file C:\path\.env
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "local"))   # -I does not add the script dir, so be explicit
import build_h3_tiles as B  # noqa: E402

BUCKET = "safecast-tiles"
PREFIX = "tiles/h3/v1/"
CURRENT_CACHE = "public, max-age=60"
PARENTS_CACHE = "public, max-age=31536000, immutable"


def default_index():
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        B.die("LOCALAPPDATA is not set; pass --index explicitly")
    return Path(base) / "safecast-data" / "tiles" / "h3" / "v1" / "index.json"


def plan_items(v1, index):
    """The two objects to upload, in upload order, with the headers they must carry."""
    build = index["current_build"]
    rows = [(v1 / f"b{build}" / "parents.json", f"{PREFIX}b{build}/parents.json", PARENTS_CACHE),
            (v1 / "current.json", f"{PREFIX}current.json", CURRENT_CACHE)]
    return [{"path": p, "key": k, "bytes": p.stat().st_size, "cache": c, "type": "application/json"}
            for p, k, c in rows]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--index", default=None, help="path to a local index.json")
    ap.add_argument("--upload", action="store_true", help="upload parents.json then current.json")
    ap.add_argument("--dry-run", action="store_true", help="with --upload: print keys, sizes, headers only")
    ap.add_argument("--env-file", default=None, help="env file holding the SAFECAST_S3_* variables")
    a = ap.parse_args(argv)
    if a.dry_run and not a.upload:
        B.die("--dry-run only applies with --upload")
    index_path = Path(a.index) if a.index else default_index()
    if not index_path.is_file():
        B.die(f"index not found: {index_path}")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    v1 = index_path.parent
    paths = B.write_pointer_files(v1, index)
    parents = B.parents_from_index(index)
    B.say(f"index {index_path}: current_build {index['current_build']}, {len(index['objects'])} objects")
    for w, by_res in parents.items():
        B.say(f"  window {w}: " + ", ".join(f"res {r}: {len(ids):,}" for r, ids in by_res.items()))
    for p in paths:
        B.say(f"wrote {p} ({p.stat().st_size:,} bytes)")
    if not a.upload:
        return 0

    items = plan_items(v1, index)
    import upload as U   # archive/local/upload.py
    for it in items:   # the uploader derives headers from the key; make sure it agrees with ours
        if U.cache_control(it["key"]) != it["cache"] or U.content_type(it["key"]) != it["type"]:
            B.die(f"upload.py would send different headers for {it['key']}; refusing")
    B.say(f"\nbucket {BUCKET}, {len(items)} objects, in this order:")
    for it in items:
        B.say(f"  {it['key']}  {it['bytes']:,} bytes  Content-Type: {it['type']}  Cache-Control: {it['cache']}")
    if a.dry_run:
        B.say("dry run: nothing sent, no credentials read")
        return 0
    if not a.env_file:
        B.die("--upload needs --env-file <path>")
    cfg = U.load_config(a.env_file)
    s3, _region = U.connect(cfg, BUCKET)
    results = []
    for it in items:   # sequential: parents.json must land before current.json
        r = U.upload_one(s3, BUCKET, it)
        B.say(f"  {r['result']}  {r['key']}  {r['bytes']:,} bytes")
        results.append(r)
        if r["result"].startswith("FAILED"):
            B.say("stopping: an earlier object failed, current.json is not uploaded")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
