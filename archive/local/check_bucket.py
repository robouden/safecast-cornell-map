"""check_bucket.py: usage  python -I archive/local/check_bucket.py <repo root> <path to .env with SAFECAST_S3_KEY_ID / SAFECAST_S3_SECRET>
   Read-back check against the bucket: manifest from S3, then DuckDB row counts straight from
remote Parquet chunks via httpfs. Credentials are read from the .env file inside this process
and never printed."""
import sys, json, time
sys.path.insert(0, sys.argv[1] + "/archive/local")
import upload as U
import duckdb

cfg = U.load_config(sys.argv[2])
s3, region = U.connect(cfg, "safecast")
man = json.loads(s3.get_object(Bucket="safecast", Key="archive/v1/manifest.json")["Body"].read())
parts = man["partitions"]
objs = [o for p in parts for o in p.get("objects", [])]
print("manifest from bucket:", len(parts), "partitions,", len(objs), "objects,",
      sum(o.get("rows", 0) for o in objs), "rows; watermark", man.get("upload_watermark"))

con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs;")
endpoint = (cfg.get("SAFECAST_S3_ENDPOINT") or "https://xnbyvefosvgdnvuxmhir.storage.supabase.co/storage/v1/s3")
host = endpoint.replace("https://", "")
con.execute(f"""CREATE SECRET sb (TYPE s3, KEY_ID '{cfg['SAFECAST_S3_KEY_ID']}', SECRET '{cfg['SAFECAST_S3_SECRET']}',
    REGION '{region}', ENDPOINT '{host}', URL_STYLE 'path')""")
picks = [o for o in objs if o["path"].endswith("year=2024/chunk-00000.parquet") or o["path"].endswith("year=2011/chunk-00002.parquet")]
for o in picks:
    t = time.perf_counter()
    n = con.execute(f"SELECT count(*) FROM read_parquet('s3://safecast/{o['path']}')").fetchone()[0]
    print(f"{o['path']}: remote rows {n:,} vs manifest {o['rows']:,} -> {'MATCH' if n == o['rows'] else 'MISMATCH'} ({time.perf_counter()-t:.1f} s)")
t = time.perf_counter()
n = con.execute("""SELECT count(*) FROM read_parquet('s3://safecast/archive/v1/year=2024/*.parquet')
    WHERE lower(trim(unit))='cpm' AND latitude BETWEEN 35.53 AND 35.82 AND longitude BETWEEN 139.56 AND 139.92""").fetchone()[0]
print(f"Tokyo bbox, 2024, cpm, read remotely across 33 chunks: {n:,} rows in {time.perf_counter()-t:.1f} s")
