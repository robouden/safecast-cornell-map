# Local development

> **New here? Read [`START-HERE.md`](START-HERE.md) first** — it is the five-step path to a running stack. This page is the full local-development reference behind it.

Goal of this page: the SPA running in your browser and the API answering
`/health` on your own machine, with no credential anywhere. That is
[`CONTRACT.yaml`](../CONTRACT.yaml) task **T-002**.

## Prerequisites

| Tool | Version | Why |
|---|---|---|
| [Node](https://nodejs.org) | 20 or newer | builds and serves the SPA |
| [R](https://cran.r-project.org/) | 4.4 or newer | runs the Plumber API |
| Git | any recent | you know why |
| A coding agent | Claude Code, Cursor, or Codex | see [onboarding.md](onboarding.md) |

## Clone and branch

```bash
git clone https://github.com/FRASER-LABS/safecast.git
cd safecast
git checkout dev
git pull
git checkout -b feature/<your-topic>
```

Cloned before 2026-09-18, when the repo moved from `timothyfraser` to the `FRASER-LABS` org? The old URL redirects, but point your clone at the new one:

```bash
git remote set-url origin https://github.com/FRASER-LABS/safecast.git
```

**Always branch from `dev`.** Never work on `main`, never PR into `main` —
see [`../AGENTS.md`](../AGENTS.md).

## 1. The API

```bash
Rscript api/testme.R     # tests first — if these fail, fix that before anything else
Rscript api/runme.R      # starts Plumber; it prints the port
```

Then, in another terminal or your browser:

```bash
curl -i http://localhost:8000/health      # use the port runme.R actually printed
```

You want **HTTP 200** and a JSON body. `http://localhost:<port>/__docs__/` is
the interactive Swagger UI for every route.

If you add an R file or a dependency:

```bash
Rscript api/manifestme.R   # regenerate api/manifest.json
```

and **commit the regenerated manifest with your change**. CI verifies the
committed manifest and never regenerates one; a stale manifest is the single
most common cause of a failed deploy.

## 2. The SPA

```bash
cd app
npm ci          # not `npm install` — `ci` installs exactly the locked tree
npm test        # unit suite, offline, seconds
npm run dev     # Vite prints a localhost URL
```

Open the URL. The page should render with **no console errors** and the health
tile should show the API as reachable. `npm run build` produces `app/dist/`,
which is literally what gets published to Connect — run it before you push.

## 3. Environment variables

Local overrides go in a **gitignored** `app/.env.local`, copied from the committed
`app/.env.example` (that file's own first line says `.env.local`; Vite loads both,
but use `.env.local` so there is one answer):

```bash
cp app/.env.example app/.env.local
```

Rules:

- `VITE_*` values are baked into the bundle at **build time**. Change one and
  you must rebuild.
- Only **publishable** values ever go in `.env` — a Supabase publishable key is
  public by design because RLS is the security boundary. A service-role key or
  a database password **never** goes in a file on your laptop, in this repo, or
  in a chat message. The exception is the broker connection: your own Connect
  viewer API key (`CONNECT_API_KEY`, minted at connect.systems-apps.com →
  avatar → API Keys) and your broker tokens go in the gitignored `.env` at the
  **repo root** (not `app/.env`), read by `scripts/mcp-headers.mjs`. Never
  paste them into a chat message.
- `.env` and `.env.*` are in [`../.gitignore`](../.gitignore) (with
  `!.env.example` excepted). Do not remove those lines. If you ever see a real
  secret in `git status`, stop and tell Tim before doing anything else.

## 4. Talking to the database

You do not connect to Postgres. Your **agent** does, through the broker:

```
broker_whoami                  # always first — who am I, what scopes do I hold
safecast_query                 # read-only SQL         (reader token)
safecast_execute               # INSERT / UPDATE       (builder token)
safecast_ddl                   # CREATE / ALTER / DROP (builder token)
```

Keep the `reader` token enabled by default; switch the `builder` entry on for
one write and back off afterwards. Setup: [onboarding.md](onboarding.md).
Loading rows: read [broker-postgres-load.md](broker-postgres-load.md) first —
it records which statement shapes the broker accepted and how to tell its
errors apart.

## 5. The loop

1. Read [`../SPEC.md`](../SPEC.md) for the part you are touching.
2. Claim a task in [`../CONTRACT.yaml`](../CONTRACT.yaml) —
   `status: in_progress`, your name, the date.
3. Build it, with a test. Logic gets a unit test; anything a user clicks gets an
   assertion.
4. `npm test` and `Rscript api/testme.R` both green before you push.
5. PR into `dev`. Get a teammate to look. Merge it yourself.
6. Watch the dev deploy, then check
   https://connect.systems-apps.com/safecast-dev-api/health .
7. Check the task in (`status: done` + one-line `result`) **in the same commit
   as the work**.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `npm ci` fails on lockfile mismatch | someone changed `package.json` without the lockfile — pull `dev` again |
| API starts but `/health` 404s | you are hitting the wrong port; use the one `runme.R` printed |
| Deploy fails on manifest | you added an R file or dependency without `Rscript api/manifestme.R` |
| SPA loads but API calls 404 in the browser | a hard-coded API URL crept in; calls must be path-relative |
| Broker tool says scope denied | you are on the `reader` token and the tool needs `builder`. Do not ask for a wider grant first — check which token is enabled |
| `write tool: DDL is not permitted` on an INSERT | the broker refused the text before Postgres saw it — see [broker-postgres-load.md](broker-postgres-load.md#troubleshooting-which-layer-refused-you) |
| Green CI but the site is old | deploys are fire-and-forget; green means "bundle accepted". Wait and re-check `/health` |
