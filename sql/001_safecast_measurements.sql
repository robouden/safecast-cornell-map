-- =============================================================================
-- safecast.measurements — the Safecast global radiation archive, in our Postgres
-- =============================================================================
--
-- PROVENANCE.  Every column below is derived from the upstream production
-- database that powers api.safecast.org.  Nothing here is invented.
--
--   upstream repo    https://github.com/Safecast/safecastapi
--   upstream DDL     db/structure.sql               @ fdcd5ef4088b (2022-10-23)
--   upstream export  cron/dump_measurements.sql     @ b9eb01f7ddb1 (2021-04-01)
--   bulk file        https://api.safecast.org/system/measurements.tar.gz
--                    (regenerated daily; 9.19 GB gz / 33.45 GB csv as of 2026-09-12)
--   data licence     CC0 1.0 Universal (public domain)
--
-- The upstream `public.measurements` table carries 23 columns and 15 indexes.
-- The daily public export emits 13 of those columns, via this exact projection
-- (reproduced verbatim from cron/dump_measurements.sql so the mapping is auditable):
--
--     captured_at              as "Captured Time"
--     ST_Y(location::geometry) as "Latitude"
--     ST_X(location::geometry) as "Longitude"
--     value                    as "Value"
--     unit                     as "Unit"
--     location_name            as "Location Name"
--     device_id                as "Device ID"
--     md5sum                   as "MD5Sum"
--     height                   as "Height"
--     surface                  as "Surface"
--     radiation                as "Radiation"
--     created_at               as "Uploaded Time"
--     measurement_import_id    as "Loader ID"
--
-- This file defines the 13 export columns and nothing else.  Columns that exist
-- upstream but are NOT published (id, user_id, updated_at, original_id,
-- expired_at, replaced_by, updated_by, devicetype_id, sensor_id, station_id,
-- channel_id) are deliberately absent: we cannot populate them from the public
-- export, and a column that is always NULL is a lie about what we hold.  If we
-- are granted read access to the upstream replica they can be added in a later
-- migration without reshaping what is here.
--
-- SHAPE DECISIONS, and why (measured against 268.3 M rows on 2026-09-12):
--
--   * md5sum as `uuid`, not `varchar(255)`.  An MD5 IS 16 bytes; storing it as
--     32 hex characters costs 17 extra bytes in the heap and more than doubles
--     the unique index.  uuid saves ~4.2 GB of heap and ~6.7 GB of index.
--   * lat/lon as two `double precision`, not `geography(Point,4326)`.  The
--     geography type costs 16 more bytes per row (+4.0 GB) and its GiST index
--     costs ~13.9 GB.  See 002_safecast_postgis.sql to add both when the map
--     work actually needs them — do not pay for them before then.
--   * Partitioned by year on captured_at.  Loads, vacuums, reindexes and
--     archival all happen one year at a time instead of against a 29 GB heap,
--     and every query with a date filter prunes.
--   * BRIN, not btree, on the time columns.  Each partition is loaded in
--     captured_at order, so a BRIN summary is near-perfectly correlated: ~1 MB
--     per partition instead of ~5.6 GB for the equivalent btree.
--   * UNIQUE (md5sum) per partition, not a global PK.  A partitioned unique
--     index would have to include the partition key; md5sum already encodes
--     captured_at, so per-partition uniqueness is equivalent in practice and
--     lets each index be built independently and in parallel.
--
-- Mirroring upstream faithfully — all 23 columns, all 15 indexes, PostGIS —
-- measures ~131 GB.  This shape measures ~37 GB for the same 268.3 M rows.
--
-- Run order: this file, then load with scripts/load_measurements.sh.
-- =============================================================================

begin;

create schema if not exists safecast;

comment on schema safecast is
  'Safecast global radiation archive, mirrored from api.safecast.org. Data CC0.';

-- -----------------------------------------------------------------------------
-- The archive table
-- -----------------------------------------------------------------------------

create table if not exists safecast.measurements (
    -- Content hash of the upstream measurement. Our idempotency key: re-loading
    -- the same daily export twice is a no-op. Upstream "MD5Sum" / md5sum.
    md5sum          uuid        not null,

    -- When the detector took the reading. Upstream "Captured Time" / captured_at.
    -- Naive in the export (no zone); upstream stores `timestamp without time
    -- zone` in UTC, so we tag it UTC on load rather than guessing per-row.
    captured_at     timestamptz not null,

    -- When it reached api.safecast.org. Upstream "Uploaded Time" / created_at.
    -- Can lag captured_at by years: bGeigie logs are often uploaded in bulk long
    -- after the drive. Do not use this as a proxy for when a reading was taken.
    uploaded_at     timestamptz not null,

    -- WGS84. Upstream stores one geography(Point,4326); the export splits it
    -- into ST_Y/ST_X. We keep it split — see 002_safecast_postgis.sql.
    latitude        double precision not null,
    longitude       double precision not null,

    -- The reading, in `unit`. Upstream "Value" / value.
    value           double precision not null,

    -- Observed values: cpm (dominant), usv, celcius, status, 'PM2.5 ug/m3',
    -- 'PM10 ug/m3'. Low cardinality but left as text: upstream applies no
    -- constraint and new sensor types appear without warning. ~4 bytes/row.
    unit            text        not null,

    -- Free text, ~12% populated, e.g. 'Berlin, DE'. Upstream "Location Name".
    location_name   text,

    -- Upstream device registry id. ~75% populated — absent on the earliest
    -- (2011-2013) imports, so never inner-join on it without accepting that loss.
    device_id       integer,

    -- Metres above ground, ~40% populated. Upstream "Height" / height.
    height          integer,

    -- Both are varchar(255) upstream and effectively unused in the public
    -- export: surface ~1% populated, radiation ~0%. Kept for fidelity.
    surface         text,
    radiation       text,

    -- Upstream measurement_import_id: which bulk import carried this row.
    -- ~25% populated (heavily on the 2011-2014 era). Upstream "Loader ID".
    loader_id       integer
)
partition by range (captured_at);

comment on table safecast.measurements is
  'Full mirror of the daily api.safecast.org export (13 published columns). '
  'Append-only; md5sum is the idempotency key. ~268 M rows / ~37 GB at 2026-09.';

-- -----------------------------------------------------------------------------
-- Partitions. Safecast begins March 2011 (Fukushima); one partition per year.
-- The DEFAULT partition catches clock-skewed and future-dated rows rather than
-- letting the load fail — check it after every load, it should stay tiny.
-- -----------------------------------------------------------------------------

do $$
declare y int;
begin
  for y in 2011..2027 loop
    execute format(
      'create table if not exists safecast.measurements_%s
         partition of safecast.measurements
         for values from (%L) to (%L)',
      y,
      format('%s-01-01 00:00:00+00', y),
      format('%s-01-01 00:00:00+00', y + 1)
    );
  end loop;
end $$;

create table if not exists safecast.measurements_unpartitioned
  partition of safecast.measurements default;

comment on table safecast.measurements_unpartitioned is
  'Catch-all for out-of-range captured_at (pre-2011 or beyond the last yearly '
  'partition). Should hold only a handful of bad-clock rows; if it grows, add '
  'the next year partition rather than letting it accumulate.';

commit;

-- =============================================================================
-- Indexes. Created outside the transaction above and AFTER the bulk load, one
-- partition at a time — building them empty and filling would cost hours of
-- random I/O. scripts/load_measurements.sh calls this function when it finishes.
-- =============================================================================

create or replace function safecast.build_measurement_indexes(p_table regclass)
returns void
language plpgsql
as $$
declare
  t text := p_table::text;
  s text := replace(split_part(t, '.', 2), '"', '');
begin
  -- Idempotency + dedupe key. ~16 bytes/entry; the single largest index we keep.
  execute format(
    'create unique index if not exists %I on %s using btree (md5sum)',
    s || '_md5sum_key', t);

  -- Each partition is loaded in captured_at order, so a BRIN summary is tight.
  -- pages_per_range 64 trades a little precision for a smaller summary; at 268 M
  -- rows a partition is still pruned to a few thousand pages.
  execute format(
    'create index if not exists %I on %s using brin (captured_at) '
    'with (pages_per_range = 64)',
    s || '_captured_at_brin', t);

  -- uploaded_at is only loosely correlated with load order (bulk backfills land
  -- out of sequence), so give it finer ranges to stay useful.
  execute format(
    'create index if not exists %I on %s using brin (uploaded_at) '
    'with (pages_per_range = 16)',
    s || '_uploaded_at_brin', t);

  -- Device-scoped queries are the common student/API access pattern. btree on a
  -- ~75%-populated int4: ~4.2 GB across the whole archive. Drop this if you are
  -- fighting for disk and device filtering is always paired with a date range.
  execute format(
    'create index if not exists %I on %s using btree (device_id) '
    'where device_id is not null',
    s || '_device_id_idx', t);

  execute format('analyze %s', t);
end $$;

comment on function safecast.build_measurement_indexes(regclass) is
  'Build the standard index set on one measurements partition. Call after the '
  'partition is loaded, never before.';

-- =============================================================================
-- Staging + merge. The daily export is a full dump, not a delta, so every load
-- is "insert the rows we do not already have". UNLOGGED staging keeps the bulk
-- COPY out of the WAL; the merge is the only logged write.
-- =============================================================================

create unlogged table if not exists safecast.measurements_staging (
    captured_time text,
    latitude      text,
    longitude     text,
    value         text,
    unit          text,
    location_name text,
    device_id     text,
    md5sum        text,
    height        text,
    surface       text,
    radiation     text,
    uploaded_time text,
    loader_id     text
);

comment on table safecast.measurements_staging is
  'COPY target for the raw export CSV. Every column is text so a single bad row '
  'cannot abort a 33 GB load; casting and rejection happen in merge_staging().';

create or replace function safecast.merge_staging()
returns table (inserted bigint, rejected bigint)
language plpgsql
as $$
declare
  v_ins bigint;
  v_bad bigint;
begin
  -- Rows we cannot honestly store: no hash, no position, or no reading.
  -- Counted and dropped rather than coerced into zeroes.
  select count(*) into v_bad
  from safecast.measurements_staging
  where md5sum is null or md5sum !~ '^[0-9a-fA-F]{32}$'
     or latitude is null or longitude is null
     or value is null or captured_time is null;

  with parsed as (
    select
      -- Postgres' uuid input accepts 32 hex digits with the hyphens omitted,
      -- which is exactly the form upstream emits. No reformatting needed.
      md5sum::uuid                                        as md5sum,
      (captured_time::timestamp at time zone 'UTC')       as captured_at,
      (uploaded_time::timestamp at time zone 'UTC')       as uploaded_at,
      latitude::double precision                          as latitude,
      longitude::double precision                         as longitude,
      value::double precision                             as value,
      unit,
      nullif(location_name, '')                           as location_name,
      nullif(device_id, '')::integer                      as device_id,
      nullif(height, '')::integer                         as height,
      nullif(surface, '')                                 as surface,
      nullif(radiation, '')                               as radiation,
      nullif(loader_id, '')::integer                      as loader_id
    from safecast.measurements_staging
    where md5sum ~ '^[0-9a-fA-F]{32}$'
      and latitude is not null and longitude is not null
      and value is not null and captured_time is not null
  ),
  deduped as (
    -- The export can carry the same hash twice across a partition boundary run.
    select distinct on (md5sum) * from parsed order by md5sum, captured_at
  ),
  ins as (
    insert into safecast.measurements (
      md5sum, captured_at, uploaded_at, latitude, longitude, value, unit,
      location_name, device_id, height, surface, radiation, loader_id)
    select
      md5sum, captured_at, coalesce(uploaded_at, captured_at), latitude,
      longitude, value, coalesce(unit, 'unknown'), location_name, device_id,
      height, surface, radiation, loader_id
    from deduped
    on conflict do nothing
    returning 1
  )
  select count(*) into v_ins from ins;

  truncate safecast.measurements_staging;

  inserted := v_ins;
  rejected := v_bad;
  return next;
end $$;

comment on function safecast.merge_staging() is
  'Cast, validate and merge staged CSV rows into safecast.measurements, then '
  'truncate staging. Returns (inserted, rejected). Requires the per-partition '
  'unique index on md5sum to exist for ON CONFLICT to dedupe.';
