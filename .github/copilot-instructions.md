# Copilot review rules - safecast

Safecast is a map and dashboard product: a Vite/React SPA in `app/`, an R Plumber API in
`api/`, Supabase Postgres with RLS in `supabase/migrations/`, deployed to Posit Connect
by GitHub Actions.

## Red lines for this repo
- **Never weaken RLS.** A migration that drops a policy, adds `USING (true)`, disables
  row level security, or grants a table to `anon`/`authenticated` beyond what the policy
  intends is a finding - say so plainly.
- The Supabase **service-role key must never appear client-side**: not in `app/`, not in
  any `VITE_*` variable, not in any bundled file.
- **The branch model is non-negotiable:** `feature/* -> dev -> main`, and `dev -> main`
  is a Tim-only PR. Flag any PR that targets `main` from a feature branch.
- API endpoints must validate input and sit behind the auth filter; flag a new route
  that skips either.

## What to comment on
Comment on **bugs, security and correctness only**. Never comment on style, naming,
formatting, wording or docs. If a diff touches only `*.md`, `docs/`, comments or
strings, return no findings at all - including low-severity ones about whether the
prose is accurate. Leave comments; never approve and never request changes. Be
selective: a few high-confidence findings beat a long list.

## Always flag
- Secrets in code or config: API keys, tokens, passwords, DB URLs with credentials,
  service-account JSON, `.env` / `.Renviron` contents. Secrets come from env vars only.
- SQL built by string pasting with caller input (R `paste`/`glue` into `dbGetQuery`,
  Python f-strings into `execute`, JS template strings). Require parameterized queries.
- Identifiers that cannot be bound as parameters - ORDER BY / sort columns, table or
  schema names, LIMIT built from caller input. Require an explicit server-side allowlist
  mapping the caller's value to a fixed identifier; a parameterized query alone does not
  cover these.
- Auth or authorization checks removed, weakened, or bypassed on a request path.
- Python: `eval`/`exec`/`pickle.loads`/`subprocess(shell=True)` on untrusted input;
  `verify=False`; debug mode on in a deployed app.
- R Plumber: endpoints with no input validation or auth filter; `eval(parse())` or
  `system()` on request data; CORS `*` on authenticated routes; errors that leak
  stack traces or environment values.
- JS/React: `dangerouslySetInnerHTML` or `innerHTML` with user data; secrets or
  service-role keys in a frontend bundle (`VITE_*`, `NEXT_PUBLIC_*`).
- Workflows: secrets echoed to logs, `pull_request_target` checking out PR code,
  unpinned third-party actions with write permissions.

## Ignore
`renv.lock`, `package-lock.json`, `node_modules/`, `.Rproj.user/`, generated or
vendored build output, and anything that is only a formatting change.
