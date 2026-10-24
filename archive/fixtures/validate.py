"""Validate the archive/tile/index fixtures against their JSON Schemas (archive-spec.md section 8).

Run from the repo root:  python -I archive/fixtures/validate.py
                         python -I archive/fixtures/validate.py --manifest <path>
                         python -I archive/fixtures/validate.py --current <path>
The second form validates one real manifest file (for example the local archive's) against
manifest.schema.json and nothing else; it does not require the FAKE DATA marker. The third
validates one real tiles/h3/v1/current.json or b<run_id>/parents.json against current.schema.json
(the schema accepts either file).
Uses jsonschema when installed; otherwise falls back to a minimal hand check of
required keys and constants. Also checks the quarantine-row fixture's row_key
against the surrogate rule in archive-spec.md section 2, so the fixture doubles
as a test vector for the loader. Fixtures are FAKE DATA by design.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = [("tile.example.json", "tile.schema.json"),
         ("index.example.json", "index.schema.json"),
         ("manifest.example.json", "manifest.schema.json"),
         ("current.example.json", "current.schema.json")]
RAW_FIELDS = ["captured_time", "latitude", "longitude", "value", "unit", "location_name",
              "device_id", "md5sum", "height", "surface", "radiation", "uploaded_time",
              "loader_id"]
VALID_MD5 = re.compile(r"^[0-9A-Fa-f]{32}$")


def load(name):
    with open(HERE / name, encoding="utf-8") as f:
        return json.load(f)


def row_key(raw):
    """archive-spec.md section 2: md5sum when valid, else MD5 of the domain-prefixed raw fields."""
    if VALID_MD5.match(raw["md5sum"]):
        return raw["md5sum"].lower(), False
    payload = "\x1f".join(["safecast_csv/v1"] + [raw[k] for k in RAW_FIELDS])
    return hashlib.md5(payload.encode("utf-8")).hexdigest(), True


def hand_check(doc, schema):
    errors = [f"missing key {k!r}" for k in schema.get("required", []) if k not in doc]
    for k, sub in schema.get("properties", {}).items():
        if k in doc and "const" in sub and doc[k] != sub["const"]:
            errors.append(f"{k!r} must equal {sub['const']!r}")
    return errors


def validate(doc, schema):
    if "FAKE DATA" not in doc.get("_note", ""):
        return ["fixture lacks a FAKE DATA _note"]
    try:
        import jsonschema
    except ImportError:
        return hand_check(doc, schema)
    v = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    return [f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in v.iter_errors(doc)]


def check_manifest(path, schema_name="manifest.schema.json"):
    """--manifest <path> / --current <path>: validate one arbitrary file against a schema."""
    try:
        import jsonschema  # noqa: F401
        mode = "jsonschema (Draft 2020-12)"
    except ImportError:
        mode = "minimal hand check (jsonschema not installed; weaker)"
    print(f"validator: {mode}")
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError) as e:
        print(f"FAIL  {path}: cannot read as JSON: {e}")
        return 1
    schema = load(schema_name)
    try:
        import jsonschema
        v = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
        errs = [f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in v.iter_errors(doc)]
    except ImportError:
        errs = hand_check(doc, schema)
    if errs:
        print(f"FAIL  {path} against {schema_name}")
        for e in errs:
            print(f"      - {e}")
        return 1
    print(f"OK    {path} is valid against {schema_name}")
    return 0


def main():
    if len(sys.argv) > 1:
        if sys.argv[1] == "--manifest" and len(sys.argv) == 3:
            return check_manifest(sys.argv[2])
        if sys.argv[1] == "--current" and len(sys.argv) == 3:
            return check_manifest(sys.argv[2], "current.schema.json")
        print("usage: validate.py [--manifest <path> | --current <path>]")
        return 2
    try:
        import jsonschema  # noqa: F401
        mode = "jsonschema (Draft 2020-12)"
    except ImportError:
        mode = "minimal hand check (jsonschema not installed)"
    print(f"validator: {mode}")
    failed = 0
    for doc_name, schema_name in PAIRS:
        errs = validate(load(doc_name), load(schema_name))
        if errs:
            failed += 1
            print(f"FAIL  {doc_name} against {schema_name}")
            for e in errs:
                print(f"      - {e}")
        else:
            print(f"OK    {doc_name} validates against {schema_name}")

    # Cross-checks (archive-spec.md 5.1 and 5.3): the tile's build segment equals its run_id, and
    # the index points at a build that is not its own predecessor and holds at least one object.
    tile, idx = load("tile.example.json"), load("index.example.json")
    problems = []
    if f"/b{tile['run_id']}/" not in tile["_note"]:
        problems.append("tile _note path build segment != tile run_id")
    if idx["previous_build"] == idx["current_build"]:
        problems.append("previous_build equals current_build")
    if not any(f"/b{idx['current_build']}/" in o["path"] for o in idx["objects"]):
        problems.append("no object lives in current_build's folder")
    if any(not o["path"].startswith(idx["schema"].removesuffix("/index") + "/") for o in idx["objects"]):
        problems.append("an object path is outside the index's own prefix")
    if problems:
        failed += 1
        print("FAIL  index.example.json cross-checks: " + "; ".join(problems))
    else:
        print("OK    index.example.json points at a build folder it uses; tile run_id matches its path")

    q = load("quarantine-row.example.json")
    raw = {k: q[f"raw_{k}"] for k in RAW_FIELDS}
    key, surrogate = row_key(raw)
    problems = []
    if "FAKE DATA" not in q.get("_note", ""):
        problems.append("lacks a FAKE DATA _note")
    if q["row_key"] != key:
        problems.append(f"row_key {q['row_key']} != expected {key} (surrogate={surrogate})")
    if q["reason"] not in q["reasons"]:
        problems.append("reason is not one of reasons")
    if problems:
        failed += 1
        print("FAIL  quarantine-row.example.json: " + "; ".join(problems))
    else:
        kind = "surrogate" if surrogate else "md5sum"
        print(f"OK    quarantine-row.example.json row_key matches the {kind} rule ({key})")

    print("all fixtures valid" if not failed else f"{failed} fixture(s) failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
