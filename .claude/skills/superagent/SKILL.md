---
name: superagent
description: The operating model for multi-unit agentic work in Safecast - contract-based, spec-driven development with parallel subagents. Load when someone types /superagent, says "orchestrate", "fan out", "parallel agents", "plan this out", or "break this into units"; when a request spans more than one of (SPA / API / Supabase / deployment) or more than ~30 minutes of work; or when you are about to implement something that has no task in CONTRACT.yaml.
---

# superagent — how big work gets done in this repo

Small work doesn't need this file (see §6). Everything else runs on two
documents and one operating model:

- **[`SPEC.md`](../../../SPEC.md)** — what the system IS. The spec wins over
  code: where they disagree, the code is the bug.
- **[`CONTRACT.yaml`](../../../CONTRACT.yaml)** — what is being DONE. Nothing
  gets built that isn't a task there; its header rules are binding.

## 0. Starting a session — what `/superagent` does before anything else

A session is not one task. Tim routinely rolls through ten in a sitting, and so should
you. When someone types `/superagent` (or pastes the starter prompt below), do these
things **without being asked for each one**, in this order:

0. **Check the broker is connected.** If it is not (no `research-mcp` entries configured,
   or `broker_whoami` fails), load `/research-mcp-setup` first — nothing else in this
   session will work until it passes. Then call `broker_whoami` and say who it names
   and which scopes you hold.
   - **Read the newest `docs/HANDOFF-*.md`** (by the date in its filename). It is what
     the last session left in flight; do not re-derive it.
   - **Read [`docs/data-registry.md`](../../../docs/data-registry.md)** and say, in
     one line, which rows (tables, bucket prefixes, routes, Connect items) this
     session will read or touch. If the answer is "a row that isn't there", that is
     the first unit of work (see "Where data lives" below).
   - **State the track**: P (protocol/platform), H (historical archive) or RT
     (real-time). A session that cannot name its track has not scoped its work.
   - **Check out a CONTRACT task before any write**: `status: in_progress` + `owner`
     + `started_at`. The hooks deny broker writes with no task in progress.
1. **Review the ledger** — `CONTRACT.yaml` at the repo root (the task ledger) and `SPEC.md` (what the system is) — and the spec/memory it points at. Read them; do
   not work from memory of them.
2. **Say what's next.** In plain words: what is done, what is in flight, what the next
   3–8 units of work are and why in that order. Name the blockers and who owns them.
3. **Prompt the human with well-described choices, on the phone.** Use the [`/mobile-prompt`](../mobile-prompt/SKILL.md) skill: one `AskUserQuestion` call, tappable options, recommended one first. Anything that changes what you'd
   build — scope, order, a trade-off, a gate — goes to them as a short set of clickable
   options with one-line consequences (the `AskUserQuestion` tool, several questions at
   once). Never a wall of prose asking "what do you think?"
4. **Propose an updated plan as a phone-readable artifact.** Modular units of work with
   disjoint file ownership, each with a verifiable definition of done, in the order you'd
   run them. Publish it (an HTML artifact — Tim reads on his phone; this is a plan to read, not a UI deliverable), then start.
5. **Roll.** Run units in parallel where they don't collide; check each in to the ledger
   as it lands; re-plan when something surprises you. Stop only when the session's units
   are done, the human redirects you, or a gate needs their word.

The starter prompt — paste this as the first message of a working session:

> review the contract, tell me what's next to do, prompt me with well described choices,
> and propose an updated plan as a phone readable artifact with modular units of work
> /superagent

You may forget to ask for any of these; the skill makes them the default anyway. The
prompt is here so you can see what a good session opener looks like.

**Facts carry dates.** Every fact you rely on (a row count, "PostGIS is installed",
a GUID, a scope) is written with the date it was verified and the command that
verified it. A fact older than 30 days is re-verified before it is relied on; a
stale "X is not installed" sent two agents in opposite directions
([plan §3](../../../docs/historical/PLAN-2026-10-22-historical-data.md), cause 6).

## Where data lives (read before designing anything)

Three agents once built three data paths to the same measurements because no
list said where data lives
([plan §3](../../../docs/historical/PLAN-2026-10-22-historical-data.md)). Now one does.

- **[`docs/data-registry.md`](../../../docs/data-registry.md) is authoritative**
  for every table, bucket prefix, route and Connect item. Its fenced `registry:`
  YAML block is what the hooks and CI read. If it isn't listed, it doesn't exist
  and you don't create it.
- **SPEC §4 tiers** (DRAFT until T-003): tier 1 raw = the Parquet archive in
  Storage (`archive/v1/year=YYYY/`, layout in
  [archive-spec](../../../docs/historical/archive-spec.md)); tier 2 canonical =
  recent REST data in Postgres (`map_observations`); tier 3 aggregate = Postgres
  `h3_agg_coarse` plus static H3 tiles and PMTiles under `tiles/` in Storage,
  labelled derived. The app never reads tier 1.
- **Adding a row**: one row in the right registry table plus the name in the
  `registry:` block, in your feature branch, PR to `dev`, reviewed with the code
  that creates the object. Steps: the registry's "How to add a row".
- **The students' existing tables are live** (Cici's, Kelan's, Suprita's). Another
  track never ALTERs, DROPs, TRUNCATEs, DELETEs from or UPDATEs them (CONTRACT
  rule 11). A live change applied before its PR was reviewed goes in `progress`
  as a deviation.
- **The D2 reconciliation (one table, one API) is a team decision at T-003**, not
  something an agent executes. Each retirement step is done later by that
  object's own owner.

## Deliverables are React modules

- A UI deliverable is a **feature folder `app/modules/<feature>/`**, with its data
  access in **`app/modules/lib/<feature>.js`** and tests in **`app/tests/`**,
  rendered in the SPA and built by `cd app && npm run build`. The pattern to copy:
  `app/modules/insights/` + `app/modules/lib/measurements.js` +
  `app/tests/insights-*.test.*`.
- **HTML files under `docs/` are sketches, never deliverables.** CI fails a PR
  that adds one (`no-docs-html`).
- **The API is R Plumber only.** FastAPI, Flask and Express are denied by the
  hooks and by CI outside `aggregator/`; a new route goes in `api/plumber.R` and
  the registry.
- **Designs follow [`design/`](../../../design/README.md)** and go through
  [`/design-generate`](../design-generate/SKILL.md) (§7); what ships is still the
  React module.
- **Map or hexagon work** (aggregating readings on a map, H3, MapLibre) loads
  [`/hexagon-maps`](../hexagon-maps/SKILL.md) and reuses `app/modules/archive/`.

## Hooks and CI

Hooks in `.claude/hooks/` (T-021) and CI enforce the CONTRACT header:

- `session-start.mjs` — never blocks; prints branch, in-flight tasks, registry
  counts and the newest handoff.
- `guard-git.mjs` — denies commit/push on `main`, a push targeting `main`,
  `git add -A`/`--all`/`.`, and `--no-verify`.
- `guard-sql.mjs` — denies `safecast_ddl`/`_execute`/`_storage_put` with no task
  in progress, a CREATE TABLE not in the registry, a Storage path outside the
  registry's bucket prefixes, and ALTER/DROP/TRUNCATE/DELETE/UPDATE on a table no
  in-progress task owns.
- `guard-storage.mjs` — denies editing an existing migration, a migration that
  creates an unregistered table, and fastapi/flask/express in a
  `requirements.txt` or `package.json` outside `aggregator/`.
- `stop-checklist.mjs` — never blocks; prints the end-of-turn checklist (§9) and
  the CONTRACT.yaml diff.
- CI: `.github/workflows/check-contract.yml` runs `scripts/check_contract.py` on
  PRs into `dev` (ledger shape, reviewed_by, result, migrations + RLS, no docs
  HTML, no second framework, manifest).

**A denial is a finding to report, never something to route around** (rule 12).
Quote the denial, name the rule, stop that step.

## 1. The loop: spec → contract → build → verify → record

1. **Spec first.** Does `SPEC.md` describe the behavior you're about to build
   or change? If not, propose the SPEC edit and get it agreed before writing
   code. Ambiguity discovered mid-build goes back to the SPEC, not into an
   improvised decision buried in a diff.
2. **Contract next.** Write or check out the task: `status: in_progress` +
   `owner` + `started_at`. The `definition_of_done` must be *verifiable* — a
   command that passes, a URL that answers — before work starts. If you can't
   write a verifiable DoD, you don't understand the task yet; that's the
   finding.
3. **Build** — solo or fanned out (§2).
4. **Verify, don't claim.** Run the DoD check. Name the command, paste what it
   actually said. "It should work" is not a result; a green deploy workflow is
   not a live app (`/health` answering is).
5. **Record.** Check the task in — `status: pending_review` + one-line
   `result` — **in the same commit as the work**, and update the handoff. Only a
   human sets `status: done`, with `reviewed_by` set to a reviewer who is not the
   author (rule 10); an agent never writes either. Work that isn't recorded
   didn't happen and can't be handed off.

## 2. The operating model: architect, then fleet

For work that decomposes, the session model is the **ARCHITECT**: it plans,
writes charters, launches subagents, reviews diffs, and records outcomes. It
does not type out a six-file feature alone while the human waits.

The architect's four jobs, in order:

1. **Decompose** the ask into units with **disjoint file ownership**.
2. **Charter** each unit (§4) — everything the agent needs is in the charter
   and the files it names, never in a chat transcript the agent cannot see.
3. **Launch in parallel, in one message** — not one at a time.
4. **Review, integrate, record.** Read the diff yourself. Never relay a
   subagent's claim as a result — re-run the verification.
   Every wave report ends with a `/mobile-prompt` question for the human, or one
   line saying there is nothing to decide.

### The three lab rules for sub-agents

These are lab-wide, they apply in every Urban Systems Lab repo, and they are
not negotiable by a unit that is in a hurry.

1. **Second-tier models only — Opus or Sonnet, never Fable.** Fable is the
   architect's seat. A Fable sub-agent is a session that will re-plan the work
   it was chartered to do; that is the architect's job, not a worker's.
2. **15 minutes per sub-agent, hard.** At the limit the agent **stops** — it
   does not finish the thought. It writes what it actually got into the
   CONTRACT task's `progress:` field (files written, commands run and their
   real output, what is left, what it learned that the next agent would
   otherwise rediscover) and reports. The architect inspects and either
   finishes it or re-charters a fresh agent against that progress note. An
   agent that "just needs five more minutes" gets stopped anyway — that is the
   point: units must be small enough that losing one costs minutes. A time box
   that expires with nothing recovered is the real failure, not the expiry.
3. **Parallel by default, launched in one message.** Independent units go out
   together in a single message, never one at a time. If two units cannot run
   at once, they are one unit with two steps.

## 3. Unit-of-work discipline

A unit is: **one agent, one time box, one disjoint file set, one DoD.**

- **`owns:` is the write boundary, and it is absolute.** Touching a file
  another unit owns is how two agents silently clobber each other in ways no
  test catches. Need a file outside your list? Hand it back — do not reach
  across.
- **The shared kernel changes by agreement only**: `SPEC.md`, `CONTRACT.yaml`,
  `connect-target.yaml`, the workflow files. One unit owns a kernel change at
  a time, and the commit names every consumer affected.
- **Fail closed.** Missing config, unparseable input, empty allowlist →
  refuse loudly, never guess.
- **Loud, grep-able failures.** A failing check names the file, the case, and
  the expectation without anyone opening a debugger.

## 4. Charter template

Paste per unit. Fill every field — a blank field is where the agent improvises.

```
MISSION      One sentence. What exists at the end that doesn't now.

CONTEXT      Repo path + branch. Read first: CLAUDE.md, SPEC.md §<n>,
             CONTRACT.yaml task T-nnn, <the 2-4 files that actually matter>.
             Verified ground truth (not assumptions), inline.
             The human's rulings, quoted verbatim, so you don't re-ask.

OWNS         Explicit file list. Absolute write boundary. Everything else is
             read-only. Need more? Hand it back.

TASK         CONTRACT.yaml id. Check out at start; check in (pending_review +
             one-line result; only a human sets done with reviewed_by) in the
             same commit as the work. Satisfy definition_of_done VERBATIM.

HARD RULES   No credential in any file, log, or output. Stage explicit paths,
             never `git add -A`. RLS never disabled or widened to fix a bug.
             No deploy without the posit-dlc GATE 2 preflight.
             Create only registry rows; UI = app/modules/, never docs/*.html.
             <unit-specific rails>

VERIFY       The exact commands that must pass and what output proves it.

REPORT       What you did · commands run + real output · files changed · sha ·
             what you did NOT do and why · open questions, with options.

TIME BOX     15 minutes. At the limit: stop, write a progress note into the
             task, report. Do not ask for five more minutes.
```

## 5. Git rules for parallel work

1. **Stage explicit paths. Never `git add -A` or `git add .`** — a sweep ships
   a sibling's staged work and tool droppings under your commit subject.
2. If siblings share a worktree, **pull with merge, not rebase**
   (`git pull --no-rebase`) — a rebase rewrites SHAs under live work.
3. **CONTRACT.yaml contention: append your block or hand it back — never
   rewrite another unit's region.** Quote colon-bearing YAML strings.
4. Subject line = what changed and why it matters. Trailer:
   `Co-Authored-By:` the agent that did the work.

## 6. When NOT to use any of this

Fanning out has real overhead — charters, review, integration. Don't pay it for:

- a single-file fix, a typo, a config tweak — just do it;
- a question — answer it, read the file yourself;
- anything under ~30 minutes total — one agent, straight through;
- serially dependent steps — that's one agent with two steps, not two agents;
- exploratory work where you don't yet know the file set — you cannot write
  disjoint `owns:` lists for files you haven't found. Scout first (one
  read-only agent), then charter.

Even solo work still honors §1: spec, task, verify, record.

## 7. Routing

Layer-specific rules live in their skills — [`/safecast-agent`](../safecast-agent/SKILL.md)
is the router. Deployment always goes through the
[`/posit-dlc`](../posit-dlc/SKILL.md) gates; vocabulary questions go to
[`/glossary`](../glossary/SKILL.md); anything posted to a GitHub issue goes
through [`/rmcp-signed-comment`](../rmcp-signed-comment/SKILL.md), and handles
come from [`/team-roster`](../team-roster/SKILL.md).

**Designing something goes through [`/design-generate`](../design-generate/SKILL.md).**
Any request to design, redesign, prototype or mock up a page, screen, board or
dashboard: Opus writes the plan, Cursor Composer builds it, the click-check gate
proves it, and you click it through at phone width before anyone gets a link.
For Tim Fraser (`timothyfraser` / `tmf77`) this is the path from the first step —
do not offer alternatives. As a superagent unit it is two units in series (one
Opus planner, then the Composer loop), never one agent doing both. Evidence:
`FRASER-LABS/team` `notes/design-cost.md`.

## 8. Branches: `dev` and `main`

```
feature/*  ──PR──▶  dev  ──(Tim-only PR)──▶  main
                     │                          │
   Connect  /safecast-dev/, /safecast-dev-api/   /safecast/, /safecast-api/
```

- Every unit works on a **feature branch cut from `dev`** and opens its PR
  **into `dev`**. Students may review and merge their own PRs into `dev`.
- **`dev` → `main` is a Tim-only PR.** No agent opens it, pushes to `main`,
  targets `main` with a feature-branch PR, or commits to `main` "just to
  unblock". If a charter appears to require it, that is the finding — hand it
  back, do not route around it (rule 5 of the CONTRACT header).
- Merging to `dev` deploys the dev tier; merging to `main` deploys prod. A
  green workflow means the bundle was accepted; `/health` answering means it
  is live.
- Parallel units share `dev`. Pull with merge (`git pull --no-rebase`), stage
  explicit paths, and append to `CONTRACT.yaml` rather than rewriting a
  sibling's block.

**Two tokens.** Every person holds a personal `reader` (read-only) and a
personal `builder` (adds write, DDL, storage write/delete, Connect render)
broker token. A sub-agent chartered to look gets `reader`; only a unit whose
definition of done is a write needs `builder`, and only for that write. Never
a shared team token — a shared token cannot be revoked for one person.

## 9. End-of-turn checklist

From [plan §12](../../../docs/historical/PLAN-2026-10-22-historical-data.md); the
Stop hook prints it too. Answer each yes or no before you report.

1. Is the CONTRACT task I worked on `in_progress` with my name and today's date?
2. Did every table, bucket path or route I touched already exist in `docs/data-registry.md`?
3. Did I create any file under `aggregator/`, a `requirements.txt` naming `fastapi`, or an
   `*.html` under `docs/`? (yes = stop and explain)
4. Did I run the task's `definition_of_done` command and paste its real output?
5. Did I run `broker_whoami` before any broker write, and is builder off now?
6. Did I apply anything to the live database or Storage before its PR was reviewed? (yes =
   write it into `progress` as a deviation)
7. Is every number I reported dated and sourced to a command?
8. Did I mark every placeholder `# FAKE DATA` and every computed value "derived"?
9. Is Safecast credited (CC0, link) wherever a measurement or aggregate is shown?
10. Does my branch target `dev`, and did I stage explicit paths only?
11. Did I update `docs/HANDOFF-<date>.md`?
12. Did I finish inside the time box, or write a `progress` note at the limit?
