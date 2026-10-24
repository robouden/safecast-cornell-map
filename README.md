# Safecast Map + Dashboard Revamp

[![deploy: web](https://github.com/FRASER-LABS/safecast/actions/workflows/deploy-app-react.yml/badge.svg?branch=main)](https://github.com/FRASER-LABS/safecast/actions/workflows/deploy-app-react.yml) [![deploy: api](https://github.com/FRASER-LABS/safecast/actions/workflows/deploy-api-plumber.yml/badge.svg?branch=main)](https://github.com/FRASER-LABS/safecast/actions/workflows/deploy-api-plumber.yml) ![tier: production](https://img.shields.io/badge/tier-production-2ea44f) [![Fraser Labs](https://img.shields.io/badge/Fraser_Labs-org-B31B1B?logo=github)](https://github.com/FRASER-LABS)

**New here? Start here:** [`docs/START-HERE.md`](docs/START-HERE.md) — five steps, about
ten minutes, from a Connect API key to the local stack answering `/health`.

A public map and dashboard for [Safecast](https://safecast.org) radiation
measurements, built by a Cornell MEng team in the Urban Systems Lab. Safecast
volunteers drive, walk and fly bGeigie detectors around the world and publish
every reading under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/);
we ingest that data, store it in Postgres, and serve a fast interactive map plus
summary dashboards. **All measurement data comes from Safecast — every view that
shows a measurement credits Safecast and links back.** Coursework for a Cornell
MEng project team; not affiliated with, nor endorsed by, Safecast.

## Team

| Name | GitHub | Team |
|---|---|---|
| Cici Fu | `@YuCiciFu` | SAFECAST |
| Suprita V | `@souplearnstocode` | SAFECAST |
| Kelan Mao | `@ClaireM7` | SAFECAST |
| Miles Lu | `@RuiyangLu2003` | SAFECAST + MOVESAI |
| Tim Fraser | `@timothyfraser` | advisor / repo admin |

## Quick links

- **Start here** — [the pinned onboarding issue](https://github.com/FRASER-LABS/safecast/issues/4)
- [SPEC.md](SPEC.md) — what the system is
- [CONTRACT.yaml](CONTRACT.yaml) — what is being done (the task ledger)
- [CLAUDE.md](CLAUDE.md) / [AGENTS.md](AGENTS.md) — agent instructions
- [docs/overview.md](docs/overview.md) — orientation: repo map, skills, the broker
- [docs/architecture.md](docs/architecture.md) — system shape and why
- [docs/local-dev.md](docs/local-dev.md) — run the stack on your laptop
- [docs/onboarding.md](docs/onboarding.md) — week 1: agent, tokens, first comment
- [docs/deploy.md](docs/deploy.md) — tiers, workflows, Connect targets
- App (dev): https://connect.systems-apps.com/safecast-dev/
- API health (dev): https://connect.systems-apps.com/safecast-dev-api/health
- Prod paths `/safecast/` and `/safecast-api/` on the same server — deployed on merge to `main`
- [research-mcp](https://github.com/timothyfraser/research-mcp) — the broker your agent talks to

## Branches

```
feature/*  ──PR──▶  dev  ──(Tim-only PR)──▶  main
```

- Feature branch → PR into `dev`; you merge your own PR.
- `dev` → `main` is Tim's PR. Never push to `main`, never target it.

## Commands

```bash
cd app && npm ci && npm test && npm run build && npm run dev
Rscript api/runme.R      # starts the Plumber API
Rscript api/testme.R     # API tests
```
