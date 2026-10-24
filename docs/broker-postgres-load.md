# Loading rows into Postgres through the broker

How to write data rows into the Safecast Supabase Postgres database with the
research-mcp broker (`safecast_execute`), and how to tell its failures apart.
Read this **before** you load anything into Postgres through the broker.

- **Scope:** row loads (`INSERT`) through `safecast_execute`, plus what was
  learned about `safecast_ddl` along the way. Schema rules stay in
  [AGENTS.md](../AGENTS.md#when-changing-db-schema); storage-engine choice
  stays in [data-architecture.md](data-architecture.md); token setup stays in
  [onboarding.md](onboarding.md) and the `research-mcp-setup` skill.
- **Evidence base:** one load on **2026-10-20**, project `xnbyvefosvgdnvuxmhir`,
  table `public.measurements_slice`, 828 official rows (T-008 in
  [CONTRACT.yaml](../CONTRACT.yaml)). The full record is in
  [ingest/slice/README.md](../ingest/slice/README.md#what-actually-happened-2026-10-20).
- **Shelf life:** everything under "Verified behavior" describes the broker as
  it behaved in these tests. The broker is maintained outside this repo and its
  guard can change. If you see different behavior, trust what you see, record
  it with the date, and update this page.

## Verified behavior (2026-10-20)

### `safecast_execute` (builder token)

| Statement sent | Result |
|---|---|
| Plain `INSERT INTO public.measurements_slice (cols) VALUES (...), (...);` with real Safecast rows: multi-line text, a trailing `;`, `'...'::timestamptz` casts, long URL strings, a `measurement_import_id` column | **Accepted.** Reached Postgres; `{"rows_affected": N}`. 1 row, then 16 × 50 rows and 1 × 27 rows. |
| Zero-row probe P0: one plain `INSERT ... VALUES` whose row violates the table's CHECK | Reached Postgres: `new row for relation "measurements_slice" violates check constraint "measurements_slice_source_check"`. |
| Probe P3: **the same text as P0** + ` on conflict (id) do nothing` | Refused by the broker: `write tool: DDL is not permitted`. Nothing reached the table. |
| `INSERT ... VALUES ... ON CONFLICT (id) DO NOTHING` with a real row (the committed `load/insert-*.sql` format) | Refused: `write tool: DDL is not permitted`. |
| `WITH ... INSERT ... SELECT` and `INSERT INTO ... (cols) WITH ... SELECT` (fingerprint-guarded forms) | Refused: `write tool: DDL is not permitted`. |

What this does and does not show:

- P0 and P3 differ **only** in the `ON CONFLICT (id) DO NOTHING` clause, so
  that clause is confirmed as what moves an otherwise accepted INSERT to a
  refusal.
- It does **not** show which word or token of the clause the guard matches,
  and it does not reveal the guard's full rule set. Do not write code that
  depends on a guessed rule. The `WITH` forms were refused too, for a reason
  these tests did not isolate.
- 50 rows per statement is the batch size **used and verified here**. It is
  not a known tool limit; no larger batch was tried.

### `safecast_ddl` (builder token) — a separate problem

- The first call returns a preview, not an execution:
  `CONFIRMATION REQUIRED: this statement will create ... Re-send with
  confirm=true after the person you work for has approved.` Re-sending with
  `confirm: true` is a human decision (GATE-style), not something an agent
  does on its own.
- A multi-statement migration file (`begin; ... commit;`, several `create`
  statements) was refused on the confirmed call with
  `cannot insert multiple commands into a prepared statement`. Nothing was
  created. `safecast_ddl` takes **one statement per call**.
- In this run the committed migration was then applied unchanged by a human in
  the Supabase SQL Editor, so the objects are owned by `postgres`. That is a
  recorded deviation for T-008, not a recommended route: agents reach the
  database only through the broker ([SPEC.md](../SPEC.md) §7, invariant 5).
  Ask Tim before anyone uses the SQL Editor.
- The database's event trigger `rmcp_broker_policies` adds `rmcp_broker_read` /
  `rmcp_broker_write` policies to every new table. They are not in any
  migration file. Check `pg_policies` after creating a table.

### `safecast_query` (reader token)

Observed in these tests (a few read-only controls, not a description of the
guard's full or permanent rules):

- A non-SELECT statement was refused:
  `read-only: only SELECT is permitted by this tool`.
- The keyword check appeared to cover the **whole text, string literals
  included**, and to match whole words: `select 'insert'` was refused, and a
  name containing `x_insert_y` passed. SELECTs whose string literals contained
  `insert`, `update` or `delete` were refused. Other words and forms were not
  tested.
- Practical consequence for now: keep those words out of verification
  queries, even as text. If a query is refused, record the exact text and
  message rather than assuming the rule.
- Schemas outside the reader's grants answer with a database error, for
  example `Failed to prepare query : ERROR: permission denied for schema
  storage`.

## The procedure

This is the generic method. The script that implemented it for T-008 is
described after it.

**Preconditions.** The target table exists, came from a committed migration,
and has RLS on. The rows you will load are already fixed in committed files
(a raw source plus generated SQL) that a check script ties to the source.

1. **Verify where you are**, reader token:
   - `broker_whoami` on the reader entry: the expected person and
     `safecast:read`. Each entry reports only its own token, so the builder
     entry's `safecast:write` is checked on that entry, once it is enabled.
   - `select current_database()` and the project ref in your client config
     (`xnbyvefosvgdnvuxmhir` for this repo).
   - `information_schema.columns` for the target table: every column your SQL
     names exists, with the type you expect. `pg_policies` for its policies.
2. **Read the current state**, reader token: one query that returns the loaded
   ids, the row count, and a fingerprint over **every field** of every row
   (md5 of a canonical text per row, ordered by id). Compute the same
   fingerprint locally from the source files.
3. **Plan only the missing rows.** Compare the table with the source:
   - an id in the table that is not in your source → **stop**;
   - the loaded rows' fingerprint differs from the source's for the same ids
     → **stop**;
   - otherwise write the next batch of missing rows as one plain
     `INSERT ... VALUES` (no `ON CONFLICT`, no `WITH`), with row literals
     copied from the committed SQL, plus the expected count and fingerprint
     after it.
4. **Write one batch**, builder token: send the batch text once with
   `safecast_execute`. `rows_affected` must equal the batch size.
5. **Verify after every batch**, reader token: re-run step 2. Count and
   fingerprint must equal the expected values exactly. Any difference, error or
   refusal stops the load. Do not retry with a different statement shape; that
   is a decision for a human.
6. Repeat 3–5 until the planner reports nothing missing.
7. **Re-run check:** one more plan against the final state must produce
   **zero** INSERTs. That is what "re-running inserts 0 rows" means on this
   path.
8. **Switch builder off and restart the client.** Editing the config does
   nothing until the restart. Then confirm the builder entry is gone: it is
   no longer listed as connected (`/mcp` in Claude Code) and no
   `research-mcp-builder` tools are offered. A `broker_whoami` on the reader
   entry does **not** prove this: it reports the reader token only, and says
   nothing about whether the builder entry is still connected.

Why idempotency lives in the planner: without `ON CONFLICT`, the database no
longer skips existing ids, so the read-check-plan step does. If an id appears
between your plan and your write (someone else loading concurrently), the
INSERT fails with a primary-key error (`duplicate key value violates unique
constraint`, SQLSTATE 23505). That is a **stop and re-check**, never a
success. The broker's write role has no UPDATE or DELETE grant on this table,
so a wrong row cannot be repaired through the broker; a mismatch is a human
decision.

### Switching the builder token on and off

Do not paste a token anywhere. Tokens live in the repo-root `.env`; the
gitignored `.mcp.json` declares the `research-mcp-reader` and
`research-mcp-builder` entries. In Claude Code the switch is the two lists in
the gitignored `.claude/settings.local.json`:

```json
{
  "enabledMcpjsonServers": ["research-mcp-reader", "research-mcp-builder"],
  "disabledMcpjsonServers": []
}
```

Restart the client (the lists are read at start-up), run `broker_whoami` on
the builder entry, write, then put `research-mcp-builder` back under
`disabledMcpjsonServers` and restart again. Until that second restart the
builder entry stays connected, whatever the file says; check the client's
server list, as in step 8.
Other clients: [onboarding.md](onboarding.md).

## The T-008 implementation: `ingest/slice/plan_missing_load.R`

[`ingest/slice/plan_missing_load.R`](../ingest/slice/plan_missing_load.R)
implements steps 2–3 and 7 **for one dataset only**: the Fukushima 10 km slice
of 2024-01-15 in `data/slices/fukushima-10km-2024-01-15/`, loaded into
`public.measurements_slice`. Its slice directory, column list, canonical row
text and fingerprint SQL are hardcoded to that slice and that table. **Do not
point it at another dataset.** For a new load, copy its structure and rewrite
those parts, and add a check script that ties your SQL to your source, the way
`check_sql_matches_raw.R` does here.

```sh
# 1. the state query to run with safecast_query (reader)
Rscript ingest/slice/plan_missing_load.R --state-sql
# 2. save the answer as state.json: {"ids": "id1,id2,...", "n": 0, "fp": "<md5>"}
# 3. plan the next batch (batch_size 1-200, default 50; out_dir default tempdir)
Rscript ingest/slice/plan_missing_load.R state.json 50 <out_dir>
```

- Exit 1, nothing written: foreign ids in the table, or a fingerprint
  mismatch.
- Exit 0 with a batch: `missing-<first>-<last>.sql` and
  `missing-<first>-<last>.state-after.json`, and on stdout `batch_fp`,
  `expect_n_after`, `expect_fp_after`, `full_slice_fp`. Use the
  `.state-after.json` as the next `state.json` **only after** a reader query
  returns the same `n` and `fp`.
- Exit 0, "nothing missing": no SQL written.

Results of the 2026-10-20 run: 1 row, then 17 batches; 828 rows
(556 `cpm`, 272 `status`); whole-table fingerprint
`5ff5b80de26eabe196764c1d84853137`, equal to the one computed from the raw
page; the final re-run wrote no SQL. The batch files were working files and are
not committed.

## Troubleshooting: which layer refused you

Read the error text before you change anything. Examples are redacted; never
copy a token, key, `.env` value or email address into an issue, a log or a
chat.

| Layer | What you see | What it means | What to do |
|---|---|---|---|
| **Authentication** (Connect / broker) | HTTP `401 Unauthorized` from `connect.systems-apps.com` (per the `research-mcp-setup` skill; not seen in these tests); `broker_whoami` fails or names nobody; the tools do not appear | The Connect API key or broker token did not reach the broker or is not valid | `research-mcp-setup` skill. No SQL was evaluated |
| **Scope** (broker) | The tool reports a missing scope, or the builder tools are absent | You are on the reader entry; the tool needs builder | Check which entry is enabled. Do not ask for a wider grant first |
| **Broker SQL guard** | `write tool: DDL is not permitted`; `read-only: only SELECT is permitted by this tool` | The broker refused the text. **Nothing reached Postgres** | Check the statement against "Verified behavior". Do not rephrase it to get around the guard; report the exact text |
| **Broker DDL handling** | `CONFIRMATION REQUIRED: ...`; `cannot insert multiple commands into a prepared statement` | A preview awaiting human approval; several statements in one call | Get approval; send one statement per call |
| **Database permission / RLS** | `permission denied for schema storage` (seen, reader token); `permission denied for table ...` (SQLSTATE 42501; seen as HTTP 401 when the publishable key read the table directly); an INSERT that RLS rejects: `new row violates row-level security policy` (standard Postgres text; not seen in these tests) | Postgres evaluated it and the role or a policy said no | Check grants and `pg_policies`. Never widen a policy or disable RLS to get a load through |
| **Constraint** | `violates check constraint "..._check"` (23514; seen in probe P0). `duplicate key value violates unique constraint` (23505) and `null value in column ... violates not-null constraint` (23502) are standard Postgres texts, not seen in these tests | Postgres evaluated it; the data broke a table rule | Fix the data or the plan, not the table. 23505 during a load means stop and re-read the state |
| **Storage** (not Postgres) | `NoSuchKey`, `NoSuchBucket`, an empty object list | The object or bucket is not visible **to that key**. In the 2026-10-20 test the broker could write and read a test object while the publishable (`anon`) key got `NoSuchKey` / `NoSuchBucket` / `[]` for the same path | Say which key or tool you used. Do not change Storage policies to make it visible |

A database error message is evidence that the statement passed the broker and
reached Postgres. A broker refusal is evidence that it did not. That is the
whole basis of the P0/P3 diagnostic above: a statement that cannot store a row
(its row breaks a CHECK) is sent once with and once without the suspect
clause, and the error text says which layer answered.

Data: [Safecast](https://safecast.org), CC0 1.0.
