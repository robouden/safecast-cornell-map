#!/usr/bin/env bash
# connect-publish-async.sh — upload a MANIFEST-BASED bundle (Plumber API) to
# Posit Connect, start the deploy, watch it only BRIEFLY, then detach.
#
# WHY THIS EXISTS (FaultDB T-010, 2026-08-28):
# deploy-api-plumber.yml used to call `rsconnect deploy manifest`, which does
# upload -> deploy -> and then BLOCKS in wait_for_task() until Connect has
# restored the whole R environment and activated the content. For this API that
# restore compiles igraph from source — roughly SEVEN GitHub Actions minutes
# per push, spent watching a server do work it does whether or not a runner is
# looking. The build belongs on Connect; the WAITING does not.
#
# rsconnect-python offers no way out: `deploy manifest` has no
# --no-wait/--detach/--async flag, and its only nearby option (--no-verify)
# skips the post-deploy HTTP check of the deployed URL, NOT the task wait.
# So we drive Connect's own bundle/deploy/tasks API instead. This is a port of
# cpportal's .github/scripts/connect-publish-async.sh (the deploy-airnow.yml /
# deploy-model-fect-train.yml pattern), with sigma's set -e-safe emit() and
# bundle_id output folded in.
#
# Ending the poll does NOT cancel anything: the deploy task is server-side and
# GET /v1/tasks/{id} is read-only. We poll for POLL_BUDGET_SECONDS only to
# catch IMMEDIATE failures (bad manifest, missing package, env-restore error),
# then detach with the task id logged for follow-up in Connect.
#
# The bundle is built from manifest.json's OWN file list (plus manifest.json
# itself) — exactly what rsconnect would ship. A file listed in the manifest
# but missing on disk is a HARD ERROR: the manifest is stale and must be
# regenerated (Rscript api/manifestme.R), never papered over.
#
# API sequence (Connect Server API v1):
#   1. POST /v1/content/{guid}/bundles   body: bundle tar.gz (application/gzip)
#      -> { "id": "<bundle_id>", ... }
#   2. POST /v1/content/{guid}/deploy    body: {"bundle_id": "<bundle_id>"}
#      -> { "task_id": "<task_id>" }
#   3. GET  /v1/tasks/{task_id}?wait=N&first=M   (bounded loop)
#      -> { "output": [...], "last": int, "finished": bool, "code": int, "error": "..." }
#
# Required env:
#   CONNECT_SERVER      e.g. https://connect.systems-apps.com (trailing slash ok)
#   CONNECT_API_KEY     Connect API key (NEVER echoed by this script)
#   CONTENT_GUID        target content GUID — a wrong GUID here overwrites
#                       whatever content it names. The workflow pins it.
#   BUNDLE_DIR          directory containing manifest.json + content files
# Optional env:
#   POLL_BUDGET_SECONDS how long to watch the deploy task before detaching
#                       (default 120; the task keeps running either way)
#   POLL_WAIT_SECONDS   long-poll window per GET /tasks call (default 10) —
#                       this is the poll interval; Connect returns early when
#                       there is new output or the task ends.
#   DRY_RUN=1           build and list the bundle, then STOP before contacting
#                       Connect. Credentials are not required in this mode.
#                       Used to structurally test the bundler off-CI.
#
# Outputs (GITHUB_OUTPUT): deploy_status=succeeded|detached, task_id, bundle_id
#
# Exit codes:
#   0 = deploy finished successfully within budget (deploy_status=succeeded),
#       OR detached cleanly with the task still running on Connect
#       (deploy_status=detached). The log says which, in words.
#   1 = definite failure (stale manifest, upload rejected, deploy rejected,
#       task finished with a nonzero code, bad config)
set -euo pipefail

DRY_RUN="${DRY_RUN:-0}"
: "${BUNDLE_DIR:?BUNDLE_DIR is required}"
if [ "$DRY_RUN" != "1" ]; then
  : "${CONNECT_SERVER:?CONNECT_SERVER is required}"
  : "${CONNECT_API_KEY:?CONNECT_API_KEY is required}"
  : "${CONTENT_GUID:?CONTENT_GUID is required}"
fi
POLL_BUDGET_SECONDS="${POLL_BUDGET_SECONDS:-120}"
POLL_WAIT_SECONDS="${POLL_WAIT_SECONDS:-10}"

SERVER="${CONNECT_SERVER:-}"
SERVER="${SERVER%/}"
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT

fail() { echo "ERROR: $*" >&2; exit 1; }

# set -e safe: `[ -n "$X" ] && echo ...` as a statement exits the script when
# the test is false. Use a function with an explicit if instead.
emit() {
  if [ -n "${GITHUB_OUTPUT:-}" ]; then
    printf '%s\n' "$1" >> "$GITHUB_OUTPUT"
  fi
}

command -v jq >/dev/null || fail "jq is required"
[ -f "${BUNDLE_DIR%/}/manifest.json" ] || fail "no manifest.json in ${BUNDLE_DIR}"

# ---------------------------------------------------------------- 1. bundle --
# Files = manifest.json's declared file list + manifest.json itself.
# `tr -d '\r'`: CI's jq emits bare LF, but the Windows jq build a developer uses
# to dry-run this script (DRY_RUN=1) emits CRLF, and a trailing CR turns every
# path into a phantom "missing file". Stripping it costs nothing on Linux.
mapfile -t FILES < <(jq -r '.files | keys[]' "${BUNDLE_DIR%/}/manifest.json" | tr -d '\r')
[ "${#FILES[@]}" -gt 0 ] || fail "manifest.json declares no files"

MISSING=0
for f in "${FILES[@]}"; do
  if [ ! -f "${BUNDLE_DIR%/}/${f}" ]; then
    echo "ERROR: manifest lists '${f}' but it does not exist in ${BUNDLE_DIR}" >&2
    MISSING=1
  fi
done
[ "$MISSING" -eq 0 ] \
  || fail "stale manifest — regenerate with 'Rscript api/manifestme.R' and commit it (never hand-edit)"

TARBALL="${WORKDIR}/bundle.tar.gz"
# -h dereferences symlinked files so what ships matches what the manifest hashed.
tar -czhf "$TARBALL" -C "${BUNDLE_DIR%/}" manifest.json "${FILES[@]}"
echo "bundle: ${#FILES[@]} files + manifest.json ($(wc -c < "$TARBALL") bytes)"

if [ "$DRY_RUN" = "1" ]; then
  echo "DRY_RUN=1 — bundle contents:"
  tar -tzf "$TARBALL" | sed 's/^/   /'
  echo "DRY_RUN=1 — stopping before upload. Connect was never contacted."
  exit 0
fi

AUTH=(-H "Authorization: Key ${CONNECT_API_KEY}")

# ---------------------------------------------------------------- 2. upload --
UP_BODY="${WORKDIR}/upload.json"
UP_CODE=$(curl -sS -o "$UP_BODY" -w '%{http_code}' \
  -X POST "${SERVER}/__api__/v1/content/${CONTENT_GUID}/bundles" \
  "${AUTH[@]}" -H "Content-Type: application/gzip" \
  --data-binary @"$TARBALL") || fail "curl could not reach ${SERVER} to upload the bundle"
[ "$UP_CODE" = "200" ] || [ "$UP_CODE" = "201" ] \
  || fail "bundle upload failed (HTTP ${UP_CODE}): $(cat "$UP_BODY")"
BUNDLE_ID=$(jq -r '.id' "$UP_BODY" | tr -d '\r')
[ -n "$BUNDLE_ID" ] && [ "$BUNDLE_ID" != "null" ] || fail "no bundle id in upload response"
echo "uploaded bundle id=${BUNDLE_ID}"
emit "bundle_id=${BUNDLE_ID}"

# ---------------------------------------------------------------- 3. deploy --
DEP_BODY="${WORKDIR}/deploy.json"
DEP_CODE=$(curl -sS -o "$DEP_BODY" -w '%{http_code}' \
  -X POST "${SERVER}/__api__/v1/content/${CONTENT_GUID}/deploy" \
  "${AUTH[@]}" -H "Content-Type: application/json" \
  -d "{\"bundle_id\": \"${BUNDLE_ID}\"}") || fail "curl could not reach ${SERVER} to start the deploy"
[ "$DEP_CODE" = "200" ] || [ "$DEP_CODE" = "202" ] \
  || fail "deploy request failed (HTTP ${DEP_CODE}): $(cat "$DEP_BODY")"
TASK_ID=$(jq -r '.task_id' "$DEP_BODY" | tr -d '\r')
[ -n "$TASK_ID" ] && [ "$TASK_ID" != "null" ] || fail "no task_id in deploy response"
echo "deploy task started: ${TASK_ID}"
emit "task_id=${TASK_ID}"

# ----------------------------------------------- 4. bounded watch, then detach
DEADLINE=$(( $(date +%s) + POLL_BUDGET_SECONDS ))
FIRST=0
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  T_BODY="${WORKDIR}/task.json"
  T_CODE=$(curl -sS -o "$T_BODY" -w '%{http_code}' \
    "${SERVER}/__api__/v1/tasks/${TASK_ID}?wait=${POLL_WAIT_SECONDS}&first=${FIRST}" \
    "${AUTH[@]}")
  if [ "$T_CODE" != "200" ]; then
    echo "WARNING: task poll HTTP ${T_CODE} (transient?) — continuing" >&2
    sleep 5
    continue
  fi
  jq -r '.output[]?' "$T_BODY" | sed 's/^/   connect> /'
  NEXT=$(jq -r '.last // 0' "$T_BODY" | tr -d '\r')
  if [ "$(jq -r '.finished' "$T_BODY" | tr -d '\r')" = "true" ]; then
    CODE=$(jq -r '.code' "$T_BODY" | tr -d '\r')
    if [ "$CODE" = "0" ]; then
      echo "deploy task ${TASK_ID} finished successfully within the watch window."
      emit "deploy_status=succeeded"
      exit 0
    fi
    fail "deploy task ${TASK_ID} FAILED (code=${CODE}): $(jq -r '.error // "see output above"' "$T_BODY")"
  fi
  # Guard against a hot loop if Connect returns instantly with no new output.
  if [ "$NEXT" = "$FIRST" ]; then sleep 1; fi
  FIRST="$NEXT"
done

echo "DETACHING after ${POLL_BUDGET_SECONDS}s: task ${TASK_ID} is still running on Connect."
echo "   This is the designed fire-and-forget behavior, NOT a failure — Connect"
echo "   finishes restoring the R environment and activating the API server-side"
echo "   whether or not this runner is watching, and watching costs Actions minutes."
echo "   Follow it in Connect: ${SERVER}/connect/#/apps/${CONTENT_GUID}"
emit "deploy_status=detached"
exit 0
