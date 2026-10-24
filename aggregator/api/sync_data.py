"""Copy the newest export into this API's data/ folder (no network, no credentials).

PROPOSAL / prototype, not part of the ratified Safecast system.

Reads the pointer file latest.json written by aggregator/export_summary_json.py, then copies it and every chart
file it names into aggregator/api/data/, keeping the same relative layout.

  * Timestamped chart files are never overwritten: an identical file is skipped, a different file with the same
    name stops the copy.
  * The ONE deliberate overwrite is data/latest.json, the pointer (written atomically).

Usage (from the repository root):
  aggregator\\.venv\\Scripts\\python aggregator\\api\\sync_data.py
  aggregator\\.venv\\Scripts\\python aggregator\\api\\sync_data.py --export <export folder> --data <data folder>

Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_EXPORT = HERE.parent / "output" / "aizuwakamatsu" / "export"
DEFAULT_DATA = HERE / "data"


class SyncError(Exception):
    pass


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sync(export_root: Path, data_dir: Path) -> dict:
    export_root, data_dir = Path(export_root), Path(data_dir)
    pointer = export_root / "latest.json"
    if not pointer.exists():
        raise SyncError(f"no latest.json in {export_root}; run export_summary_json.py first")
    try:
        doc = json.loads(pointer.read_text(encoding="utf-8"))
        cards = doc["devices"]
    except (ValueError, KeyError):
        raise SyncError("latest.json is not a valid export pointer")

    plan = []
    for card in cards:
        rel = card.get("chart_file")
        rel_path = Path(rel) if isinstance(rel, str) else None
        if rel_path is None or rel_path.is_absolute() or ".." in rel_path.parts:
            raise SyncError(f"device {card.get('device_id')}: chart_file {rel!r} must be a relative path")
        src = export_root / rel_path
        if not src.is_file():
            raise SyncError(f"device {card.get('device_id')}: {rel} is named by latest.json but is missing")
        dst = data_dir / rel_path
        if dst.exists() and _sha(dst) != _sha(src):
            raise SyncError(f"refusing to overwrite {rel}: it already exists in the data folder with different content")
        plan.append((rel, src, dst))

    copied, skipped = [], []
    for rel, src, dst in plan:                       # nothing is written until every file has been checked
        if dst.exists():
            skipped.append(rel)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        copied.append(rel)
    data_dir.mkdir(parents=True, exist_ok=True)
    tmp = data_dir / "latest.json.tmp"
    shutil.copyfile(pointer, tmp)
    tmp.replace(data_dir / "latest.json")           # the pointer: overwritten on purpose
    return {"generated_at": doc.get("generated_at"), "copied": copied, "skipped_identical": skipped, "pointer": "latest.json"}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Copy the newest export into the API's data folder.")
    p.add_argument("--export", default=str(DEFAULT_EXPORT), help="the export folder holding latest.json")
    p.add_argument("--data", default=str(DEFAULT_DATA), help="the API data folder")
    args = p.parse_args(argv)
    try:
        result = sync(Path(args.export), Path(args.data))
    except SyncError as exc:
        print(f"Sync problem: {exc}")
        return 2
    print("API DATA SYNC (files only, no network)")
    print(f"  snapshot generated_at: {result['generated_at']}")
    print(f"  chart files copied: {len(result['copied'])}  already there (identical): {len(result['skipped_identical'])}")
    for rel in result["copied"]:
        print(f"    + {rel}")
    print("  latest.json pointer overwritten (by design)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
