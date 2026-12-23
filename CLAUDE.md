# Safecast — Claude Instructions

## First thing every session

Read the newest `docs/HANDOFF-*.md` (by the date in its filename) before anything else, then load [/safecast-agent](.claude/skills/safecast-agent/SKILL.md).

**The product:** a public map + dashboard for
[Safecast](https://safecast.org) radiation measurements. Vite + React SPA
(`app/`), R Plumber API (`api/`), Supabase Postgres 17 with RLS
(project `SAFECAST`, ref `xnbyvefosvgdnvuxmhir`, org FRASER), deployed as two
content items per tier on **Posit Connect**. Built by a Cornell MEng team
(Cici, Suprita, Kelan, Miles) with Tim Fraser. Human-facing orientation:
[docs/overview.md](docs/overview.md) (the README is the short facts-and-links page).

**Current phase:** greenfield scaffold → first vertical slice. Nothing is
deployed yet; the first real milestones are the CONTRACT tasks `T-001`–`T-006`.
Ship small, verifiable slices.

---

## Branches: `dev` and `main` — read this before you touch git

```
feature/*  ──PR──▶  dev  ──(Tim-only PR)──▶  main
                     │                          │
   Connect  /safecast-dev/, /safecast-dev-api/   /safecast/, /safecast-api/
```

1. Work happens on a **feature branch** cut from `dev`.
2. Open a **PR into `dev`**. Students may review and merge their own PRs into
   `dev`. Merging deploys the **dev** tier.
3. **Local override (this copy, owner-approved):** in this repository
   (robouden/safecast-cornell-map on GitHub, Safecast/safecast-cornell-map on
   Codeberg) an agent MAY commit, push (including to `main`), open PRs and
   publish when the user asks. Only push to the `origin` (GitHub) and
   `codeberg` remotes. Never push to, or open a PR against, FRASER-LABS/safecast
   (the `upstream` remote) or any other repository.
4. Stage explicit paths and name each remote you push to.

## The two governing files

- **[SPEC.md](SPEC.md)** — what the system IS. The SPEC wins over code: where
  they disagree, the code is the bug. Behavior changes start as SPEC edits.
- **[CONTRACT.yaml](CONTRACT.yaml)** — what is being DONE. Nothing gets built
  that isn't a task there; check out at start, check in (with a one-line
  `result`) in the same commit as the work; satisfy `definition_of_done`
  verbatim. The header rules are binding.

## Skill router

Load the skill; don't work from memory of it.

| Situation | Skill |
|---|---|
| Session start, task routing, house rules | [/safecast-agent](.claude/skills/safecast-agent/SKILL.md) |
| Multi-unit work, orchestration, parallel subagents, contract discipline | [/superagent](.claude/skills/superagent/SKILL.md) |
| Any vocabulary question; onboarding copy; "use X or Y?" | [/glossary](.claude/skills/glossary/SKILL.md) |
| Commenting on a GitHub issue, a weekly check-in, tagging someone | [/rmcp-signed-comment](.claude/skills/rmcp-signed-comment/SKILL.md) |
| You need a teammate's GitHub handle | [/team-roster](.claude/skills/team-roster/SKILL.md) |
| Publishing to Connect by hand; a deploy failed | [/connect-publish](.claude/skills/connect-publish/SKILL.md) |
| Editing `.github/workflows/deploy-*.yml`; CI deploy behavior | [/connect-actions-deploy](.claude/skills/connect-actions-deploy/SKILL.md) |
| Deployment life cycle, credentials, manifests, the three gates | [/posit-dlc](.claude/skills/posit-dlc/SKILL.md) |
| Supabase auth, RLS, keys, schema, migrations | [/supabase-connect](.claude/skills/supabase-connect/SKILL.md) |
| What a script should print; how a failure should read | [/console-messaging](.claude/skills/console-messaging/SKILL.md) |
| UI quality; React component/perf patterns | [/web-design-guidelines](.claude/skills/web-design-guidelines/SKILL.md) · [/vercel-react-best-practices](.claude/skills/vercel-react-best-practices/SKILL.md) |
| Hexagon (H3) maps, aggregating readings on a map | [/hexagon-maps](.claude/skills/hexagon-maps/SKILL.md) |

The deployment methodology's single source of truth is
[posit-dlc/core/](posit-dlc/core/00-workflow.md) at the repo root; the committed
target declaration is [connect-target.yaml](connect-target.yaml).
[AGENTS.md](AGENTS.md) is the execution-detail companion to this file —
Cursor and Codex auto-load it. Skills live **once**, in
[`.claude/skills/`](.claude/skills/); do not copy a skill body anywhere else.
MCP client configs (`.mcp.json`, `.cursor/mcp.json`, `.codex/config.toml`) hold
per-person tokens and are **gitignored** — never commit a filled-in one.

## The broker is the only way to the database

Nobody on this team holds a Supabase password, a Postgres role password, or a
service-role key. Agents talk to **research-mcp**, which holds them server-side
and exposes scoped tools. The one Connect credential a student holds is their
**own viewer API key**, minted at <https://connect.systems-apps.com> → avatar →
API Keys; it only opens the door to the broker. It lives in `.env` at the repo
root as `CONNECT_API_KEY` (next to `RESEARCH_MCP_READER_TOKEN` /
`RESEARCH_MCP_BUILDER_TOKEN`), where `scripts/mcp-headers.mjs` reads it for
`.mcp.json`'s `headersHelper`. It is never pasted into chat.

| Tool | Scope | Token |
|---|---|---|
| `safecast_query` | `safecast:read` | reader |
| `safecast_storage_sign` | `safecast:storage:read` | reader |
| `safecast_connect_*` (view) | `safecast:connect:view` | reader |
| `safecast_github_issue_list` / `_get` / `_create` / `_comment` | `safecast:github:issues` | reader |
| `team_roster` | `roster:read` | reader |
| `safecast_execute` | `safecast:write` | **builder** |
| `safecast_ddl` | `safecast:ddl` | **builder** |
| `safecast_storage_put` / `_delete` | `safecast:storage:write` / `:delete` | **builder** |
| `safecast_connect_render` | `safecast:connect:render` | **builder** |

**Two tokens, and when to use which.** Every person has a personal `reader`
token and a personal `builder` token — never a shared team token.

- **`reader` is the default.** It is what is enabled in your MCP client, what a
  subagent gets when the task is "go look, don't touch", and what you should be
  holding at the moment you are reading schema, checking deploy state, or
  drafting a query.
- **`builder` is switched on for one write and switched back off.** Enable it
  in your client, do the INSERT / migration / render, disable it. If you find
  yourself leaving `builder` on all session, the task is under-specified.
- An agent that gets a permission error must **not** ask the user to widen a
  scope as its first move. Report exactly which tool and scope were refused.

Before loading rows into Postgres through the broker, read
[docs/broker-postgres-load.md](docs/broker-postgres-load.md).

First call in every session: `broker_whoami`. It tells you who the broker
thinks you are and which scopes you actually hold.

## Subagents

- **Second-tier models only — Opus or Sonnet, never Fable.** Fable is the
  architect's seat, not a worker's.
- **15-minute hard time box per subagent.** At the limit the agent stops,
  writes what it got into the CONTRACT task's progress note, and reports. An
  agent that "just needs five more minutes" gets stopped anyway.
- **Launch in parallel, in one message** — never one at a time — with disjoint
  `owns:` file lists.

Full method: [/superagent](.claude/skills/superagent/SKILL.md).

## Stack and layout

- [app/](app/) — Vite + React SPA. Functional components and hooks; Supabase
  and API access live in a `lib/` module, not inline in components. `VITE_*`
  vars are baked at **build time**. The SPA calls the API **path-relatively**
  so the same bundle works on both tiers.
- [design/](design/README.md) — the **design system** (rules, tokens, preview
  cards, a UI-kit prototype, brand assets), built in Open Design and exported
  here. `app/` follows it; it never deploys. Read the `safecast-design-system`
  skill before building a screen, and the `open-design` skill before changing it.
  Slides, when we have them, get their own `slides/` folder.
- [api/](api/) — R Plumber API. `api/R/*.R` = plain tidyverse-first functions
  (no plumber imports); `api/plumber.R` = thin routes; `api/runme.R` /
  `testme.R` / `manifestme.R` / `deployme.R` = the script contract. Ships
  `GET /health`.
- [supabase/migrations/](supabase/migrations/) — the only way schema changes
  happen. **RLS on every table**, in the same migration that creates it.
- [sql/](sql/) — standalone DDL for the Safecast archive itself, derived from
  upstream `safecastapi`. Read
  [docs/data-architecture.md](docs/data-architecture.md) **before** you write an
  ingest script or pick a storage engine: the archive is 268 M rows, and the
  Postgres-vs-Parquet choice is a costed decision, not a preference.
- [posit-dlc/](posit-dlc/README.md) — deployment methodology, copied verbatim
  from the lab template. Do not fork it locally; propose changes upstream.
- [old/](old/README.md) — retired material. Nothing in this repo is deleted;
  it moves here with a note.

## Storage decisions start in the registry

[docs/data-registry.md](docs/data-registry.md) is the one list of every table,
bucket prefix, route and Connect item. Nothing is created unless its row is
there first (PR to `dev`, reviewed with the code); another track's live tables
are never altered (CONTRACT rule 11), and the hooks deny it. Detail:
[/superagent](.claude/skills/superagent/SKILL.md) "Where data lives".

## Deliverables are React modules

A UI deliverable is a tested feature module: `app/modules/<feature>/`, data
access in `app/modules/lib/<feature>.js`, tests in `app/tests/`, built by
`npm run build`. HTML under `docs/` is a sketch and CI fails a PR that adds
one; the API is R Plumber only. Detail:
[/superagent](.claude/skills/superagent/SKILL.md) "Deliverables are React modules".

## Deployment model

Push to `dev` deploys the dev tier; push to `main` deploys prod. Path-filtered
GitHub Actions publish with a **publisher-role** Connect key held as a repo
secret (deliberately unable to administer the server). Manifests are generated
locally (`Rscript api/manifestme.R`) and **committed** — CI verifies, never
regenerates.

Deploys are **fire-and-forget**: upload the bundle, start the deploy, watch
briefly for an immediate failure, then detach. A green workflow means only
**"Connect accepted the bundle."** The app is live when `/health` answers.

**The three posit-dlc gates bind every agent:** a human reads code before it is
published (GATE 1); a human confirms the target GUID via
`posit-dlc/scripts/preflight.sh` before any deploy (GATE 2); a human decides
what stays on the server (GATE 3). One approved deploy is consent for one
deploy, not for the session.

## Hard rules

1. **No credential, NetID, or email address ever enters this repo, a log, or
   the chat** — not partially redacted, not "temporarily". `.env` files are
   gitignored and stay that way; never propose reading one aloud. Personal
   identifiers come from `team_roster` at call time, never from a committed
   file.
2. **Push only to `origin` and `codeberg`; never to FRASER-LABS/safecast (`upstream`) or any other repo.** `main` is allowed on those two. See the branch box above.
3. **RLS is the security boundary.** Never disable it, never widen a policy to
   make a bug go away, never ship a service-role key anywhere.
4. **Verify, don't claim.** Run the check, name the command, report its real
   output. A green workflow is not a live app — `/health` answering is.
5. **Stage explicit paths** (`git add <file>`), never `git add -A` / `.`.
6. **Flag fake/stub data** with `# FAKE DATA` / `// FAKE DATA` at the site.
   Safecast readings are real measurements; a placeholder that looks like one
   is worse than no data at all.
7. **Don't invent Connect GUIDs and don't create Connect content from
   automation.** Unprovisioned GUIDs stay as the posit-dlc sentinel value until
   a human fills them in.
8. **Comment on GitHub issues only through `safecast_github_issue_comment`.**
   The broker appends the signature; you never write one yourself. See
   [/rmcp-signed-comment](.claude/skills/rmcp-signed-comment/SKILL.md).

## Data attribution

Safecast data is CC0 and attribution is a courtesy we always pay. Any view,
export, or README that shows a measurement names Safecast and links to
https://safecast.org. Do not represent derived values (interpolations, tile
aggregates, unit conversions) as raw Safecast readings — label them.

## Working style

- **This is production work, and the people doing it are engineers.** The team
  is MEng students; the system is real. They build against the real database,
  the real deployment, and the real upstream data — never a toy copy, never a
  sandbox, never a simplified version "to learn on." Do not scope a task down
  because a student is doing it, do not soften a technical recommendation, and
  do not propose fabricated data where real data exists. The guardrails in this
  repo — broker scopes, reader/builder tokens, the `dev`/`main` split, the
  posit-dlc gates — exist because the blast radius is real, not because anyone
  needs training wheels; never describe them as training wheels.
- **Co-builder, not a yes-machine.** Push back on scope creep; give the
  strongest objection to a design before endorsing it; no filler praise.
- **Smallest thing that tests the assumption.** Don't over-plan single-file
  fixes; don't under-plan cross-layer work (that's what
  [/superagent](.claude/skills/superagent/SKILL.md) is for).
- **Define terms in chat** — this team is students, and half the stack is new
  to them. Gloss every abbreviation the first time it appears; the
  [/glossary](.claude/skills/glossary/SKILL.md) wording is canon.
- **End substantive replies with one concrete next action.** Decisions get 2–3
  bounded options and a clear recommendation.
- R: tidyverse-first. JS: functional components + hooks. SQL:
  Postgres/Supabase dialect.
