"""Manifest for the local Parquet archive (CONTRACT T-035, plan unit S-02).

Reads the files on disk under <archive>/v1 and writes archive-spec.md section 4's manifest to
<out>/runs/<run_id>/manifest.json first, then <out>/manifest.json. Local only: no upload, no
database, no credential, and no Parquet file is modified. Data: Safecast, CC0, https://safecast.org.

  python -I archive/local/manifest_local.py --archive DIR\\archive\\v1 --build-log DIR\\build-log.json \\
      --source-headers DIR\\raw\\source-headers.txt --out DIR\\archive\\v1

All four flags default to the paths under %LOCALAPPDATA%\\safecast-data. DuckDB runs with
memory_limit 3GB and 4 threads. Validate the result with
  python -I archive/fixtures/validate.py --manifest <path>
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DATA_ROOT = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "safecast-data"
SOURCE_URL = "https://api.safecast.org/system/measurements.csv"
BUCKETS = 32
REASONS = {"wrong_field_count", "unparseable_captured_at", "unparseable_uploaded_at", "unparseable_latlon",
           "unparseable_value", "missing_unit", "captured_before_2011_03_01", "captured_after_upload",
           "latlon_out_of_range", "null_island"}
OBJ_RE = re.compile(r"^(chunk-[0-9]{5}|delta-[0-9]{8}T[0-9]{6}Z|compacted-[0-9]{8}T[0-9]{6}Z-[0-9]{5})[.]parquet$")


def say(msg):
    print(f"[manifest {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def die(msg):
    print(f"manifest_local: {msg}", file=sys.stderr)
    sys.exit(2)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb", buffering=0) as f:
        buf = bytearray(8 * 1024 * 1024)
        view = memoryview(buf)
        while True:
            n = f.readinto(buf)
            if not n:
                break
            h.update(view[:n])
    return h.hexdigest()


def iso(v):
    """Timestamps arrive from DuckDB already formatted as 'YYYY-MM-DDTHH:MM:SSZ' (session TimeZone is UTC; pytz is
    not installed, so no tz-aware Python datetimes). They sort lexicographically. None stays None."""
    return v


def T(col):
    return f"strftime(CAST({col} AS TIMESTAMP), '%Y-%m-%dT%H:%M:%SZ')"


def run_id_to_iso(run_id):
    return dt.datetime.strptime(run_id, "%Y%m%dT%H%M%SZ").strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_headers(path):
    h = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            h[k.strip().lower()] = v.strip()
    for k in ("content-length", "last-modified", "etag"):
        if k not in h:
            die(f"{path} lacks a {k} line")
    return h


def connect(memory, threads, tmp):
    import duckdb
    con = duckdb.connect()
    con.execute(f"SET memory_limit='{memory}'")
    con.execute(f"SET threads={threads}")
    con.execute("SET preserve_insertion_order=false")
    con.execute(f"SET temp_directory='{Path(tmp).as_posix()}'")
    con.execute("SET max_temp_directory_size='20GB'")
    con.execute("SET TimeZone='UTC'")
    return con


def list_objects(v1):
    """(partition or 'quarantine', Path) for every parquet object the manifest must list."""
    found = []
    for d in sorted(v1.iterdir()):
        if not d.is_dir():
            continue
        if d.name == "quarantine" or re.fullmatch(r"year=20[1-9][0-9]", d.name):
            for f in sorted(d.glob("*.parquet")):
                if not OBJ_RE.match(f.name):
                    die(f"{f} does not match the spec object name pattern (archive-spec.md 1.1); "
                        "refusing to list it. Move it out of the archive first.")
                found.append((d.name, f))
    return found


def kind_of(name):
    return name.split("-")[0]   # chunk | delta | compacted


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--archive", default=str(DATA_ROOT / "archive" / "archive" / "v1"))
    ap.add_argument("--build-log", default=str(DATA_ROOT / "archive" / "build-log.json"))
    ap.add_argument("--source-headers", default=str(DATA_ROOT / "raw" / "source-headers.txt"))
    ap.add_argument("--out", default=str(DATA_ROOT / "archive" / "archive" / "v1"))
    ap.add_argument("--memory", default="3GB")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--skip-dup-check", action="store_true",
                    help="do not re-run the bucketed distinct check (then duplicate_row_keys cannot be set; run aborts)")
    a = ap.parse_args()
    if a.threads > 4:
        die("threads above 4 are refused (house rule)")
    t0 = time.perf_counter()
    v1, out = Path(a.archive), Path(a.out)
    if not v1.is_dir():
        die(f"archive dir not found: {v1}")
    log = json.loads(Path(a.build_log).read_text(encoding="utf-8"))
    hdr = parse_headers(a.source_headers)
    run_id = log["run_id"]
    if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", run_id):
        die(f"build-log run_id {run_id!r} is not a spec run_id")
    objs = list_objects(v1)
    n_year = sum(1 for p, _ in objs if p != "quarantine")
    say(f"{len(objs)} objects ({n_year} year files, {len(objs) - n_year} quarantine); run_id {run_id}")

    # sha256 of every object, in threads (hashlib releases the GIL), started first.
    total_bytes = sum(f.stat().st_size for _, f in objs)
    say(f"hashing {total_bytes / 1e9:,.2f} GB in the background")
    pool = ThreadPoolExecutor(max_workers=4)
    sha_futs = {f: pool.submit(sha256_file, f) for _, f in objs}

    con = connect(a.memory, a.threads, out / "tmp-manifest")
    try:
        entries = []   # one dict per object
        surrogate_total = 0
        nonrad_total = 0
        for part, f in objs:
            q = f.as_posix()
            if part == "quarantine":
                rows = con.execute(f"SELECT count(*) FROM read_parquet('{q}')").fetchone()[0]
                mn_c = mx_c = mn_u = mx_u = None
            else:
                rows, mn_c, mx_c, mn_u, mx_u, sur, nonrad = con.execute(f"""
                    SELECT count(*), {T('min(captured_at)')}, {T('max(captured_at)')}, {T('min(uploaded_at)')}, {T('max(uploaded_at)')},
                           sum((list_contains(quality_flags, 'surrogate_key_md5_missing')
                                OR list_contains(quality_flags, 'surrogate_key_md5_malformed'))::INT),
                           sum((lower(trim(unit)) NOT IN ('cpm', 'usv'))::INT)
                    FROM read_parquet('{q}')""").fetchone()
                surrogate_total += int(sur or 0)
                nonrad_total += int(nonrad or 0)
            entries.append({"part": part, "file": f, "rows": int(rows), "mn_c": mn_c, "mx_c": mx_c,
                            "mn_u": mn_u, "mx_u": mx_u})
            say(f"  {part}/{f.name}: {rows:,} rows")

        year_rows = sum(e["rows"] for e in entries if e["part"] != "quarantine")
        q_rows = sum(e["rows"] for e in entries if e["part"] == "quarantine")

        # Upload watermark: max uploaded_at over every year file; the quarantine files hold raw text,
        # so their maximum (TRY_CAST) is computed separately and the larger of the two is the watermark.
        wm_year = max(e["mx_u"] for e in entries if e["mx_u"] is not None)
        wm_quar = None
        for _, f in [o for o in objs if o[0] == "quarantine"]:
            v = con.execute(f"SELECT {T('max(try_cast(raw_uploaded_time AS TIMESTAMPTZ))')} "
                            f"FROM read_parquet('{f.as_posix()}')").fetchone()[0]
            if v is not None and (wm_quar is None or v > wm_quar):
                wm_quar = v
        watermark = max(w for w in (wm_year, wm_quar) if w is not None)
        say(f"watermark: year files {iso(wm_year)}; quarantine raw {iso(wm_quar)}; used {iso(watermark)}")

        # Quarantine reasons: first reason per row, so the counts sum to the quarantined rows.
        qglob = (v1 / "quarantine").as_posix() + "/*.parquet"
        qc = dict(con.execute(f"SELECT reason, count(*) FROM read_parquet('{qglob}') GROUP BY 1 ORDER BY 2 DESC").fetchall())
        bad = set(qc) - REASONS
        if bad:
            die(f"quarantine holds reasons the schema does not know: {sorted(bad)}")
        qc = {k: int(v) for k, v in qc.items()}

        # Duplicate row_key over every year file, in hash buckets so the distinct count fits in 3 GB
        # (same check as build_local.py profile, section 5).
        if a.skip_dup_check:
            die("--skip-dup-check: duplicate_row_keys 0 would be unproven; the manifest is not written")
        t = time.perf_counter()
        yglob = v1.as_posix() + "/year=*/*.parquet"
        dups = 0
        for b in range(BUCKETS):
            dups += con.execute(f"SELECT count(*) - count(DISTINCT row_key) FROM read_parquet('{yglob}') "
                                f"WHERE hash(row_key) % {BUCKETS} = {b}").fetchone()[0]
        say(f"duplicate row_key over all year files: {dups} ({time.perf_counter() - t:.0f} s, re-run, {BUCKETS} buckets)")
    finally:
        con.close()
        tmp = out / "tmp-manifest"
        if tmp.is_dir():
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
    if dups != 0:
        die(f"duplicate_row_keys = {dups}, not 0: spec section 2 aborts the run before the manifest is written")

    # Reconcile against the build log before anything is written.
    if year_rows != log["rows_archived"]:
        die(f"year rows on disk {year_rows:,} != build-log rows_archived {log['rows_archived']:,}")
    if q_rows != log["rows_quarantined"]:
        die(f"quarantine rows on disk {q_rows:,} != build-log rows_quarantined {log['rows_quarantined']:,}")
    if sum(qc.values()) != q_rows:
        die(f"quarantine reason counts sum {sum(qc.values()):,} != quarantine rows {q_rows:,}")
    if log["rows_read"] != year_rows + q_rows + log["rows_deduped"]:
        die("build-log rows_read does not reconcile with disk")

    say("waiting for sha256")
    shas = {f: fut.result() for f, fut in sha_futs.items()}
    pool.shutdown()

    def obj(e):
        f = e["file"]
        return {"path": f"archive/v1/{e['part']}/{f.name}", "kind": kind_of(f.name), "run_id": run_id,
                "rows": e["rows"], "bytes": f.stat().st_size, "sha256": shas[f],
                "min_captured_at": iso(e["mn_c"]), "max_captured_at": iso(e["mx_c"]),
                "min_uploaded_at": iso(e["mn_u"]), "max_uploaded_at": iso(e["mx_u"])}

    parts = {}
    for e in entries:
        if e["part"] != "quarantine":
            parts.setdefault(e["part"], []).append(obj(e))
    started = run_id_to_iso(log["started_at"])
    finished = (dt.datetime.strptime(started, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
                + dt.timedelta(seconds=float(log["wall_seconds"]))).strftime("%Y-%m-%dT%H:%M:%SZ")
    counts = {"rows_read": log["rows_read"], "rows_archived": log["rows_archived"],
              "rows_quarantined": log["rows_quarantined"], "rows_deduped": log["rows_deduped"],
              "duplicate_row_keys": 0, "surrogate_keys": surrogate_total, "non_radiation_unit_rows": nonrad_total}
    note = (
        "Built from the local archive on disk (archive/local/manifest_local.py, CONTRACT T-035). "
        f"loader_version: the build log says 'local-0.1.0' (build_local.py); the schema needs semver, so it is recorded as "
        f"{re.sub('^local-', '', log['loader_version'])}. "
        f"finished_at = started_at + build wall_seconds ({log['wall_seconds']}) from build-log.json; the build did not log an end time. "
        "source.content_length, etag and last_modified are the curl -I values of the upstream tarball measurements.tar.gz "
        f"(9,276,246,032 bytes, not the {log['csv_bytes']:,}-byte extracted CSV); the url is the schema constant, "
        "source-headers.txt does not record it. "
        "run_mode is initial. Objects are the chunk-NNNNN files listed under partitions (one or many per capture year; "
        "archive/local/split_years.py splits per-year files to <= 45 MB because the Supabase project rejects objects "
        "over ~50 MB), all with the build run_id. "
        "Quarantine objects: rows only; their timestamp columns are raw text, so min/max captured_at and uploaded_at are null. "
        "quarantine.counts use the first reason per row, so they sum to rows_quarantined. "
        "upload_watermark = max uploaded_at over the year files, compared with max TRY_CAST(raw_uploaded_time) over quarantine "
        "(spec: every row read); the larger is used. "
        "duplicate_row_keys 0 was re-computed by this script (count(*) - count(DISTINCT row_key) over year=*/, 32 hash buckets), "
        "not copied from profile-report.md. "
        "surrogate_keys = rows flagged surrogate_key_md5_missing or _malformed; non_radiation_unit_rows = rows whose "
        "lower(trim(unit)) is not cpm or usv (archive-spec.md 3.4). "
        "counts equals totals because this is the only run. "
        "Not provided by a local build: compacted objects and per-object sha256 of anything other than these files "
        "(superseded is empty); derived index hashes are null until tiles are built; the Parquet key-value metadata "
        "already carries safecast.source_namespace=safecast_csv, the files were not rewritten."
    )
    manifest = {
        "_note": note,
        "schema": "archive/v1/manifest",
        "run_id": run_id,
        "run_mode": "initial",
        "loader_version": re.sub("^local-", "", log["loader_version"]),
        "started_at": started,
        "finished_at": finished,
        "source": {"url": SOURCE_URL, "etag": hdr["etag"], "last_modified": hdr["last-modified"],
                   "content_length": int(hdr["content-length"]), "namespace": "safecast_csv"},
        "upload_watermark": iso(watermark),
        "partitions": [{"partition": p, "objects": parts[p]} for p in sorted(parts)],
        "quarantine": {"objects": [obj(e) for e in entries if e["part"] == "quarantine"], "counts": qc},
        "counts": counts,
        "totals": dict(counts),
        "superseded": [],
        "derived": {"h3_index_sha256": None, "pmtiles_index_sha256": None},
    }
    text = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    run_dir = out / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "manifest.json").write_text(text, encoding="utf-8", newline="\n")   # per-run first
    (out / "manifest.json").write_text(text, encoding="utf-8", newline="\n")       # current last
    say(f"wrote {run_dir / 'manifest.json'}")
    say(f"wrote {out / 'manifest.json'}")
    say(f"year rows {year_rows:,}; quarantine rows {q_rows:,}; watermark {manifest['upload_watermark']}; "
        f"surrogate_keys {surrogate_total:,}; non_radiation_unit_rows {nonrad_total:,}; wall {time.perf_counter() - t0:,.0f} s")


if __name__ == "__main__":
    main()
