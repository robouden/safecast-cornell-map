# Onboarding — week 1

> **New here? Read [`START-HERE.md`](START-HERE.md) first** — five steps, about ten minutes, from a Connect API key to the local stack answering `/health`. This page is the week-1 reference behind it.

> **Your actual checklist is the pinned onboarding issue in this repo.**
> Open https://github.com/FRASER-LABS/safecast/issues/4 — *Welcome to SAFECAST —
> start here*. That issue is the live checklist; this
> page is the reference behind it.

Everything here is task **T-001** and **T-002** in
[`../CONTRACT.yaml`](../CONTRACT.yaml).

## The one rule that matters most

> **Moved from README on 2026-09-11.**

> **Feature branches → PR to `dev`. Students merge their own PRs into `dev`.**
> **`dev` → `main` is a Tim-only PR. Never target `main` directly — not with a**
> **branch, not with a push, not with a PR.**
> Push to `dev` deploys the dev tier; push to `main` deploys production.

## Start here (students)

> **Moved from README on 2026-09-11.**

1. **Read this page** and find the pinned onboarding issue in this repo. It
   carries the week-1 checklist.
2. **Install a coding agent** — Claude Code, Cursor, or Codex — and open this
   repo in it. Claude Code reads [`../CLAUDE.md`](../CLAUDE.md); Cursor and
   Codex read [`../AGENTS.md`](../AGENTS.md). Type `/safecast-agent` to orient
   it.
3. **Wire up your two broker tokens** (`reader` and `builder`) exactly as §2
   below describes. First call in every session: `broker_whoami`.
4. **Get the stack running locally** — [`local-dev.md`](local-dev.md). The
   finish line is `npm run dev` serving the SPA and `Rscript api/runme.R`
   answering `GET /health` with 200.
5. **Read [`../SPEC.md`](../SPEC.md)**, then claim a task in
   [`../CONTRACT.yaml`](../CONTRACT.yaml) — `T-001` through `T-006` are yours
   and are meant to be done roughly in order.

If a term is unfamiliar, it is defined in
[the glossary](../.claude/skills/glossary/SKILL.md). Ask; don't guess.

## 1. Install a coding agent

Pick one: **Claude Code**, **Cursor**, or **Codex**. Open this repo in it.

- Claude Code reads [`../CLAUDE.md`](../CLAUDE.md) automatically.
- Cursor and Codex read [`../AGENTS.md`](../AGENTS.md).
- Type `/safecast-agent` to orient it, or just ask it a question.

Skills live once, in [`../.claude/skills/`](../.claude/skills/). Do not copy
them anywhere else.

## 2. Your two broker tokens

> **Moved from README on 2026-09-11.** Your agent should never hold a database
> password, a Connect key, or a Supabase service-role key. It talks to
> **research-mcp**, the lab's MCP broker, which holds those credentials
> server-side and exposes scoped tools (the tool list is in
> [`overview.md`](overview.md)). You get **two tokens**: `reader` (read-only —
> your default) and `builder` (adds the write scopes). Enable `builder` in your
> MCP client only while you are doing a write, then switch back.

You get **two personal tokens** for the lab's `research-mcp` broker. They are
personal — never shared, never committed, never pasted into a chat.

| Token | Holds | Use it |
|---|---|---|
| **`reader`** | read-only SQL, storage reads, Connect view, GitHub issue comments, `team_roster` | **always on.** This is your default. It is also what a subagent gets when the job is "go look, don't touch". |
| **`builder`** | everything in `reader` **plus** write, DDL, storage write/delete, Connect render | **on for one write, then off.** Enable it, do the INSERT or the migration, disable it. |

You switch between them by enabling or disabling the `research-mcp-reader` and
`research-mcp-builder` server entries in your client's MCP settings.

**Where the tokens are:** Tim shares them with you individually through a
Google Drive folder shared to you alone. They are not in this repo, not in any
issue, and not in any chat. If you lose one, tell Tim and he revokes and
re-mints it — that is routine, not a problem.

**Your Connect API key:** you also need your **own viewer API key** for Posit
Connect — it is the door the broker sits behind. Mint it yourself at
<https://connect.systems-apps.com> → avatar → API Keys → New API Key (shown
once). Never paste it into a chat.

**Where the tokens go (Claude Code):** copy `.mcp.example.json` to `.mcp.json`
and put the three values in `.env` **at the repo root** (not `app/.env`):

```
CONNECT_API_KEY=...
RESEARCH_MCP_READER_TOKEN=brk_...
RESEARCH_MCP_BUILDER_TOKEN=brk_...
```

`.mcp.json` runs `node scripts/mcp-headers.mjs` as a `headersHelper`, which
reads `.env` and sends the headers. Claude Code itself does **not** read `.env`
(a `${VAR}` in `.mcp.json` only sees exported shell variables), so do not go
back to `${VAR}` headers. Restart Claude Code and accept the folder-trust prompt
once — the helper only runs in a trusted folder. Cursor (`.cursor/mcp.json`)
and Codex (`.codex/config.toml`) read environment variables; see the
research-mcp-setup skill. **Every filled-in config file and `.env` is
gitignored.**

**Smoke test.** In your agent, first call of every session:

```
broker_whoami
```

It should name you and list your scopes. If it errors, your token is not wired
up — fix that before anything else. If it names someone else, stop and tell Tim.

## 3. `.env` and `.gitignore` — the rule

- Copy `app/.env.example` to `app/.env` for local overrides. **Only publishable
  values** go in it (a Supabase publishable key is public by design — RLS is the
  security boundary).
- `.env` and `.env.*` are gitignored, with `!.env.example` as the one exception.
  **Do not remove those lines from [`../.gitignore`](../.gitignore).**
- A database password or a service-role key never touches your laptop at all.
  You do not need one. The broker holds them. The only secrets on your laptop
  are your own Connect viewer API key and your two broker tokens, in the
  repo-root `.env` (see section 2).
- If you ever see something secret-looking in `git status` or in a diff: stop,
  do not commit, tell Tim.

## 4. Your first two comments (T-001)

1. **By hand**, in the GitHub web UI, comment on the pinned onboarding issue:
   who you are, what you want to build this semester. Tag `@timothyfraser` and
   your teammates by handle.
2. **Through your agent**, post a second comment — ask it to comment on the
   issue. It will use the broker's `safecast_github_issue_comment` tool, and the
   comment will arrive with a signature line the tool adds saying it was posted
   on your behalf. **Neither you nor your agent writes that signature.** Details:
   [`/rmcp-signed-comment`](../.claude/skills/rmcp-signed-comment/SKILL.md).

Your agent should call `team_roster` to get handles rather than guessing them,
and should never `@`-mention anyone outside the team.

## 5. Get the stack running (T-002)

Follow [`local-dev.md`](local-dev.md) to the end: `npm ci && npm test &&
npm run build`, `npm run dev`, `Rscript api/testme.R`, `Rscript api/runme.R`
with `GET /health` returning 200. Then report those commands and their real
output in a broker-posted comment on the issue.

## 6. Then: branch, PR, ratify, build

- Cut `feature/<topic>` from `dev`. PR into `dev`. Merge your own PR once a
  teammate has looked. **Never target `main`** — `dev` → `main` is Tim's PR.
- Read [`../SPEC.md`](../SPEC.md), especially §4 and §5. They are marked as a
  proposal on purpose: ratifying them is task **T-003**, and the team's edits to
  that section *are* the decision.
- Then `T-004` (first migration, RLS in the same file), `T-005` (first verified
  dev deploy), `T-006` (first map tile from real Safecast data).

## Weekly rhythm

Once a week, post a check-in comment on the onboarding issue **through your
agent** so it is signed: what you finished, what you are on now, what is
blocking you, which CONTRACT task ids. The format is in
[`/rmcp-signed-comment`](../.claude/skills/rmcp-signed-comment/SKILL.md).

## Where to ask

| Question | Go to |
|---|---|
| What does this word mean? | [`/glossary`](../.claude/skills/glossary/SKILL.md) |
| How do I run this? | [`local-dev.md`](local-dev.md) |
| What is the system supposed to do? | [`../SPEC.md`](../SPEC.md) |
| What should I work on? | [`../CONTRACT.yaml`](../CONTRACT.yaml) |
| How does deployment work? | [`deploy.md`](deploy.md) · [`../posit-dlc/README.md`](../posit-dlc/README.md) |
| Anything else | the pinned issue — ask in the open, tag people |
