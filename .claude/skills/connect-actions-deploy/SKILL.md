---
name: connect-actions-deploy
description: How Safecast's GitHub Actions deploy the Plumber API and the Vite/React SPA to Posit Connect - committed manifests, pinned content GUIDs, access_type self-healing, fire-and-forget publishing, and the CI failure modes each pattern prevents. Use when editing .github/workflows/deploy-*.yml, when a CI deploy fails or goes green without a live app, when adding a new deployable, or when someone asks how pushes reach the server.
---

# GitHub Actions → Posit Connect

Two workflows, one per content item:

| Workflow | Deploys | Trigger paths |
|---|---|---|
| `.github/workflows/deploy-api-plumber.yml` | `api/` → Plumber API | `api/**` |
| `.github/workflows/deploy-app-react.yml` | `app/` → static SPA | `app/**` |

Each deploys the **dev** tier on push to `dev` and the **prod** tier on push to
`main` (path-filtered), plus `workflow_dispatch`. `dev` -> `main` is a Tim-only
PR; no agent ever targets `main`. Both
need repo secrets `CONNECT_SERVER` and `CONNECT_API_KEY`, and fail fast with a
plain-English message when anything is missing.

These patterns are lifted from workflows that have deployed green for months in
`timothyfraser/cpportal` and `timothyfraser/sigma`. Each rule below exists
because its absence caused a real outage there.

## Rule 1 — the manifest is committed, never regenerated in CI

`manifest.json` is not a build config. **It is an environment fingerprint of
the machine that generated it** — locale, interpreter version, an MD5 per file.
`rsconnect deploy` regenerates it from whatever machine it runs on; on a CI
runner that records the *runner* instead of your app, and Connect is asked to
satisfy a fingerprint describing the wrong computer. That is the whole of "it
deploys from my laptop and fails in Actions."

So: generate `api/manifest.json` once on a developer machine
(`Rscript api/manifestme.R`), commit it, and let CI **verify** it — never
rewrite it. Deploy with `rsconnect deploy manifest`, which cannot regenerate.

## Rule 2 — the manifest must list every helper on disk

The API workflow diffs `api/manifest.json` against `api/R/*.R` and fails the
deploy on any missing file. A manifest that omits a helper deploys "green" and
then silently 500s on every endpoint that uses the omitted file's functions —
in cpportal this shipped a broken endpoint for weeks before anyone noticed.
When you add a helper: `Rscript api/manifestme.R`, commit the regenerated
manifest **in the same commit** as the helper.

## Rule 3 — content GUIDs are pinned in the workflow env block

Each workflow deploys to an `--app-id` GUID declared at the top of the file.
Automation never invents a GUID and never creates content implicitly — a human
provisions the content item once on Connect and pastes the GUID in (posit-dlc
GATE 2). Until the GUIDs are filled in, the workflows fail fast with
instructions instead of deploying somewhere surprising.

## Rule 4 — access_type is an invariant, asserted after every deploy

The SPA and the API must have matching visibility (or the API more permissive).
In cpportal, a Connect UI hand-edit drifted the API to `acl` while the SPA was
`all` — every API call 401'd for logged-out visitors and the app silently
degraded instead of erroring. The durable fix: each workflow re-asserts the
intended `access_type` on **both** content items after every deploy, so a
future hand-edit self-heals instead of persisting. Do not "tighten" one side
for consistency without changing the other.

## Rule 5 — path filters must cover everything baked into the bundle

The SPA workflow triggers on `app/**`. If some other folder's files get
copied into the Vite build, add that folder to the trigger paths — cpportal
shipped a dead feature because a PR changed only an asset folder and no deploy
fired. The workflow file itself is always in its own path filter, so editing
the workflow re-runs it.

## Rule 6 — fire-and-forget, then verify the health route

A blocking `rsconnect deploy` sits in `wait_for_task()` while Connect restores
the environment — pure Actions-minute burn; Connect finishes server-side
whether or not a runner watches. For long builds, upload the bundle, start the
deploy, watch ~120 s for an immediate failure, then **detach with exit 0**
(sigma's `deploy-connect.yml` pattern; script shape in
`posit-dlc/scripts/publish-async.sh`).

The discipline that comes with it: a detached run reports **DETACHED — upload
accepted, NOT live**. Green is not live. Only a health route answering proves
the app came up — the API ships `GET /health` for exactly this. Never report a
detached deploy as a success, and never smoke-test a URL that is still serving
the previous bundle and call it a pass.

## Rule 7 — VITE_API_BASE is path-relative, set at build time

The SPA bakes the API base into the JS bundle at build time. Keep it
**path-relative** (`/safecast-api`, not `https://connect.../safecast-api`) so the
bundle resolves against `window.location.origin` and works same-origin on
Connect and behind any fronting custom domain. An absolute URL forces
cross-origin calls that CORS then blocks. Change it only if the API's vanity
path changes, then re-run the SPA workflow.

## Adding a new deployable

Copy the closest existing workflow, then walk rules 1–7 as a checklist. Keep
runtime env vars (secrets, DB credentials, `CORS_ORIGIN`) in the Connect
content settings panel, not in the workflow and never in the bundle.
