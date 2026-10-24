#!/usr/bin/env python3
"""check_contract.py - CI lint for the Safecast ledger (CONTRACT.yaml) and data registry.

Usage (from anywhere inside the repo):
    python -I scripts/check_contract.py --base origin/dev
    python -I scripts/check_contract.py --base origin/dev --contract /tmp/CONTRACT.yaml

Prints one PASS / FAIL / SKIP line per check; exits 1 if any check FAILs.
Requires: Python 3, PyYAML, git. Reads only; never writes, never needs a credential.

Checks (CONTRACT task T-022, plan task P-03):
  1 ledger-shape        CONTRACT.yaml parses; required keys; legal status; unique ids;
                        blocked tasks name a blocked_on.
  2 reviewed-by         A task that BECAME done in this PR has reviewed_by, and it is
                        not the owner. (Older done tasks are never re-judged.)
  3 result              A task that BECAME pending_review or done in this PR has a result.
  4 migrations          Added migrations: every CREATE TABLE is in docs/data-registry.md
                        and enables RLS in the same file; no existing migration modified,
                        renamed or deleted.
  5 no-docs-html        No .html file ADDED under docs/ (prototypes are React modules).
  6 no-second-framework fastapi/flask/express not added to a requirements*.txt or
                        package.json outside aggregator/.
  7 manifest            If anything under api/ changed, run
                        posit-dlc/scripts/check-manifest.sh api/manifest.json.

"Changed in this PR" means: compared with the merge-base of --base and HEAD
(the same comparison as `git diff --name-status base...HEAD`).
"""
import argparse
import os
import re
import subprocess
import sys

try:
    import yaml
except ImportError:  # pragma: no cover
    print("FAIL setup: PyYAML is not installed (pip install pyyaml)")
    sys.exit(1)

LEGAL_STATUS = ("todo", "in_progress", "blocked", "pending_review", "done")
REQUIRED_KEYS = ("id", "title", "status", "owns", "definition_of_done")
FRAMEWORKS = ("fastapi", "flask", "express")

results = []  # (name, status, detail)


def record(name, status, detail=""):
    results.append((name, status, detail))
    line = "%s %s" % (status, name)
    if detail:
        line += " - " + detail.replace("\n", "\n     ")
    print(line)


def git(*args, check=True):
    p = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), p.stderr.strip()))
    return p


def load_yaml_text(text):
    return yaml.safe_load(text)


def tasks_of(doc):
    if not isinstance(doc, dict) or not isinstance(doc.get("tasks"), list):
        return None
    return [t for t in doc["tasks"] if isinstance(t, dict)]


def blank(v):
    return v is None or (isinstance(v, str) and not v.strip()) or v == []


def norm_person(v):
    return str(v or "").strip().lstrip("@").lower()


# --------------------------------------------------------------------------- checks

def check_ledger(tasks, parse_error):
    name = "1 ledger-shape"
    if parse_error:
        return record(name, "FAIL", "CONTRACT.yaml does not parse: %s" % parse_error)
    if tasks is None:
        return record(name, "FAIL", "CONTRACT.yaml has no top-level `tasks:` list")
    problems, seen = [], set()
    for i, t in enumerate(tasks):
        tid = t.get("id") or "<task #%d>" % (i + 1)
        for k in REQUIRED_KEYS:
            if k not in t or (k != "owns" and blank(t.get(k))):
                problems.append("%s: missing or empty `%s`" % (tid, k))
        if t.get("status") not in LEGAL_STATUS:
            problems.append("%s: status %r is not one of %s" % (tid, t.get("status"), "|".join(LEGAL_STATUS)))
        if t.get("id") in seen:
            problems.append("%s: duplicate id" % tid)
        seen.add(t.get("id"))
        if t.get("status") == "blocked" and blank(t.get("blocked_on")):
            problems.append("%s: status blocked but blocked_on is empty" % tid)
    if problems:
        record(name, "FAIL", "\n".join(problems))
    else:
        record(name, "PASS", "%d tasks" % len(tasks))


def check_status_changes(tasks, base_tasks):
    base_status = {t.get("id"): t.get("status") for t in (base_tasks or [])}
    became_done, became_review = [], []
    for t in tasks or []:
        old, new = base_status.get(t.get("id")), t.get("status")
        if new == old:
            continue
        if new == "done":
            became_done.append(t)
        if new in ("done", "pending_review"):
            became_review.append(t)

    bad = []
    for t in became_done:
        rb, owner = t.get("reviewed_by"), t.get("owner")
        if blank(rb):
            bad.append("%s: status changed to done but reviewed_by is empty (rule 10)" % t.get("id"))
        elif norm_person(rb) == norm_person(owner):
            bad.append("%s: reviewed_by equals owner; the reviewer must not be the author (rule 10)" % t.get("id"))
    if bad:
        record("2 reviewed-by", "FAIL", "\n".join(bad))
    else:
        record("2 reviewed-by", "PASS", "%d task(s) newly done" % len(became_done))

    bad = ["%s: status changed to %s but result is empty (rule 3)" % (t.get("id"), t.get("status"))
           for t in became_review if blank(t.get("result"))]
    if bad:
        record("3 result", "FAIL", "\n".join(bad))
    else:
        record("3 result", "PASS", "%d task(s) newly pending_review/done" % len(became_review))


def read_registry_tables():
    """Return (state, set_of_table_names). state in ok | missing | bad."""
    path = "docs/data-registry.md"
    if not os.path.isfile(path):
        return "missing", set()
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    blocks = re.findall(r"```ya?ml\s*\n(.*?)```", text, flags=re.S)
    for body in reversed(blocks):
        try:
            doc = yaml.safe_load(body)
        except yaml.YAMLError:
            continue
        if isinstance(doc, dict) and isinstance(doc.get("registry"), dict):
            raw = doc["registry"].get("tables") or []
            names = set()
            for item in raw:
                if isinstance(item, dict):
                    item = item.get("name") or item.get("table") or ""
                names.add(strip_ident(str(item)))
            names.discard("")
            return "ok", names
    return "bad", set()


def strip_ident(s):
    s = s.strip().strip('"')
    if "." in s:
        s = s.split(".")[-1]
    return s.strip('"').lower()


CREATE_RE = re.compile(
    r"\bcreate\s+(?:unlogged\s+|temp(?:orary)?\s+)?table\s+(?:if\s+not\s+exists\s+)?"
    r"((?:\"[^\"]+\"|\w+)(?:\s*\.\s*(?:\"[^\"]+\"|\w+))?)", re.I)


def strip_sql_comments(sql):
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return re.sub(r"--[^\n]*", " ", sql)


def rls_enabled(sql, table):
    pat = re.compile(
        r"alter\s+table\s+(?:only\s+)?(?:if\s+exists\s+)?(?:(?:\"?\w+\"?)\s*\.\s*)?\"?%s\"?\s+enable\s+row\s+level\s+security"
        % re.escape(table), re.I)
    return bool(pat.search(sql))


def check_migrations(changes):
    name = "4 migrations"
    mig = [(s, p) for s, p in changes if p.startswith("supabase/migrations/") and p.endswith(".sql")]
    problems = []
    for status, p in mig:
        if status[0] != "A":
            problems.append("%s: migration was %s; applied migrations are immutable - add a new one"
                            % (p, {"M": "MODIFIED", "D": "DELETED", "R": "RENAMED", "T": "type-changed"}.get(status[0], status)))
    state, registry = read_registry_tables()
    new_tables = 0
    notes = []
    for status, p in mig:
        if status[0] != "A" or not os.path.isfile(p):
            continue
        with open(p, encoding="utf-8") as fh:
            sql = strip_sql_comments(fh.read())
        for m in CREATE_RE.finditer(sql):
            t = strip_ident(m.group(1))
            new_tables += 1
            if state == "ok" and t not in registry:
                problems.append("%s: table `%s` is not in docs/data-registry.md `registry.tables` (rule 11)" % (p, t))
            if not rls_enabled(sql, t):
                problems.append("%s: table `%s` has no `enable row level security` in the same file" % (p, t))
    if new_tables and state == "missing":
        problems.append("registry missing: docs/data-registry.md does not exist but a migration creates %d table(s)" % new_tables)
    if new_tables and state == "bad":
        problems.append("registry unreadable: docs/data-registry.md has no yaml block with a top `registry:` key; "
                        "cannot confirm %d new table(s)" % new_tables)
    if state == "missing" and not new_tables:
        notes.append("registry missing (no new tables, so not a failure)")
    if problems:
        record(name, "FAIL", "\n".join(problems))
    else:
        record(name, "PASS", "; ".join(["%d migration file(s) in PR, %d new table(s)" % (len(mig), new_tables)] + notes))


def check_docs_html(changes):
    bad = [p for s, p in changes if s[0] == "A" and p.startswith("docs/") and p.lower().endswith(".html")]
    if bad:
        record("5 no-docs-html", "FAIL", "\n".join(
            "%s: added .html under docs/; a prototype is a React module under app/modules/" % p for p in bad))
    else:
        record("5 no-docs-html", "PASS")


def check_frameworks(base_sha, changes):
    cand = []
    for s, p in changes:
        if s[0] == "D" or p.startswith("aggregator/") or "/node_modules/" in "/" + p:
            continue
        b = p.rsplit("/", 1)[-1]
        if re.fullmatch(r"requirements.*\.txt", b) or b == "package.json":
            cand.append(p)
    bad = []
    for p in cand:
        diff = git("diff", "-U0", "%s...HEAD" % base_sha, "--", p).stdout
        for line in diff.splitlines():
            if not line.startswith("+") or line.startswith("+++"):
                continue
            body = line[1:]
            if p.endswith("package.json"):
                m = re.search(r'"(%s)"\s*:' % "|".join(FRAMEWORKS), body, re.I)
            else:
                m = re.match(r"\s*(%s)(?![A-Za-z0-9_])" % "|".join(FRAMEWORKS), body, re.I)
            if m:
                bad.append("%s: adds `%s`; a second API framework is only allowed under aggregator/" % (p, m.group(1).lower()))
    if bad:
        record("6 no-second-framework", "FAIL", "\n".join(sorted(set(bad))))
    else:
        record("6 no-second-framework", "PASS", "%d manifest file(s) inspected" % len(cand))


def check_manifest(changes):
    name = "7 manifest"
    if not any(p.startswith("api/") for _, p in changes):
        return record(name, "SKIP", "nothing under api/ changed")
    script = "posit-dlc/scripts/check-manifest.sh"
    if not os.path.isfile(script):
        return record(name, "SKIP", "%s not found" % script)
    if not os.path.isfile("api/manifest.json"):
        return record(name, "FAIL", "api/ changed but api/manifest.json is missing (generate with Rscript api/manifestme.R and commit)")
    try:
        p = subprocess.run(["bash", script, "api/manifest.json"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return record(name, "SKIP", "could not run check-manifest.sh (%s)" % e)
    tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-8:])
    if p.returncode == 0:
        record(name, "PASS", "check-manifest.sh api/manifest.json exit 0")
    else:
        record(name, "FAIL", "check-manifest.sh api/manifest.json exit %d\n%s" % (p.returncode, tail))


# --------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default="origin/dev", help="git ref the PR targets (default origin/dev)")
    ap.add_argument("--contract", default="CONTRACT.yaml", help="ledger file to lint (default CONTRACT.yaml)")
    args = ap.parse_args()

    try:
        os.chdir(git("rev-parse", "--show-toplevel").stdout.strip())
    except RuntimeError as e:
        print("FAIL setup: not inside a git repository (%s)" % e)
        return 1

    contract_path = args.contract
    if not os.path.isabs(contract_path):
        contract_path = os.path.join(os.getcwd(), contract_path)

    # Current ledger.
    tasks, parse_error = None, None
    try:
        with open(contract_path, encoding="utf-8") as fh:
            tasks = tasks_of(load_yaml_text(fh.read()))
    except (OSError, yaml.YAMLError) as e:
        parse_error = " ".join(str(e).split())
    check_ledger(tasks, parse_error)

    # Base side of the comparison.
    mb = git("merge-base", args.base, "HEAD", check=False)
    if mb.returncode != 0:
        msg = "base ref %r not found (in CI use fetch-depth: 0; locally `git fetch origin`)" % args.base
        for n in ("2 reviewed-by", "3 result", "4 migrations", "5 no-docs-html", "6 no-second-framework", "7 manifest"):
            record(n, "FAIL", msg)
        return 1
    base_sha = mb.stdout.strip()
    changes = []
    for line in git("diff", "--name-status", "--no-renames", "%s...HEAD" % base_sha.split()[0]).stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            changes.append((parts[0], parts[-1]))

    base_tasks = []
    shown = git("show", "%s:CONTRACT.yaml" % base_sha, check=False)
    if shown.returncode == 0:
        try:
            base_tasks = tasks_of(load_yaml_text(shown.stdout)) or []
        except yaml.YAMLError:
            base_tasks = []  # base ledger unparseable: treat every task as new
    if tasks is not None:
        check_status_changes(tasks, base_tasks)
    else:
        record("2 reviewed-by", "FAIL", "cannot compare: current ledger did not parse")
        record("3 result", "FAIL", "cannot compare: current ledger did not parse")

    check_migrations(changes)
    check_docs_html(changes)
    check_frameworks(base_sha, changes)
    check_manifest(changes)

    failed = [r for r in results if r[1] == "FAIL"]
    print("\n%d check(s): %d FAIL" % (len(results), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
