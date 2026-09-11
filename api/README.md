# safecast/api — R Plumber API

Minimal Plumber API deployed to Posit Connect as two content items:
`/safecast-api/` (prod, from `main`) and `/safecast-dev-api/` (dev, from `dev`).

## Routes

| Route | Payload |
| --- | --- |
| `GET /health` | `{status, time, r_version, deps}` |
| `GET /version` | `{app, version, r_version}` |

## Layout

```
api/
  plumber.R       thin routing shell — library(plumber), source R/, 2 routes
  R/health.R      plain functions, no plumber import
  testme.R        source R/ and assert the payloads (no server, no port)
  runme.R         local run on http://127.0.0.1:8000
  manifestme.R    rsconnect::writeManifest(appMode = "api")
  deployme.R      one-off manual deploy (rsconnect::deployAPI)
  manifest.json   COMMITTED environment fingerprint — see below
```

`plumber.R` stays thin on purpose: everything testable lives in `R/` as plain
functions, so `testme.R` exercises the logic without starting a server.

## Commands

```bash
Rscript api/testme.R        # gate 1 — must pass before any deploy
Rscript api/runme.R         # local server on :8000
curl http://127.0.0.1:8000/health
Rscript api/manifestme.R    # regenerate manifest.json, then COMMIT it
Rscript api/deployme.R      # deliberate manual deploy (needs CONNECT_* env)
```

## The manifest is committed and never generated in CI

`api/manifest.json` is an environment fingerprint of the machine that wrote it
— R version, every package and its exact build. CI **verifies** it against
`api/R/` on disk and refuses to deploy a stale one; CI **never** regenerates
it. A manifest missing an `R/` helper deploys green and then 500s on every
endpoint that sources the omitted file, which is the failure mode the
manifest-sync guard in `.github/workflows/deploy-api-plumber.yml` exists to
catch. See `posit-dlc/core/03-manifest-hygiene.md`.

So: **every time you add a file to `api/R/` or change a dependency, run
`Rscript api/manifestme.R` and commit the regenerated manifest in the same
commit.**

`manifestme.R` passes `appMode = "api"` explicitly rather than trusting
autodetection — appmode is baked into the manifest, and a misdetected folder
gets launched the wrong way by Connect.

## Status

Generated on 2026-09-11 by the T-011 scaffold.

- `Rscript api/testme.R` — **8 assertions, ALL PASS** on R 4.5.2.
- `Rscript api/manifestme.R` — **run successfully** on this machine; rsconnect
  captured 37 dependencies and wrote `api/manifest.json`. It is committed as
  generated, not hand-written.
- Tim should still re-run `Rscript api/manifestme.R` once on his own machine
  before the first production deploy if his R library differs from the one that
  produced this manifest — Connect restores the environment the manifest
  describes, so a fingerprint from the wrong machine is a slow, confusing
  install failure rather than a fast one.

Not done here: nothing was deployed, no content was provisioned, and no GUID in
this repo is real. See `scripts/README.md`.

## Credentials

None live in this directory, and none ever will. `CONNECT_SERVER` and
`CONNECT_API_KEY` come from the environment or a gitignored `.env` at the
moment of use. Runtime configuration for the deployed API (database URLs, keys)
is set on the Connect content item itself, not in the repo and not in a
workflow file.
