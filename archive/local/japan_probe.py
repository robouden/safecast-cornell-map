# Japan example-area probe over the local Parquet archive (T-024). Usage: python -I archive/local/japan_probe.py <archive/v1 dir> <out.json>
import duckdb, time, json, os, sys
A = sys.argv[1].replace("\\","/") + "/year=*/*.parquet"
con = duckdb.connect(); con.execute("SET memory_limit='3GB'"); con.execute("SET threads=4"); con.execute("SET preserve_insertion_order=false")
con.execute("INSTALL h3 FROM community; LOAD h3;")
out = {}
def q(name, sql):
    t=time.perf_counter(); r=con.execute(sql).fetchall(); out[name]={"seconds":round(time.perf_counter()-t,2),"rows":r}; print(name, round(time.perf_counter()-t,1),"s", r[:12], flush=True)
J = f"read_parquet('{A}') WHERE latitude BETWEEN 24 AND 46 AND longitude BETWEEN 122 AND 146"
q("japan_by_unit", f"SELECT lower(trim(unit)) u, count(*) n FROM {J} GROUP BY 1 ORDER BY 2 DESC LIMIT 8")
q("japan_cpm_by_year", f"SELECT year(captured_at) y, count(*) n, count(DISTINCT device_id) devices FROM {J} AND lower(trim(unit))='cpm' GROUP BY 1 ORDER BY 1")
q("japan_h3_cells", f"SELECT count(DISTINCT h3_cell_to_parent(h3_r10,4)) r4, count(DISTINCT h3_cell_to_parent(h3_r10,6)) r6, count(DISTINCT h3_cell_to_parent(h3_r10,8)) r8 FROM {J} AND lower(trim(unit)) IN ('cpm','usv')")
places = {"Tokyo Station":(35.6812,139.7671),"Fukushima Daiichi 10km":(37.42,141.03),"Aizuwakamatsu":(37.49,139.93),"Hiroshima":(34.39,132.46),"Sapporo":(43.06,141.35),"Osaka":(34.69,135.50)}
for name,(la,lo) in places.items():
    d=0.09; dl=0.09/abs(__import__('math').cos(__import__('math').radians(la)))
    q(f"place:{name}", f"SELECT count(*) n, count(DISTINCT device_id) dev, min(captured_at)::DATE first, max(captured_at)::DATE last, round(median(value),1) p50_cpm FROM read_parquet('{A}') WHERE lower(trim(unit))='cpm' AND latitude BETWEEN {la-d} AND {la+d} AND longitude BETWEEN {lo-dl} AND {lo+dl}")
q("tokyo_res8_cells_2024", f"SELECT count(DISTINCT h3_cell_to_parent(h3_r10,8)) FROM read_parquet('{A}') WHERE year(captured_at)=2024 AND lower(trim(unit))='cpm' AND latitude BETWEEN 35.53 AND 35.82 AND longitude BETWEEN 139.56 AND 139.92")
json.dump(out, open(sys.argv[2], "w"), indent=1, default=str)
print("DONE")
