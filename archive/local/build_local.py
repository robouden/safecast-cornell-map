"""Local full-archive build and exact profile (CONTRACT T-024, reopened).

Turns the Safecast measurements CSV into the year-partitioned Parquet archive of
docs/historical/archive-spec.md and profiles the result exactly. Local only: no upload, no
database write, no credential. Data: Safecast, CC0, https://safecast.org.

  python -I archive/local/build_local.py extract --src measurements.tar.gz --out DIR
  python -I archive/local/build_local.py build   --csv measurements-out.csv --out DIR
  python -I archive/local/build_local.py profile --archive DIR --report report.md

See archive/local/README.md for the exact full-run commands and the disk/RAM guards.
"""
import argparse
import ctypes
import datetime as dt
import json
import os
import shutil
import sys
import tarfile
import threading
import time
from pathlib import Path

# Data lives outside the repo and outside CrashPlan's backup set: %LOCALAPPDATA%\safecast-data
DATA_ROOT = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "safecast-data"
FLOOR_GB = 200.0          # Tim's rule: free space on the data drive never drops below this
CSV_EXPECTED_BYTES = 34 * 10**9
GUARD_MARGIN_GB = 3.0     # the watchdog trips this far above the floor (it polls every 2 s)
LOADER_VERSION = "local-0.1.0"
RAW = ["captured_time", "latitude", "longitude", "value", "unit", "location_name", "device_id",
       "md5sum", "height", "surface", "radiation", "uploaded_time", "loader_id"]
RAWC = ["raw_" + c for c in RAW]
US = "chr(31)"

# Surrogate-key test vector: archive/fixtures/quarantine-row.example.json (FAKE DATA fixture).
VECTOR = {"raw_captured_time": "2072-01-14 03:22:10", "raw_latitude": "37.4210",
          "raw_longitude": "141.0330", "raw_value": "355", "raw_unit": "cpm",
          "raw_location_name": "", "raw_device_id": "", "raw_md5sum": "abc123", "raw_height": "",
          "raw_surface": "", "raw_radiation": "", "raw_uploaded_time": "2026-10-28 06:01:55",
          "raw_loader_id": "99999"}
VECTOR_KEY = "a7ae49711f574082f997b8400284432e"

# Spec section 2: a valid md5sum is used as is; otherwise MD5 of the domain-prefixed raw texts.
MD5_OK = "regexp_full_match(coalesce(raw_md5sum, ''), '[0-9A-Fa-f]{32}')"
ROW_KEY = ("unhex(CASE WHEN " + MD5_OK + " THEN lower(raw_md5sum) ELSE md5(concat_ws(" + US +
           ", 'safecast_csv/v1', " + ", ".join(f"coalesce({c}, '')" for c in RAWC) + ")) END)")


def say(msg):
    print(f"[{dt.datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def die(msg):
    print(f"ERROR: {msg}", file=sys.stderr, flush=True)
    sys.exit(2)


def free_gb(path):
    p = Path(path)
    while not p.exists():
        p = p.parent
    return shutil.disk_usage(p).free / 1e9


def peak_rss_mb():
    """Peak working set of this process in MB (Windows ctypes; None elsewhere or on failure)."""
    try:
        class PMC(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + \
                       [(n, ctypes.c_size_t) for n in (
                           "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                           "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                           "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
        c = PMC()
        c.cb = ctypes.sizeof(c)
        k32, ps = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        ps.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
        ps.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
        return c.PeakWorkingSetSize / 1e6
    except Exception:
        try:
            import resource
            return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e3
        except Exception:
            return None


class Guard(threading.Thread):
    """Watchdog: interrupts DuckDB and flags the run if free disk nears the 200 GB floor."""

    def __init__(self, path, con):
        super().__init__(daemon=True)
        self.path, self.con = path, con
        self.stop_evt = threading.Event()
        self.tripped = False
        self.min_free = free_gb(path)

    def run(self):
        while not self.stop_evt.wait(2.0):
            f = free_gb(self.path)
            self.min_free = min(self.min_free, f)
            if f < FLOOR_GB + GUARD_MARGIN_GB:
                self.tripped = True
                try:
                    self.con.interrupt()
                except Exception:
                    pass
                return

    def stop(self):
        self.stop_evt.set()


class Steps:
    def __init__(self):
        self.rows = []

    def run(self, name, fn, guard=None):
        say(f"START {name}")
        t = time.perf_counter()
        try:
            return fn()
        finally:
            dur = time.perf_counter() - t
            self.rows.append({"step": name, "seconds": round(dur, 1), "peak_rss_mb": peak_rss_mb(),
                              "free_gb": round(free_gb(Path.cwd()), 1)})
            say(f"DONE  {name}: {dur:,.1f} s, peak RSS so far {peak_rss_mb() or 0:,.0f} MB")
            if guard and guard.tripped:
                die(f"free disk fell to the guard line ({FLOOR_GB + GUARD_MARGIN_GB:.0f} GB) during '{name}'; "
                    f"stopped so C: never drops below {FLOOR_GB:.0f} GB")


# ----------------------------------------------------------------------------- extract

def cmd_extract(a):
    src, out = Path(a.src), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    free = free_gb(out)
    need = a.expected_bytes / 1e9
    if free - need < FLOOR_GB:
        die(f"refusing to extract: free {free:,.1f} GB minus expected CSV {need:,.1f} GB = "
            f"{free - need:,.1f} GB, below the {FLOOR_GB:.0f} GB floor")
    say(f"free {free:,.1f} GB; expected CSV {need:,.1f} GB; after extract about {free - need:,.1f} GB")
    t0 = time.perf_counter()
    buf = 8 << 20
    with open(src, "rb", buffering=buf) as fh, tarfile.open(fileobj=fh, mode="r|gz", bufsize=buf) as tf:
        member = None
        for m in tf:
            if m.isreg():
                member = m
                break
        if member is None:
            die("no regular file in the archive")
        name = os.path.basename(member.name)
        if not name or name in (".", ".."):
            die(f"unsafe member name {member.name!r}")
        dest = out / name
        say(f"extracting {member.name} ({member.size / 1e9:,.2f} GB) -> {dest}")
        if free - member.size / 1e9 < FLOOR_GB:
            die(f"member is {member.size / 1e9:,.1f} GB; extracting would leave "
                f"{free - member.size / 1e9:,.1f} GB, below the floor")
        done, next_mark = 0, 2 * 10**9
        src_f = tf.extractfile(member)
        with open(dest, "wb", buffering=buf) as w:
            while True:
                chunk = src_f.read(buf)
                if not chunk:
                    break
                w.write(chunk)
                done += len(chunk)
                if done >= next_mark:
                    say(f"  {done / 1e9:,.1f} GB written ({done / max(member.size, 1) * 100:.0f} %), "
                        f"free {free_gb(out):,.1f} GB, {done / 1e6 / (time.perf_counter() - t0):,.0f} MB/s")
                    next_mark += 2 * 10**9
                    if free_gb(out) < FLOOR_GB + GUARD_MARGIN_GB:
                        w.close()
                        die("free disk reached the guard line; stopped (partial file left for you to delete)")
    say(f"done: {done:,} bytes in {time.perf_counter() - t0:,.0f} s -> {dest}")


# ----------------------------------------------------------------------------- build

def connect(out, memory, threads):
    import duckdb
    tmp = out / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET memory_limit='{memory}'")
    con.execute(f"SET threads={threads}")
    con.execute("SET preserve_insertion_order=false")
    con.execute(f"SET temp_directory='{tmp.as_posix()}'")
    con.execute("SET max_temp_directory_size='40GB'")
    con.execute("SET TimeZone='UTC'")   # naive CSV timestamps are UTC; the default is the laptop's zone
    con.execute("INSTALL h3 FROM community")
    con.execute("LOAD h3")
    return con


def selftest(con):
    cols = ", ".join(f"'{v}' AS {k}" for k, v in VECTOR.items())
    got = con.execute(f"SELECT lower(hex({ROW_KEY})) FROM (SELECT {cols})").fetchone()[0]
    vcols = ", ".join(f"'{v}' AS {k}" for k, v in {**VECTOR, "raw_md5sum": "D7DAD8162CF037795AE6F19233F3937E"}.items())
    ok = con.execute(f"SELECT lower(hex({ROW_KEY})) FROM (SELECT {vcols})").fetchone()[0]
    say(f"surrogate test vector: expected {VECTOR_KEY}, got {got}")
    if got != VECTOR_KEY:
        die("surrogate row_key does not reproduce the archive-spec / validate.py test vector")
    if ok != "d7dad8162cf037795ae6f19233f3937e":
        die(f"valid md5sum is not lower-cased as is: {ok}")
    say("surrogate test vector reproduced; valid uppercase md5 maps to lowercase bytes")
    return {"vector_expected": VECTOR_KEY, "vector_got": got}


def staging_select(csv, q):
    """One pass over the CSV: raw text -> typed columns, row_key, flags, reasons."""
    cols = ", ".join(f"'{c}': 'VARCHAR'" for c in RAWC)
    return f"""
    WITH r AS (
      SELECT * FROM read_csv('{csv}', header=true, columns={{{cols}}},
        quote='"', escape='"', ignore_errors=true, store_rejects=true, max_line_size=2000000)
    ), t AS (
      SELECT r.*,
        {MD5_OK} AS md5_ok,
        {ROW_KEY} AS row_key,
        try_cast(raw_captured_time AS TIMESTAMPTZ) AS captured_at,
        try_cast(raw_uploaded_time AS TIMESTAMPTZ) AS uploaded_at,
        try_cast(raw_latitude AS DOUBLE) AS latitude,
        try_cast(raw_longitude AS DOUBLE) AS longitude,
        try_cast(raw_value AS DOUBLE) AS value,
        raw_unit AS unit,
        lower(trim(coalesce(raw_unit, ''))) IN ('cpm', 'usv') AS is_rad
      FROM r
    ), u AS (
      SELECT t.*,
        list_filter([
          CASE WHEN captured_at IS NULL THEN 'unparseable_captured_at' END,
          CASE WHEN uploaded_at IS NULL THEN 'unparseable_uploaded_at' END,
          CASE WHEN latitude IS NULL OR longitude IS NULL OR NOT isfinite(latitude)
                    OR NOT isfinite(longitude) THEN 'unparseable_latlon' END,
          CASE WHEN value IS NULL OR NOT isfinite(value) THEN 'unparseable_value' END,
          CASE WHEN coalesce(raw_unit, '') = '' THEN 'missing_unit' END,
          CASE WHEN captured_at < TIMESTAMPTZ '2011-03-01 00:00:00+00' THEN 'captured_before_2011_03_01' END,
          CASE WHEN captured_at > uploaded_at + INTERVAL 1 DAY THEN 'captured_after_upload' END,
          CASE WHEN isfinite(latitude) AND isfinite(longitude)
                    AND (latitude NOT BETWEEN -90 AND 90 OR longitude NOT BETWEEN -180 AND 180)
               THEN 'latlon_out_of_range' END,
          CASE WHEN latitude = 0 AND longitude = 0 THEN 'null_island' END
        ], lambda x: x IS NOT NULL) AS reasons
      FROM t
    )
    SELECT
      CASE WHEN len(reasons) > 0 THEN 0 ELSE CAST(year(captured_at) AS INTEGER) END AS part,
      captured_at, latitude, longitude, value, unit,
      raw_location_name AS location_name,
      try_cast(raw_device_id AS INTEGER) AS device_id,
      CASE WHEN md5_ok THEN row_key END AS md5sum,
      try_cast(raw_height AS INTEGER) AS height,
      raw_surface AS surface, raw_radiation AS radiation,
      uploaded_at,
      try_cast(raw_loader_id AS INTEGER) AS loader_id,
      row_key,
      CASE WHEN len(reasons) = 0 THEN h3_latlng_to_cell(latitude, longitude, 10) END AS h3_r10,
      list_filter([
        CASE WHEN NOT md5_ok AND coalesce(raw_md5sum, '') = '' THEN 'surrogate_key_md5_missing' END,
        CASE WHEN NOT md5_ok AND coalesce(raw_md5sum, '') <> '' THEN 'surrogate_key_md5_malformed' END,
        CASE WHEN is_rad AND value < 0 THEN 'negative_value' END,
        CASE WHEN abs(latitude) < 1 AND abs(longitude) < 1 AND NOT (latitude = 0 AND longitude = 0)
             THEN 'near_null_island' END
      ], lambda x: x IS NOT NULL) AS quality_flags,
      reasons,
      {", ".join(f"CASE WHEN len(reasons) > 0 THEN {c} END AS {c}" for c in RAWC)}
    FROM u
    """


FINAL_COLS = ("captured_at, latitude, longitude, value, unit, location_name, device_id, md5sum, "
              "height, surface, radiation, uploaded_at, loader_id, row_key, h3_r10, quality_flags")


def cmd_build(a):
    csv = Path(a.csv)
    out = Path(a.out)
    if not csv.is_file():
        die(f"csv not found: {csv}")
    out.mkdir(parents=True, exist_ok=True)
    free = free_gb(out)
    if free - a.need_gb < FLOOR_GB:
        die(f"refusing to build: free {free:,.1f} GB minus planned working space {a.need_gb:,.0f} GB "
            f"is below the {FLOOR_GB:.0f} GB floor (planned: staging + spill + final Parquet)")
    if a.threads > 4:
        die("--threads above 4 refused (other work is running on this machine)")
    run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    arch = out / "archive" / "v1"
    stage = out / "stage"
    for p in (arch, stage):
        if p.exists() and any(p.iterdir()):
            die(f"{p} is not empty; refusing to overwrite (delete it yourself or pick a new --out)")
    (arch / "quarantine").mkdir(parents=True, exist_ok=True)
    stage.mkdir(parents=True, exist_ok=True)
    say(f"run_id {run_id}; csv {csv} ({csv.stat().st_size / 1e9:,.2f} GB); free {free:,.1f} GB; "
        f"memory_limit {a.memory}, threads {a.threads}")
    con = connect(out, a.memory, a.threads)
    guard = Guard(out, con)
    guard.start()
    steps = Steps()
    log = {"run_id": run_id, "csv": str(csv), "csv_bytes": csv.stat().st_size, "memory": a.memory,
           "threads": a.threads, "loader_version": LOADER_VERSION, "started_at": run_id}
    t_all = time.perf_counter()
    try:
        log["selftest"] = steps.run("surrogate test vector", lambda: selftest(con), guard)
        sd = stage.as_posix()

        def do_stage():
            sql = staging_select(csv.as_posix(), None)
            return con.execute(
                f"COPY ({sql}) TO '{sd}' (FORMAT parquet, COMPRESSION zstd, COMPRESSION_LEVEL 1, "
                f"PARTITION_BY (part), ROW_GROUP_SIZE 122880, OVERWRITE_OR_IGNORE)").fetchone()[0]
        log["rows_staged"] = steps.run("pass 1: CSV -> typed staging Parquet (partitioned)", do_stage, guard)

        def do_rejects():
            n = con.execute("SELECT count(*) FROM (SELECT DISTINCT file_id, line FROM reject_errors)").fetchone()[0]
            if n:
                qf = (arch / "quarantine" / "wrong_field_count-00000.parquet").as_posix()
                con.execute(f"""COPY (
                  SELECT csv_line AS raw_line, line AS line_number,
                         md5(concat_ws({US}, 'safecast_csv/v1', coalesce(csv_line, ''))) AS row_key,
                         'wrong_field_count' AS reason, ['wrong_field_count'] AS reasons,
                         '{run_id}' AS run_id, CAST(NULL AS INTEGER) AS source_chunk
                  FROM (SELECT DISTINCT ON (file_id, line) * FROM reject_errors ORDER BY file_id, line)
                  ORDER BY row_key) TO '{qf}' (FORMAT parquet, COMPRESSION zstd, COMPRESSION_LEVEL 3)""")
            return n
        log["wrong_field_count_lines"] = steps.run("quarantine: wrong_field_count lines", do_rejects, guard)
        log["rows_read"] = log["rows_staged"] + log["wrong_field_count_lines"]

        parts = sorted(int(p.name.split("=")[1]) for p in stage.iterdir() if p.name.startswith("part="))
        log["per_part"] = {}
        meta = (f"{{'safecast.schema': 'archive/v1', 'safecast.run_id': '{run_id}', "
                f"'safecast.source_namespace': 'safecast_csv', 'safecast.loader_version': '{LOADER_VERSION}'}}")
        for part in parts:
            src = f"{(stage / f'part={part}').as_posix()}/*.parquet"
            if part == 0:
                def do_q():
                    qf = (arch / "quarantine" / "chunk-00000.parquet").as_posix()
                    n_in = con.execute(f"SELECT count(*) FROM read_parquet('{src}')").fetchone()[0]
                    con.execute(f"""COPY (
                      SELECT {", ".join(RAWC)}, row_key, reasons[1] AS reason, reasons,
                             '{run_id}' AS run_id, CAST(NULL AS INTEGER) AS source_chunk
                      FROM (SELECT *, row_number() OVER (PARTITION BY row_key ORDER BY uploaded_at NULLS LAST) AS rn
                            FROM read_parquet('{src}')) WHERE rn = 1
                      ORDER BY reason, row_key) TO '{qf}' (FORMAT parquet, COMPRESSION zstd,
                      COMPRESSION_LEVEL 3, KV_METADATA {meta})""")
                    n_out = con.execute(f"SELECT count(*) FROM read_parquet('{qf}')").fetchone()[0]
                    return {"staged": n_in, "written": n_out, "deduped": n_in - n_out}
                log["per_part"]["quarantine"] = steps.run("pass 2: quarantine (dedupe + write)", do_q, guard)
            else:
                def do_y(part=part, src=src):
                    ydir = arch / f"year={part}"
                    ydir.mkdir(parents=True, exist_ok=True)
                    dest = (ydir / "chunk-00000.parquet").as_posix()
                    n_in, n_dist = con.execute(
                        f"SELECT count(*), count(DISTINCT row_key) FROM read_parquet('{src}')").fetchone()
                    if n_in == n_dist:
                        body = f"SELECT {FINAL_COLS} FROM read_parquet('{src}')"
                    else:   # keep the first by uploaded_at
                        body = (f"SELECT {FINAL_COLS} FROM (SELECT *, row_number() OVER (PARTITION BY row_key "
                                f"ORDER BY uploaded_at, captured_at) AS rn FROM read_parquet('{src}')) WHERE rn = 1")
                    con.execute(f"COPY ({body} ORDER BY h3_r10, captured_at) TO '{dest}' (FORMAT parquet, "
                                f"COMPRESSION zstd, COMPRESSION_LEVEL 3, ROW_GROUP_SIZE 131072, KV_METADATA {meta})")
                    n_out = con.execute(f"SELECT count(*) FROM read_parquet('{dest}')").fetchone()[0]
                    return {"staged": n_in, "written": n_out, "deduped": n_in - n_out,
                            "bytes": Path(dest).stat().st_size}
                log["per_part"][str(part)] = steps.run(f"pass 2: year={part} (sort by h3_r10, captured_at; write)", do_y, guard)
            if not a.keep_stage:
                shutil.rmtree(stage / f"part={part}", ignore_errors=True)
        log["rows_archived"] = sum(v["written"] for k, v in log["per_part"].items() if k != "quarantine")
        log["rows_quarantined"] = log["per_part"].get("quarantine", {}).get("written", 0) + log["wrong_field_count_lines"]
        log["rows_deduped"] = sum(v["deduped"] for v in log["per_part"].values())
        log["reconcile_ok"] = (log["rows_read"] == log["rows_archived"] + log["rows_quarantined"] + log["rows_deduped"])
        say(f"rows_read {log['rows_read']:,} = archived {log['rows_archived']:,} + quarantined "
            f"{log['rows_quarantined']:,} + deduped {log['rows_deduped']:,}: {log['reconcile_ok']}")
    finally:
        guard.stop()
        log["wall_seconds"] = round(time.perf_counter() - t_all, 1)
        log["peak_rss_mb"] = peak_rss_mb()
        log["min_free_gb_observed"] = round(guard.min_free, 1)
        log["steps"] = steps.rows
        con.close()
        if not a.keep_stage:
            shutil.rmtree(stage, ignore_errors=True)
        shutil.rmtree(out / "tmp", ignore_errors=True)
        (out / "build-log.json").write_text(json.dumps(log, indent=2, default=str), encoding="utf-8")
    say(f"build finished in {log['wall_seconds']:,.0f} s; peak RSS {log['peak_rss_mb'] or 0:,.0f} MB; "
        f"minimum free disk observed {log['min_free_gb_observed']:,.1f} GB; log {out / 'build-log.json'}")


# ----------------------------------------------------------------------------- profile

# Sample estimates from docs/historical/measurements-2026-10.md (sections 2 and 3).
EST = {
    "rows": (273e6, "about 273 M (33.78 GB / 123.5 B)"),
    "bytes_per_row": (28.7, "28.7 B/row"),
    "parquet_bytes": (7.8e9, "about 7.8 GB"),
    "device_share": (0.356, "35.6 % (24 to 48 % by era)"),
    "md5_bad_share": (0.0072, "0.72 %"),
    "unit": {"cpm": 93.34, "status": 4.02, "celcius": 1.09, "usv": 1.00,
             "PM10 ug/m3": 0.21, "PM2.5 ug/m3": 0.21, "211": 0.12},
    "cells": {2: (121, "at least 121; about 125"), 4: (727, "at least 727; about 800"),
              6: (5591, "at least 5,591; about 7,100"), 8: (40450, "at least 40,450; about 90,000")},
    "objects": {2: (1, "1"), 4: (21, "at least 21 (cap 122)"), 6: (121, "at least 121 (cap 5,882)"),
                8: (727, "at least 727 (cap 288,122)")},
    "mean_obj_kb": {2: 25, 4: 6, 6: 8, 8: 9},
}


class Timer:
    def __init__(self, con):
        self.con, self.rows = con, []

    def q(self, name, sql):
        t = time.perf_counter()
        r1 = self.con.execute(sql).fetchall()
        s1 = time.perf_counter() - t
        t = time.perf_counter()
        self.con.execute(sql).fetchall()
        s2 = time.perf_counter() - t
        self.rows.append((name, s1, s2, r1[0] if len(r1) == 1 else f"{len(r1)} rows"))
        say(f"  {name}: {s1:.2f} s first, {s2:.2f} s second -> {self.rows[-1][3]}")
        return r1


def resolve_v1(d):
    d = Path(d)
    for c in (d / "archive" / "v1", d / "v1", d):
        if any(c.glob("year=*")):
            return c
    die(f"no year=*/ partitions under {d}")


def md_table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return "\n".join(out)


def cmd_profile(a):
    v1 = resolve_v1(a.archive)
    root = v1.parent.parent if (v1.parent.name == "archive") else v1.parent
    if a.threads > 4:
        die("--threads above 4 refused")
    con = connect(root if root.exists() else v1, a.memory, a.threads)
    blog = {}
    for c in (root / "build-log.json", v1 / "build-log.json"):
        if c.exists():
            blog = json.loads(c.read_text(encoding="utf-8"))
            break
    A = f"read_parquet('{v1.as_posix()}/year=*/*.parquet')"
    qdir = v1 / "quarantine"
    qfiles = [p for p in qdir.glob("chunk-*.parquet")] if qdir.exists() else []
    wfiles = list(qdir.glob("wrong_field_count-*.parquet")) if qdir.exists() else []
    T = Timer(con)
    t_all = time.perf_counter()
    md = []
    P = md.append
    P("# Local archive profile (exact)\n")
    P(f"Archive: `{v1}`. Generated {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}. "
      "Every number below is a count or a timing of the files on disk, not an estimate, except the "
      "right-hand column of the comparison table and the JSON-size column (160 B per record, an estimate). "
      "Data credit: Safecast (CC0), https://safecast.org.\n")

    say("totals")
    kept = con.execute(f"SELECT count(*) FROM {A}").fetchone()[0]
    qrows = con.execute(f"SELECT count(*) FROM read_parquet('{(qdir / 'chunk-*.parquet').as_posix()}')").fetchone()[0] if qfiles else 0
    wrows = con.execute(f"SELECT count(*) FROM read_parquet('{(qdir / 'wrong_field_count-*.parquet').as_posix()}')").fetchone()[0] if wfiles else 0
    total_bytes = sum(f.stat().st_size for f in v1.glob("year=*/*.parquet"))
    P("## 1. Totals\n")
    rows_read = blog.get("rows_read")
    P(md_table(["measure", "value"], [
        ["rows read from CSV (build log)", f"{rows_read:,}" if rows_read else "n/a (no build-log.json)"],
        ["kept (in year= partitions)", f"{kept:,}"],
        ["quarantined (typed rows)", f"{qrows:,}"],
        ["quarantined (wrong_field_count lines)", f"{wrows:,}"],
        ["deduplicated away (build log)", f"{blog.get('rows_deduped', 'n/a'):,}" if blog else "n/a"],
        ["Parquet bytes, archive", f"{total_bytes:,} ({total_bytes / 1e9:,.3f} GB)"],
        ["bytes per kept row", f"{total_bytes / max(kept, 1):.2f}"],
    ]))
    if rows_read:
        P(f"\nReconciliation: read {rows_read:,} = kept {kept:,} + quarantined {qrows + wrows:,} + deduped "
          f"{blog.get('rows_deduped', 0):,} -> {'OK' if rows_read == kept + qrows + wrows + blog.get('rows_deduped', 0) else 'MISMATCH'}\n")

    say("quarantine by reason")
    P("\n## 2. Quarantine by reason\n")
    rr = []
    if qfiles:
        qa = f"read_parquet('{(qdir / 'chunk-*.parquet').as_posix()}')"
        first = dict(con.execute(f"SELECT reason, count(*) FROM {qa} GROUP BY 1").fetchall())
        anyr = dict(con.execute(f"SELECT r, count(*) FROM (SELECT unnest(reasons) r FROM {qa}) GROUP BY 1").fetchall())
        for k in sorted(set(first) | set(anyr), key=lambda x: -first.get(x, 0)):
            rr.append([k, f"{first.get(k, 0):,}", f"{anyr.get(k, 0):,}"])
    if wrows:
        rr.append(["wrong_field_count", f"{wrows:,}", f"{wrows:,}"])
    P(md_table(["reason", "rows (first reason)", "rows (any reason)"], rr) if rr else "No quarantined rows.")

    say("per capture year")
    P("\n\n## 3. Per capture year\n")
    yr = con.execute(f"""SELECT CAST(year(captured_at) AS INTEGER) y, count(*) n,
        avg((device_id IS NOT NULL)::INT) dev,
        sum((md5sum IS NOT NULL)::INT) md5_valid,
        sum(list_contains(quality_flags, 'surrogate_key_md5_missing')::INT) md5_missing,
        sum(list_contains(quality_flags, 'surrogate_key_md5_malformed')::INT) md5_malformed
        FROM {A} GROUP BY 1 ORDER BY 1""").fetchall()
    rows = []
    for y, n, dev, mv, mm, mf in yr:
        b = sum(f.stat().st_size for f in (v1 / f"year={y}").glob("*.parquet"))
        rows.append([y, f"{n:,}", f"{b:,}", f"{b / n:.1f}", f"{dev * 100:.1f} %", f"{mv:,}", f"{mm:,}", f"{mf:,}"])
    P(md_table(["year", "rows", "Parquet bytes", "B/row", "device_id present", "md5 valid", "md5 missing", "md5 malformed"], rows))

    say("per unit")
    P("\n\n## 4. Per unit (stored exactly as published)\n")
    un = con.execute(f"SELECT unit, count(*) n FROM {A} GROUP BY 1 ORDER BY 2 DESC").fetchall()
    P(md_table(["unit", "rows", "share"], [[u, f"{n:,}", f"{n / kept * 100:.3f} %"] for u, n in un]))

    say("md5 totals and duplicate check")
    P("\n\n## 5. md5sum and duplicates\n")
    mv, mm, mf = con.execute(f"""SELECT sum((md5sum IS NOT NULL)::INT),
        sum(list_contains(quality_flags,'surrogate_key_md5_missing')::INT),
        sum(list_contains(quality_flags,'surrogate_key_md5_malformed')::INT) FROM {A}""").fetchone()
    t = time.perf_counter()
    # 32 hash buckets so the distinct count fits in the 3 GB cap (one global DISTINCT over
    # 268 M keys ran out of memory on 2026-10-23); same answer, rows of one key share a bucket.
    dups = 0
    for bkt in range(32):
        dups += con.execute(f"SELECT count(*) - count(DISTINCT row_key) FROM {A} "
                            f"WHERE hash(row_key) % 32 = {bkt}").fetchone()[0]
    dup_s = time.perf_counter() - t
    P(md_table(["measure", "value"], [
        ["md5sum valid (stored as BLOB)", f"{mv:,}"], ["md5sum missing (empty; surrogate key)", f"{mm:,}"],
        ["md5sum malformed (surrogate key)", f"{mf:,}"],
        ["surrogate share", f"{(mm + mf) / kept * 100:.4f} %"],
        ["duplicate row_key over all year= files (count(*) - count(DISTINCT row_key))", f"**{dups:,}** ({dup_s:.0f} s)"]]))
    if dups:
        P("\n**FAIL: duplicate row_key is not 0.** Spec section 2 aborts the run before the manifest is written.")

    say("H3 aggregates (radiation units only)")
    P("\n\n## 6. H3 aggregates, window `all`, radiation units only (cpm, usv)\n")
    P("Inputs: allowlisted unit (`lower(trim(unit)) IN ('cpm','usv')`), no `negative_value` flag. A record is one "
      "(cell, unit). Objects: res 2 is one `all-cells` object; res 4/6/8 have one object per parent four levels up. "
      "Estimated JSON bytes = records x 160 (estimate; 256 KB budget = 1,638 records).\n")
    t = time.perf_counter()
    # Grouped at res 8 (the finest resolution this profile reports): res-10 grouping makes
    # tens of millions of groups. Column keeps the name h3_r10 so the queries below are unchanged;
    # h3_cell_to_parent(res-8 cell, r) for r <= 8 is exact.
    con.execute(f"""CREATE TABLE ra AS SELECT h3_cell_to_parent(h3_r10, 8) AS h3_r10, unit, count(*) n FROM {A}
        WHERE lower(trim(unit)) IN ('cpm','usv') AND NOT list_contains(quality_flags, 'negative_value')
        GROUP BY 1, 2""")
    agg_s = time.perf_counter() - t
    rad_rows = con.execute("SELECT coalesce(sum(n), 0) FROM ra").fetchone()[0]
    h3rows = []
    h3res = {}
    for r in (2, 4, 6, 8):
        cells, recs = con.execute(f"""SELECT count(DISTINCT c), count(*) FROM
            (SELECT DISTINCT h3_cell_to_parent(h3_r10, {r}) c, unit FROM ra)""").fetchone()
        if r == 2:
            objs, mx, mean, over = (1 if recs else 0), recs, float(recs), int(recs * 160 > 262144)
        else:
            objs, mx, mean, over = con.execute(f"""SELECT count(*), max(k), avg(k), sum((k * 160 > 262144)::INT) FROM
              (SELECT h3_cell_to_parent(c, {r - 4}) p, count(*) k FROM
                (SELECT DISTINCT h3_cell_to_parent(h3_r10, {r}) c, unit FROM ra) GROUP BY p)""").fetchone()
            # the inner GROUP BY above groups (c,unit) pairs by parent via the distinct subquery
        h3res[r] = (cells, objs, recs, mx, mean)
        h3rows.append([r, f"{cells:,}", f"{recs:,}", f"{objs:,}", f"{mx:,}", f"{mean:,.1f}", f"{mx * 160:,}",
                       f"{mean * 160:,.0f}", f"{over:,}"])
    P(f"Radiation rows aggregated: {rad_rows:,} (grouping step {agg_s:.0f} s).\n")
    P(md_table(["res", "non-empty cells", "records (cell x unit)", "tile objects", "max records/object",
                "mean records/object", "max est. bytes", "mean est. bytes", "objects over 256 KB"], h3rows))

    say("timed queries")
    P("\n\n## 7. Timed DuckDB queries against the Parquet\n")
    P(f"memory_limit {a.memory}, threads {a.threads}. Each query is run twice; the second run benefits from the "
      "OS file cache.\n")
    T.q("count by capture year (all rows)", f"SELECT year(captured_at) y, count(*) FROM {A} GROUP BY 1 ORDER BY 1")
    tk = T.q("Tokyo bbox (35.53-35.82, 139.56-139.92), all years, cpm count (lat/lon predicate)",
             f"SELECT count(*) FROM {A} WHERE unit='cpm' AND latitude BETWEEN 35.53 AND 35.82 AND longitude BETWEEN 139.56 AND 139.92")
    # H3-pruned variant: res-4 cells covering the bbox plus a ring of 1, as one h3_r10 range.
    try:
        la, lo = [35.53 + i * 0.05 for i in range(-1, 8)], [139.56 + i * 0.05 for i in range(-1, 10)]
        pts = ", ".join(f"({x:.4f}, {y:.4f})" for x in la for y in lo)
        cells = [c[0] for c in con.execute(f"""SELECT DISTINCT unnest(h3_grid_disk(h3_latlng_to_cell(x, y, 4), 1))
                                              FROM (VALUES {pts}) v(x, y)""").fetchall()]
        lo_hi = []
        for c in cells:
            lo10 = con.execute("SELECT h3_cell_to_center_child(?, 10)", [c]).fetchone()[0]
            lo_hi.append((lo10, lo10 + 6 * sum(8 ** (15 - d) for d in range(5, 11))))
        lo_, hi_ = min(x[0] for x in lo_hi), max(x[1] for x in lo_hi)
        pr = T.q("Tokyo bbox, same count with an h3_r10 BETWEEN range ahead of the lat/lon predicate",
                 f"SELECT count(*) FROM {A} WHERE h3_r10 BETWEEN {lo_} AND {hi_} AND unit='cpm' AND latitude BETWEEN 35.53 AND 35.82 AND longitude BETWEEN 139.56 AND 139.92")
        same = (pr[0][0] == tk[0][0])
        T.rows[-1] = T.rows[-1][:3] + (f"{pr[0][0]:,} (equals plain count: {same})",)
    except Exception as e:
        say(f"  h3-pruned variant skipped: {e}")
    fy = v1 / "year=2024"
    if fy.exists():
        T.q("Fukushima 10 km bbox (37.331-37.511, 140.919-141.146), 2024, all units count",
            f"SELECT count(*) FROM read_parquet('{fy.as_posix()}/*.parquet') WHERE latitude BETWEEN 37.331 AND 37.511 AND longitude BETWEEN 140.919 AND 141.146")
    else:
        T.rows.append(("Fukushima 10 km bbox, 2024", 0, 0, "year=2024 not in this archive"))
    devs = con.execute(f"SELECT device_id, count(*) n FROM {A} WHERE device_id IS NOT NULL GROUP BY 1 ORDER BY 2 DESC").fetchall()
    for label, idx in (("busiest device", 0), ("typical device (100th busiest)", min(99, len(devs) - 1))):
        if devs:
            d, n = devs[idx]
            T.q(f"one device, all time: {label} (id {d}, {n:,} rows)",
                f"SELECT count(*), min(captured_at)::VARCHAR, max(captured_at)::VARCHAR, avg(value) FROM {A} WHERE device_id = {d}")
    P(md_table(["query", "first run (s)", "second run (s)", "result"],
               [[n, f"{s1:.2f}", f"{s2:.2f}", r if isinstance(r, str) else str(r)] for n, s1, s2, r in T.rows]))

    say("comparison with sample estimates")
    P("\n\n## 8. Side by side with the sample estimates (measurements-2026-10.md)\n")
    cmp_rows = [
        ["rows (kept + quarantined)", EST["rows"][1], f"{kept + qrows + wrows:,}"],
        ["Parquet bytes per row", EST["bytes_per_row"][1], f"{total_bytes / max(kept, 1):.1f}"],
        ["Parquet total", EST["parquet_bytes"][1], f"{total_bytes / 1e9:,.2f} GB"],
        ["device_id present", EST["device_share"][1], f"{con.execute(f'SELECT avg((device_id IS NOT NULL)::INT) FROM {A}').fetchone()[0] * 100:.1f} %"],
        ["md5 missing or malformed", EST["md5_bad_share"][1], f"{(mm + mf) / kept * 100:.3f} %"],
    ]
    ush = {u: n / kept * 100 for u, n in un}
    for u, est in EST["unit"].items():
        cmp_rows.append([f"unit `{u}` share", f"{est:.2f} %", f"{ush.get(u, 0):.3f} %"])
    other = [(u, n) for u, n in un if u not in EST["unit"]]
    if other:
        cmp_rows.append(["units not in the sample", "none", ", ".join(f"{u} ({n:,})" for u, n in other[:8])])
    for r in (2, 4, 6, 8):
        c, o, recs, mx, mean = h3res[r]
        cmp_rows.append([f"res {r} non-empty cells", EST["cells"][r][1], f"{c:,}"])
        cmp_rows.append([f"res {r} tile objects (window all)", EST["objects"][r][1], f"{o:,}"])
        cmp_rows.append([f"res {r} mean est. KB/object", f"{EST['mean_obj_kb'][r]} (12 to 20 expected at full density)", f"{mean * 160 / 1000:,.1f}"])
    if rr:
        cmp_rows.append(["bad device clocks (captured_after_upload)", "228 of 2.2 M in sample (2072: 8, 2080: 220)",
                         next((x[2] for x in rr if x[0] == "captured_after_upload"), "0")])
        cmp_rows.append(["captured before 2011-03-01", "481 in sample (year 2000)",
                         next((x[2] for x in rr if x[0] == "captured_before_2011_03_01"), "0")])
    P(md_table(["measure", "sample estimate", "exact (this archive)"], cmp_rows))
    P(f"\n\nProfile wall time {time.perf_counter() - t_all:,.0f} s; peak RSS {peak_rss_mb() or 0:,.0f} MB.")
    P("\nData: Safecast (CC0), https://safecast.org. Counts of raw readings in their native units; none is converted.")
    text = "\n".join(md) + "\n"
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    Path(a.report).write_text(text, encoding="utf-8")
    print("\n" + text)
    shutil.rmtree(root / "tmp", ignore_errors=True)
    say(f"report written to {a.report}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("--src", default=str(DATA_ROOT / "raw" / "measurements.tar.gz"))
    e.add_argument("--out", default=str(DATA_ROOT / "raw"))
    e.add_argument("--expected-bytes", type=int, default=CSV_EXPECTED_BYTES)
    b = sub.add_parser("build")
    b.add_argument("--csv", default=str(DATA_ROOT / "raw" / "measurements-out.csv"))
    b.add_argument("--out", default=str(DATA_ROOT / "archive"))
    b.add_argument("--memory", default="3GB")
    b.add_argument("--threads", type=int, default=4)
    b.add_argument("--need-gb", type=float, default=45.0, help="planned working space (staging + spill + output)")
    b.add_argument("--keep-stage", action="store_true")
    p = sub.add_parser("profile")
    p.add_argument("--archive", default=str(DATA_ROOT / "archive"), help="the build --out directory (or its archive/v1)")
    p.add_argument("--report", default=str(DATA_ROOT / "archive" / "profile-report.md"))
    p.add_argument("--memory", default="3GB")
    p.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    {"extract": cmd_extract, "build": cmd_build, "profile": cmd_profile}[a.cmd](a)


if __name__ == "__main__":
    main()
