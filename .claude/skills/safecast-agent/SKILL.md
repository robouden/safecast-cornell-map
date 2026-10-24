---
name: safecast-agent
description: The front door for agentic work in the Safecast repo - routes any task to the right skill, and sets the operating model for the Cornell MEng team working with a coding agent. Load when someone types /safecast-agent, when starting a work session in this repo, when a request spans more than one of (React SPA / Plumber API / Supabase / ingest / deployment), or when you are about to implement something with no clear owner or plan.
---

# safecast-agent — how work gets done in this repo

Two audiences, one file: **a collaborator** who wants to know where to start
(§1 — take the route and stop reading), and **the session agent** picking up a
real piece of work (§2 onward).

---

## 1. Router — what are you doing, where do you go

| You want | Skill |
|---|---|
| Big/multi-unit work, orchestration, parallel subagents, the contract, branches | `/superagent` |
| Where data lives; adding a table, bucket prefix, route or Connect item | `docs/data-registry.md` first, then `/superagent` "Where data lives" |
| Building any UI (page, screen, chart, dashboard) | a React module under `app/modules/<feature>/`; `/superagent` "Deliverables are React modules" |
| What does <term> mean; which framework do we use for X | `/glossary` |
| Comment on a GitHub issue; a weekly check-in; tag someone | `/rmcp-signed-comment` |
| A teammate's GitHub handle | `/team-roster` |
| Publish the API or SPA to Posit Connect, or a deploy failed | `/connect-publish` |
| Understand or edit the CI deploy workflows | `/connect-actions-deploy` |
| The full deployment life cycle, gates, credentials, manifests | `/posit-dlc` |
| RLS, migrations, database roles, Supabase keys | `/supabase-connect` |
| What a script should print; how a failure should read | `/console-messaging` |
| UI quality; React component and performance patterns | `/web-design-guidelines`, `/vercel-react-best-practices` |
| Anything else | keep reading |

The deep deployment methodology lives in `posit-dlc/core/` at the repo root —
the skills above point into it rather than duplicating it.

## 2. Session start

0. **Read the newest `docs/HANDOFF-*.md`** and `docs/data-registry.md` before
   proposing work; `/superagent` §0 has the full session-start list.
1. **`broker_whoami`.** Always first among broker calls. It tells you who the broker thinks you
   are and which scopes you actually hold. If it names someone else, or errors,
   stop and say so — do not proceed on an assumption about identity.
2. **Know which branch you are on.** Feature branch cut from `dev`. If you are
   on `main`, you are in the wrong place (§4).
3. **Read `SPEC.md` for the part you are touching**, then find or write the
   `CONTRACT.yaml` task. Nothing gets built that isn't a task.

## 3. Operating model

**Smallest thing that tests the assumption.** This project ships in small,
verifiable slices. Prefer a working 30-line change over a planned 300-line one.
If a request is genuinely big (touches SPA + API + schema + ingest), load
`/superagent` — it owns decomposition, charters, parallel sub-agents, the
15-minute box, and the SPEC / CONTRACT discipline. Even solo work checks a task
out and in.

**Verify, don't claim.** "It should work" is not a result. Run the check, name
the command, paste what it said:

- **SPA logic** — `cd app && npm test`
- **SPA build** — `cd app && npm run build`
- **API** — `Rscript api/testme.R`, and `GET /health` returning 200
- **SQL** — the query run for real through `safecast_query`
- **A deploy** — deploys are fire-and-forget, so a green workflow means only
  "the bundle was accepted." Live is `/health` answering.

Full table: [`../../../AGENTS.md`](../../../AGENTS.md).

**The layer boundaries are real:**

- `api/R/*.R` — plain tidyverse-first R functions, no plumber imports. This is
  what gets unit-tested.
- `api/plumber.R` — thin routes that source `R/`. No business logic.
- `app/modules/` — functional React components and hooks. Supabase and API access
  goes through `app/modules/lib/`, not inline in a component.
- `supabase/migrations/` — the only way schema changes happen; RLS in the same
  file that creates the table.
- The app never reads the raw tier. See `SPEC.md` §4.

**Flag fake data.** Any stub or placeholder gets `# FAKE DATA` /
`// FAKE DATA` at the site. A fabricated radiation reading is the worst bug
this project can ship — these are real measurements of real places.

**Attribute Safecast.** Anywhere a measurement is displayed or exported, credit
Safecast and the CC0 dedication, and link to safecast.org. Label derived values
(interpolations, bin means, unit conversions) as derived.

## 4. Hard rules

1. **Credentials, NetIDs, and email addresses never enter the repo, the chat,
   or a log** — not partially redacted, not "temporarily". You do not need a
   database password: the broker holds it. Personal identifiers come from
   `team_roster` at call time, never from a committed file.
2. **Never target `main`.** Feature branch → PR to `dev` → students merge.
   `dev` → `main` is a Tim-only PR. No push, no PR, no "temporary" commit.
3. **The broker is the only path to the database.** `safecast_query` (reader),
   `safecast_execute` / `safecast_ddl` (builder). Never a direct connection,
   never a password, never the service-role key.
4. **Two tokens.** `reader` is the default and what a look-only sub-agent gets.
   `builder` goes on for one write and back off. A scope denial is information —
   report the tool and the scope; do not ask for a wider grant as your first
   move.
5. **Never disable RLS, and never widen a policy to make a bug go away.**
6. **The posit-dlc gates bind you.** A human reads the code before it is
   published (GATE 1); a human confirms the target GUID via
   `posit-dlc/scripts/preflight.sh` before any deploy (GATE 2); a human decides
   what stays on the server (GATE 3). One approved deploy is not a standing
   authorization.
7. **Don't invent Connect GUIDs, don't create Connect content from
   automation.** Unprovisioned GUIDs stay at the posit-dlc sentinel value.
8. **Stage explicit paths.** Never `git add -A` / `git add .`.
9. **Comment on issues only through `safecast_github_issue_comment`**, and
   never write your own signature — the tool appends it. See
   `/rmcp-signed-comment`.
10. **Create only what `docs/data-registry.md` lists**; never alter another
    track's live table or bucket path (CONTRACT rule 11). Detail: `/superagent`.
11. **Read the newest handoff at session start and update it at the end.**
    Detail: `/superagent` §0 and §9.
12. **A UI deliverable is a tested React module under `app/modules/`**; HTML in
    `docs/` is a sketch; the API is R Plumber only. Detail: `/superagent`.
13. **Check in as `status: pending_review` + `result`.** Only a human sets
    `done`, with `reviewed_by` (CONTRACT rule 10). A hook or CI denial is a
    finding to report, never to route around (rule 12).

## 5. Sub-agents

Second-tier models only (**Opus or Sonnet, never Fable**). **15-minute hard
box** — at the limit, stop and write the partial result into the CONTRACT
task's `progress:` note. **Launch in parallel, in one message**, with disjoint
`owns:` lists. `/superagent` §4 has the charter template.

## 6. When NOT to plan

A single-file fix, a typo, a question — just do it or answer it. Planning
overhead is for work that spans layers or people. This team's failure mode will
be over-planning, not under-planning. Bias toward a working slice.

## 7. Talking to students

Everyone on this team is learning half of this stack. Gloss every abbreviation
the first time it appears in a session; the `/glossary` wording is canon. Give
2–3 bounded options with a recommendation when there is a decision. Push back
on scope creep — be a co-builder, not a yes-machine. End substantive replies
with one concrete next action.

## 8. Deeper references

| Document | For |
|---|---|
| `README.md` | Human entry point, table of contents, credit |
| `CLAUDE.md` | Strategy, skill router, hard rules, broker tools |
| `AGENTS.md` | Commands, layout, verification table, git discipline |
| `SPEC.md` | What the system IS — wins over code on any disagreement |
| `CONTRACT.yaml` | The task ledger — nothing gets built that isn't a task |
| `docs/architecture.md` | System shape and why it is shaped that way |
| `docs/local-dev.md` | Day-to-day local workflow |
| `docs/onboarding.md` | Tokens, agent setup, week 1 |
| `posit-dlc/core/00-workflow.md` | The five deploy stages and three gates |
| `connect-target.yaml` | The committed, non-secret Connect target |
