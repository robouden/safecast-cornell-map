---
name: supabase-connect
description: Wiring Supabase (Postgres + RLS) into Safecast's React SPA and Plumber API when both are hosted on Posit Connect - which key goes where, RLS as the real security boundary, migrations, and why agents reach the database only through the research-mcp broker. Use when touching supabase/migrations/, app/modules/lib/, RLS policies, database roles, or anything that reads or writes measurement data.
---

# Supabase on Posit Connect

Safecast uses Supabase (project `SAFECAST`, ref `xnbyvefosvgdnvuxmhir`, org
FRASER, Postgres 17) for all measurement storage. The SPA may read public data
directly with the JS client; the Plumber API serves the aggregate endpoints.
Connect hosts both but knows nothing about Supabase — all wiring is env vars
and keys, and putting the right key in the right place is the whole game.

## Which key goes where

| Key | Lives | Rule |
|---|---|---|
| Publishable / anon key | SPA bundle (`VITE_SUPABASE_PUBLISHABLE_KEY`) | Fine to ship — it is public by design. **RLS is what protects the data, not key secrecy.** |
| Service-role key | Nowhere in this repo | Bypasses RLS entirely. Never in the SPA, never in a bundle, never committed. If a server-side job truly needs it, it goes in the Connect content settings panel of that one content item. |
| Database role passwords (`safecast_mcp_read` / `_write` / `_ddl`) | Only inside the **research-mcp broker** on Connect | Never on a laptop, never in this repo, never in an `.env`. Agents get to the database through `safecast_query` / `safecast_execute` / `safecast_ddl` and nothing else. |

Client code: `app/modules/lib/supabaseClient.js` reads
`VITE_SUPABASE_URL` + `VITE_SUPABASE_PUBLISHABLE_KEY` at **build time** — for a
Connect deploy these must be present when `npm run build` runs (workflow env),
not on the server afterward.

## RLS is the security boundary

Every user-data table is scoped by `user_id` and protected by a Row Level
Security policy. The test for any new table or policy:

1. **Enable RLS on every table in `public`.** A table without RLS is world-
   readable through the anon key. No exceptions, including "temporary" ones.
2. Policies compare `auth.uid()` to the row's `user_id` for select / insert /
   update / delete. Inserts set `user_id` via a default or explicit check —
   never trust the client to claim an arbitrary owner.
3. Schema changes are **additive and migration-based**: new file in
   `supabase/migrations/`, never a hand-edit in the dashboard that the repo
   doesn't know about.
4. After schema work, run the Supabase advisors (security + performance) and
   fix what they flag before merging.

## The API does not own user data

The Plumber API (`api/`) receives a tree payload, computes, and returns
results. It holds no Supabase connection today, and the default is to keep it
that way — the SPA reads/writes Supabase with the user's own session, so RLS
applies automatically. If the API ever must touch Supabase, it authenticates
the **user's JWT** (verify, extract `sub` as user_id) rather than wielding the
service-role key, and the key material lives in the Connect settings panel.

## There is no serverless layer, and none may appear

Posit Connect does not run serverless functions — static content is static.
Every operation has one of two legal homes:

- **Data reads the browser may do itself** → `app/modules/lib/` calling supabase-js,
  with RLS doing the authorization.
- **Anything aggregated, bounded, or expensive** → a Plumber route in `api/`,
  reached path-relatively via `VITE_API_BASE`.

Anything that would exist only to hide a key from the browser is a policy
problem, not a hosting problem. Fix the policy.

## Migrations and the broker

Schema changes are files in `supabase/migrations/` and nothing else. A new
table gets `ENABLE ROW LEVEL SECURITY` plus its policies **in the same file**.
Apply migrations through the broker's `safecast_ddl` tool with your `builder`
token; verify with `safecast_query`; then check the Supabase advisors. A change
applied to the database but not committed as a migration did not happen.

## Local dev

`app/.env` (gitignored; copy `app/.env.example`) holds `VITE_SUPABASE_URL`,
`VITE_SUPABASE_PUBLISHABLE_KEY`, `VITE_API_BASE=http://localhost:<plumber port>`.
Never commit real values; never put a service-role key in any `.env` that
lives inside this repo tree.
