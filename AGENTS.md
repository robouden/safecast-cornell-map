# Safecast — Agent Execution Guide

Execution-layer guide for any coding agent (Claude Code, Cursor, Codex) working
in this repo. [CLAUDE.md](CLAUDE.md) carries the strategy, skill router, and
hard rules — **read it first**; this file adds the hands-on detail: the
commands, the layout, the verification table, and the git discipline.
Humans: start at [README.md](README.md) instead.

Skills live **once**, in [`.claude/skills/`](.claude/skills/). Load
[`/safecast-agent`](.claude/skills/safecast-agent/SKILL.md) at session start.
Do not copy a skill body into another folder — a surface that restates a rule
drifts (see
[`posit-dlc/core/06-generation-discipline.md`](posit-dlc/core/06-generation-discipline.md)).

This repo hosts on **Posit Connect**, not Vercel. Deploy skills are
[`/connect-publish`](.claude/skills/connect-publish/SKILL.md),
[`/connect-actions-deploy`](.claude/skills/connect-actions-deploy/SKILL.md), and
[`/posit-dlc`](.claude/skills/posit-dlc/SKILL.md).

Hexagon (H3) maps: [`/hexagon-maps`](.claude/skills/hexagon-maps/SKILL.md).

## Mission

Build and maintain the Safecast map + dashboard as a working product:

- Vite + React SPA — [app/](app/)
- R Plumber API — [api/](api/)
- Supabase Postgres + RLS — [supabase/migrations/](supabase/migrations/)
- Posit Connect deploys via GitHub Actions — [.github/workflows/](.github/workflows/)

Every slice runs the loop in
[/superagent](.claude/skills/superagent/SKILL.md) §1: check
[SPEC.md](SPEC.md), check out a [CONTRACT.yaml](CONTRACT.yaml) task, build,
verify with a real command, check in with the work's commit.

## Branch model — non-negotiable

```
feature/*  ──PR──▶  dev  ──(Tim-only PR)──▶  main
```

- Cut feature branches **from `dev`**. `feature/<short-topic>`.
- PR into **`dev`**. Students may merge their own PRs into `dev`. That merge
  deploys `/safecast-dev/` and `/safecast-dev-api/`.
- **`dev` → `main` is a Tim-only PR.** Never push to `main`, never open a PR
  against `main`, never merge into `main`. If a task appears to need it, stop
  and report — that is the finding, not a blocker to route around.
- Push to `main` deploys `/safecast/` and `/safecast-api/`.

## The two broker tokens

| | `reader` | `builder` |
|---|---|---|
| Holds | `safecast:read`, `:storage:read`, `:connect:view`, `:github:issues`, `roster:read` | everything in `reader` **plus** `safecast:write`, `:ddl`, `:storage:write`, `:storage:delete`, `:connect:render` |
| Enabled | always — your default MCP server entry | only while you are doing one specific write |
| Give to a subagent | yes, for "go look, don't touch" | only when the unit's DoD is a write |

Switch by enabling/disabling the `research-mcp-reader` /
`research-mcp-builder` server entries in your client. Run `broker_whoami`
first in every session and again after switching — it is the only way to know
which token you are actually holding.

## Commands

### The SPA — `app/`

| Command | What it does |
|---|---|
| `cd app && npm ci` | Install exactly the locked dependency tree. Use `ci`, not `install`. |
| `cd app && npm test` | Unit suite. Offline, seconds. Run before every push. |
| `cd app && npm run build` | Compile to `app/dist/` — what actually gets published. |
| `cd app && npm run dev` | Vite dev server with hot reload. Prints its localhost URL. |

### The API — `api/`

| Command | What it does |
|---|---|
| `Rscript api/runme.R` | Start Plumber locally. Hit `GET /health`; `/__docs__/` is the Swagger UI. |
| `Rscript api/testme.R` | The API test suite. Must be green before a manifest or a deploy. |
| `Rscript api/manifestme.R` | Regenerate `api/manifest.json`. **Run and commit this whenever you add an R file or a dependency** — CI verifies the committed manifest, it never regenerates one. |
| `Rscript api/deployme.R` | Manual publish to Connect. Only behind the posit-dlc gates. |

### Deployment — `posit-dlc/scripts/`

| Command | What it does |
|---|---|
| `posit-dlc/scripts/preflight.sh` | **GATE 2.** Resolves the target GUID and shows a human what is about to be overwritten. Nothing deploys without it. |
| `posit-dlc/scripts/check-manifest.sh` | Proves the committed manifest matches the source tree. |
| `posit-dlc/scripts/publish-async.sh` | Upload the bundle, start the deploy, detach. |
| `posit-dlc/scripts/verify.sh` | Poll the deployed URL until `/health` answers — the only thing that proves "live". |
| `scripts/provision_connect_content.sh` | **Prints** the four content-creation calls for a human to run. It does not create content. |

## Verification table

| Layer | Check | What proves it |
|---|---|---|
| SPA logic | `cd app && npm test` | suite green, offline |
| SPA build | `cd app && npm run build` | `app/dist/` produced, no build errors |
| SPA behavior | `cd app && npm run dev` | the page renders, no console errors, the `/health` tile is green |
| API tests | `Rscript api/testme.R` | suite green |
| API liveness (local) | `Rscript api/runme.R`, then `GET /health` | **HTTP 200** with a JSON body |
| API manifest | `posit-dlc/scripts/check-manifest.sh` | committed `api/manifest.json` in sync |
| Database | the query or migration run for real via `safecast_query` / `safecast_execute` / `safecast_ddl` | rows returned / migration applied, then Supabase advisors show no new findings |
| RLS | a `SELECT` that should be denied is denied | an error or zero rows, from the actual role |
| Deploy (dev) | merge to `dev`, then `posit-dlc/scripts/verify.sh` | https://connect.systems-apps.com/safecast-dev-api/health answers 200 |
| Deploy (prod) | Tim merges `dev` → `main`, then verify | https://connect.systems-apps.com/safecast-api/health answers 200 |

Report the command and its actual output. "It should work" is not a result. A
green GitHub Actions run means "Connect accepted the bundle" — nothing more.

## Layout

| Path | Rules |
|---|---|
| `design/` | The **design system** (rules in `design/DESIGN.md`, tokens in `design/colors_and_type.css`, preview cards, UI-kit prototype, logos). Built in Open Design and exported here; `app/` follows it, it never deploys. Read `.claude/skills/safecast-design-system/SKILL.md` before building a screen and `.claude/skills/open-design/SKILL.md` before changing it. Slides will get their own `slides/`. |
| `app/modules/` | Functional components + hooks. Supabase/API access goes through a `lib/` module, never inline in a component. A UI deliverable is a feature folder `app/modules/<feature>/` + `app/modules/lib/<feature>.js` + tests in `app/tests/`; HTML under `docs/` is a sketch, never a deliverable (CI fails a PR that adds one). |
| `docs/data-registry.md` | The one list of tables, bucket prefixes, routes and Connect items. Create nothing that is not listed; add the row in the same PR (CONTRACT rule 11). |
| `app/` env | `VITE_*` values are baked at **build time**. Local overrides go in a gitignored `app/.env`; the committed file is `app/.env.example`. |
| `api/R/*.R` | Plain tidyverse-first functions, **no plumber imports**. This is what gets unit-tested. |
| `api/plumber.R` | Thin routes that source `R/`. No business logic here. |
| `supabase/migrations/` | One migration per change, additive and reversible. A new table gets `ENABLE ROW LEVEL SECURITY` and its policies **in the same file**. |
| `docs/` | [architecture](docs/architecture.md) · [local-dev](docs/local-dev.md) · [onboarding](docs/onboarding.md) · [broker-postgres-load](docs/broker-postgres-load.md) |
| `old/` | Retired material. Move, don't delete. |

## When changing DB schema

1. Read existing state first (`supabase/migrations/`, then `safecast_query`
   against `information_schema`).
2. One migration file per change; additive and reversible where possible.
3. New table ⇒ RLS enabled + policies in the same migration. No exceptions.
4. Apply with the `builder` token via `safecast_ddl`, then re-read to confirm,
   then check the Supabase advisors. `safecast_ddl` takes one statement per
   call; see [docs/broker-postgres-load.md](docs/broker-postgres-load.md).
5. Commit the migration file. A schema change applied to the database but not
   committed as a migration did not happen.

**Before ingesting Safecast data at all**, read
[docs/data-architecture.md](docs/data-architecture.md). It carries measured
figures — the archive is **268.3 M rows / 33.45 GB CSV**, which is 37 GB in
Postgres or 7.3 GB as Parquet — plus the three sources (one of which is
abandoned and still looks alive) and the traps that strand a bulk load.
`sql/001_safecast_measurements.sql` is the costed Postgres shape; do not invent
a different one without reading why that one is the way it is.

## Git discipline

- **Stage explicit paths.** `git add app/modules/Map.jsx` — never `git add -A` or
  `git add .`. A sweep ships a teammate's work and tool droppings under your
  commit subject.
- **Branch from `dev`, PR to `dev`.** Never `main` (see above).
- **Commit subject = what changed and why it matters**, not `fix: update files`.
- **Check the CONTRACT task in the same commit as the work** —
  `status: pending_review` plus a one-line `result`. Only a human sets
  `status: done`, with `reviewed_by` (CONTRACT rule 10).
- **A hook or CI denial is a finding** to report, never to route around (rule 12).
- **Read the newest `docs/HANDOFF-*.md` at session start; update it at the end.**
- **CONTRACT.yaml contention:** append your block, never rewrite someone
  else's region. Quote any YAML string containing a colon.
- If siblings share a worktree, pull with merge (`git pull --no-rebase`), not
  rebase — a rebase rewrites SHAs under live work.
- **Never commit:** `.env`, any credential, `node_modules/`, `dist/`,
  `.Rproj.user`, `.Rhistory`, `*.zip`, or a filled-in MCP config.

## Subagents

Second-tier models only (**Opus or Sonnet, never Fable**). **15-minute hard
time box** — at the limit, stop, write the partial result into the CONTRACT
task's progress note, and report. **Launch in parallel, in one message**, with
disjoint `owns:` lists. Charter template and the rest:
[/superagent](.claude/skills/superagent/SKILL.md).

## Engineering defaults

- **Build it as production, because it is.** This team is MEng students and the
  system is real: real database, real deploys, real upstream data. Never
  substitute a toy dataset, a sandbox project, or a simplified schema "because
  it's a student task," and never soften a technical recommendation for the
  same reason. Scope down only when Tim says to — not on your own read of who
  is doing the work.
- Keep components small and readable; explicit loading / error / empty states.
  A map with no tiles yet must say so, not show a blank rectangle.
- Imports at top level; no hidden global state; obvious data flow.
- Preserve API contracts or update both sides atomically (SPEC first).
- Loud, grep-able failures — name the file, the case, and the expectation.
- Mark every placeholder with `// FAKE DATA` / `# FAKE DATA`. A fabricated
  radiation reading is the worst bug this project can ship.
- Attribute Safecast (CC0) wherever a measurement is displayed or exported.

## Open Design

Design work uses Open Design. Read `.claude/skills/od-design-loop/SKILL.md` first; setup is `od-setup`, the shared lab library is `od-library`, phone tweak panels are `od-phone-tweaks`, and design -> app handoff is `od-handoff`. Canonical copies: https://github.com/FRASER-LABS/design/tree/main/skills

Docs follow the lab convention: README for people, docs = human section, then --- and For agents. See https://github.com/FRASER-LABS/team/blob/main/CONVENTIONS.md
