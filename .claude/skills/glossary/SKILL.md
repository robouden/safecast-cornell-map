---
name: glossary
description: The Safecast project vocabulary - plain-English definitions of every radiation, data, stack, access and process term used in this repo, plus the "use this, not that" table that keeps development on the chosen tools. Use when a collaborator asks what something is or how a term is used here, when writing docs or onboarding material, or when an agent is about to introduce a new tool or framework and should check the canon first.
---

# Safecast glossary

Definitions are how *this project* uses each term. When explaining the system
to a teammate, use these words with these meanings — and define any code name
or abbreviation in the same sentence you first use it. Everyone on this team is
new to at least half of this stack; assume nothing.

## Radiation and the measurements

- **Safecast** — the volunteer citizen-science project (safecast.org) that
  collects and publishes open radiation measurements. **The source of all our
  data, and the thing we credit on every view.** Not affiliated with us.
- **CC0** — the Creative Commons "public domain dedication." Safecast's data is
  CC0: we may use it for anything, with no permission needed. Attribution is
  *requested as a courtesy* and we always give it. CC0 is not a licence with
  conditions; giving credit is our policy, not a legal obligation.
- **bGeigie** — the portable radiation detector Safecast volunteers use: a
  Geiger counter with a GPS logger, famously packed in a Japanese bento box
  (hence the name). It records a reading with a time and a location as the
  volunteer drives, walks, or flies.
- **cpm (counts per minute)** — the raw output of a Geiger counter: how many
  ionizing events the tube registered in a minute. It is a count of *detector
  clicks*, not a dose. Converting cpm to a dose rate depends on the tube and
  the radiation type, so **cpm is not comparable across detector models**
  without a conversion factor.
- **µSv/h (microsieverts per hour)** — a dose-rate unit: how much radiation
  exposure a person would receive per hour. This is what people intuitively
  mean by "how radioactive is it here."
- **Unit** — the field on every measurement saying which of the above (or
  another) it is in. **Never sum, average, or color measurements of different
  units together.** Either convert explicitly and label the result as derived,
  or facet by unit. This is the single easiest way to publish a wrong map.
- **device_id** — which physical detector produced a reading. Useful for
  spotting a miscalibrated or stuck device, and for coverage analysis.
- **MD5Sum** — a hash Safecast publishes with each record. **Our natural dedupe
  key**: re-ingesting the same file twice must change nothing, and `md5sum` is
  how we know a row has already landed.
- **Captured Time vs Uploaded Time** — when the measurement was *taken* versus
  when it reached Safecast. They can be far apart. Time-series work uses
  captured time; ingest bookkeeping uses uploaded time.
- **Derived value** — anything we computed: a bin mean, an interpolation, a
  unit conversion. It must be labeled as derived and never presented as a raw
  Safecast reading.

## The data model

- **Tier 1 / raw** — upstream rows as they landed, append-only, never edited.
  The app never reads this.
- **Tier 2 / canonical** — the typed, validated, deduplicated measurements the
  application actually uses.
- **Tier 3 / aggregate** — pre-computed spatial and temporal bins that make the
  map fast. Derived and disposable: any tier-3 table must be rebuildable from
  tier 2 by re-running its job.
- **Tile** — a chunk of the map at a given zoom level. Our "tiles" are
  aggregate bins of measurements, not image tiles.
- **Ingest** — pulling data from Safecast into tier 1. **Idempotent**: running
  it twice produces the same database.
- **Idempotent** — an operation you can run repeatedly with the same result as
  running it once. Every ingest and every migration aims for this.

## The stack

- **React** — the JavaScript library the UI is built with: the page is a tree
  of **components** (functions returning UI) whose state lives in **hooks**.
- **Vite** — the build tool and dev server for the React app. `npm run dev`
  serves it locally with hot reload; `npm run build` compiles everything into a
  static `app/dist/` folder.
- **SPA (single-page application)** — the built app is static files; the
  browser renders and talks to APIs. That is why Connect can host it as plain
  static content.
- **R** — the statistics language the API is written in. **Plumber** is the R
  package that turns annotated R functions (`#* @get /health`) into HTTP
  endpoints: you write ordinary R, Plumber serves it as a web API.
- **Supabase** — our hosted Postgres database (plus auth and file storage).
  **Postgres** is the database engine itself; we are on version 17.
- **RLS (Row Level Security)** — Postgres rules that decide, per row, who may
  read or write it. **RLS is our security boundary** — not hidden keys, not
  JavaScript checks. Every table has it enabled in the same migration that
  creates the table.
- **Migration** — a file in `supabase/migrations/` describing a schema change.
  The *only* way schema changes happen. A change made to the database without a
  committed migration did not happen.
- **Publishable (anon) key** — the Supabase key that ships in the browser
  bundle. Public by design; RLS is what protects the data.
- **Service-role key** — the Supabase key that bypasses RLS entirely. It
  appears nowhere in this repo, in no bundle, ever.
- **Posit Connect** — the server (`connect.systems-apps.com`) that hosts both
  our pieces as "content items", each with its own URL and settings.
- **Content item** — one deployed thing on Connect, identified by a **GUID**.
  We have four: SPA and API, on a dev and a prod tier. Content items are
  created **once, by a human**. Never invent a GUID.
- **Manifest** (`api/manifest.json`) — the file telling Connect exactly which R
  files and packages the API needs. Generated locally with
  `Rscript api/manifestme.R` and **committed**; CI verifies it and never
  regenerates it.
- **Fire-and-forget deploy** — our deploys upload the bundle, start the deploy,
  and detach. A green workflow means *"Connect accepted the bundle"* and
  nothing more. **Live means `/health` answers.**

## Access and the broker

- **research-mcp / the broker** — the lab's MCP server on Connect that holds
  every credential server-side and exposes scoped tools. It is the **only** way
  an agent touches our database, storage, Connect, or GitHub issues.
- **MCP (Model Context Protocol)** — the standard by which a coding agent gets
  tools. You configure "servers" in your client; each server offers tools.
- **Scope** — a named permission on a token, like `safecast:read` or
  `safecast:ddl`. A tool refuses to run unless your token holds its scope.
- **`reader` token** — your personal, read-only token: query, storage read,
  Connect view, GitHub issue comments, `team_roster`. **Your default**, and
  what a sub-agent gets for "go look, don't touch".
- **`builder` token** — your personal token that adds the write scopes
  (`safecast:write`, `:ddl`, `:storage:write`, `:storage:delete`,
  `:connect:render`). **On for one write, then off.**
- **`broker_whoami`** — the tool that tells you who the broker thinks you are
  and which scopes you hold. First call of every session.
- **`team_roster`** — the tool that returns the team's names and GitHub
  handles. Call it rather than guessing a handle; handles are not in this repo
  beyond the README table.
- **Signed comment** — a GitHub issue comment posted through
  `safecast_github_issue_comment`, which the broker stamps with a signature
  saying who it was posted on behalf of. **You never write that signature.**

## Process

- **SPEC.md** — what the system IS. Wins over code: where they disagree, the
  code is the bug.
- **CONTRACT.yaml** — what is being DONE. Every task has an owner and a
  **verifiable** definition of done; checked out at start, checked in (with a
  one-line result) in the same commit as the work.
- **Definition of done (DoD)** — a command that passes, a URL that answers, a
  file that exists. Not a vibe. If you cannot write one, you do not yet
  understand the task — and that is the finding.
- **`dev` / `main`** — `dev` is the students' integration branch and deploys
  the dev tier; `main` is production and only Tim merges into it. Feature
  branches PR into `dev`. **Never target `main`.**
- **posit-dlc** — the deployment life cycle methodology in `posit-dlc/`, with
  its **three human gates**: a human reads the code before publish (GATE 1), a
  human confirms the target GUID (GATE 2), a human decides what stays on the
  server (GATE 3).
- **Sentinel GUID** — the placeholder value in `connect-target.yaml` for a
  content item a human has not provisioned yet. It stays until a human fills it.
- **Time box** — the 15-minute hard limit on a sub-agent. At the limit it stops
  and writes what it has into the task's progress note.

## Use this, not that

Introducing a new tool or framework starts with a SPEC change, not a commit.

| For | Use | Not |
|---|---|---|
| Frontend | React + Vite | Next.js, Angular, Svelte, plain jQuery |
| Frontend state | hooks + local state | Redux, MobX, a global store |
| API | R + Plumber | FastAPI, Express, a serverless function |
| R style | tidyverse-first | base-R-only rewrites of tidyverse code |
| Database | Supabase Postgres | a second database, SQLite files, a CSV in the repo |
| Schema change | a migration file | ad-hoc SQL run once and forgotten |
| DB access from an agent | the broker's `safecast_*` tools | a direct connection string |
| Hosting | Posit Connect | Vercel, Netlify, a personal server |
| Issue comments from an agent | `safecast_github_issue_comment` | a personal `gh` CLI, a PAT |
| Retiring code | move it to `old/` with a note | `rm` |
| Secrets | the broker, or a gitignored `.env` of publishable values | anything committed |
