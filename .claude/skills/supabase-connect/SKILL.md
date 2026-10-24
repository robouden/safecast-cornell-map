---
name: supabase-connect
description: Safecast's Supabase pattern - which key goes where, tables closed to anon with public reads through bounded SECURITY DEFINER RPCs, broker roles (safecast_mcp_read/_write/_ddl) holding the grants, migrations with RLS in the same file, and why agents reach the database only through the research-mcp broker. Use when touching supabase/migrations/, app/modules/lib/, RLS policies, database roles, or anything that reads or writes measurement data.
---

# Supabase on Posit Connect

Safecast uses Supabase (project `SAFECAST`, ref `xnbyvefosvgdnvuxmhir`, org
FRASER) for all measurement storage: Postgres 17.6 with PostGIS 3.3.7 and
pg_cron 1.6.4 installed (measured 2026-10-22). The SPA may call the public RPCs
with the JS client; the Plumber API serves the aggregate endpoints. Connect
hosts both but knows nothing about Supabase — all wiring is env vars and keys,
and putting the right key in the right place is the whole game.

## Which key goes where

| Key | Lives | Rule |
|---|---|---|
| Publishable / anon key | SPA bundle (`VITE_SUPABASE_PUBLISHABLE_KEY`) | Fine to ship — it is public by design. **RLS is what protects the data, not key secrecy.** |
| Service-role key | Nowhere in this repo | Bypasses RLS entirely. Never in the SPA, never in a bundle, never committed. If a server-side job truly needs it, it goes in the Connect content settings panel of that one content item. |
| Database role passwords (`safecast_mcp_read` / `_write` / `_ddl`) | Only inside the **research-mcp broker** on Connect | Never on a laptop, never in this repo, never in an `.env`. Agents get to the database through `safecast_query` / `safecast_execute` / `safecast_ddl` and nothing else. |

Client code: `app/modules/lib/supabase.js` reads
`VITE_SUPABASE_URL` + `VITE_SUPABASE_PUBLISHABLE_KEY` at **build time** — for a
Connect deploy these must be present when `npm run build` runs (workflow env),
not on the server afterward.

## RLS is the security boundary

Safecast's tables hold **measurements, not user data**: there are no users
tables and no `user_id` column (SPEC §7.6 stores no people-shaped identifier;
the raw uploader id is stripped before ingest). So there is no per-user,
owner-scoped policy here. The real pattern, as implemented in
[`supabase/migrations/20261009000000_measurements_slice.sql`](../../../supabase/migrations/20261009000000_measurements_slice.sql):

1. **RLS on every table in `public`, in the same migration that creates it.**
   A table without RLS is world-readable through the anon key. No exceptions.
2. **`anon` and `authenticated` get nothing on the tables**: `revoke all ... from
   anon, authenticated, public`, and no policies for them. The publishable key
   cannot page through a table.
3. **Public reads go through a bounded `SECURITY DEFINER` RPC** (a Postgres
   function called via `supabase.rpc(...)`), granted to `anon`, with
   `set search_path = ''`. It validates its inputs (bbox, date range, unit) and
   caps its output, because anyone holding the publishable key can call it
   directly. Bounds live in the function, not only in the API.
4. **Broker roles hold the grants.** `safecast_mcp_read` gets `SELECT`;
   `safecast_mcp_write` gets `INSERT` (plus `SELECT` if you use
   `on conflict ... do nothing`, which needs a SELECT policy); no `UPDATE` or
   `DELETE` unless a task says so. `safecast_mcp_ddl` runs migrations.
5. **New tables get broker policies automatically.** An event trigger,
   `rmcp_broker_policies`, adds `rmcp_broker_read` / `rmcp_broker_write` policies
   to new tables. Read [`docs/broker-postgres-load.md`](../../../docs/broker-postgres-load.md)
   before writing a loader, and check the trigger's output rather than
   assuming it.
6. Schema changes are **additive and migration-based**: a new file in
   `supabase/migrations/`, never a hand-edit in the dashboard that the repo
   doesn't know about. After schema work, run the Supabase advisors (security +
   performance) and fix what they flag before merging.

## The API and the database

The Plumber API (`api/`) is the bounded, path-relative read surface for the SPA.
It reaches data through the same bounded RPCs (as `anon`), never the
service-role key. If the API ever needs more than an RPC offers, add a new
bounded RPC in a migration; do not widen a table grant or a policy.

## There is no serverless layer, and none may appear

Posit Connect does not run serverless functions — static content is static.
Every operation has one of two legal homes:

- **Data reads the browser may do itself** → `app/modules/lib/` calling a
  bounded public RPC via supabase-js (tables are closed to `anon`).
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
