# Safecast Map + Dashboard Revamp

[![deploy: web](https://github.com/FRASER-LABS/safecast/actions/workflows/deploy-app-react.yml/badge.svg?branch=main)](https://github.com/FRASER-LABS/safecast/actions/workflows/deploy-app-react.yml) [![deploy: api](https://github.com/FRASER-LABS/safecast/actions/workflows/deploy-api-plumber.yml/badge.svg?branch=main)](https://github.com/FRASER-LABS/safecast/actions/workflows/deploy-api-plumber.yml) ![tier: production](https://img.shields.io/badge/tier-production-2ea44f) [![Fraser Labs](https://img.shields.io/badge/Fraser_Labs-org-B31B1B?logo=github)](https://github.com/FRASER-LABS) [![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/robouden/safecast-cornell-map/) ![data: CC0](https://img.shields.io/badge/data-CC0_1.0-lightgrey)

A public map and dashboard for [Safecast](https://safecast.org) radiation measurements.
Safecast volunteers drive, walk and fly bGeigie detectors around the world and publish every
reading under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). We ingest that data
into Postgres and serve a fast interactive map plus summary dashboards.

**All measurement data comes from Safecast.** Every view that shows a measurement credits Safecast
and links back. This is coursework for a Cornell MEng project team in the Urban Systems Lab. It is
not affiliated with, nor endorsed by, Safecast.

> **New here?** Read [`docs/START-HERE.md`](docs/START-HERE.md): five steps, about ten minutes,
> from a Connect API key to the local stack answering `/health`.
>
> **Want a guided tour of the code?** Browse the auto-generated
> [DeepWiki for this repo](https://deepwiki.com/robouden/safecast-cornell-map/) and ask it questions.
> DeepWiki is machine-generated, so treat [`SPEC.md`](SPEC.md) as the source of truth.

## What it does

- **Insights dashboard**: summary statistics and value distributions over real measurements
  (`app/modules/insights/`).
- **Historical hexagon map** (`#historical` in the app): Safecast readings aggregated into H3
  hexagons at four zoom resolutions, coloured on a diverging scale centred on the Japan median
  (`app/modules/archive/`).
- **Measurements API**: `GET /measurements` returns readings for a bounding box and UTC date range
  as published, with no unit conversion. It answers 400 on bad input and 503 rather than silently
  falling back to another source.
- **Ingest and tile pipelines**: scripts that pull Safecast data into our own storage and build the
  tile files behind the map, so a pan never queries Safecast directly.

## How it fits together

```mermaid
flowchart LR
  SC["Safecast<br/>(CC0 data)"] --> ING["ingest / tile builders"]
  ING --> DB[("Supabase<br/>Postgres 17 + Storage")]
  B(("Browser")) --> SPA["React SPA<br/>(Vite, MapLibre, h3-js)"]
  SPA --> API["R Plumber API"]
  SPA --> DB
  API --> DB
  AG["Student + coding agent"] --> BR["research-mcp broker"] --> DB
```

Static SPA and R API both run on Posit Connect. The only path an agent has to the database is the
broker, so nobody holds a database password. Full picture and reasoning:
[`docs/architecture.md`](docs/architecture.md). Everything the project depends on, as a diagram:
[`docs/dependencies.md`](docs/dependencies.md).

## Repository map

| Path | What is in it |
|---|---|
| [`app/`](app/) | Vite + React single-page app, with feature modules and Vitest tests |
| [`api/`](api/) | R Plumber API; logic in `R/`, thin routes in `plumber.R` |
| [`supabase/migrations/`](supabase/migrations/) | The only way schema changes happen (RLS in the same file) |
| [`sql/`](sql/) | Standalone DDL for the Safecast archive table |
| [`ingest/`](ingest/) | R scripts that fetch and load a slice of readings |
| [`archive/`](archive/) | Python tools that build H3 tiles from the local Parquet archive |
| [`aggregator/`](aggregator/) | Prototype recent-readings aggregator (not ratified) |
| [`data/`](data/) | Device registry and conversion factors |
| [`design/`](design/) | The SAFECAST design system: tokens, preview cards, brand assets |
| [`posit-dlc/`](posit-dlc/) | Deployment methodology for Posit Connect |
| [`docs/`](docs/) | Architecture, onboarding, deploy guide, dated handoffs |
| [`SPEC.md`](SPEC.md) / [`CONTRACT.yaml`](CONTRACT.yaml) | What the system is / what is being done |

## Quick start

You need Node 20 and R 4.5. Python 3.12 is only needed for the archive and aggregator tools.

```bash
# Web app
cd app && npm ci && npm test && npm run build && npm run dev

# API (from the repo root)
Rscript api/runme.R      # start the Plumber API
Rscript api/testme.R     # run the API tests
```

The app reads `VITE_*` settings at build time; copy [`app/.env.example`](app/.env.example) to
`app/.env` first. [`docs/local-dev.md`](docs/local-dev.md) has the full local stack.

## Deployment

| Tier | App | API | Deployed by |
|---|---|---|---|
| dev | [`/safecast-dev/`](https://connect.systems-apps.com/safecast-dev/) | [`/safecast-dev-api/health`](https://connect.systems-apps.com/safecast-dev-api/health) | push to `dev` |
| prod | `/safecast/` | `/safecast-api/` | push to `main` |

Both tiers live on `https://connect.systems-apps.com`. A green workflow only means Connect accepted
the bundle; the app is live when `/health` answers. Details: [`docs/deploy.md`](docs/deploy.md).

## Branches

```
feature/*  ──PR──▶  dev  ──(Tim-only PR)──▶  main
```

- Feature branch → PR into `dev`; you merge your own PR.
- `dev` → `main` is Tim's PR. Never push to `main`, never target it.

## Working with agents

This repo is built with coding agents. Agent instructions are in [`CLAUDE.md`](CLAUDE.md) and
[`AGENTS.md`](AGENTS.md), and reusable skills live once in [`.claude/skills/`](.claude/skills/).
Agents reach the database only through the [research-mcp](https://github.com/timothyfraser/research-mcp)
broker. Week-1 setup is in [`docs/onboarding.md`](docs/onboarding.md).

## Documentation

- [`docs/overview.md`](docs/overview.md): orientation, repo map, skills, the broker
- [`docs/architecture.md`](docs/architecture.md): system shape and why
- [`docs/data-architecture.md`](docs/data-architecture.md): the 268 M-row archive and storage choices
- [`docs/local-dev.md`](docs/local-dev.md): run the stack on your laptop
- [`docs/deploy.md`](docs/deploy.md): tiers, workflows, Connect targets
- [`docs/data-registry.md`](docs/data-registry.md): every table, bucket prefix and route
- Latest handoff: [`docs/HANDOFF-2026-10-24.md`](docs/HANDOFF-2026-10-24.md)

## Team

| Name | GitHub | Team |
|---|---|---|
| Cici Fu | `@YuCiciFu` | SAFECAST |
| Suprita V | `@souplearnstocode` | SAFECAST |
| Kelan Mao | `@ClaireM7` | SAFECAST |
| Miles Lu | `@RuiyangLu2003` | SAFECAST + MOVESAI |
| Tim Fraser | `@timothyfraser` | advisor / repo admin |

## Data and attribution

Measurements are © their contributors and released by [Safecast](https://safecast.org) under
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Derived values (aggregates, tiles,
unit conversions) are labelled as derived and are never presented as raw readings.
