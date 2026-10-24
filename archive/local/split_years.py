"""Re-write the local year files as chunks of at most --max-mb (CONTRACT T-035/T-039).

The Supabase project's Storage limit is about 50 MB per object (HTTP 413 above it). archive-spec.md
section 4 already names initial-load objects year=YYYY/chunk-NNNNN.parquet, many per year, so this
only splits each year file; nothing about the schema changes. Local only: no upload, no database, no
credential. The source tree is read, never modified. Data: Safecast, CC0, https://safecast.org.

  python -I archive/local/split_years.py --src DIR\\archive\\v1 --out DIR\\archive-split\\v1 --max-mb 45

Per year: COPY (SELECT * FROM read_parquet(year file)) TO a temp dir with FILE_SIZE_BYTES. The scan is
NOT re-sorted: with preserve_insertion_order TRUE the rows leave in the order the source file holds
them (h3_r10, captured_at; the build sorted them), so no ties are reshuffled and no sort spills to
disk. The sort order is then verified, not assumed (inside every chunk and across chunk boundaries).
If FILE_SIZE_BYTES is rejected or a chunk exceeds 50 MB, the year is re-written in fixed row-count
chunks sized from the first attempt's bytes/row. Files are renamed chunk-00000, chunk-00001, ... ;
Parquet key-value metadata (safecast.*) is copied from the source file via KV_METADATA.
quarantine/ is copied unchanged. A year that is already split and verifies is skipped (re-runnable).
DuckDB: memory_limit 3GB, threads 4. Free disk on the data drive must stay above 200 GB.
"""
import argparse
import os
import re
import shutil
import sys
import time
from pathlib import Path

DATA_ROOT = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "safecast-data"
HARD_LIMIT = 50 * 10**6        # Storage ceiling, measured 2026-10-23 (a 50 MB object uploads, 52 MB does not)
FLOOR_GB = 200.0
ROW_GROUP = 131072


def say(msg):
    print(f"[split {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def die(msg):
    print(f"split_years: {msg}", file=sys.stderr, flush=True)
    sys.exit(2)


def free_gb(path):
    p = Path(path)
    while not p.exists():
        p = p.parent
    return shutil.disk_usage(p).free / 1e9


def q(p):
    return str(p).replace("\\", "/").replace("'", "''")


def sql_str(s):
    return "'" + s.replace("'", "''") + "'"


def connect(tmp):
    import duckdb
    con = duckdb.connect()
    con.execute("SET memory_limit='3GB'")
    con.execute("SET threads=4")
    con.execute("SET preserve_insertion_order=true")
    con.execute(f"SET temp_directory='{q(tmp)}'")
    con.execute("SET max_temp_directory_size='20GB'")
    con.execute("SET TimeZone='UTC'")
    return con


def kv_of(con, f):
    rows = con.execute(f"SELECT key::VARCHAR, value::VARCHAR FROM parquet_kv_metadata('{q(f)}')").fetchall()
    return {k: v for k, v in rows if k.startswith("safecast.")}


def copy_opts(kv, extra=None):
    kvs = ", ".join(f"{sql_str(k)}: {sql_str(v)}" for k, v in kv.items())
    return (f"FORMAT PARQUET, COMPRESSION ZSTD, COMPRESSION_LEVEL 3, ROW_GROUP_SIZE {ROW_GROUP}, "
            f"KV_METADATA {{{kvs}}}" + (f", {extra}" if extra else ""))


def rename_chunks(tmpdir, final_dir, prefix):
    files = sorted(tmpdir.glob(f"{prefix}*.parquet"), key=lambda p: int(re.search(r"(\d+)$", p.stem).group(1)))
    final_dir.mkdir(parents=True, exist_ok=True)
    for i, f in enumerate(files):
        f.rename(final_dir / f"chunk-{i:05d}.parquet")
    return sorted(final_dir.glob("chunk-*.parquet"))


def verify_year(con, src_file, chunks, max_bytes, src_rows):
    """Row count, size cap, sort order (inside each chunk and across boundaries), KV metadata."""
    if not chunks:
        die(f"{src_file.parent.name}: no chunks written")
    big = max(c.stat().st_size for c in chunks)
    if big > max_bytes:
        return None, big, f"largest chunk {big:,} B exceeds {max_bytes:,} B"
    glob = chunks[0].parent.as_posix() + "/chunk-*.parquet"
    n = con.execute(f"SELECT count(*) FROM read_parquet('{q(glob)}')").fetchone()[0]
    if n != src_rows:
        return None, big, f"rows {n:,} != source rows {src_rows:,}"
    prev = None
    for c in chunks:
        bad, first, last = con.execute(f"""
            WITH t AS (SELECT h3_r10 h, epoch_us(captured_at) c, file_row_number r FROM read_parquet('{q(c)}', file_row_number=true)),
                 l AS (SELECT h, c, lag(h) OVER (ORDER BY r) ph, lag(c) OVER (ORDER BY r) pc FROM t)
            SELECT count(*) FILTER (WHERE ph IS NOT NULL AND (h < ph OR (h = ph AND c < pc))),
                   (SELECT struct_pack(h := h, c := c) FROM t ORDER BY r LIMIT 1),
                   (SELECT struct_pack(h := h, c := c) FROM t ORDER BY r DESC LIMIT 1)
            FROM l""").fetchone()
        if bad:
            return None, big, f"{c.name}: {bad:,} rows out of (h3_r10, captured_at) order"
        if prev is not None and (first["h"], first["c"]) < (prev["h"], prev["c"]):
            return None, big, f"{c.name}: starts before the previous chunk ends (sort broken across the boundary)"
        prev = last
    want = kv_of(con, src_file)
    for c in chunks:
        got = kv_of(con, c)
        if got != want:
            return None, big, f"{c.name}: key-value metadata {got} != source {want}"
    return n, big, None


def split_year(con, src_file, out_year, max_bytes, work, try_fsb=False):
    year_dir = out_year.name
    src_rows = con.execute(f"SELECT count(*) FROM read_parquet('{q(src_file)}')").fetchone()[0]
    src_bytes = src_file.stat().st_size
    kv = kv_of(con, src_file)
    if "safecast.source_namespace" not in kv:
        die(f"{src_file} lacks safecast.source_namespace key-value metadata")

    if out_year.is_dir():
        chunks = sorted(out_year.glob("chunk-*.parquet"))
        n, big, why = verify_year(con, src_file, chunks, HARD_LIMIT, src_rows) if chunks else (None, 0, "empty")
        if why is None:
            say(f"{year_dir}: already split and verified ({len(chunks)} chunks); skipped")
            return dict(year=year_dir, src_bytes=src_bytes, chunks=len(chunks), big=big, src_rows=src_rows,
                        rows=n, mode="skipped (already done)", total=sum(c.stat().st_size for c in chunks))
        die(f"{out_year} exists but does not verify ({why}); remove it by hand and re-run")

    tmpdir = work / year_dir
    shutil.rmtree(tmpdir, ignore_errors=True)
    mode = "FILE_SIZE_BYTES"
    try:
        if not try_fsb:
            raise RuntimeError("skipped: DuckDB 2.0 FILE_SIZE_BYTES overshot 45 MB to 50.17 MB when measured on year=2011")
        con.execute(f"COPY (SELECT * FROM read_parquet('{q(src_file)}')) TO '{q(tmpdir)}' "
                    f"({copy_opts(kv, f'FILE_SIZE_BYTES {max_bytes}, FILENAME_PATTERN ' + sql_str('tmp-{i}'))})")
        chunks = rename_chunks(tmpdir, out_year, "tmp-")
        n, big, why = verify_year(con, src_file, chunks, HARD_LIMIT, src_rows)
        if why is None:
            shutil.rmtree(tmpdir, ignore_errors=True)
            return dict(year=year_dir, src_bytes=src_bytes, chunks=len(chunks), big=big, src_rows=src_rows,
                        rows=n, mode=mode, total=sum(c.stat().st_size for c in chunks))
        say(f"{year_dir}: FILE_SIZE_BYTES result rejected ({why}); falling back to fixed row counts")
    except Exception as e:  # DuckDB option rejected or write failed
        say(f"{year_dir}: FILE_SIZE_BYTES unavailable ({type(e).__name__}: {e}); falling back to fixed row counts")
    shutil.rmtree(out_year, ignore_errors=True)
    shutil.rmtree(tmpdir, ignore_errors=True)

    # Fallback: fixed row-count chunks, sized from this year's bytes per row (85% of the cap for headroom).
    mode = "fixed rows"
    rpc = int(max_bytes * 0.85 / (src_bytes / src_rows))
    rpc = max(ROW_GROUP, rpc // ROW_GROUP * ROW_GROUP)
    tmpdir.mkdir(parents=True)
    todo = [(lo, min(src_rows, lo + rpc)) for lo in range(0, src_rows, rpc)]
    while todo:   # a range whose chunk lands above the soft cap is halved and re-written
        lo, hi = todo.pop(0)
        f = tmpdir / f"tmp-{lo}.parquet"
        con.execute(f"""COPY (SELECT * EXCLUDE (file_row_number) FROM read_parquet('{q(src_file)}', file_row_number=true)
                        WHERE file_row_number >= {lo} AND file_row_number < {hi})
                        TO '{q(f)}' ({copy_opts(kv)})""")
        if f.stat().st_size > max_bytes and hi - lo > ROW_GROUP:
            f.unlink()
            mid = lo + (hi - lo) // 2 // ROW_GROUP * ROW_GROUP
            todo[:0] = [(lo, mid), (mid, hi)]
    chunks = rename_chunks(tmpdir, out_year, "tmp-")
    n, big, why = verify_year(con, src_file, chunks, HARD_LIMIT, src_rows)
    if why is not None:
        die(f"{year_dir}: {why}")
    shutil.rmtree(tmpdir, ignore_errors=True)
    return dict(year=year_dir, src_bytes=src_bytes, chunks=len(chunks), big=big, src_rows=src_rows, rows=n,
                mode=mode, total=sum(c.stat().st_size for c in chunks))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=str(DATA_ROOT / "archive" / "archive" / "v1"))
    ap.add_argument("--out", default=str(DATA_ROOT / "archive-split" / "v1"))
    ap.add_argument("--max-mb", type=float, default=45.0)
    ap.add_argument("--try-file-size-bytes", action="store_true",
                    help="try COPY ... FILE_SIZE_BYTES first (it overshot the target by 11%% on year=2011, so the "
                         "default goes straight to fixed row counts)")
    ap.add_argument("--years", default="", help="comma list of years to do (default: all)")
    a = ap.parse_args()
    src, out = Path(a.src), Path(a.out)
    max_bytes = int(a.max_mb * 10**6)
    if max_bytes >= HARD_LIMIT:
        die(f"--max-mb {a.max_mb} leaves no headroom under the 50 MB ceiling")
    if not src.is_dir():
        die(f"source dir not found: {src}")
    if src.resolve() == out.resolve() or out.resolve().is_relative_to(src.resolve()):
        die("--out must not be the source tree or inside it")
    want = {y.strip() for y in a.years.split(",") if y.strip()}
    years = [d for d in sorted(src.glob("year=20[1-9][0-9]")) if d.is_dir() and (not want or d.name[5:] in want)]
    if not years:
        die(f"no year=YYYY directories in {src}")
    need = sum((d / "chunk-00000.parquet").stat().st_size for d in years) / 1e9 * 1.05
    free = free_gb(out)
    say(f"free {free:,.1f} GB; the split needs about {need:,.1f} GB; floor {FLOOR_GB:.0f} GB")
    if free - need < FLOOR_GB:
        die(f"free {free:,.1f} GB minus {need:,.1f} GB would drop below the {FLOOR_GB:.0f} GB floor")
    out.mkdir(parents=True, exist_ok=True)
    work = out.parent / "_work"
    work.mkdir(parents=True, exist_ok=True)
    con = connect(work / "duckdb-tmp")
    t0 = time.perf_counter()
    res = []
    for d in years:
        f = d / "chunk-00000.parquet"
        if not f.is_file():
            die(f"{f} not found")
        f_free = free_gb(out)
        if f_free - f.stat().st_size / 1e9 * 1.05 < FLOOR_GB:
            die(f"free {f_free:,.1f} GB: splitting {d.name} would drop below the {FLOOR_GB:.0f} GB floor")
        t = time.perf_counter()
        r = split_year(con, f, out / d.name, max_bytes, work, a.try_file_size_bytes)
        say(f"{r['year']}: {r['chunks']} chunks, max {r['big']:,} B, rows {r['rows']:,} of {r['src_rows']:,}, "
            f"{r['mode']}, {time.perf_counter() - t:,.0f} s; free {free_gb(out):,.1f} GB")
        res.append(r)
    con.close()
    shutil.rmtree(work / "duckdb-tmp", ignore_errors=True)

    if not want:
        qsrc, qout = src / "quarantine", out / "quarantine"
        if not qsrc.is_dir():
            die(f"{qsrc} not found")
        qout.mkdir(parents=True, exist_ok=True)
        for f in sorted(qsrc.glob("*.parquet")):
            shutil.copy2(f, qout / f.name)
            if (qout / f.name).stat().st_size != f.stat().st_size:
                die(f"quarantine copy of {f.name} has the wrong size")
        say(f"quarantine copied unchanged ({sum(1 for _ in qout.glob('*.parquet'))} file)")
    try:
        work.rmdir()
    except OSError:
        pass

    print()
    print(f"{'year':<10}{'src bytes':>16}{'chunks':>8}{'max chunk B':>14}{'rows source':>14}{'rows split':>14}  mode")
    for r in res:
        print(f"{r['year']:<10}{r['src_bytes']:>16,}{r['chunks']:>8}{r['big']:>14,}{r['src_rows']:>14,}{r['rows']:>14,}  {r['mode']}")
    print(f"{'total':<10}{sum(r['src_bytes'] for r in res):>16,}{sum(r['chunks'] for r in res):>8}"
          f"{max(r['big'] for r in res):>14,}{sum(r['src_rows'] for r in res):>14,}{sum(r['rows'] for r in res):>14,}")
    print(f"split bytes total {sum(r['total'] for r in res):,}; wall {time.perf_counter() - t0:,.0f} s")


if __name__ == "__main__":
    main()
