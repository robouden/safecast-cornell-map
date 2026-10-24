"""Generate plain INSERT ... VALUES batch files for public.devices and public.conversion_factors (T-025).
Run: python -I data/devices/load/gen_inserts.py   (stdlib only; reads ../devices.json and ../conversion_factors.csv)"""
import csv, json, sys
from decimal import Decimal
from pathlib import Path

here = Path(__file__).resolve().parent
src = here.parent

def lit(v):
    if v is None or v == "":
        return "NULL"
    return "'" + str(v).replace("'", "''") + "'"

def req(v, what):
    if v is None or v == "":
        sys.exit(f"missing required value: {what}")
    return lit(v)

d = json.loads((src / "devices.json").read_text(encoding="utf-8"))
fetched_at, source = d["fetched_at"], d["source"]
devs = d["devices"]
assert len(devs) == d["count"] == 285, len(devs)
assert len({x["id"] for x in devs}) == len(devs)
cols = "id, manufacturer, model, sensor, fetched_at, source"
for n, i in enumerate(range(0, len(devs), 50), 1):
    rows = []
    for x in devs[i:i + 50]:
        rows.append("(%d, %s, %s, %s, %s::timestamptz, %s)" % (
            int(x["id"]), lit(x.get("manufacturer")), lit(x.get("model")), lit(x.get("sensor")),
            lit(fetched_at), lit(source)))
    (here / f"devices-{n}.sql").write_text(
        f"INSERT INTO public.devices ({cols}) VALUES\n" + ",\n".join(rows) + ";\n", encoding="utf-8")
    print(f"devices-{n}.sql rows={len(rows)}")

with open(src / "conversion_factors.csv", newline="", encoding="utf-8") as f:
    cf = list(csv.DictReader(f))
assert len(cf) == 33, len(cf)
cols = ("scope, key, cpm_per_usvh, radionuclide_assumption, applies_from, source_repo, "
        "source_path_line, source_url, notes, confirmed_by")
rows = []
for r in cf:
    Decimal(r["cpm_per_usvh"])  # must parse
    ap = r["applies_from"].strip()
    rows.append("(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)" % (
        req(r["scope"], "scope"), req(r["key"], "key"), r["cpm_per_usvh"].strip(),
        req(r["radionuclide_assumption"], "radionuclide_assumption"),
        ("'%s'::date" % ap) if ap else "NULL",
        req(r["source_repo"], "source_repo"), req(r["source_path_line"], "source_path_line"),
        req(r["source_url"], "source_url"), lit(r["notes"]), lit(r["confirmed_by"].strip())))
(here / "conversion_factors-1.sql").write_text(
    f"INSERT INTO public.conversion_factors ({cols}) VALUES\n" + ",\n".join(rows) + ";\n", encoding="utf-8")
print("conversion_factors-1.sql rows=%d" % len(rows))
