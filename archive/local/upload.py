#!/usr/bin/env python
"""Upload a local directory tree to Supabase Storage through its S3 endpoint.

CONTRACT T-037 (plan unit S-04). Data credit: Safecast (CC0), https://safecast.org.

Credentials come only from SAFECAST_S3_KEY_ID and SAFECAST_S3_SECRET (optional
SAFECAST_S3_REGION, SAFECAST_S3_ENDPOINT), read from the process environment or from
--env-file. Values are never printed, logged or written; the run prints only
"credentials: loaded from <source>".

Examples (PowerShell, repo root):
  archive/.venv/Scripts/python -I archive/local/upload.py --dry-run `
      --src "$env:LOCALAPPDATA\\safecast-data\\archive\\archive\\v1" --bucket safecast --prefix archive/v1/
  archive/.venv/Scripts/python -I archive/local/upload.py --test-only --bucket safecast --env-file C:\\path\\.env
  archive/.venv/Scripts/python -I archive/local/upload.py --cleanup-test --bucket safecast --env-file C:\\path\\.env

Rules: skip an object when remote Content-Length equals the local size and remote metadata
sha256 equals the local sha256; files over 32 MB go multipart (the endpoint rejects 64 MB bodies with HTTP 413); manifest.json and index.json
are uploaded last, and only if every other object succeeded.
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

DEFAULT_ENDPOINT = "https://xnbyvefosvgdnvuxmhir.storage.supabase.co/storage/v1/s3"
DEFAULT_REGION = "us-east-1"
MB = 1024 * 1024
# Measured 2026-10-23: the endpoint answers HTTP 413 to a 64 MB request body (32 MB passes), so
# the threshold is 32 MB, not 64 MB: every object over 32 MB is multipart in 32 MB parts.
MULTIPART_THRESHOLD = 32 * MB
MULTIPART_CHUNK = 32 * MB
IMMUTABLE = "public, max-age=31536000, immutable"
SHORT = "public, max-age=60"
LAST_NAMES = ("manifest.json", "index.json")
CONTENT_TYPES = {
    ".parquet": "application/vnd.apache.parquet",
    ".json": "application/json",
    ".pmtiles": "application/vnd.pmtiles",
}
BUILD_RE = re.compile(r"(^|/)b[0-9]{8}T[0-9]{6}Z/")
YEAR_RE = re.compile(r"(^|/)archive/v1/year=[^/]+/")
RUN_RE = re.compile(r"(^|/)archive/v1/runs/[0-9]{8}T[0-9]{6}Z/")
ENV_NAMES = ("SAFECAST_S3_KEY_ID", "SAFECAST_S3_SECRET", "SAFECAST_S3_REGION", "SAFECAST_S3_ENDPOINT")
TEST_PREFIX = "_upload-test/"
TEST_RUN = "b20260101T000000Z"
TEST_KEYS = (
    TEST_PREFIX + "index.json",
    TEST_PREFIX + TEST_RUN + "/test-5mb.bin",
    TEST_PREFIX + TEST_RUN + "/test-70mb.bin",
)

_secrets = []  # credential values, used only to scrub text before it is printed


def redact(text):
    s = str(text)
    for v in _secrets:
        if v:
            s = s.replace(v, "***")
    return re.sub(r"(?i)(token|signature|x-amz-credential|x-amz-security-token)=[^&\s]+", r"\1=***", s)


def say(msg):
    print(redact(msg), flush=True)


def die(msg, code=1):
    print("ERROR: " + redact(msg), file=sys.stderr, flush=True)
    sys.exit(code)


# ---------------------------------------------------------------- environment


def read_env_file(path):
    out = {}
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:]
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        elif " #" in v:
            v = v.split(" #", 1)[0].strip()
        if k in ENV_NAMES:
            out[k] = v
    return out


def load_config(env_file):
    vals, source = {}, "environment"
    if env_file:
        p = Path(env_file)
        if not p.is_file():
            die("--env-file not found: %s" % env_file, 2)
        vals = read_env_file(p)
        source = "env-file %s" % p
    for n in ENV_NAMES:
        if not vals.get(n) and os.environ.get(n):
            vals[n] = os.environ[n]
    missing = [n for n in ("SAFECAST_S3_KEY_ID", "SAFECAST_S3_SECRET") if not vals.get(n)]
    if missing:
        die("missing credential variable(s): %s (source: %s)" % (", ".join(missing), source), 2)
    _secrets.extend([vals["SAFECAST_S3_KEY_ID"], vals["SAFECAST_S3_SECRET"]])
    say("credentials: loaded from %s" % source)
    return vals


# ---------------------------------------------------------------- S3 client


def make_client(cfg, region):
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=cfg.get("SAFECAST_S3_ENDPOINT") or DEFAULT_ENDPOINT,
        region_name=region,
        aws_access_key_id=cfg["SAFECAST_S3_KEY_ID"],
        aws_secret_access_key=cfg["SAFECAST_S3_SECRET"],
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"max_attempts": 5, "mode": "standard"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
            max_pool_connections=32,
        ),
    )


def connect(cfg, bucket):
    """Build a client and probe it with a cheap list; on a region error retry once."""
    from botocore.exceptions import ClientError

    region = cfg.get("SAFECAST_S3_REGION") or DEFAULT_REGION
    for attempt in (1, 2):
        s3 = make_client(cfg, region)
        try:
            s3.list_objects_v2(Bucket=bucket, MaxKeys=1)
            say("endpoint ok; region used: %s" % region)
            return s3, region
        except ClientError as e:
            err = e.response.get("Error", {})
            code = err.get("Code", "")
            msg = err.get("Message", "")
            regional = code in ("AuthorizationHeaderMalformed", "InvalidRegionName", "IllegalLocationConstraintException") or "region" in msg.lower()
            if attempt == 1 and regional:
                m = re.search(r"expecting '([a-z0-9-]+)'", msg) or re.search(r"region '([a-z0-9-]+)'", msg)
                new = err.get("Region") or (m.group(1) if m else None)
                if new and new != region:
                    say("region %s rejected (%s); retrying once with %s" % (region, code, new))
                    region = new
                    continue
            if regional:
                die("region error from server (%s: %s). Set SAFECAST_S3_REGION to the region shown in the error." % (code, msg))
            die("could not list bucket %r: %s %s" % (bucket, code, msg))
    die("unreachable")


def head(s3, bucket, key):
    from botocore.exceptions import ClientError

    try:
        return s3.head_object(Bucket=bucket, Key=key)
    except ClientError as e:
        c = e.response.get("Error", {}).get("Code", "")
        status = e.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if c in ("404", "NoSuchKey", "NotFound") or status == 404:
            return None
        raise


# ---------------------------------------------------------------- rules


def cache_control(key):
    name = key.rsplit("/", 1)[-1]
    if name in LAST_NAMES:
        return SHORT
    if BUILD_RE.search(key) or YEAR_RE.search(key) or RUN_RE.search(key):
        return IMMUTABLE
    return SHORT  # quarantine and anything else that may be rewritten


def content_type(key):
    return CONTENT_TYPES.get(os.path.splitext(key)[1].lower(), "application/octet-stream")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(8 * MB)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


POINTERS = ("manifest.json", "index.json")


def walk(src, prefix, min_age=0, skip_pointers=False):
    """List files under src. min_age skips files modified in the last N seconds (still
    being written by a concurrent build); skip_pointers holds back manifest.json and
    index.json so they can be uploaded last, after everything they list."""
    src = Path(src)
    items = []
    now = time.time()
    for p in sorted(src.rglob("*")):
        if not p.is_file():
            continue
        if skip_pointers and p.name in POINTERS:
            continue
        st = p.stat()
        if min_age and now - st.st_mtime < min_age:
            continue
        rel = p.relative_to(src).as_posix()
        items.append({"path": p, "key": prefix + rel, "bytes": st.st_size})
    return items


def norm_prefix(p):
    p = (p or "").lstrip("/")
    return p if (not p or p.endswith("/")) else p + "/"


# ---------------------------------------------------------------- upload


def upload_one(s3, bucket, item, force_new_hash=None):
    from boto3.s3.transfer import TransferConfig

    t0 = time.time()
    key, path, size = item["key"], item["path"], item["bytes"]
    rec = {"key": key, "bytes": size, "seconds": 0.0, "result": ""}
    try:
        digest = force_new_hash or sha256_file(path)
        rec["sha256"] = digest
        h = head(s3, bucket, key)
        if h and h.get("ContentLength") == size and h.get("Metadata", {}).get("sha256") == digest:
            rec["result"] = "skipped (same size and sha256)"
            rec["seconds"] = round(time.time() - t0, 3)
            return rec
        t1 = time.time()
        s3.upload_file(
            str(path),
            bucket,
            key,
            ExtraArgs={
                "ContentType": content_type(key),
                "CacheControl": cache_control(key),
                "Metadata": {"sha256": digest},
            },
            Config=TransferConfig(
                multipart_threshold=MULTIPART_THRESHOLD,
                multipart_chunksize=MULTIPART_CHUNK,
                max_concurrency=4,
            ),
        )
        rec["upload_seconds"] = round(time.time() - t1, 3)
        rec["result"] = "uploaded" + (" (multipart)" if size > MULTIPART_THRESHOLD else "")
    except Exception as e:  # noqa: BLE001 - report every failure per object
        hint = ""
        if size > 50 * MB and "UploadPart" in str(e):
            hint = " [HINT: HTTP 413 from the endpoint; measured 2026-10-23, objects over 50 MB are rejected whatever the part size. Raise the project Storage 'Upload file size limit' (Dashboard > Storage > Settings)]"
        rec["result"] = "FAILED: " + redact(type(e).__name__ + ": " + str(e))[:300] + hint
    rec["seconds"] = round(time.time() - t0, 3)
    return rec


def write_log(records, meta):
    root = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "safecast-data" / "upload-logs"
    root.mkdir(parents=True, exist_ok=True)
    p = root / ("upload-%s.json" % time.strftime("%Y%m%dT%H%M%S", time.gmtime()))
    p.write_text(json.dumps({"meta": meta, "objects": records}, indent=2), encoding="utf-8")
    return p


def list_prefix(s3, bucket, prefix):
    n, total, keys = 0, 0, {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for o in page.get("Contents", []):
            n += 1
            total += o["Size"]
            keys[o["Key"]] = o["Size"]
    return n, total, keys


def run_items(s3, bucket, items, workers):
    first = [i for i in items if i["key"].rsplit("/", 1)[-1] not in LAST_NAMES]
    last = [i for i in items if i["key"].rsplit("/", 1)[-1] in LAST_NAMES]
    records, lock = [], threading.Lock()
    done = {"n": 0, "b": 0}
    total = len(items)

    def work(it):
        r = upload_one(s3, bucket, it)
        with lock:
            done["n"] += 1
            done["b"] += r["bytes"]
            say("[%d/%d] %s  %s  %.1f MB  %.1fs" % (done["n"], total, r["result"][:40], r["key"], r["bytes"] / MB, r["seconds"]))
        return r

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        records += list(ex.map(work, first))
    failed = [r for r in records if r["result"].startswith("FAILED")]
    if last and failed:
        say("holding back %d manifest/index file(s): %d earlier object(s) failed" % (len(last), len(failed)))
        for it in last:
            records.append({"key": it["key"], "bytes": it["bytes"], "seconds": 0.0, "result": "NOT ATTEMPTED (earlier failures)"})
    else:
        for it in last:
            records.append(work(it))
    return records


# ---------------------------------------------------------------- modes


def mode_plan(args):
    prefix = norm_prefix(args.prefix)
    items = walk(args.src, prefix)
    total = sum(i["bytes"] for i in items)
    say("DRY RUN (no network, no hashing): %s -> %s/%s" % (args.src, args.bucket, prefix))
    groups = {}
    for i in items:
        g = "multipart" if i["bytes"] > MULTIPART_THRESHOLD else "single"
        cc = cache_control(i["key"])
        k = (cc, g)
        groups.setdefault(k, [0, 0])
        groups[k][0] += 1
        groups[k][1] += i["bytes"]
    for it in items:
        say("  %-70s %12d B  %s  %s" % (it["key"], it["bytes"], content_type(it["key"]).split("/")[-1], cache_control(it["key"])))
    for (cc, g), (n, b) in sorted(groups.items()):
        say("group: %-40s %-9s objects=%d bytes=%d" % (cc, g, n, b))
    last = [i["key"] for i in items if i["key"].rsplit("/", 1)[-1] in LAST_NAMES]
    say("uploaded last: %s" % (", ".join(last) or "(none)"))
    big = [i for i in items if i["bytes"] > 50 * MB]
    if big:
        say("WARNING: %d object(s) exceed 50 MB; the project Storage file size limit was measured at 50 MB on 2026-10-23 (HTTP 413 above it). Raise it in the dashboard before the real upload." % len(big))
    say("PLAN: %d objects, %d bytes (%.2f GB)" % (len(items), total, total / 1024**3))
    return 0


def mode_upload(args, cfg):
    prefix = norm_prefix(args.prefix)
    s3, region = connect(cfg, args.bucket)
    items = walk(args.src, prefix, args.min_age_seconds, args.skip_pointers)
    local_total = sum(i["bytes"] for i in items)
    say("uploading %d objects (%d bytes) to %s/%s with %d workers" % (len(items), local_total, args.bucket, prefix, args.workers))
    t0 = time.time()
    records = run_items(s3, args.bucket, items, args.workers)
    secs = time.time() - t0
    n, total, keys = list_prefix(s3, args.bucket, prefix)
    wanted = {i["key"]: i["bytes"] for i in items}
    mism = [k for k, b in wanted.items() if keys.get(k) != b]
    say("remote listing %s/%s: %d objects, %d bytes | local: %d objects, %d bytes | size mismatches/missing: %d" % (args.bucket, prefix, n, total, len(items), local_total, len(mism)))
    p = write_log(records, {"bucket": args.bucket, "prefix": prefix, "region": region, "seconds": round(secs, 1), "local_objects": len(items), "local_bytes": local_total, "remote_objects": n, "remote_bytes": total})
    say("upload log: %s" % p)
    bad = [r for r in records if r["result"].startswith(("FAILED", "NOT ATTEMPTED"))]
    return 1 if (bad or mism) else 0


def make_test_files(d, big_mb=70):
    d = Path(d)
    (d / TEST_RUN).mkdir(parents=True, exist_ok=True)
    (d / "index.json").write_text(json.dumps({"schema": "upload-test", "note": "T-037 test object", "pad": "x" * 900}), encoding="utf-8")
    for name, mb in (("test-5mb.bin", 5), ("test-70mb.bin", big_mb)):
        with open(d / TEST_RUN / name, "wb") as f:
            for _ in range(mb):
                f.write(os.urandom(MB))
    return walk(d, TEST_PREFIX)


def mode_test(args, cfg):
    s3, region = connect(cfg, args.bucket)
    with tempfile.TemporaryDirectory(prefix="sc-upload-test-") as td:
        items = make_test_files(td, args.test_big_mb)
        assert sorted(i["key"] for i in items) == sorted(TEST_KEYS)
        order = sorted(items, key=lambda i: i["key"].rsplit("/", 1)[-1] in LAST_NAMES)
        records = []
        ok = True
        for it in order:
            r = upload_one(s3, args.bucket, it)
            records.append(r)
            say("%s  %s  %d B  %.2fs" % (r["result"], r["key"], r["bytes"], r["seconds"]))
            if r["result"].startswith("FAILED"):
                ok = False
        if ok:
            say("--- round trip (download, sha256, headers) ---")
            for it in order:
                key = it["key"]
                h = s3.head_object(Bucket=args.bucket, Key=key)
                body = s3.get_object(Bucket=args.bucket, Key=key)["Body"]
                hh = hashlib.sha256()
                for chunk in iter(lambda: body.read(8 * MB), b""):
                    hh.update(chunk)
                local = sha256_file(it["path"])
                eq = hh.hexdigest() == local and h["ContentLength"] == it["bytes"]
                ok &= eq
                say("%s  bytes=%d  sha256 %s  Content-Type=%s  Cache-Control=%s  meta.sha256 %s" % (
                    key, h["ContentLength"], "EQUAL" if eq else "DIFFERENT", h.get("ContentType"), h.get("CacheControl"),
                    "ok" if h.get("Metadata", {}).get("sha256") == local else "MISSING"))
            # re-run to exercise the skip rule on one small object
            r2 = upload_one(s3, args.bucket, order[0])
            say("skip-rule check on %s: %s" % (order[0]["key"], r2["result"]))
            ok &= r2["result"].startswith("skipped")
        big = next((r for r in records if r["key"].endswith("test-70mb.bin")), None)
        if big and big["result"].startswith("uploaded"):
            sec = big.get("upload_seconds") or big["seconds"]
            say("measured upload speed (%d MB multipart, 4 parallel parts): %.2f MB/s (%.1fs)" % (args.test_big_mb, args.test_big_mb / sec, sec))
    p = write_log(records, {"bucket": args.bucket, "prefix": TEST_PREFIX, "region": region, "mode": "test-only"})
    say("upload log: %s" % p)
    say("TEST " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def mode_cleanup(args, cfg):
    s3, _ = connect(cfg, args.bucket)
    for key in TEST_KEYS:  # exactly these three, never a prefix delete
        if head(s3, args.bucket, key):
            s3.delete_object(Bucket=args.bucket, Key=key)
            say("deleted %s/%s" % (args.bucket, key))
        else:
            say("already absent %s/%s" % (args.bucket, key))
    gone = all(head(s3, args.bucket, k) is None for k in TEST_KEYS)
    n, total, _ = list_prefix(s3, args.bucket, TEST_PREFIX)
    say("verify: all 3 keys gone = %s; objects still under %s: %d" % (gone, TEST_PREFIX, n))
    return 0 if gone else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--src", help="local directory to upload")
    ap.add_argument("--bucket", default="safecast")
    ap.add_argument("--prefix", default="", help="key prefix, e.g. archive/v1/")
    ap.add_argument("--dry-run", action="store_true", help="print the plan only; no network")
    ap.add_argument("--env-file", help="read SAFECAST_S3_* from this file (default: environment)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--test-only", action="store_true", help="upload 3 generated objects to <bucket>/_upload-test/ and round-trip them")
    ap.add_argument("--test-big-mb", type=int, default=70, help="size of the multipart test object (default 70; the file is still keyed test-70mb.bin)")
    ap.add_argument("--cleanup-test", action="store_true", help="delete exactly the 3 test objects and verify")
    ap.add_argument("--min-age-seconds", type=int, default=0,
                    help="skip files modified in the last N seconds (a build is still writing them)")
    ap.add_argument("--skip-pointers", action="store_true",
                    help="hold back manifest.json and index.json (upload them last, in a final run without this flag)")
    args = ap.parse_args()
    if args.workers < 1 or args.workers > 16:
        die("--workers must be 1..16", 2)

    if args.dry_run:
        if not args.src or not Path(args.src).is_dir():
            die("--dry-run needs an existing --src directory", 2)
        return mode_plan(args)
    if args.test_only or args.cleanup_test:
        cfg = load_config(args.env_file)
        rc = mode_test(args, cfg) if args.test_only else 0
        if args.cleanup_test:
            rc = mode_cleanup(args, cfg) or rc
        return rc
    if not args.src or not Path(args.src).is_dir():
        die("--src must be an existing directory", 2)
    cfg = load_config(args.env_file)
    return mode_upload(args, cfg)


if __name__ == "__main__":
    sys.exit(main())
