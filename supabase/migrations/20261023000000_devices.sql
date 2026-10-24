-- 20261023000000_devices.sql — T-025 / plan task H-05: device registry and cpm -> uSv/h factor table.
--
-- NOT APPLIED. Apply only after the table names are in docs/data-registry.md (T-020) and Tim approves the safecast_ddl confirm step.
--
-- Creates two NEW tables, public.devices and public.conversion_factors. It does not ALTER,
-- DROP, TRUNCATE or reference any existing table (Track H non-destructive rule).
-- Data: Safecast (CC0 1.0), https://safecast.org
--
-- Apply one statement per safecast_ddl call (builder token). There is no begin/commit
-- wrapper on purpose. Each statement ends with a semicolon and the file is ordered so
-- that a failed call can be fixed and resumed from that statement. Re-running a
-- statement that already succeeded FAILS LOUDLY (no `if not exists`).
--
-- Access, smallest that is needed:
--   * anon / authenticated / PUBLIC: no privileges and no policies. Nothing here is
--     readable with the publishable key; the Plumber API reads through the broker path.
--   * safecast_mcp_read (reader token): SELECT, so maintainers can check the API's answers.
--   * safecast_mcp_write (builder token): INSERT, plus SELECT (needed for
--     `insert ... on conflict do nothing` under RLS). No UPDATE or DELETE: a factor
--     correction is a NEW row, so the history of who confirmed what stays auditable.
--     Filling confirmed_by happens the same way (a new row), never by UPDATE.

-- ---------------------------------------------------------------------------
-- public.devices : the Safecast device registry, as published by GET /devices.json
-- ---------------------------------------------------------------------------
create table public.devices (
    id           integer     primary key,          -- Safecast's own device id
    manufacturer text,
    model        text,
    sensor       text,
    fetched_at   timestamptz not null,             -- when data/devices/devices.json was fetched
    source       text        not null              -- the exact URL the rows came from
);

comment on table public.devices is
  'Safecast device registry, one row per device as published by GET https://api.safecast.org/devices.json. Data: Safecast (CC0 1.0), https://safecast.org. A registry row does NOT carry a cpm to uSv/h sensitivity; see public.conversion_factors (UNCONFIRMED).';

ALTER TABLE public.devices ENABLE ROW LEVEL SECURITY;

revoke all on table public.devices from public, anon, authenticated;

grant select on table public.devices to safecast_mcp_read;

grant select, insert on table public.devices to safecast_mcp_write;

create policy devices_maintainer_read
  on public.devices for select
  to safecast_mcp_read
  using (true);

create policy devices_loader_read
  on public.devices for select
  to safecast_mcp_write
  using (true);

create policy devices_loader_insert
  on public.devices for insert
  to safecast_mcp_write
  with check (true);

-- ---------------------------------------------------------------------------
-- public.conversion_factors : sourced cpm per uSv/h constants found in Safecast's own code
-- ---------------------------------------------------------------------------
create table public.conversion_factors (
    id                      bigint generated always as identity primary key,
    scope                   text    not null check (scope in ('device_id', 'sensor_tube', 'device_type')),
    key                     text    not null,                 -- device id, tube name or device type, as in data/devices/conversion_factors.csv
    cpm_per_usvh            numeric not null check (cpm_per_usvh > 0),  -- counts per minute that equal 1 uSv/h
    radionuclide_assumption text    not null,                 -- what the source assumes; "not stated in source" when it does not say
    applies_from            date,                             -- first date the constant applies, when the source gives one
    source_repo             text    not null,
    source_path_line        text    not null,
    source_url              text    not null,
    notes                   text,
    confirmed_by            text                              -- empty until Azby or Rob confirm on the issue thread
);

comment on table public.conversion_factors is
  'cpm per uSv/h constants as found in Safecast upstream code (safecastapi, safecast-new-map, Tilemap), one row per distinct constant, disagreements kept as separate rows. UNCONFIRMED: no row is confirmed until confirmed_by is filled by Safecast. Any value converted with one is DERIVED, not a Safecast reading. Data: Safecast (CC0 1.0), https://safecast.org';

ALTER TABLE public.conversion_factors ENABLE ROW LEVEL SECURITY;

revoke all on table public.conversion_factors from public, anon, authenticated;

grant select on table public.conversion_factors to safecast_mcp_read;

grant select, insert on table public.conversion_factors to safecast_mcp_write;

create policy conversion_factors_maintainer_read
  on public.conversion_factors for select
  to safecast_mcp_read
  using (true);

create policy conversion_factors_loader_read
  on public.conversion_factors for select
  to safecast_mcp_write
  using (true);

create policy conversion_factors_loader_insert
  on public.conversion_factors for insert
  to safecast_mcp_write
  with check (true);
