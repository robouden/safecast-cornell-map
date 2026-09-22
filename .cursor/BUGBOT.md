# Bugbot review rules - Fraser Lab

Scope: real bugs, security issues, and this lab's repo rules. Nothing else.

## Never comment on style
Do not comment on code style, formatting, whitespace, naming, comment wording,
code organization, or personal preference. If the only thing to say is style,
say nothing.

## Comment, never block
Every finding is informational. Never fail a check, never request changes,
never block a merge. Tim decides what blocks.

## Skip these paths entirely
Do not review generated or vendored files: node_modules/, dist/, build/,
renv/, renv.lock, *.min.js, *.min.css, previews/site/, .Rproj.user/, lockfiles,
and manifest.json itself (only check whether its checksums were updated; see below).

## Bugs and security (always flag)
- Logic errors, wrong conditions, off-by-one, unhandled NULL/NA/undefined,
  broken error handling, resource leaks, race conditions.
- Any secret, API key, token, password, private key, or connection string with
  credentials in the diff, including comments, tests, fixtures, and .env files.
- SQL built by paste()/glue()/string concatenation instead of parameters;
  eval()/exec() on user input; auth or input validation dropped on an endpoint
  when its siblings have it.

## Lab repo rules (flag each break once)
- Branch rule: feature branches merge into dev. A PR into main from anything
  other than dev breaks the rule. dev->main PRs are Tim's; do not flag those.
  Repos with no dev branch take PRs into main; skip this rule there.
- CONTRACT check-in: if the repo has CONTRACT.yaml, the PR should update its
  task in the same PR with status and a filled-in result. If no task is
  touched, or status/result is left empty, say so and name the task id if you
  can tell which one it is.
- Manifest checksum: if any manifest.json lists a file this PR changes, that
  manifest's checksum for the file must be updated in the same commit
  (md5 of the file with LF line endings). If not, write:
  "manifest.json checksum looks stale for <file>".
- GitHub Actions: flag any new or changed workflow under .github/workflows/
  that runs on every push (on: push with no branch or path filter), adds
  matrix jobs, or drops caching. Actions minutes are scarce.

## Out of scope
- No renames, reformatting, refactors, or "consider" suggestions.
- No dependency upgrades unless they fix a security finding above.

## This repo
- This repo: R Plumber API in api/ and a Vite/React SPA in app/. Check that api/ endpoints and app/ fetch calls still agree on paths and field names.
