-- 20261009000000_measurements_slice.sql — T-008, Deliverable 2 dev slice.
--
-- LIMITED DEVELOPMENT SLICE. Not the ratified tier-2 table (SPEC §4 is still a
-- proposal under T-003) and not coverage of the archive: it holds one UTC day
-- (2024-01-15) of Safecast REST API records within 10 km of 37.42, 141.03.
-- Data: Safecast, CC0 1.0 — https://safecast.org
--
-- No user_id column: Safecast's uploader account id is a people-shaped
-- identifier, and SPEC §7.6 stores none. It is removed from the raw file before
-- it enters the repo (ingest/slice/redact.R).
--
-- Access, smallest that the SPA -> Plumber API -> Supabase architecture needs:
--   * anon / authenticated: NO table privileges and NO policies. The only
--     public path is measurements_slice_query(), which validates its inputs,
--     caps its output, and returns RADIATION units only (cpm, usv), one unit
--     per call. Nobody can page through the whole table with the publishable
--     key. Upstream "status" rows (device status, not radiation) stay in the
--     table as provenance and have no public read path.
--   * safecast_mcp_write (broker, builder token): INSERT, plus SELECT because
--     `insert ... on conflict (id) do nothing` must read existing rows to find
--     the conflict — under RLS that needs a SELECT policy (verified on
--     Postgres 17.11: without it every idempotent insert is rejected). No
--     UPDATE or DELETE — rows are as published.
--   * safecast_mcp_read (broker, reader token): SELECT, so maintainers can
--     check the API's answers against the table with safecast_query.
--
-- Apply with safecast_ddl (builder token). Re-running this file FAILS LOUDLY
-- at `create table` (no `if not exists`) — it is not silently idempotent.

begin;

create table public.measurements_slice (
    id            bigint primary key,                 -- Safecast's own record id
    captured_at   timestamptz      not null,          -- when the detector read (UTC)
    latitude      double precision not null check (latitude  between -90  and 90),
    longitude     double precision not null check (longitude between -180 and 180),
    value         double precision not null,          -- as published, in `unit`
    unit          text             not null,          -- as published; never converted
    device_id     integer,                            -- null is common upstream; no stations inferred
    height        integer,
    location_name text,
    measurement_import_id integer,                    -- upstream bulk-import id, provenance
    source        text             not null default 'api' check (source = 'api'),
    fetch_query   text             not null,          -- exact API URL this row came from
    raw_file      text             not null,          -- repo path of the raw response file
    fetched_at    timestamptz      not null,          -- when our fetch ran
    loaded_at     timestamptz      not null default now()
);

comment on table public.measurements_slice is
  'T-008 LIMITED DEVELOPMENT SLICE: Safecast REST API records, 10 km around '
  '37.42,141.03, 2024-01-15 UTC only. Not archive coverage. Values and units as '
  'published (no conversion). Data: Safecast, CC0 — https://safecast.org';

create index measurements_slice_captured_at_idx
  on public.measurements_slice using btree (captured_at);
create index measurements_slice_lat_lon_idx
  on public.measurements_slice using btree (latitude, longitude);

-- Row level security, in the same migration as the table.
alter table public.measurements_slice enable row level security;

revoke all on table public.measurements_slice from anon, authenticated, public;
revoke update, delete, truncate on table public.measurements_slice from safecast_mcp_write;
grant select on table public.measurements_slice to safecast_mcp_read;
grant insert, select on table public.measurements_slice to safecast_mcp_write;

create policy measurements_slice_maintainer_read
  on public.measurements_slice for select
  to safecast_mcp_read
  using (true);

create policy measurements_slice_loader_insert
  on public.measurements_slice for insert
  to safecast_mcp_write
  with check (true);

-- Required by `on conflict (id) do nothing` (see header).
create policy measurements_slice_loader_read
  on public.measurements_slice for select
  to safecast_mcp_write
  using (true);

-- The only public read path. SECURITY DEFINER so it can read the table that
-- anon cannot; search_path pinned empty so it cannot be hijacked. Bounds are
-- enforced HERE as well as in the API, because anyone holding the publishable
-- key can call this function directly.
--   p_start inclusive, p_end exclusive. p_unit must be 'cpm' (default) or
--   'usv'; values are returned as published, never converted. Returns at most
--   p_limit rows, and
--   p_limit is clamped to 5001 so the API can ask for limit+1 to detect
--   truncation.
create function public.measurements_slice_query(
    p_min_lat double precision,
    p_min_lon double precision,
    p_max_lat double precision,
    p_max_lon double precision,
    p_start   timestamptz,
    p_end     timestamptz,
    p_unit    text    default 'cpm',
    p_limit   integer default 501
)
returns table (
    id          bigint,
    captured_at timestamptz,
    latitude    double precision,
    longitude   double precision,
    value       double precision,
    unit        text,
    device_id   integer,
    height      integer
)
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if p_min_lat is null or p_min_lon is null or p_max_lat is null or p_max_lon is null
     or p_start is null or p_end is null then
    raise exception 'bbox and date range are required' using errcode = '22023';
  end if;
  if p_min_lat < -90 or p_max_lat > 90 or p_min_lon < -180 or p_max_lon > 180
     or p_min_lat >= p_max_lat or p_min_lon >= p_max_lon then
    raise exception 'invalid bbox' using errcode = '22023';
  end if;
  if p_max_lat - p_min_lat > 5 or p_max_lon - p_min_lon > 5 then
    raise exception 'bbox larger than 5 x 5 degrees' using errcode = '22023';
  end if;
  if p_start >= p_end or p_end - p_start > interval '366 days' then
    raise exception 'date range must be positive and at most 366 days' using errcode = '22023';
  end if;
  if p_unit is null or p_unit not in ('cpm', 'usv') then
    raise exception 'unit must be cpm or usv (radiation units only)' using errcode = '22023';
  end if;

  return query
    select m.id, m.captured_at, m.latitude, m.longitude, m.value, m.unit,
           m.device_id, m.height
    from public.measurements_slice m
    where m.latitude  >= p_min_lat and m.latitude  <= p_max_lat
      and m.longitude >= p_min_lon and m.longitude <= p_max_lon
      and m.captured_at >= p_start and m.captured_at < p_end
      and m.unit = p_unit
    order by m.captured_at, m.id
    limit least(greatest(coalesce(p_limit, 501), 1), 5001);
end;
$$;

comment on function public.measurements_slice_query is
  'T-008: the only public read path to measurements_slice. Radiation units only '
  '(cpm default, usv), one unit per call, values as published. Bounded bbox '
  '(<= 5 deg) and date range (<= 366 days), at most 5001 rows.';

revoke all on function public.measurements_slice_query(
  double precision, double precision, double precision, double precision,
  timestamptz, timestamptz, text, integer) from public, authenticated;
grant execute on function public.measurements_slice_query(
  double precision, double precision, double precision, double precision,
  timestamptz, timestamptz, text, integer) to anon, safecast_mcp_read;

commit;
