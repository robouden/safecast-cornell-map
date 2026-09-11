# Safecast Map + Dashboard Revamp

**A public map and dashboard for [Safecast](https://safecast.org) radiation
measurements**, built by a Cornell MEng team in the Urban Systems Lab
(Fraser Lab). Safecast is a volunteer-run, open citizen-science project: its
volunteers drive, walk and fly bGeigie radiation detectors around the world and
publish every reading. We ingest that data, store it in Postgres, and serve a
fast interactive map plus summary dashboards.

Two deployed pieces on **Posit Connect**: a **Vite + React SPA** (`app/`) and
an **R Plumber API** (`api/`). Data lives in **Supabase** (project `SAFECAST`,
Postgres 17, RLS on every table). Coding agents never hold a database password
— they reach the database only through the lab's **research-mcp broker**.

> ### The one rule that matters most
> **Feature branches → PR to `dev`. Students merge their own PRs into `dev`.**
> **`dev` → `main` is a Tim-only PR. Never target `main` directly — not with a**
> **branch, not with a push, not with a PR.**
> Push to `dev` deploys the dev tier; push to `main` deploys production.

## Quick links

| What | Where |
|---|---|
| 🌐 App (prod) | https://connect.systems-apps.com/safecast/ |
| ⚙️ API health (prod) | https://connect.systems-apps.com/safecast-api/health |
| 🧪 App (dev) | https://connect.systems-apps.com/safecast-dev/ |
| 🧪 API health (dev) | https://connect.systems-apps.com/safecast-dev-api/health |
| 🖥️ Posit Connect server | https://connect.systems-apps.com/connect/ |
| 🗄️ Supabase project `SAFECAST` | ref `xnbyvefosvgdnvuxmhir` (org FRASER) |
| 📐 System spec | [SPEC.md](SPEC.md) |
| ✅ Task ledger | [CONTRACT.yaml](CONTRACT.yaml) |
| 📚 Glossary | [.claude/skills/glossary/SKILL.md](.claude/skills/glossary/SKILL.md) |
| 🚪 Start here (students) | [docs/onboarding.md](docs/onboarding.md) |

## Table of contents

| File | What it is |
|---|---|
| [README.md](README.md) | This file — the human entry point |
| [SPEC.md](SPEC.md) | What the system **is**. Wins over code. |
| [CONTRACT.yaml](CONTRACT.yaml) | What is being **done** — the task ledger (T-001…) |
| [CLAUDE.md](CLAUDE.md) | Agent strategy: governing files, skill router, hard rules |
| [AGENTS.md](AGENTS.md) | Agent execution detail: commands, layout, verification, git |
| [docs/architecture.md](docs/architecture.md) | System shape, data flow, deployment tiers |
| [docs/local-dev.md](docs/local-dev.md) | Run the whole stack on your laptop |
| [docs/onboarding.md](docs/onboarding.md) | Week 1: agent, tokens, first signed comment |
| [old/README.md](old/README.md) | Retired material — nothing is ever deleted |
| [posit-dlc/](posit-dlc/README.md) | The deployment life cycle + its three human gates |
| [posit-dlc/core/00-workflow.md](posit-dlc/core/00-workflow.md) | The five deploy stages |
| [posit-dlc/scripts/](posit-dlc/scripts/) | `preflight.sh` · `check-manifest.sh` · `publish-async.sh` · `verify.sh` |
| [skills-lock.json](skills-lock.json) | Pinned provenance for vendored skills |
| [.gitignore](.gitignore) | What never gets committed (`.env` first among them) |

### Agent skills — [`.claude/skills/`](.claude/skills/)

| Skill | What it knows |
|---|---|
| [/safecast-agent](.claude/skills/safecast-agent/SKILL.md) | Front door — routes any task, house rules |
| [/super-agent](.claude/skills/super-agent/SKILL.md) | Spec + contract discipline; parallel subagents; branches |
| [/glossary](.claude/skills/glossary/SKILL.md) | Every project term (cpm, µSv/h, bGeigie, RLS…) |
| [/rmcp-signed-comment](.claude/skills/rmcp-signed-comment/SKILL.md) | How an agent comments on a GitHub issue (only via the broker) |
| [/team-roster](.claude/skills/team-roster/SKILL.md) | Look up a teammate's handle before tagging them |
| [/posit-dlc](.claude/skills/posit-dlc/SKILL.md) | Deployment life cycle + the three human gates |
| [/connect-publish](.claude/skills/connect-publish/SKILL.md) | Publishing to Connect by hand; deploy failures |
| [/connect-actions-deploy](.claude/skills/connect-actions-deploy/SKILL.md) | The CI deploy workflows and why they're shaped this way |
| [/supabase-connect](.claude/skills/supabase-connect/SKILL.md) | Supabase keys, RLS, auth wiring |
| [/console-messaging](.claude/skills/console-messaging/SKILL.md) | What a script prints, and how failures read |
| [/web-design-guidelines](.claude/skills/web-design-guidelines/SKILL.md) | UI quality bar |
| [/vercel-react-best-practices](.claude/skills/vercel-react-best-practices/SKILL.md) | React component & performance patterns |

### Code (owned by the app/API unit — see its own files for detail)

| Path | What |
|---|---|
| [app/](app/) | Vite + React SPA. `npm ci` · `npm test` · `npm run build` · `npm run dev` |
| [api/](api/) | R Plumber API. `api/runme.R` · `api/testme.R` · `api/manifestme.R` · `api/deployme.R` |
| [supabase/migrations/](supabase/migrations/) | The only way schema changes happen |
| [.github/workflows/](.github/workflows/) | `deploy-app-react.yml` · `deploy-api-plumber.yml` (dev + main tiers) |
| [connect-target.yaml](connect-target.yaml) | Non-secret Connect declaration (server, prefixes, GUID sentinels) |
| [scripts/provision_connect_content.sh](scripts/provision_connect_content.sh) | Prints (does not run) the content-creation calls |

## Start here (students)

1. **Read [docs/onboarding.md](docs/onboarding.md)** and find the pinned
   onboarding issue in this repo. It carries the week-1 checklist.
2. **Install a coding agent** — Claude Code, Cursor, or Codex — and open this
   repo in it. Claude Code reads [CLAUDE.md](CLAUDE.md); Cursor and Codex read
   [AGENTS.md](AGENTS.md). Type `/safecast-agent` to orient it.
3. **Wire up your two broker tokens** (`reader` and `builder`) exactly as
   [docs/onboarding.md](docs/onboarding.md) describes. First call in every
   session: `broker_whoami`.
4. **Get the stack running locally** — [docs/local-dev.md](docs/local-dev.md).
   The finish line is `npm run dev` serving the SPA and `Rscript api/runme.R`
   answering `GET /health` with 200.
5. **Read [SPEC.md](SPEC.md)**, then claim a task in
   [CONTRACT.yaml](CONTRACT.yaml) — `T-001` through `T-006` are yours and are
   meant to be done roughly in order.

If a term is unfamiliar, it is defined in
[the glossary](.claude/skills/glossary/SKILL.md). Ask; don't guess.

## How we work: spec + contract

Two files keep four people and their agents coherent:

- **[SPEC.md](SPEC.md)** — what the system *is*. If code and SPEC disagree,
  the SPEC is right and the code is the bug.
- **[CONTRACT.yaml](CONTRACT.yaml)** — what is being *done*. Every piece of
  work is a task with an owner and a **verifiable** definition of done,
  checked out when you start and checked in (with a one-line result) in the
  same commit as the work.

The full method — including how an agent decomposes big work into parallel
units — is [/super-agent](.claude/skills/super-agent/SKILL.md).

## Give your agent safe access: the broker

Your agent should never hold a database password, a Connect key, or a Supabase
service-role key. It talks to **research-mcp**, the lab's MCP broker, which
holds those credentials server-side and exposes scoped tools:

| Tool family | What it does |
|---|---|
| `safecast_query` | Read-only SQL against the SAFECAST database |
| `safecast_execute` | INSERT / UPDATE through the write role |
| `safecast_ddl` | CREATE / ALTER / DROP (greenfield — allowed here) |
| `safecast_storage_*` | Supabase Storage: sign, put, delete |
| `safecast_connect_*` | Look at our Connect content; re-run allowlisted jobs |
| `safecast_github_issue_*` | List / get / create / comment on issues in this repo |
| `team_roster` | Who is on the team and what their GitHub handle is |

You get **two tokens**: `reader` (read-only — your default) and `builder`
(adds the write scopes). Enable `builder` in your MCP client only while you are
doing a write, then switch back. See [docs/onboarding.md](docs/onboarding.md).

## The team

| Name | GitHub | Team |
|---|---|---|
| Cici Fu | `@YuCiciFu` | SAFECAST |
| Suprita V | `@souplearnstocode` | SAFECAST |
| Kelan Mao | `@ClaireM7` | SAFECAST |
| Miles Lu | `@RuiyangLu2003` | SAFECAST + MOVESAI |
| Tim Fraser | `@timothyfraser` | advisor / repo admin |

Names and GitHub handles only. **No email addresses, NetIDs, or other personal
identifiers belong in this repo** — call the broker's `team_roster` tool when a
tool needs more than a handle.

## Credit

All measurement data comes from **[Safecast](https://safecast.org)** and is
published under **[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)**
— dedicated to the public domain, no permission required. Safecast asks that
attribution be given where practical, and we do: every view that shows a
measurement credits Safecast and links back. Safecast's volunteers built this
dataset; we are only drawing a map of it.

This repo is coursework for a Cornell MEng project team. It is not affiliated
with, nor endorsed by, Safecast.
