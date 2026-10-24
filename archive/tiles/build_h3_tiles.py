"""H3 tile builder: local Parquet archive -> tiles/h3/v1 JSON objects (archive-spec.md section 5).

Reads  : <archive>/archive/v1/year=*/*.parquet  (default %LOCALAPPDATA%\\safecast-data\\archive)
Writes : <out>/h3/v1/b<run_id>/r{res}/{window}/{parent}.json, <out>/h3/v1/b<run_id>/parents.json,
         <out>/h3/v1/index.json and, last, <out>/h3/v1/current.json (the tiny pointer; section 5.4)
         (default <out> = %LOCALAPPDATA%\\safecast-data\\tiles; <out> plays the role of the
         bucket prefix "tiles/", so the index paths keep their "tiles/h3/v1/..." form).
No upload, no network except DuckDB's one-time INSTALL h3.

Statistics are computed from the raw rows of each cell (p50 / p95 are not mergeable, so no
resolution is built from its children). Work is chunked by res-0 parent, using an h3_r10 range
predicate so Parquet row-group statistics prune the scan, which keeps memory inside the limit.

Unit normalisation (decision D8a, plan section 5), applied to the tile only; the archive keeps
the original spelling:
    lower(trim(unit)) = 'cpm'                                   -> cpm
    trim(unit) = 'usv', or lower(trim(unit)) in
      'microsievert', 'usv/h', 'usv/hr'                         -> usv (factor 1)
    lower(trim(unit)) = 'nsv/h'                                 -> usv, value / 1000
    bare 'uSv' (any other case/spelling of usv without /h)      -> excluded (ambiguous)
Rows flagged negative_value, and rows whose (normalised) value is < 0, are excluded.

Run:  archive/.venv/Scripts/python archive/tiles/build_h3_tiles.py --bbox 24,122,46,146 --windows all
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

RUN_ID_RE = re.compile(r"^[0-9]{8}T[0-9]{6}Z$")
SCHEMA = "tiles/h3/v1"
INDEX_SCHEMA = "tiles/h3/v1/index"
PARENTS_SCHEMA = "tiles/h3/v1/parents"
CURRENT_SCHEMA = "tiles/h3/v1/current"
TILE_PATH = "tiles/h3/v1/b{build}/r{res}/{window}/{parent}.json"
NOTE_POINTER = "Values in the tiles are derived aggregates of Safecast readings, not raw Safecast readings."
OBJECT_PATH_RE = re.compile(r"^tiles/h3/v1/b([0-9]{8}T[0-9]{6}Z)/r([0-9]+)/([A-Za-z0-9]+)/([0-9a-z-]+)\.json$")
CREDIT = "Safecast (CC0)"
CREDIT_URL = "https://safecast.org"
NOTE = "Statistics of raw readings in their native unit; not converted; not raw Safecast readings."
NOTE_NORMALISED = (" Dose-rate unit usv includes readings normalised from the spellings microsievert, "
                   "uSv/h, usv/hr, uSv/hr (factor 1) and nSv/h (divided by 1000).")
BUDGET_BYTES = 256 * 1024
RECENT_DAYS = 1826
RES8_WINDOWS = ("all", "recent5y")   # decision D7a
DEFAULT_RES = (2, 4, 6, 8)
PARQUET_REL = Path("archive") / "v1" / "year=*" / "*.parquet"

# SQL fragments (column name `unit` is the archived spelling).
UNIT_PREFILTER = ("(lower(trim(unit)) IN ('cpm','microsievert','usv/h','usv/hr','nsv/h') "
                  "OR trim(unit) = 'usv')")
UNIT_CASE = ("CASE WHEN lower(trim(unit)) = 'cpm' THEN 'cpm' "
             "WHEN trim(unit) = 'usv' OR lower(trim(unit)) IN ('microsievert','usv/h','usv/hr','nsv/h') "
             "THEN 'usv' END")
VALUE_CASE = "CASE WHEN lower(trim(unit)) = 'nsv/h' THEN value / 1000.0 ELSE value END"


def say(msg):
    print(msg, flush=True)


def die(msg):
    print(f"ERROR: {msg}", file=sys.stderr, flush=True)
    sys.exit(2)


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def data_root():
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        die("LOCALAPPDATA is not set; pass --archive and --out explicitly")
    return Path(base) / "safecast-data"


# ----------------------------------------------------------------------------- SQL helpers

def window_clause(window, build_start):
    """SQL predicate on captured_at (plus the hive `year` column for pruning) for a window."""
    if window == "all":
        return "TRUE"
    if window == "recent5y":
        lo = build_start - timedelta(days=RECENT_DAYS)
        return (f"captured_at >= TIMESTAMPTZ '{iso(lo)}' AND captured_at <= TIMESTAMPTZ '{iso(build_start)}'")
    m = re.fullmatch(r"y(20[1-9][0-9])", window)
    if not m:
        die(f"bad window {window!r}")
    y = int(m.group(1))
    return (f"year = {y} AND captured_at >= TIMESTAMPTZ '{y}-01-01T00:00:00Z' "
            f"AND captured_at < TIMESTAMPTZ '{y + 1}-01-01T00:00:00Z'")


def bbox_clause(bbox):
    if not bbox:
        return "TRUE"
    a, b, c, d = bbox
    return f"latitude BETWEEN {a} AND {c} AND longitude BETWEEN {b} AND {d}"


def child_range(res, cell_hex_or_int, con):
    """[lo, hi] h3_r10 range containing every res-10 descendant of a cell of resolution `res`."""
    lo = con.execute("SELECT h3_cell_to_center_child(?, 10)", [cell_hex_or_int]).fetchone()[0]
    hi = lo | (((1 << (3 * (10 - res))) - 1) << 15)
    return lo, hi


def stats_sql(glob, res, lo, hi, bbox, wclause):
    parent_expr = f"h3_cell_to_parent(cell, {res - 4})" if res >= 4 else "cell"
    return f"""
SELECT {parent_expr} AS parent, cell, u AS unit, count(*) AS n,
       count(DISTINCT device_id) AS n_devices,
       count(*) FILTER (WHERE device_id IS NULL) AS n_device_null,
       avg(v) AS mean, quantile_cont(v, 0.5) AS p50, quantile_cont(v, 0.95) AS p95,
       min(v) AS vmin, max(v) AS vmax,
       strftime(max(captured_at), '%Y-%m-%dT%H:%M:%SZ') AS last_captured_at
FROM (
  SELECT h3_cell_to_parent(h3_r10, {res}) AS cell, {UNIT_CASE} AS u, {VALUE_CASE} AS v,
         device_id, captured_at
  FROM read_parquet('{glob}', hive_partitioning=true)
  WHERE h3_r10 BETWEEN {lo} AND {hi}
    AND {UNIT_PREFILTER}
    AND NOT list_contains(quality_flags, 'negative_value')
    AND value >= 0
    AND {bbox_clause(bbox)}
    AND {wclause}
) WHERE u IS NOT NULL
GROUP BY ALL"""


def approx_stats_sql(sql):
    return (sql.replace("quantile_cont(v, 0.5)", "approx_quantile(v, 0.5)")
               .replace("quantile_cont(v, 0.95)", "approx_quantile(v, 0.95)"))


def chunk_rows(con, cell, level, res, glob, bbox, wclause, log, state, tag):
    """Stats rows for every output cell (resolution `res`) under `cell` (resolution `level`).

    On a DuckDB out-of-memory error the chunk is split into its children down to `res`; only if a
    single output-resolution cell still does not fit does it fall back to approx_quantile, which
    is recorded in state["method"] and logged."""
    lo, hi = child_range(level, cell, con)
    sql = stats_sql(glob, res, lo, hi, bbox, wclause)
    try:
        return con.execute(sql).fetchall()
    except Exception as e:
        if "memory" not in str(e).lower():
            raise
    if level < res:
        rows = []
        for ch in con.execute("SELECT unnest(h3_cell_to_children(?, ?))", [cell, level + 1]).fetchall():
            rows.extend(chunk_rows(con, ch[0], level + 1, res, glob, bbox, wclause, log, state, tag))
        return rows
    log(f"  {tag}: cell {cell:x} does not fit in memory, using approx_quantile for it")
    state["method"] = "approx_quantile"
    return con.execute(approx_stats_sql(sql)).fetchall()


def connect(out, memory, threads):
    import duckdb
    tmp = Path(out) / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET memory_limit='{memory}'")
    con.execute(f"SET threads={threads}")
    con.execute("SET preserve_insertion_order=false")
    con.execute(f"SET temp_directory='{tmp.as_posix()}'")
    con.execute("SET TimeZone='UTC'")
    con.execute("INSTALL h3 FROM community")
    con.execute("LOAD h3")
    return con


# ----------------------------------------------------------------------------- JSON output

def num(x):
    """Round to 6 decimals; whole numbers become ints (smaller JSON, still a JSON number)."""
    x = round(float(x), 6)
    return int(x) if x == int(x) else x


def hexid(v):
    return f"{int(v):x}"


def make_record(row):
    _parent, cell, unit, n, nd, ndn, mean, p50, p95, vmin, vmax, last = row
    return {"h3": hexid(cell), "unit": unit, "n": int(n), "n_devices": int(nd), "n_device_null": int(ndn),
            "mean": num(mean), "p50": num(p50), "p95": num(p95), "min": num(vmin), "max": num(vmax),
            "last_captured_at": last}


def write_object(out, run_id, manifest_run_id, res, window, parent, records, budget):
    """Write one tile object (write-once). Returns the index entry."""
    records = sorted(records, key=lambda r: (r["h3"], r["unit"]))
    built_at = iso(utc_now())
    note = NOTE + (NOTE_NORMALISED if any(r["unit"] == "usv" for r in records) else "")
    obj = {"schema": SCHEMA, "res": res, "window": window, "parent": parent, "built_at": built_at,
           "run_id": run_id, "manifest_run_id": manifest_run_id, "derived": True, "credit": CREDIT,
           "credit_url": CREDIT_URL, "note": note, "records": records}
    data = json.dumps(obj, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    rel = f"h3/v1/b{run_id}/r{res}/{window}/{'all-cells' if res == 2 else parent}.json"
    dest = Path(out) / rel
    if dest.exists():
        raise FileExistsError(f"tile objects are write-once, refusing to rewrite {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".json.part")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    entry = {"path": f"tiles/{rel}", "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
             "records": len(records), "built_at": built_at}
    if len(data) > budget:
        entry["over_budget"] = True
    return entry


def plan_windows(windows, res, build_start, allow_res8_all):
    if res == 8 and not allow_res8_all:
        return [w for w in windows if w in RES8_WINDOWS]
    return list(windows)


def default_windows(build_start):
    return ["all"] + [f"y{y}" for y in range(2011, build_start.year + 1)] + ["recent5y"]


def check_disk(path, min_free_gb):
    free = shutil.disk_usage(path).free / 1e9
    if free < min_free_gb:
        die(f"free disk {free:.0f} GB on the output volume is below the {min_free_gb} GB floor; stopping")
    return free


# ----------------------------------------------------------------------------- pointer files

def window_sort_key(w):
    """all first, then yYYYY ascending, then recent5y, then anything else alphabetically."""
    if w == "all":
        return (0, "")
    if re.fullmatch(r"y[0-9]{4}", w):
        return (1, w)
    return (2, w) if w == "recent5y" else (3, w)


def parents_from_index(index):
    """{window: {res: sorted parent ids}} for every tile object listed in `index`.

    Res 2 is the single object `all-cells`, so its list is ["all-cells"]. Parent ids are the
    object file names, so a client requests exactly the objects that exist."""
    acc = {}
    for o in index["objects"]:
        m = OBJECT_PATH_RE.match(o["path"])
        if not m:
            raise ValueError(f"index path {o['path']!r} is not a tile object path")
        _build, res, window, parent = m.groups()
        acc.setdefault(window, {}).setdefault(int(res), set()).add(parent)
    return {w: {str(r): sorted(acc[w][r]) for r in sorted(acc[w])}
            for w in sorted(acc, key=window_sort_key)}


def make_parents(index):
    """parents.json: which parent ids have a tile object, by window then resolution."""
    return {"schema": PARENTS_SCHEMA, "build": index["current_build"], "built_at": index["built_at"],
            "derived": True, "credit": CREDIT, "credit_url": CREDIT_URL, "note": NOTE_POINTER,
            "parents": parents_from_index(index)}


def make_current(index):
    """current.json: the tiny pointer a browser fetches first (under 2 KB)."""
    parents = parents_from_index(index)
    build = index["current_build"]
    return {"schema": CURRENT_SCHEMA, "current_build": build, "previous_build": index["previous_build"],
            "built_at": index["built_at"],
            "resolutions": sorted({int(r) for w in parents.values() for r in w}),
            "windows": list(parents),
            "parents_path": f"tiles/h3/v1/b{build}/parents.json",
            "index_path": "tiles/h3/v1/index.json",
            "tile_path": TILE_PATH,
            "total_objects": len(index["objects"]),
            "credit": CREDIT, "credit_url": CREDIT_URL, "note": NOTE_POINTER}


def write_json_atomic(path, doc):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(json.dumps(doc, separators=(",", ":"), ensure_ascii=True).encode("ascii"))
    os.replace(tmp, path)
    return path


def write_pointer_files(v1_dir, index, which=("parents", "current")):
    """Write parents.json (inside the current build folder) and current.json (next to index.json).

    Callers write index.json before this; current.json is the last object of a build."""
    v1_dir = Path(v1_dir)
    paths = []
    if "parents" in which:
        paths.append(write_json_atomic(v1_dir / f"b{index['current_build']}" / "parents.json", make_parents(index)))
    if "current" in which:
        paths.append(write_json_atomic(v1_dir / "current.json", make_current(index)))
    return paths


# ----------------------------------------------------------------------------- build

def build(archive, out, run_id, bbox=None, windows=None, resolutions=DEFAULT_RES, manifest_run_id=None,
          memory="3GB", threads=4, budget=BUDGET_BYTES, min_free_gb=200, allow_res8_all=False,
          build_start=None, con=None, log=say):
    """Build the tiles; returns a summary dict. `archive` is the dir holding archive/v1/year=*/."""
    t_all = time.time()
    build_start = build_start or utc_now()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    windows = windows or default_windows(build_start)
    glob = (Path(archive) / PARQUET_REL).as_posix()
    manifest_run_id = manifest_run_id or run_id
    con = con or connect(out, memory, threads)
    prev_index = out / "h3" / "v1" / "index.json"
    previous_build = None
    if prev_index.exists():
        try:
            previous_build = json.loads(prev_index.read_text(encoding="utf-8")).get("current_build")
        except Exception:
            previous_build = None
        if previous_build == run_id:
            previous_build = None

    res0 = [r[0] for r in con.execute("SELECT unnest(h3_get_res0_cells())").fetchall()]
    entries, per_res, p50_method = [], {}, {}
    for res in resolutions:
        wins = plan_windows(windows, res, build_start, allow_res8_all)
        for window in wins:
            check_disk(out, min_free_gb)
            t0 = time.time()
            wc = window_clause(window, build_start)
            acc2, n_obj, n_rec, nbytes, maxb, over = [], 0, 0, 0, 0, 0
            state = {"method": "quantile_cont"}
            for cell0 in res0:
                rows = chunk_rows(con, cell0, 0, res, glob, bbox, wc, log, state, f"r{res} {window}")
                if not rows:
                    continue
                if res == 2:
                    acc2.extend(make_record(r) for r in rows)
                    continue
                groups = {}
                for r in rows:
                    groups.setdefault(r[0], []).append(make_record(r))
                for parent, recs in groups.items():
                    e = write_object(out, run_id, manifest_run_id, res, window, hexid(parent), recs, budget)
                    entries.append(e)
                    n_obj += 1; n_rec += e["records"]; nbytes += e["bytes"]; maxb = max(maxb, e["bytes"])
                    if e.get("over_budget"):
                        over += 1
                        log(f"  OVER BUDGET {e['path']} {e['bytes']} bytes, {e['records']} records")
            if res == 2 and acc2:
                e = write_object(out, run_id, manifest_run_id, 2, window, "all-cells", acc2, budget)
                entries.append(e)
                n_obj, n_rec, nbytes, maxb = 1, e["records"], e["bytes"], e["bytes"]
                if e.get("over_budget"):
                    over = 1
                    log(f"  OVER BUDGET {e['path']} {e['bytes']} bytes, {e['records']} records")
            secs = time.time() - t0
            per_res[(res, window)] = {"objects": n_obj, "records": n_rec, "bytes": nbytes,
                                      "max_object_bytes": maxb, "over_budget": over, "seconds": round(secs, 1)}
            method = state["method"]
            p50_method[f"r{res}/{window}"] = method
            log(f"r{res} {window}: {n_obj} objects, {n_rec} records, {nbytes} bytes, max {maxb}, "
                f"over_budget {over}, {secs:.1f}s, p50 {method}")

    entries.sort(key=lambda e: e["path"])
    built_at = iso(utc_now())
    index = {"schema": INDEX_SCHEMA, "current_build": run_id, "previous_build": previous_build,
             "built_at": built_at, "manifest_run_id": manifest_run_id, "objects": entries}
    idx_path = out / "h3" / "v1" / "index.json"
    idx_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = idx_path.with_suffix(".json.part")
    tmp.write_text(json.dumps(index, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, idx_path)
    write_pointer_files(idx_path.parent, index, ("parents",))   # before the pointer, after every tile
    write_pointer_files(idx_path.parent, index, ("current",))   # written last: this is the swap

    summary = {"run_id": run_id, "manifest_run_id": manifest_run_id, "built_at": built_at,
               "bbox": bbox, "windows": windows, "resolutions": list(resolutions),
               "objects": len(entries), "bytes": sum(e["bytes"] for e in entries),
               "p50_method": p50_method, "wall_seconds": round(time.time() - t_all, 1),
               "per_res_window": {f"r{r}/{w}": v for (r, w), v in per_res.items()}}
    logs = out / "logs"
    logs.mkdir(exist_ok=True)
    (logs / f"build-{run_id}.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary


def print_summary(summary):
    rows = {}
    for key, v in summary["per_res_window"].items():
        res = key.split("/")[0]
        a = rows.setdefault(res, {"objects": 0, "records": 0, "bytes": 0, "max": 0, "over": 0, "s": 0.0})
        a["objects"] += v["objects"]; a["records"] += v["records"]; a["bytes"] += v["bytes"]
        a["max"] = max(a["max"], v["max_object_bytes"]); a["over"] += v["over_budget"]; a["s"] += v["seconds"]
    say("\n| res | objects | records | total bytes | max object bytes | over budget | seconds |")
    say("|---|---|---|---|---|---|---|")
    for res, a in sorted(rows.items()):
        say(f"| {res} | {a['objects']:,} | {a['records']:,} | {a['bytes']:,} | {a['max']:,} | {a['over']} | {a['s']:.0f} |")
    say(f"\ntotal: {summary['objects']:,} objects, {summary['bytes']:,} bytes, wall {summary['wall_seconds']} s, "
        f"run_id {summary['run_id']}")


def parse_args(argv=None):
    root = None
    try:
        root = data_root()
    except SystemExit:
        pass
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--archive", default=str(root / "archive") if root else None,
                   help="dir containing archive/v1/year=*/*.parquet")
    p.add_argument("--out", default=str(root / "tiles") if root else None, help="output root (plays 'tiles/')")
    p.add_argument("--run-id", default=None, help="UTC build id, default now (^[0-9]{8}T[0-9]{6}Z$)")
    p.add_argument("--manifest-run-id", default=None,
                   help="run_id of the archive manifest; default: run_id in <archive>/build-log.json")
    p.add_argument("--bbox", default=None, help="minlat,minlon,maxlat,maxlon (optional filter)")
    p.add_argument("--windows", default=None, help="comma list; default all,y2011..y<now>,recent5y")
    p.add_argument("--res", default=",".join(map(str, DEFAULT_RES)))
    p.add_argument("--memory", default="3GB")
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--min-free-gb", type=float, default=200)
    p.add_argument("--allow-res8-all-windows", action="store_true",
                   help="build res 8 for every requested window (D7c); default is all + recent5y only (D7a)")
    return p.parse_args(argv)


def main(argv=None):
    a = parse_args(argv)
    if not a.archive or not a.out:
        die("--archive and --out are required when LOCALAPPDATA is unset")
    if a.threads > 4:
        die("--threads above 4 refused (other work is running on this machine)")
    start = utc_now()
    run_id = a.run_id or start.strftime("%Y%m%dT%H%M%SZ")
    if not RUN_ID_RE.match(run_id):
        die(f"--run-id {run_id!r} does not match ^[0-9]{{8}}T[0-9]{{6}}Z$")
    bbox = None
    if a.bbox:
        try:
            bbox = [float(x) for x in a.bbox.split(",")]
            assert len(bbox) == 4 and bbox[0] <= bbox[2] and bbox[1] <= bbox[3]
        except Exception:
            die("--bbox must be minlat,minlon,maxlat,maxlon with min <= max")
    res = [int(x) for x in a.res.split(",")]
    if any(r not in (2, 4, 6, 8) for r in res):
        die("--res values must be among 2,4,6,8")
    windows = [w.strip() for w in a.windows.split(",")] if a.windows else default_windows(start)
    for w in windows:
        window_clause(w, start)   # validates names
    mrid = a.manifest_run_id
    if not mrid:
        bl = Path(a.archive) / "build-log.json"
        if bl.exists():
            mrid = json.loads(bl.read_text(encoding="utf-8")).get("run_id")
    mrid = mrid or run_id
    if not RUN_ID_RE.match(mrid):
        die(f"manifest run id {mrid!r} is not a valid run_id")
    if not list((Path(a.archive) / "archive" / "v1").glob("year=*")):
        die(f"no year=* partitions under {Path(a.archive) / 'archive' / 'v1'}")
    check_disk(a.out if Path(a.out).exists() else Path(a.out).anchor or ".", a.min_free_gb)
    say(f"build {run_id}: archive {a.archive}, out {a.out}, bbox {bbox}, windows {len(windows)}, res {res}, "
        f"manifest {mrid}, memory {a.memory}, threads {a.threads}")
    summary = build(a.archive, a.out, run_id, bbox, windows, res, mrid, a.memory, a.threads,
                    min_free_gb=a.min_free_gb, allow_res8_all=a.allow_res8_all_windows, build_start=start)
    print_summary(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
