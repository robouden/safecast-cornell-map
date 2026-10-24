// tests/sliceResponse.js — a GET /measurements body built from the COMMITTED
// real slice (data/slices/fukushima-10km-2024-01-15/raw/page-001.json), the
// same rows the T-008 load inserts. Not fake data, but a test stand-in for
// the API: it applies the database function's filter (bbox, [start, end),
// unit) and output fields so tests can check numbers against real readings.
// Test-only; the app never reads this file.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { EXPECTED_SOURCE } from '../modules/lib/measurements.js';

// vitest runs from app/ (npm test); jsdom makes import.meta.url non-file.
const RAW = resolve(process.cwd(), '../data/slices/fukushima-10km-2024-01-15/raw/page-001.json');

export const sliceRecords = JSON.parse(readFileSync(RAW, 'utf8'));

export function sliceResponse({ start, end, unit = 'cpm', limit = 5000, bbox }) {
  const t0 = Date.parse(start), t1 = Date.parse(end);
  const rows = sliceRecords
    .filter((r) => r.unit === unit)
    .filter((r) => !bbox || (r.latitude >= bbox.minLat && r.latitude <= bbox.maxLat && r.longitude >= bbox.minLon && r.longitude <= bbox.maxLon))
    .filter((r) => { const t = Date.parse(r.captured_at); return t >= t0 && t < t1; })
    .sort((a, b) => Date.parse(a.captured_at) - Date.parse(b.captured_at) || a.id - b.id);
  const page = rows.slice(0, limit);
  return {
    // Source metadata exactly as api/R/measurements.R sends it for the DB source.
    source: EXPECTED_SOURCE.source,
    table: EXPECTED_SOURCE.table,
    label: EXPECTED_SOURCE.label,
    query: { bbox: bbox ? [bbox.minLon, bbox.minLat, bbox.maxLon, bbox.maxLat] : null, start, end, end_exclusive: true, unit, limit },
    unit,
    count: page.length,
    truncated: rows.length > limit,
    measurements: page.map((r) => ({
      id: r.id,
      captured_at: new Date(r.captured_at).toISOString().replace(/\.\d{3}Z$/, 'Z'),
      latitude: r.latitude, longitude: r.longitude, value: r.value, unit: r.unit,
      device_id: r.device_id, height: r.height,
    })),
    attribution: 'Data: Safecast (CC0 1.0), https://safecast.org',
  };
}

/** A fetch stand-in answering like the API, from the real slice. */
export function sliceFetch({ status, body } = {}) {
  const calls = [];
  const impl = async (url) => {
    calls.push(url);
    if (status) return { ok: false, status, json: async () => body };
    const q = new URL(url, 'http://local').searchParams;
    const bbox = { minLat: +q.get('min_lat'), maxLat: +q.get('max_lat'), minLon: +q.get('min_lon'), maxLon: +q.get('max_lon') };
    return { ok: true, status: 200, json: async () => sliceResponse({ start: q.get('start'), end: q.get('end'), unit: q.get('unit'), limit: +q.get('limit'), bbox }) };
  };
  impl.calls = calls;
  return impl;
}
