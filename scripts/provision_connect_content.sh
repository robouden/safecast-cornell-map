#!/usr/bin/env bash
# provision_connect_content.sh — PRINTS the Connect provisioning calls. Runs none.
#
# WHY THIS SCRIPT DOES NOT EXECUTE ANYTHING
# -----------------------------------------
# Creating content on Connect is the one step automation must not take
# (posit-dlc GATE 2). A script that creates content can create it twice, create
# it with the wrong name, or silently create a fifth item nobody knows about —
# and a GUID that automation invented is a GUID no human ever chose to trust.
# So this prints eight curl calls; a human reads them, runs them, and keeps the
# returned GUIDs.
#
# WHAT TO DO WITH THE OUTPUT
# --------------------------
#   1. Read every printed call. Confirm the names and vanity paths are what you
#      want BEFORE running any of them.
#   2. Run the four POST calls. Each returns JSON containing "guid".
#   3. Run the matching vanity PATCH call for each GUID.
#   4. Paste the four GUIDs into all three places, which must agree:
#        - .github/workflows/deploy-app-react.yml     env: block
#        - .github/workflows/deploy-api-plumber.yml   env: block
#        - connect-target.yaml                        tiers: block
#      Until then the workflows fail fast on the REPLACE-ME-* sentinels rather
#      than deploying somewhere unintended.
#   5. Deploy the API tier first, then the SPA: the SPA's /health tile has
#      nothing to talk to otherwise.
#
# Usage:
#   export CONNECT_SERVER=https://connect.systems-apps.com
#   export CONNECT_API_KEY=...        # from a gitignored .env; never committed
#   bash scripts/provision_connect_content.sh
#
# The API key is read only to build the printed command text. It is NEVER
# echoed: the printed calls reference "$CONNECT_API_KEY" so you run them in a
# shell that already has it, and a workflow log or a pasted transcript of this
# output contains no credential.

set -euo pipefail

server="${CONNECT_SERVER:-}"
api_key="${CONNECT_API_KEY:-}"

if [ -z "$server" ] || [ -z "$api_key" ]; then
  echo "Refusing to print anything." >&2
  echo >&2
  echo "  CONNECT_SERVER and CONNECT_API_KEY must BOTH be set in this shell." >&2
  echo "  Missing:" >&2
  [ -z "$server" ]  && echo "    CONNECT_SERVER   (e.g. https://connect.systems-apps.com)" >&2
  [ -z "$api_key" ] && echo "    CONNECT_API_KEY  (from your gitignored .env)" >&2
  echo >&2
  echo "  Printing the calls without them would hand you commands that 401" >&2
  echo "  against a server you have not named, which reads as a permissions" >&2
  echo "  bug an hour later. See posit-dlc/core/02-publisher-credentials.md." >&2
  exit 1
fi

base="${server%/}"

echo "# ============================================================"
echo "# Safecast Connect provisioning — COPY, READ, THEN RUN BY HAND"
echo "# server: $base"
echo "# api key: present in this shell (value withheld, and never printed)"
echo "# ============================================================"
echo "#"
echo "# STEP 1 of 2 — create the four content items."
echo "# Each POST prints JSON; the field you want is \"guid\"."
echo

# name | title | description
items="
safecast-web|Safecast|Safecast SPA (production) — built from app/ on branch main.
safecast-api|safecast-api|Safecast Plumber API (production) — built from api/ on branch main.
safecast-web-dev|Safecast (dev)|Safecast SPA (dev tier) — built from app/ on branch dev.
safecast-api-dev|safecast-api-dev|Safecast Plumber API (dev tier) — built from api/ on branch dev.
"

printf '%s\n' "$items" | while IFS='|' read -r name title description; do
  [ -n "$name" ] || continue
  cat <<EOF
# --- $name ---
curl -sS -X POST "$base/__api__/v1/content" \\
  -H "Authorization: Key \$CONNECT_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
        "name": "$name",
        "title": "$title",
        "description": "$description",
        "access_type": "all"
      }'

EOF
done

echo "# access_type 'all' is deliberate and is an INVARIANT, not a default:"
echo "# the SPA must reach the API from logged-out browsers, so the API can"
echo "# never be less permissive than the SPA of the same tier. Both deploy"
echo "# workflows re-assert this on every run, so a Connect UI hand-edit"
echo "# self-heals on the next push instead of quietly 401ing every API call."
echo
echo "# ============================================================"
echo "# STEP 2 of 2 — set the vanity path on each item."
echo "# Substitute the GUID each POST above returned. A vanity path is what"
echo "# makes '/safecast-api' a stable base the SPA bundle can be built"
echo "# against; without it the content URL carries an opaque id that changes"
echo "# if the item is ever recreated."
echo

vanities="
safecast-web|/safecast/|dc8b50b5-8aa4-4cc3-a726-f2238783cb86
safecast-api|/safecast-api/|acdb5c88-7de6-43cf-be89-7597e8c54458
safecast-web-dev|/safecast-dev/|69a1db95-54dc-47db-ae6d-66fd1d66163e
safecast-api-dev|/safecast-dev-api/|1d8eabe1-971d-40a8-917f-2969c5ab51ac
"

printf '%s\n' "$vanities" | while IFS='|' read -r name path sentinel; do
  [ -n "$name" ] || continue
  cat <<EOF
# --- $name -> $path ---
curl -sS -X PUT "$base/__api__/v1/content/$sentinel/vanity" \\
  -H "Authorization: Key \$CONNECT_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"path": "$path", "force": false}'

EOF
done

cat <<'EOF'
# ============================================================
# AFTERWARDS
#
#   Paste each returned GUID into ALL THREE of:
#     .github/workflows/deploy-app-react.yml     env: SAFECAST_*_GUID_*
#     .github/workflows/deploy-api-plumber.yml   env: SAFECAST_*_GUID_*
#     connect-target.yaml                        tiers: prod/dev web/api guid
#
#   They must agree. The workflows cross-check the OTHER tier member's GUID
#   when they self-heal access_type, so a GUID pasted into only one file
#   silently skips half the invariant.
#
#   Confirm before you trust it:
#     bash posit-dlc/scripts/preflight.sh    # is this GUID the thing you mean?
#     bash posit-dlc/scripts/verify.sh       # does /health actually answer?
#
#   Nothing above was executed. This script only ever prints.
# ============================================================
EOF
