"""Profile the Safecast measurements.csv archive from HTTP range samples (T-024 / H-01).

Run:  python -I archive/profile/profile_archive.py --sample 2000000

Reads N/4 rows at each byte offset of https://api.safecast.org/system/measurements.csv
(HTTP Range), drops the partial first and last line, prepends the header, loads the
lot into DuckDB and prints one table: rows, rows per capture year, rows per unit,
device_id share, distinct md5sum share, non-empty H3 cells at res 2/4/6/8,
p50/p95 rows per res-8 cell, Parquet bytes/row (ZSTD, md5sum as 16-byte BLOB) and
the wall-clock of each step.  Sample files live in a temp dir and are deleted.

Caveats printed with the table: the CSV is ordered by Uploaded Time descending, so
byte offsets sample upload periods, not capture years; H3 cell counts from a sample
are lower bounds (cells saturate).

Safecast data is CC0 (https://safecast.org).
"""
import argparse
import os
import shutil
import tempfile
import time
import urllib.request

import duckdb
import h3
import pyarrow as pa

URL = "https://api.safecast.org/system/measurements.csv"
HEADER = ("Captured Time,Latitude,Longitude,Value,Unit,Location Name,Device ID,"
          "MD5Sum,Height,Surface,Radiation,Uploaded Time,Loader ID")
BYTES_PER_ROW_MARGIN = 140  # measured ~123.5; margin so we keep enough whole rows

TIMES = []


class step:
    """Context manager that records wall-clock of a named step."""

    def __init__(self, name):
        self.name = name

    def __enter__(self):
        self.t = time.perf_counter()

    def __exit__(self, *exc):
        TIMES.append((self.name, time.perf_counter() - self.t))


def fetch_range(offset, nbytes, dest):
    req = urllib.request.Request(URL, headers={
        "Range": f"bytes={offset}-{offset + nbytes - 1}",
        "User-Agent": "safecast-profile/1.0 (T-024)"})
    with urllib.request.urlopen(req, timeout=180) as r:
        if r.status != 206:
            raise SystemExit(f"expected 206 Partial Content, got {r.status}")
        with open(dest, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
    return os.path.getsize(dest)


def clean_lines(path, out):
    """Drop the partial first and last line of a range chunk; append the rest to out."""
    with open(path, "rb") as f:
        data = f.read()
    first = data.find(b"\n")
    last = data.rfind(b"\n")
    body = data[first + 1:last + 1] if last > first else b""
    out.write(body)
    return body.count(b"\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=2_000_000, help="target rows in total")
    ap.add_argument("--offsets", default="0,8e9,17e9,26e9",
                    help="comma-separated byte offsets (default 0,8e9,17e9,26e9)")
    a = ap.parse_args()
    offsets = [int(float(x)) for x in a.offsets.split(",")]
    per = a.sample // len(offsets)
    tmp = tempfile.mkdtemp(prefix="safecast_profile_")
    try:
        run(a, offsets, per, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run(a, offsets, per, tmp):
    t_all = time.perf_counter()
    csv_path = os.path.join(tmp, "sample.csv")
    dl_bytes = 0
    per_offset_rows = []
    with step("download range samples"):
        with open(csv_path, "wb") as out:
            out.write((HEADER + "\n").encode())
            for i, off in enumerate(offsets):
                chunk = os.path.join(tmp, f"chunk{i}.part")
                dl_bytes += fetch_range(off, per * BYTES_PER_ROW_MARGIN, chunk)
                per_offset_rows.append(clean_lines(chunk, out))
                os.remove(chunk)

    con = duckdb.connect()
    con.execute("PRAGMA threads=4")
    with step("load CSV into DuckDB"):
        con.execute(f"""
            CREATE TABLE raw AS SELECT * FROM read_csv('{csv_path.replace(os.sep, '/')}',
              header=true, all_varchar=true, ignore_errors=true, null_padding=true,
              quote='"', escape='"')""")
        con.execute("""
            CREATE TABLE m AS SELECT
              try_cast("Captured Time" AS TIMESTAMP) AS captured_at,
              try_cast("Latitude" AS DOUBLE) AS lat,
              try_cast("Longitude" AS DOUBLE) AS lon,
              try_cast("Value" AS DOUBLE) AS value,
              "Unit" AS unit,
              nullif("Location Name",'') AS location_name,
              try_cast(nullif("Device ID",'') AS BIGINT) AS device_id,
              lower("MD5Sum") AS md5_hex,
              try_cast(nullif("Height",'') AS DOUBLE) AS height,
              try_cast("Uploaded Time" AS TIMESTAMP) AS uploaded_at,
              try_cast(nullif("Loader ID",'') AS BIGINT) AS loader_id
            FROM raw""")
        con.execute("DROP TABLE raw")
    rows = con.execute("SELECT count(*) FROM m").fetchone()[0]

    with step("rows, years, units, device_id, md5"):
        years = con.execute("""SELECT coalesce(CAST(year(captured_at) AS VARCHAR),'unparsed') y, count(*) n
                           FROM m GROUP BY 1 ORDER BY 1""").fetchall()
        units = con.execute("SELECT coalesce(unit,'(null)'), count(*) n FROM m GROUP BY 1 ORDER BY n DESC").fetchall()
        dev_share = con.execute("SELECT avg((device_id IS NOT NULL)::INT) FROM m").fetchone()[0]
        md5_distinct = con.execute("SELECT count(DISTINCT md5_hex) FROM m").fetchone()[0]
        md5_bad = con.execute("SELECT count(*) FROM m WHERE md5_hex IS NULL OR length(md5_hex)<>32").fetchone()[0]
        up_min, up_max = con.execute("SELECT min(uploaded_at), max(uploaded_at) FROM m").fetchone()

    with step("H3 (latlng_to_cell res 8 and 10 on distinct lat/lon; parents 6/4/2/0)"):
        pairs = con.execute("""SELECT lat, lon, count(*) n FROM m
                           WHERE lat BETWEEN -90 AND 90 AND lon BETWEEN -180 AND 180
                           GROUP BY 1,2""").fetchall()
        bad_geo = rows - sum(p[2] for p in pairs)
        c8 = [h3.str_to_int(h3.latlng_to_cell(p[0], p[1], 8)) for p in pairs]
        c10 = [h3.str_to_int(h3.latlng_to_cell(p[0], p[1], 10)) for p in pairs]
        c6 = [h3.cell_to_parent(h3.int_to_str(c), 6) for c in c8]
        c4 = [h3.cell_to_parent(h3.int_to_str(c), 4) for c in c8]
        c2 = [h3.cell_to_parent(h3.int_to_str(c), 2) for c in c8]
        c0 = [h3.cell_to_parent(h3.int_to_str(c), 0) for c in c8]
        t = pa.table({"lat": [p[0] for p in pairs], "lon": [p[1] for p in pairs],
                      "c0": [h3.str_to_int(x) for x in c0], "c2": [h3.str_to_int(x) for x in c2],
                      "c4": [h3.str_to_int(x) for x in c4], "c6": [h3.str_to_int(x) for x in c6],
                      "c8": c8, "h3_r10": c10})
        con.register("cellmap_arrow", t)
        con.execute("CREATE TABLE cellmap AS SELECT * FROM cellmap_arrow")
        con.execute("""CREATE TABLE g AS SELECT m.*, c.c0, c.c2, c.c4, c.c6, c.c8, c.h3_r10
                       FROM m JOIN cellmap c ON m.lat = c.lat AND m.lon = c.lon""")

    with step("cell counts, saturation, rows per res-8 cell"):
        cells = {}
        for r in (2, 4, 6, 8):
            cells[r] = {}
            for k in (1, 2, 4):  # 1/4, 1/2, all of the sample (by hash of md5)
                cells[r][k] = con.execute(
                    f"SELECT count(DISTINCT c{r}) FROM g WHERE hash(md5_hex) % 4 < {k}").fetchone()[0]
        p50, p95, maxr = con.execute("""SELECT quantile_cont(n,0.5), quantile_cont(n,0.95), max(n)
                                     FROM (SELECT count(*) n FROM g GROUP BY c8)""").fetchone()
        objects = {2: 1}
        for r, pr in ((4, 0), (6, 2), (8, 4)):
            objects[r] = con.execute(f"SELECT count(DISTINCT c{pr}) FROM g").fetchone()[0]

    with step("H3 tile record size (per cell x unit, window all, JSON)"):
        rec = {}
        for r in (2, 4, 6, 8):
            rec[r] = con.execute(f"""
              SELECT count(*), sum(length(CAST(to_json({{
                'h3': lower(hex(c{r}::UBIGINT)), 'unit': unit, 'n': n, 'n_devices': nd,
                'mean': mean, 'p50': p50, 'p95': p95, 'min': mn, 'max': mx,
                'last_captured_at': last}}) AS VARCHAR)) + 1)
              FROM (SELECT c{r}, unit, count(*) n, count(DISTINCT device_id) nd,
                           round(avg(value),3) mean, quantile_cont(value,0.5) p50,
                           quantile_cont(value,0.95) p95, min(value) mn, max(value) mx,
                           max(captured_at) last
                    FROM g GROUP BY c{r}, unit)""").fetchone()

    with step("write Parquet (zstd, md5sum BLOB16, sorted year+h3_r10)"):
        pq = os.path.join(tmp, "pq")
        os.makedirs(pq)
        ok = "captured_at IS NOT NULL AND length(md5_hex)=32"
        con.execute(f"""COPY (SELECT year(captured_at) AS year, captured_at, lat, lon, value,
                                 unit, device_id, unhex(md5_hex) AS md5sum, height, uploaded_at,
                                 loader_id, location_name, h3_r10
                          FROM g WHERE {ok} ORDER BY year, h3_r10)
                        TO '{pq.replace(os.sep, '/')}' (FORMAT parquet, COMPRESSION zstd,
                           PARTITION_BY (year), ROW_GROUP_SIZE 122880)""")
        per_year = {}
        total_pq = 0
        for d in sorted(os.listdir(pq)):
            sz = sum(os.path.getsize(os.path.join(pq, d, f)) for f in os.listdir(os.path.join(pq, d)))
            per_year[d.replace("year=", "")] = sz
            total_pq += sz
        pq_rows = con.execute(f"SELECT count(*) FROM g WHERE {ok}").fetchone()[0]
        yr_rows = dict(con.execute(f"""SELECT CAST(year(captured_at) AS VARCHAR), count(*) FROM g
                                   WHERE {ok} GROUP BY 1""").fetchall())

    total_wall = time.perf_counter() - t_all
    P = print
    P("=" * 78)
    P(f"Safecast archive profile | sample target {a.sample:,} | offsets {offsets}")
    P(f"downloaded {dl_bytes/1e6:,.1f} MB; whole rows kept per offset {per_offset_rows}")
    P("=" * 78)
    P(f"rows loaded                : {rows:,}")
    P(f"uploaded_at range          : {up_min}  ..  {up_max}")
    P(f"rows with device_id        : {dev_share*100:.1f} %")
    P(f"distinct md5sum share      : {md5_distinct/rows*100:.3f} %  ({md5_distinct:,} distinct; {md5_bad:,} bad/missing)")
    P(f"rows with invalid lat/lon  : {bad_geo:,}")
    P("-- rows per capture year (sample) --")
    for y, n in years:
        P(f"  {y:>9} : {n:>10,}  {n/rows*100:5.1f} %")
    P("-- rows per unit (sample) --")
    for u, n in units[:12]:
        P(f"  {u[:20]:<20} : {n:>10,}  {n/rows*100:5.2f} %")
    if len(units) > 12:
        P(f"  ... {len(units)-12} more units")
    P("-- non-empty H3 cells in sample (LOWER BOUNDS); objects = distinct parents 4 levels up --")
    P(f"{'res':>4} {'cells@25%':>10} {'cells@50%':>10} {'cells@100%':>11} {'objects':>8} {'records':>9} {'B/record':>9} {'mean B/object':>14}")
    for r in (2, 4, 6, 8):
        n_rec, tot = rec[r]
        P(f"{r:>4} {cells[r][1]:>10,} {cells[r][2]:>10,} {cells[r][4]:>11,} {objects[r]:>8,} {n_rec:>9,} {tot/n_rec:>9.1f} {tot/objects[r]:>14,.0f}")
    P(f"rows per res-8 cell        : p50 {p50:.0f}   p95 {p95:.0f}   max {maxr:,}")
    P("-- Parquet (zstd, md5sum BLOB16, sorted by year,h3_r10; one file set per year) --")
    P(f"  total {total_pq/1e6:,.1f} MB for {pq_rows:,} rows = {total_pq/pq_rows:.1f} bytes/row")
    for y in sorted(per_year):
        n = yr_rows.get(y, 0)
        P(f"  year {y}: {per_year[y]/1e6:8.2f} MB  rows {n:>9,}  {per_year[y]/max(n,1):6.1f} B/row")
    P("-- wall-clock per step --")
    for n, s in TIMES:
        P(f"  {n:<62} {s:7.1f} s")
    P(f"  {'TOTAL':<62} {total_wall:7.1f} s")
    P("Caveats: the CSV is ordered by Uploaded Time DESC, so byte offsets sample upload periods")
    P("(offset 0 = newest uploads), not capture years; cell counts are lower bounds; objects and")
    P("bytes per object are for window=all only. Data: Safecast, CC0, https://safecast.org")


if __name__ == "__main__":
    main()
