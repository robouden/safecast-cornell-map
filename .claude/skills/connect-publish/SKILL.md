---
name: connect-publish
description: Deploy the Safecast Plumber API (api/) or the React SPA (app/) to the Posit Connect server with rsconnect, including manifest hygiene and the failure modes that eat the first hour. Use when someone is ready to publish, when a deploy fails with a bundle or dependency error, or when someone asks how their app gets a public URL.
---

# Publishing Safecast to Posit Connect

The target server is declared in [`connect-target.yaml`](../../../connect-target.yaml)
at the repo root. **Publisher credentials are handed out by the instructor.**
Nothing in this repo contains an API key, and CI keeps its copy in repo secrets.

## Set up once

```bash
# Python side (drives Connect for static deploys and CI)
python -m pip install rsconnect-python
```

```r
# R side (Plumber API deploys)
install.packages("rsconnect")
```

Copy [`.env.template`](../../../.env.template) to a **gitignored** `.env` in
the repo root and fill `CONNECT_API_KEY` (and `BROKER_KEY` if you also wire
the MCP broker). The template already has:

```
CONNECT_SERVER=https://connect.systems-apps.com
CONNECT_API_KEY=
BROKER_KEY=
```

`.env` is already in `.gitignore`. Confirm with `git status` before you commit —
a leaked publisher key is the one mistake that cannot be undone by a revert.

## Safecast is TWO content items per tier — four in all

| Content | Folder | Type | Tier | Deploy order |
|---|---|---|---|---|
| `safecast-dev-api` | `api/` | Plumber API | dev (`dev` branch) | **first** |
| `safecast-dev` | `app/dist/` | static HTML (built by Vite) | dev | second |
| `safecast-api` | `api/` | Plumber API | prod (`main`, Tim-only) | **first** |
| `safecast` | `app/dist/` | static HTML (built by Vite) | prod | second |

Deploy the API, wire its URL into the SPA build (`VITE_API_BASE`), rebuild,
deploy the SPA. Keep `VITE_API_BASE` **path-relative** (e.g. `/safecast-api`)
so the same bundle works same-origin on Connect and behind any fronting domain.

## The script contract (api/)

Run them in this order. Do not skip `testme.R`: a deploy of an app that never
ran locally fails on the server, where the logs are further away.

```r
source("api/runme.R")        # start Plumber locally; hit /health and /__docs__/
source("api/testme.R")       # the API test suite — must be green before anything
source("api/manifestme.R")   # rsconnect::writeManifest() — on YOUR machine, never CI
source("api/deployme.R")     # rsconnect::deployApp() to the confirmed GUID
```

## The SPA (app/)

```bash
cd app
npm ci
VITE_API_BASE=/safecast-api npm run build
cd dist
rsconnect deploy html . \
  --server "$CONNECT_SERVER" --api-key "$CONNECT_API_KEY" \
  --app-id "<SPA_GUID>" --entrypoint index.html --title "Safecast"
```

## Manifest hygiene — the rules that prevent most failures

1. **Deploy from the app folder, not the repo root.** The manifest describes the
   directory it was written in. Extra folders get bundled, dependency detection
   goes wide, and the build times out.
2. **Pin your dependencies.** A clean `renv.lock` or a loadable library set for
   R; `package-lock.json` for the SPA. "It works on my laptop" is a statement
   about your laptop.
3. **Regenerate the manifest after every dependency or R/ helper change — on a
   developer machine, never on a CI runner.** A stale `manifest.json` is the
   single most common cause of "it deployed but 500s". The CI workflow checks
   that `api/manifest.json` lists every `api/R/*.R` file on disk and fails the
   deploy if not.
4. **Match the R version** to what the server offers. If the deploy log
   complains about an unavailable interpreter version, that is what it means.
5. **Never bundle data you cannot publish**, secrets, or `.env`. Everything in
   the folder goes up.
6. **Environment variables belong in Connect's content settings panel**
   (`PLUMBER_ANALYZE_SECRET`, Supabase keys, `CORS_ORIGIN`) — not in code and
   not in the bundle.

## When a deploy fails

Read the deploy log top to bottom — Connect prints the failing step. In order of
likelihood:

- dependency resolution (unpinned or unavailable package)
- stale manifest (helper file added, manifest not regenerated)
- interpreter version mismatch
- the app never actually ran locally

Fix, re-run `manifestme.R`, re-deploy. Do not start changing the app code until
you have read the log.

## The gates still apply

This is the fast path, not the lawless path. GATE 2 of
[`posit-dlc`](../posit-dlc/SKILL.md) holds: before any deploy, run
`bash posit-dlc/scripts/preflight.sh` and have a human confirm the GUID's title
is the thing they mean to overwrite. A wrong GUID overwrites live content with
no undo.
