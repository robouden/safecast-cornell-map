// modules/lib/measurements.js — the SPA's one path to GET /measurements.
//
// The browser never calls Safecast or Supabase for measurements: it calls the
// Plumber API (path-relative, see api.js), and the API reads the T-008 slice
// table in Supabase. There is deliberately NO fallback here — no embedded
// rows, no fixture, no file. If the API cannot answer, callers get a
// MeasurementsError and must render it as an error.
//
// Data: Safecast (CC0 1.0), https://safecast.org

import { apiUrl, API_BASE } from './api.js';

/**
 * The T-008 LIMITED DEVELOPMENT SLICE, as recorded in
 * data/slices/fukushima-10km-2024-01-15/raw/query.json. The upstream query was
 * a 10 km circle; the bbox below is the smallest box around that circle, so
 * every slice row falls inside it.
 */
export const SLICE = Object.freeze({
  id: 'fukushima-10km-2024-01-15',
  centerLat: 37.42,
  centerLon: 141.03,
  radiusKm: 10,
  dayStart: '2024-01-15T00:00:00Z',
  dayEnd: '2024-01-16T00:00:00Z', // exclusive
  bbox: circleBbox(37.42, 141.03, 10),
});

/** Units the API serves, as Safecast publishes them. Never converted here. */
export const RADIATION_UNITS = Object.freeze({
  cpm: { code: 'cpm', label: 'CPM', long: 'counts per minute (cpm), as published' },
  usv: { code: 'usv', label: 'µSv/h', long: 'µSv/h, as published by the device (not converted from cpm)' },
});

/** The API's own cap (api/R/measurements.R measurements_limits$max_limit). */
export const MAX_LIMIT = 5000;

/**
 * The only source this page accepts: the Postgres slice table read through
 * measurements_slice_query() (MEASUREMENTS_SOURCE unset or supabase_db).
 * `label` is the slice identifier the API sends, copied verbatim from
 * measurements_label in api/R/measurements.R (a test keeps the two equal).
 * These are the API's own claims about where rows came from; matching them
 * rules out the Storage source and a mislabeled response, but it is not by
 * itself proof of provenance (that is the T-008 load plus safecast_query).
 */
export const EXPECTED_SOURCE = Object.freeze({
  source: 'supabase',
  table: 'public.measurements_slice',
  label: 'LIMITED DEVELOPMENT SLICE: one UTC day (2024-01-15) within 10 km of '
    + '37.42, 141.03. Not coverage of the Safecast archive. Radiation readings in '
    + 'one published unit per response (cpm by default); device status rows are '
    + 'not served.',
});

/** Bounding box around a circle, rounded outward to 4 decimals. */
export function circleBbox(lat, lon, radiusKm) {
  const dLat = radiusKm / 111.32;
  const dLon = radiusKm / (111.32 * Math.cos((lat * Math.PI) / 180));
  const down = (x) => Math.floor(x * 1e4) / 1e4;
  const up = (x) => Math.ceil(x * 1e4) / 1e4;
  return Object.freeze({
    minLat: down(lat - dLat), maxLat: up(lat + dLat),
    minLon: down(lon - dLon), maxLon: up(lon + dLon),
  });
}

export class MeasurementsError extends Error {
  /** code: the API's machine-readable code, or 'network' / 'bad_response'. */
  constructor(message, { code, status } = {}) {
    super(message);
    this.name = 'MeasurementsError';
    this.code = code ?? 'unknown';
    this.status = status ?? null;
  }
}

/** Route + query string for one request. start/end are ISO UTC, end exclusive. */
export function measurementsRoute({ bbox = SLICE.bbox, start, end, unit = 'cpm', limit = MAX_LIMIT }) {
  const params = new URLSearchParams({
    min_lat: String(bbox.minLat), min_lon: String(bbox.minLon),
    max_lat: String(bbox.maxLat), max_lon: String(bbox.maxLon),
    start: toApiTime(start), end: toApiTime(end),
    unit, limit: String(limit),
  });
  return `/measurements?${params.toString()}`;
}

/** The API accepts exactly YYYY-MM-DDTHH:MM:SSZ; drop any milliseconds. */
function toApiTime(value) {
  const d = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(d.getTime())) throw new MeasurementsError(`invalid time: ${value}`, { code: 'invalid_query' });
  return d.toISOString().replace(/\.\d{3}Z$/, 'Z');
}

const ISO_UTC = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;

/**
 * Validate one row from the API. Returns { row } or { reason } — a row is
 * never repaired or guessed. `unit` is the unit the response promised.
 */
export function validateRow(raw, unit) {
  if (raw === null || typeof raw !== 'object') return { reason: 'not an object' };
  if (!Number.isInteger(raw.id)) return { reason: 'missing or non-integer id' };
  if (typeof raw.captured_at !== 'string' || !ISO_UTC.test(raw.captured_at)) return { reason: 'captured_at is not ISO UTC' };
  const t = Date.parse(raw.captured_at);
  if (Number.isNaN(t)) return { reason: 'captured_at does not parse' };
  if (typeof raw.value !== 'number' || !Number.isFinite(raw.value)) return { reason: 'value is missing or not a number' };
  if (raw.unit !== unit) return { reason: `unit ${String(raw.unit)} does not match ${unit}` };
  if (!Number.isFinite(raw.latitude) || !Number.isFinite(raw.longitude)) return { reason: 'coordinates missing' };
  if (raw.device_id !== null && raw.device_id !== undefined && !Number.isInteger(raw.device_id)) {
    return { reason: 'device_id is not an integer' };
  }
  return {
    row: {
      id: raw.id,
      capturedAt: raw.captured_at,
      t,
      value: raw.value,
      unit: raw.unit,
      latitude: raw.latitude,
      longitude: raw.longitude,
      deviceId: raw.device_id ?? null,
      height: Number.isFinite(raw.height) ? raw.height : null,
    },
  };
}

/**
 * Check the response's source metadata against EXPECTED_SOURCE and its echoed
 * query against the request. Returns a list of problems; empty means every
 * check passed. A missing field is a problem, never assumed to match.
 */
export function sourceProblems(body, filter) {
  const problems = [];
  for (const key of ['source', 'table', 'label']) {
    if (body[key] !== EXPECTED_SOURCE[key]) {
      problems.push(`${key} is ${body[key] === undefined || body[key] === null ? 'missing' : JSON.stringify(body[key])}, expected ${JSON.stringify(EXPECTED_SOURCE[key])}`);
    }
  }
  if (!filter) return problems;
  const q = body.query;
  if (!q || typeof q !== 'object') {
    problems.push('query echo is missing');
    return problems;
  }
  const bbox = filter.bbox ?? SLICE.bbox;
  const want = { start: toApiTime(filter.start), end: toApiTime(filter.end), unit: filter.unit ?? 'cpm' };
  for (const [k, v] of Object.entries(want)) {
    if (q[k] !== v) problems.push(`query.${k} is ${JSON.stringify(q[k])}, requested ${JSON.stringify(v)}`);
  }
  const wantBbox = [bbox.minLon, bbox.minLat, bbox.maxLon, bbox.maxLat];
  if (!Array.isArray(q.bbox) || q.bbox.length !== 4 || q.bbox.some((x, i) => x !== wantBbox[i])) {
    problems.push(`query.bbox is ${JSON.stringify(q.bbox)}, requested ${JSON.stringify(wantBbox)}`);
  }
  return problems;
}

/**
 * Turn a parsed GET /measurements body into { meta, rows, rejected }.
 * Throws MeasurementsError when the body is not the documented shape, when it
 * claims a unit other than the one asked for, or (code 'source_mismatch')
 * when its source metadata is not the expected Postgres slice.
 */
export function parseMeasurementsResponse(body, requestedUnit, filter) {
  if (body === null || typeof body !== 'object' || !Array.isArray(body.measurements)) {
    throw new MeasurementsError('GET /measurements returned an unexpected body', { code: 'bad_response' });
  }
  if (body.unit !== requestedUnit) {
    throw new MeasurementsError(`asked for ${requestedUnit}, the API answered in ${String(body.unit)}`, { code: 'bad_response' });
  }
  const problems = sourceProblems(body, filter);
  if (problems.length) {
    throw new MeasurementsError(
      `the API response is not from the expected source (Postgres table public.measurements_slice, T-008 slice): ${problems.join('; ')}`,
      { code: 'source_mismatch' },
    );
  }
  const rows = [];
  const rejected = [];
  for (const raw of body.measurements) {
    const out = validateRow(raw, requestedUnit);
    if (out.row) rows.push(out.row);
    else rejected.push({ id: raw?.id ?? null, reason: out.reason });
  }
  rows.sort((a, b) => a.t - b.t || a.id - b.id);
  const count = Number.isInteger(body.count) ? body.count : null;
  // truncated is the API's own signal: it asks the database for limit + 1 rows
  // and reports whether the extra row existed. There is no pagination, so a
  // truncated response cannot be completed by asking for more pages.
  const truncated = typeof body.truncated === 'boolean' ? body.truncated : null;
  return {
    meta: {
      source: body.source ?? null,
      table: body.table ?? null,
      label: body.label ?? null,
      attribution: body.attribution ?? null,
      query: body.query ?? null,
      unit: body.unit,
      count,
      truncated,
      limit: Number.isInteger(body.query?.limit) ? body.query.limit : null,
      returned: body.measurements.length,
      responseCompleteness: responseCompleteness({ truncated, count, returned: body.measurements.length }),
    },
    rows,
    rejected,
  };
}

/**
 * Is the RESPONSE complete for the filter? Decided only from the API's
 * signals — never from the limit or from a known slice size:
 *   'complete'  truncated === false and count equals the rows returned
 *   'truncated' truncated === true (more rows match than were returned)
 *   'unknown'   the flag is missing, or count disagrees with the rows
 * This says nothing about whether the slice covers all Safecast data.
 */
export function responseCompleteness({ truncated, count, returned }) {
  if (truncated === true) return 'truncated';
  if (truncated === false && count === returned) return 'complete';
  return 'unknown';
}

/**
 * GET /measurements for one filter. Resolves to parseMeasurementsResponse's
 * shape; rejects with a MeasurementsError carrying the API's error code
 * (invalid_query, unsupported_unit, supabase_unavailable, ...) when it has one.
 */
export async function fetchMeasurements(filter, { base = API_BASE, fetchImpl = fetch, signal } = {}) {
  const url = apiUrl(measurementsRoute(filter), base);
  let response;
  try {
    response = await fetchImpl(url, { headers: { Accept: 'application/json' }, signal });
  } catch (error) {
    if (error?.name === 'AbortError') throw error;
    throw new MeasurementsError(`GET ${url} could not be reached: ${error?.message ?? error}`, { code: 'network' });
  }
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    const code = body?.code ?? `http_${response.status}`;
    const why = body?.error ?? `HTTP ${response.status}`;
    throw new MeasurementsError(`GET /measurements failed (${code}): ${why}`, { code, status: response.status });
  }
  return parseMeasurementsResponse(body, filter.unit ?? 'cpm', filter);
}
