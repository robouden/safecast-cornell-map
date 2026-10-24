-- PROPOSAL ONLY. NOT RUN. NOT A MIGRATION. NOT RATIFIED.
--
-- Suprita's draft of the hot-tier tables for the Japan stations summaries (Deliverable 2).
-- It is a text file for Cici and Tim to review. Nothing here has been executed anywhere, and it must
-- never be copied into supabase/migrations/ by an agent. If the team agrees, a human writes the real
-- migration. Table names start with suprita_ until the team picks real names (T-003/T-004).
--
-- Shape follows public.measurements_slice (Cici's development table): same Safecast columns, same
-- provenance columns, primary key on the Safecast record id, row-level security from day one.
-- Roles named below (safecast_mcp_read, safecast_mcp_write) are copied from the policies seen on
-- measurements_slice on 2026-10-20. CONFIRM WITH CICI before using them.
--
-- Unit is cpm (counts per minute) everywhere: a raw detector count, not a dose. Every summary row carries
-- its unit and its time window. A device is only ever compared with its own history.
-- Data from Safecast (CC0 1.0), https://safecast.org

-- 1. Devices: one row per Safecast device ---------------------------------------------------------------
create table if not exists public.suprita_devices (
    device_id      integer primary key,
    site_id        text,
    site_name      text not null,                       -- hand-written and approximate; must say (approx.)
    latitude       double precision check (latitude  between -90  and 90),
    longitude      double precision check (longitude between -180 and 180),
    position_fixed boolean not null,                    -- false = moving device (e.g. 65002), not a station
    first_seen     timestamptz,
    last_seen      timestamptz,
    check (site_name like '%(approx.)%')
);

-- 2. Recent readings: the last 30 to 90 days only (the full history stays as files in Storage) ------------
create table if not exists public.suprita_readings_recent (
    id                    bigint primary key,           -- Safecast record id; the dedupe key
    captured_at           timestamptz not null,
    latitude              double precision check (latitude  between -90  and 90),
    longitude             double precision check (longitude between -180 and 180),
    value                 double precision,
    unit                  text not null check (unit = 'cpm'),
    device_id             integer references public.suprita_devices (device_id),
    height                integer,
    location_name         text,
    measurement_import_id integer,
    source                text not null check (source = 'api'),
    fetch_query           text,                         -- provenance: the request that returned the row
    raw_file              text,                         -- provenance: the Storage file it came from
    fetched_at            timestamptz,
    loaded_at             timestamptz not null default now()
);
create index if not exists suprita_readings_recent_device_time_idx on public.suprita_readings_recent (device_id, captured_at);

-- 3. Summaries: rebuildable from suprita_readings_recent at any time --------------------------------------
create table if not exists public.suprita_device_hourly (
    device_id    integer not null references public.suprita_devices (device_id),
    hour_start   timestamptz not null,                  -- UTC
    unit         text not null check (unit = 'cpm'),
    n_readings   integer not null,
    median_value double precision,                      -- null when not reliable
    min_value    double precision,
    max_value    double precision,
    is_reliable  boolean not null,                      -- false = show "Not enough data here"
    primary key (device_id, hour_start)
);

create table if not exists public.suprita_device_daily (
    device_id    integer not null references public.suprita_devices (device_id),
    day_start    timestamptz not null,                  -- UTC midnight
    unit         text not null check (unit = 'cpm'),
    n_readings   integer not null,
    median_value double precision,
    min_value    double precision,
    max_value    double precision,
    is_reliable  boolean not null,
    primary key (device_id, day_start)
);

create table if not exists public.suprita_device_latest (
    device_id       integer primary key references public.suprita_devices (device_id),
    unit            text not null check (unit = 'cpm'),
    captured_at     timestamptz not null,               -- the newest reading's time (the card shows its age)
    value           double precision,
    -- the device's newest reading against ITS OWN earlier readings, for two look-back windows
    pct_rank_7d     double precision, n_history_7d  integer, median_7d  double precision, reliable_7d  boolean,
    pct_rank_30d    double precision, n_history_30d integer, median_30d double precision, reliable_30d boolean,
    percentile_method text not null default
        '100 * (earlier readings below the latest + half of those equal to it) / earlier readings',
    generated_at    timestamptz not null default now()
);

-- 4. Row-level security: on for every table, same pattern as measurements_slice ---------------------------
alter table public.suprita_devices          enable row level security;
alter table public.suprita_readings_recent  enable row level security;
alter table public.suprita_device_hourly    enable row level security;
alter table public.suprita_device_daily     enable row level security;
alter table public.suprita_device_latest    enable row level security;

-- Read for the read role, write for the loader role. How the API itself reads (which role) is an OPEN
-- QUESTION for Tim: measurements_slice currently has no policy for anon or authenticated.
do $$
declare t text;
begin
    foreach t in array array['suprita_devices','suprita_readings_recent','suprita_device_hourly',
                             'suprita_device_daily','suprita_device_latest'] loop
        execute format('create policy %I on public.%I for select to safecast_mcp_read using (true)', t || '_read', t);
        execute format('create policy %I on public.%I for all to safecast_mcp_write using (true) with check (true)', t || '_write', t);
    end loop;
end $$;

-- 5. Refresh: what a pg_cron job would run after new readings are loaded --------------------------------
-- Thresholds match aggregator/summarize_devices.py: 20 readings for a day or a look-back window,
-- 6 for an hour (the 6 still awaits team confirmation). Fewer = not reliable = null numbers, never zero.
create or replace function public.suprita_refresh_summaries(min_day int default 20, min_hour int default 6)
returns void language sql as $$
    delete from public.suprita_device_hourly where hour_start >= now() - interval '8 days';
    insert into public.suprita_device_hourly
    select device_id, date_trunc('hour', captured_at), 'cpm', count(*),
           case when count(*) >= min_hour then percentile_cont(0.5) within group (order by value) end,
           case when count(*) >= min_hour then min(value) end,
           case when count(*) >= min_hour then max(value) end,
           count(*) >= min_hour
    from public.suprita_readings_recent
    where unit = 'cpm' and captured_at >= now() - interval '7 days'
    group by device_id, date_trunc('hour', captured_at)
    on conflict (device_id, hour_start) do update set
        n_readings = excluded.n_readings, median_value = excluded.median_value, min_value = excluded.min_value,
        max_value = excluded.max_value, is_reliable = excluded.is_reliable;

    insert into public.suprita_device_daily
    select device_id, date_trunc('day', captured_at), 'cpm', count(*),
           case when count(*) >= min_day then percentile_cont(0.5) within group (order by value) end,
           case when count(*) >= min_day then min(value) end,
           case when count(*) >= min_day then max(value) end,
           count(*) >= min_day
    from public.suprita_readings_recent
    where unit = 'cpm' and captured_at >= now() - interval '30 days'
    group by device_id, date_trunc('day', captured_at)
    on conflict (device_id, day_start) do update set
        n_readings = excluded.n_readings, median_value = excluded.median_value, min_value = excluded.min_value,
        max_value = excluded.max_value, is_reliable = excluded.is_reliable;
    -- suprita_device_latest (newest reading + percentile against the device's own 7 and 30 days) is left
    -- for the reviewed migration: it must reproduce summarize_devices.py exactly, and be tested against it.
$$;

-- 6. Schedule (a pg_cron job; commented out on purpose) --------------------------------------------------
-- select cron.schedule('suprita-refresh-summaries', '10 * * * *', $$select public.suprita_refresh_summaries()$$);
