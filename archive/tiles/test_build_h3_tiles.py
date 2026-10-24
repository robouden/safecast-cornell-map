"""Tests for build_h3_tiles.py on a small synthetic parquet. FAKE DATA throughout: every row below
is invented for the test and is not a Safecast measurement.

Run (venv python has duckdb 2.0 + h3; pytest/jsonschema may come from another site-packages):
    archive/.venv/Scripts/python -m pytest archive/tiles
"""
import json
import re
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_h3_tiles as B  # noqa: E402
import make_pointer_from_index as P  # noqa: E402

FIX = HERE.parent / "fixtures"
RUN = "20261101T030000Z"
MANIFEST = "20261101T020000Z"
START = datetime(2026, 11, 1, 3, 0, 0, tzinfo=timezone.utc)


def check(doc, schema_name):
    """jsonschema when importable, else a small structural check of the keywords these schemas use."""
    schema = json.loads((FIX / schema_name).read_text(encoding="utf-8"))
    try:
        import jsonschema
    except ImportError:
        for k in schema.get("required", []):
            assert k in doc
        return
    errs = list(jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).iter_errors(doc))
    assert not errs, [e.message for e in errs][:3]


# FAKE DATA rows: (captured_at, lat, lon, value, unit, device_id, flags)
TOKYO = (35.68, 139.76)
OSAKA = (34.69, 135.50)
ROWS = [
    # Tokyo cell: cpm spellings, 3 devices + 1 null device
    ("2020-05-01T00:00:00Z", *TOKYO, 10.0, "cpm", 1, []),
    ("2020-05-02T00:00:00Z", *TOKYO, 20.0, " CPM", 1, []),
    ("2020-05-03T00:00:00Z", *TOKYO, 30.0, "Cpm", 2, []),
    ("2021-05-04T00:00:00Z", *TOKYO, 40.0, "cpm", None, []),
    ("2021-05-05T00:00:00Z", *TOKYO, 99.0, "cpm", 3, ["negative_value"]),   # excluded
    # Tokyo dose rate: factor 1 spellings and nSv/h
    ("2020-06-01T00:00:00Z", *TOKYO, 0.10, "usv", 1, []),
    ("2020-06-02T00:00:00Z", *TOKYO, 0.20, "microsievert", 1, []),
    ("2020-06-03T00:00:00Z", *TOKYO, 0.30, "uSv/h", 1, []),
    ("2020-06-04T00:00:00Z", *TOKYO, 0.40, "usv/hr", 1, []),
    ("2020-06-05T00:00:00Z", *TOKYO, 0.50, "uSv/hr", 1, []),
    ("2020-06-06T00:00:00Z", *TOKYO, 600.0, "nSv/h", 1, []),               # -> 0.6
    ("2020-06-07T00:00:00Z", *TOKYO, 7.0, "uSv", 1, []),                   # bare uSv: excluded
    ("2020-06-08T00:00:00Z", *TOKYO, 5.0, "status", 1, []),                # not radiation
    ("2020-06-09T00:00:00Z", *TOKYO, -5.0, "nSv/h", 1, []),                # negative, not flagged by loader
    # Osaka: one cpm reading far in the past (outside recent5y)
    ("2012-01-01T00:00:00Z", *OSAKA, 50.0, "cpm", None, []),
    # Outside the Japan bbox (Paris)
    ("2020-05-01T00:00:00Z", 48.85, 2.35, 70.0, "cpm", 9, []),
]


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    return B.connect(tmp_path_factory.mktemp("duck"), "1GB", 2)


@pytest.fixture(scope="module")
def archive(tmp_path_factory, con):
    root = tmp_path_factory.mktemp("arch")
    for year in sorted({r[0][:4] for r in ROWS}):
        d = root / "archive" / "v1" / f"year={year}"
        d.mkdir(parents=True)
        vals = ",".join(
            f"(TIMESTAMPTZ '{ts}', {lat}, {lon}, {v}::DOUBLE, '{u}', {dev if dev is not None else 'NULL'}::INTEGER, "
            f"{flags!r}::VARCHAR[], h3_latlng_to_cell({lat}, {lon}, 10))"
            for ts, lat, lon, v, u, dev, flags in ROWS if ts.startswith(year))
        con.execute(f"""COPY (SELECT * FROM (VALUES {vals}) t(captured_at, latitude, longitude, value, unit,
                        device_id, quality_flags, h3_r10)) TO '{(d / 'chunk-00000.parquet').as_posix()}' (FORMAT parquet)""")
    return root


def run(archive, tmp_path, con, **kw):
    kw.setdefault("run_id", RUN)
    kw.setdefault("manifest_run_id", MANIFEST)
    kw.setdefault("build_start", START)
    kw.setdefault("min_free_gb", 0)
    kw.setdefault("log", lambda m: None)
    return B.build(archive, tmp_path, con=con, **kw)


def load(tmp_path, rel):
    return json.loads((tmp_path / rel).read_text(encoding="utf-8"))


def tokyo_cell(con, res):
    return f"{B_con_parent(con, TOKYO, res):x}"


def test_records_fields_hex_and_stats(archive, tmp_path, con):
    run(archive, tmp_path, con, windows=["all"], resolutions=(2, 6))
    idx = load(tmp_path, "h3/v1/index.json")
    check(idx, "index.schema.json")
    assert idx["current_build"] == RUN and idx["previous_build"] is None
    paths = [o["path"] for o in idx["objects"]]
    assert f"tiles/h3/v1/b{RUN}/r2/all/all-cells.json" in paths
    parent = tokyo_cell(con, 2)
    t6 = load(tmp_path, f"h3/v1/b{RUN}/r6/all/{parent}.json")
    check(t6, "tile.schema.json")
    assert "_note" not in t6 and t6["derived"] is True and t6["credit"] == "Safecast (CC0)"
    for r in t6["records"]:
        assert re.fullmatch(r"[0-9a-f]{15}", r["h3"]) and isinstance(r["h3"], str)
    cell = tokyo_cell(con, 6)
    by = {r["unit"]: r for r in t6["records"] if r["h3"] == cell}
    cpm = by["cpm"]
    assert cpm["n"] == 4 and cpm["n_devices"] == 2 and cpm["n_device_null"] == 1
    assert cpm["mean"] == 25 and cpm["p50"] == 25 and cpm["min"] == 10 and cpm["max"] == 40
    assert cpm["last_captured_at"] == "2021-05-04T00:00:00Z"
    assert cpm["p95"] == pytest.approx(10 + 0.95 * 3 * 10, abs=1e-6)   # quantile_cont over 10,20,30,40


def test_unit_normalisation_map(archive, tmp_path, con):
    run(archive, tmp_path, con, windows=["all"], resolutions=(6,))
    t = load(tmp_path, f"h3/v1/b{RUN}/r6/all/{tokyo_cell(con, 2)}.json")
    usv = [r for r in t["records"] if r["unit"] == "usv" and r["h3"] == tokyo_cell(con, 6)][0]
    # usv, microsievert, uSv/h, usv/hr, uSv/hr, nSv/h 600 -> 0.6 : six readings; bare uSv, status, negative excluded
    assert usv["n"] == 6
    assert usv["min"] == 0.1 and usv["max"] == 0.6
    assert usv["mean"] == pytest.approx(statistics.mean([0.1, 0.2, 0.3, 0.4, 0.5, 0.6]), abs=1e-6)
    assert usv["p50"] == pytest.approx(0.35, abs=1e-6)
    assert {r["unit"] for r in t["records"]} == {"cpm", "usv"}
    assert "nSv/h" in t["note"] and "divided by 1000" in t["note"]      # normalisation is labelled in the note
    assert not [r for r in t["records"] if r["n"] == 1 and r["unit"] == "cpm" and r["max"] == 99]


def test_bbox_and_res2_all_cells(archive, tmp_path, con):
    run(archive, tmp_path, con, windows=["all"], resolutions=(2,), bbox=[24, 122, 46, 146])
    t = load(tmp_path, f"h3/v1/b{RUN}/r2/all/all-cells.json")
    check(t, "tile.schema.json")
    assert t["parent"] == "all-cells"
    assert sum(r["n"] for r in t["records"]) == 4 + 6 + 1          # Paris excluded
    run_all = load(tmp_path, "h3/v1/index.json")
    assert run_all["objects"][0]["records"] == len(t["records"])


def test_windows(archive, tmp_path, con):
    # build_start 2025-01-01: recent5y = [2020-01-01 (1,826 days earlier), 2025-01-01]
    run(archive, tmp_path, con, windows=["y2021", "recent5y"], resolutions=(6,),
        build_start=datetime(2025, 1, 1, tzinfo=timezone.utc))
    cell, parent = tokyo_cell(con, 6), tokyo_cell(con, 2)
    y = load(tmp_path, f"h3/v1/b{RUN}/r6/y2021/{parent}.json")
    assert [r["n"] for r in y["records"] if r["h3"] == cell] == [1]   # only 2021-05-04 (flagged row excluded)
    r5 = load(tmp_path, f"h3/v1/b{RUN}/r6/recent5y/{parent}.json")
    assert [r["n"] for r in r5["records"] if r["h3"] == cell and r["unit"] == "cpm"] == [4]
    osaka_parent = f"{B_con_parent(con, OSAKA, 2):x}"
    assert not (tmp_path / f"h3/v1/b{RUN}/r6/recent5y/{osaka_parent}.json").exists()   # 2012 is outside 1,826 days


def B_con_parent(con, pt, res):
    # the tile definition: the res-10 cell of the reading, then its ancestor (H3 is only approximately nested)
    return con.execute("SELECT h3_cell_to_parent(h3_latlng_to_cell(?, ?, 10), ?)", [*pt, res]).fetchone()[0]


def test_res8_only_all_and_recent5y(archive, tmp_path, con):
    s = run(archive, tmp_path, con, windows=["all", "y2020", "recent5y"], resolutions=(8,))
    keys = set(s["per_res_window"])
    assert keys == {"r8/all", "r8/recent5y"}


def test_over_budget_flag(archive, tmp_path, con):
    run(archive, tmp_path, con, windows=["all"], resolutions=(6,), budget=200)
    idx = load(tmp_path, "h3/v1/index.json")
    assert idx["objects"] and all(o["over_budget"] is True for o in idx["objects"])
    check(idx, "index.schema.json")
    run(archive, tmp_path / "second", con, windows=["all"], resolutions=(6,), run_id="20261102T030000Z")
    idx2 = load(tmp_path / "second", "h3/v1/index.json")
    assert all("over_budget" not in o for o in idx2["objects"])


def test_index_hashes_and_previous_build(archive, tmp_path, con):
    import hashlib
    run(archive, tmp_path, con, windows=["all"], resolutions=(4,))
    run(archive, tmp_path, con, windows=["all"], resolutions=(4,), run_id="20261102T030000Z")
    idx = load(tmp_path, "h3/v1/index.json")
    assert idx["current_build"] == "20261102T030000Z" and idx["previous_build"] == RUN
    for o in idx["objects"]:
        data = (tmp_path / o["path"].removeprefix("tiles/")).read_bytes()
        assert hashlib.sha256(data).hexdigest() == o["sha256"] and len(data) == o["bytes"]
        assert data == json.dumps(json.loads(data), separators=(",", ":")).encode()   # compact JSON


def test_tiles_are_write_once(archive, tmp_path, con):
    run(archive, tmp_path, con, windows=["all"], resolutions=(4,))
    with pytest.raises(FileExistsError):
        run(archive, tmp_path, con, windows=["all"], resolutions=(4,))


def test_builder_writes_parents_and_current(archive, tmp_path, con):
    import os
    run(archive, tmp_path, con, windows=["all", "y2021"], resolutions=(2, 4, 6))
    v1 = tmp_path / "h3" / "v1"
    cur = load(tmp_path, "h3/v1/current.json")
    par = load(tmp_path, f"h3/v1/b{RUN}/parents.json")
    idx = load(tmp_path, "h3/v1/index.json")
    check(cur, "current.schema.json")
    check(par, "current.schema.json")
    assert (v1 / "current.json").stat().st_size < 2048
    assert cur["current_build"] == RUN and cur["previous_build"] is None and cur["built_at"] == idx["built_at"]
    assert cur["resolutions"] == [2, 4, 6] and cur["windows"] == ["all", "y2021"]
    assert cur["parents_path"] == f"tiles/h3/v1/b{RUN}/parents.json" and cur["index_path"] == "tiles/h3/v1/index.json"
    assert cur["total_objects"] == len(idx["objects"])
    assert cur["credit"] == "Safecast (CC0)" and cur["credit_url"] == "https://safecast.org"
    assert "derived aggregates" in cur["note"]
    assert par["build"] == RUN and par["derived"] is True
    # window then resolution; res 2 is the single all-cells object; counts equal the index
    assert par["parents"]["all"]["2"] == ["all-cells"]
    for w in ("all", "y2021"):
        for res in ("4", "6"):
            listed = par["parents"][w][res]
            assert listed == sorted(listed) and len(listed) == len(set(listed))
            on_disk = sorted(f.stem for f in (v1 / f"b{RUN}" / f"r{res}" / w).glob("*.json"))
            assert listed == on_disk
    assert sum(len(r) for w in par["parents"].values() for r in w.values()) == len(idx["objects"])
    # a parent that is not listed has no tile object (empty area, not an error)
    paris_parent = f"{B_con_parent(con, (48.85, 2.35), 2):x}"
    assert paris_parent in par["parents"]["all"]["6"]            # Paris is in the fixture rows
    assert f"{B_con_parent(con, (-33.0, 151.0), 2):x}" not in par["parents"]["all"]["6"]
    # current.json is the last file written (after the index and parents.json)
    last = os.stat(v1 / "current.json").st_mtime_ns
    assert last >= os.stat(v1 / "index.json").st_mtime_ns
    assert last >= os.stat(v1 / f"b{RUN}" / "parents.json").st_mtime_ns


def test_previous_build_in_pointer(archive, tmp_path, con):
    run(archive, tmp_path, con, windows=["all"], resolutions=(4,))
    run(archive, tmp_path, con, windows=["all"], resolutions=(4,), run_id="20261102T030000Z")
    cur = load(tmp_path, "h3/v1/current.json")
    assert cur["current_build"] == "20261102T030000Z" and cur["previous_build"] == RUN
    assert (tmp_path / "h3" / "v1" / "b20261102T030000Z" / "parents.json").exists()


def test_pointer_from_index_script(archive, tmp_path, con, capsys):
    run(archive, tmp_path, con, windows=["all"], resolutions=(2, 4, 6))
    v1 = tmp_path / "h3" / "v1"
    want_cur, want_par = (v1 / "current.json").read_bytes(), (v1 / f"b{RUN}" / "parents.json").read_bytes()
    (v1 / "current.json").unlink()
    (v1 / f"b{RUN}" / "parents.json").unlink()
    assert P.main(["--index", str(v1 / "index.json")]) == 0
    assert (v1 / "current.json").read_bytes() == want_cur            # same bytes as the builder wrote
    assert (v1 / f"b{RUN}" / "parents.json").read_bytes() == want_par
    capsys.readouterr()
    # dry run: parents.json first, current.json last, headers shown, no credentials needed
    assert P.main(["--index", str(v1 / "index.json"), "--upload", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert out.index(f"tiles/h3/v1/b{RUN}/parents.json") < out.index("tiles/h3/v1/current.json")
    assert "public, max-age=31536000, immutable" in out and "public, max-age=60" in out
    assert "no credentials read" in out


def test_pointer_from_index_requires_dry_run_with_upload(tmp_path):
    with pytest.raises(SystemExit):
        P.main(["--index", str(tmp_path / "missing.json"), "--dry-run"])
