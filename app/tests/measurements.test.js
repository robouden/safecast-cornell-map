import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  EXPECTED_SOURCE, MAX_LIMIT, MeasurementsError, SLICE, circleBbox, fetchMeasurements,
  measurementsRoute, parseMeasurementsResponse, responseCompleteness, sourceProblems, validateRow,
} from '../modules/lib/measurements.js';
import { sliceFetch, sliceRecords, sliceResponse } from './sliceResponse.js';

const DAY = { start: SLICE.dayStart, end: SLICE.dayEnd, unit: 'cpm' };

describe('SLICE bbox', () => {
  it('contains every committed slice record and stays inside the API 5-degree cap', () => {
    const b = SLICE.bbox;
    for (const r of sliceRecords) {
      expect(r.latitude).toBeGreaterThanOrEqual(b.minLat);
      expect(r.latitude).toBeLessThanOrEqual(b.maxLat);
      expect(r.longitude).toBeGreaterThanOrEqual(b.minLon);
      expect(r.longitude).toBeLessThanOrEqual(b.maxLon);
    }
    expect(b.maxLat - b.minLat).toBeLessThan(5);
    expect(b.maxLon - b.minLon).toBeLessThan(5);
  });
  it('is the box around a 10 km circle (about 0.09 deg latitude each way)', () => {
    const b = circleBbox(37.42, 141.03, 10);
    expect(b.minLat).toBeCloseTo(37.3301, 3);
    expect(b.maxLon).toBeCloseTo(141.1431, 3);
  });
});

describe('measurementsRoute', () => {
  it('sends exactly the formats the API accepts', () => {
    const q = new URLSearchParams(measurementsRoute({ ...DAY, start: '2024-01-15T06:00:00.000Z' }).split('?')[1]);
    expect(q.get('start')).toBe('2024-01-15T06:00:00Z');
    expect(q.get('end')).toBe('2024-01-16T00:00:00Z');
    expect(q.get('unit')).toBe('cpm');
    expect(q.get('limit')).toBe(String(MAX_LIMIT));
    expect(q.get('min_lat')).toBe(String(SLICE.bbox.minLat));
  });
});

describe('validateRow', () => {
  // FAKE DATA: malformed rows, to prove they are rejected rather than repaired.
  const ok = { id: 1, captured_at: '2024-01-15T00:00:29Z', latitude: 37.4, longitude: 141, value: 50, unit: 'cpm', device_id: 100131, height: null };
  it('accepts a well-formed row and keeps a null device id as null', () => {
    expect(validateRow({ ...ok, device_id: null }, 'cpm').row.deviceId).toBeNull();
  });
  it.each([
    [{ ...ok, value: null }, 'value'],
    [{ ...ok, value: '50' }, 'value'],
    [{ ...ok, unit: 'usv' }, 'unit'],
    [{ ...ok, captured_at: '2024-01-15 00:00:29' }, 'captured_at'],
    [{ ...ok, id: 1.5 }, 'id'],
    [{ ...ok, latitude: null }, 'coordinates'],
  ])('rejects %j', (row, why) => {
    expect(validateRow(row, 'cpm').reason).toMatch(why);
  });
});

describe('parseMeasurementsResponse', () => {
  it('refuses a body in a different unit than requested', () => {
    expect(() => parseMeasurementsResponse({ unit: 'usv', measurements: [] }, 'cpm')).toThrow(MeasurementsError);
  });
  it('refuses a body without a measurements array', () => {
    expect(() => parseMeasurementsResponse({ unit: 'cpm' }, 'cpm')).toThrow(/unexpected body/);
  });
  it('carries the truncated flag through', () => {
    const out = parseMeasurementsResponse({ ...EXPECTED_SOURCE, unit: 'cpm', count: 0, truncated: true, query: { limit: 5 }, measurements: [] }, 'cpm');
    expect(out.meta.truncated).toBe(true);
    expect(out.meta.limit).toBe(5);
  });
  it.each([
    [{ truncated: false, count: 2, returned: 2 }, 'complete'],
    [{ truncated: true, count: 2, returned: 2 }, 'truncated'],
    [{ truncated: null, count: 2, returned: 2 }, 'unknown'],
    [{ truncated: false, count: 3, returned: 2 }, 'unknown'],
    [{ truncated: false, count: null, returned: 2 }, 'unknown'],
  ])('responseCompleteness(%j) is %s — from API signals only, never from the limit', (m, want) => {
    expect(responseCompleteness(m)).toBe(want);
  });
  it('a response with fewer rows than the limit but no truncated flag is not "complete"', () => {
    const out = parseMeasurementsResponse({ ...EXPECTED_SOURCE, unit: 'cpm', count: 0, query: { limit: 5000 }, measurements: [] }, 'cpm');
    expect(out.meta.responseCompleteness).toBe('unknown');
  });
});

describe('fetchMeasurements', () => {
  it('returns the 556 real cpm readings of the slice day, none rejected, not truncated', async () => {
    const out = await fetchMeasurements(DAY, { fetchImpl: sliceFetch(), base: '/safecast-dev-api' });
    expect(out.rows).toHaveLength(556);
    expect(out.rejected).toHaveLength(0);
    expect(out.meta.truncated).toBe(false);
    expect(out.meta.responseCompleteness).toBe('complete');
    expect(out.rows.every((r) => r.unit === 'cpm')).toBe(true);
  });
  it('calls the API path-relatively', async () => {
    const f = sliceFetch();
    await fetchMeasurements(DAY, { fetchImpl: f, base: '/safecast-dev-api' });
    expect(f.calls[0]).toMatch(/^\/safecast-dev-api\/measurements\?/);
  });
  it('reports the API error code, with no fallback data', async () => {
    const f = sliceFetch({ status: 503, body: { code: 'supabase_unavailable', error: 'Supabase is not configured' } });
    await expect(fetchMeasurements(DAY, { fetchImpl: f })).rejects.toMatchObject({ code: 'supabase_unavailable', status: 503 });
  });
  it('turns a network failure into code "network"', async () => {
    const f = async () => { throw new TypeError('Failed to fetch'); };
    await expect(fetchMeasurements(DAY, { fetchImpl: f })).rejects.toMatchObject({ code: 'network' });
  });
  it('a 200 whose body is not JSON is an error, not an empty result', async () => {
    const f = async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError('html'); } });
    await expect(fetchMeasurements(DAY, { fetchImpl: f })).rejects.toMatchObject({ code: 'bad_response' });
  });
});

describe('source guard (Postgres slice only)', () => {
  const body = () => sliceResponse({ ...DAY, bbox: SLICE.bbox });

  it('EXPECTED_SOURCE.label is exactly measurements_label in api/R/measurements.R', () => {
    const r = readFileSync(resolve(process.cwd(), '../api/R/measurements.R'), 'utf8');
    const block = r.match(/measurements_label <- paste\(([\s\S]*?)\n\)/)[1];
    const parts = [...block.matchAll(/"([^"]*)"/g)].map((m) => m[1]);
    expect(parts.join(' ')).toBe(EXPECTED_SOURCE.label);
  });
  it('accepts the expected source with a matching query echo', () => {
    expect(sourceProblems(body(), DAY)).toEqual([]);
  });
  // FAKE DATA below: altered metadata on a real-row body, to prove each mismatch is refused.
  it('refuses the Supabase Storage source (as the API labels it)', () => {
    const b = { ...body(), source: 'supabase_storage', table: null, label: 'storage label' };
    expect(() => parseMeasurementsResponse(b, 'cpm', DAY)).toThrow(expect.objectContaining({ code: 'source_mismatch' }));
  });
  it.each(['source', 'table', 'label'])('refuses a response with %s missing', (key) => {
    const b = body(); delete b[key];
    expect(sourceProblems(b, DAY).join()).toMatch(`${key} is missing`);
  });
  it('refuses a response whose echoed window or unit differs from the request', () => {
    const b = body(); b.query = { ...b.query, start: '2024-01-14T00:00:00Z' };
    expect(sourceProblems(b, DAY).join()).toMatch('query.start');
    const c = body(); c.query = { ...c.query, bbox: [0, 0, 1, 1] };
    expect(sourceProblems(c, DAY).join()).toMatch('query.bbox');
  });
  it('fetchMeasurements rejects a mismatched source with code source_mismatch and no rows', async () => {
    const f = async () => ({ ok: true, status: 200, json: async () => ({ ...body(), table: 'public.someone_elses_table' }) });
    await expect(fetchMeasurements(DAY, { fetchImpl: f })).rejects.toMatchObject({ code: 'source_mismatch' });
  });
});
