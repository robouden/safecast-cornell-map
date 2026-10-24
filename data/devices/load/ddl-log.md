# DDL log: supabase/migrations/20261023000000_devices.sql

Applied 2026-10-23 through the research-mcp broker, tool `safecast_ddl`, one statement per call, in file
order. Comments were stripped from the statement text (inline `--` comments after column definitions);
nothing else was changed. No call returned CONFIRMATION REQUIRED, so no `confirm=true` re-send was needed.
Every call returned `{"ok":true,"rows_affected":0}`. No statement failed; no statement was rephrased.

The file contains 18 statements (the task brief said 20; the file has 9 per table).

| # | Statement | Outcome |
|---|---|---|
| 1 | create table public.devices | ok |
| 2 | comment on table public.devices | ok |
| 3 | ALTER TABLE public.devices ENABLE ROW LEVEL SECURITY | ok |
| 4 | revoke all on table public.devices from public, anon, authenticated | ok |
| 5 | grant select on table public.devices to safecast_mcp_read | ok |
| 6 | grant select, insert on table public.devices to safecast_mcp_write | ok |
| 7 | create policy devices_maintainer_read | ok |
| 8 | create policy devices_loader_read | ok |
| 9 | create policy devices_loader_insert | ok |
| 10 | create table public.conversion_factors | ok |
| 11 | comment on table public.conversion_factors | ok |
| 12 | ALTER TABLE public.conversion_factors ENABLE ROW LEVEL SECURITY | ok |
| 13 | revoke all on table public.conversion_factors from public, anon, authenticated | ok |
| 14 | grant select on table public.conversion_factors to safecast_mcp_read | ok |
| 15 | grant select, insert on table public.conversion_factors to safecast_mcp_write | ok |
| 16 | create policy conversion_factors_maintainer_read | ok |
| 17 | create policy conversion_factors_loader_read | ok |
| 18 | create policy conversion_factors_loader_insert | ok |

Policies present afterwards (pg_policies): the 6 above plus `rmcp_broker_read` (SELECT, safecast_mcp_read) and
`rmcp_broker_write` (ALL, safecast_mcp_write) on each table, added by the `rmcp_broker_policies` event trigger.
Note the trigger's `rmcp_broker_write` policy is FOR ALL, so row-level policy does not restrict the write role to
INSERT; the table GRANT (select, insert only) is what denies UPDATE and DELETE.
