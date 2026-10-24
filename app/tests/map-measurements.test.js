import { describe, expect, it } from 'vitest';
import { loadMapSlice } from '../modules/lib/mapMeasurements.js';
import { SLICE } from '../modules/lib/measurements.js';
import { sliceFetch, sliceResponse, sliceRecords } from './sliceResponse.js';

const response = () => sliceResponse({ start: SLICE.dayStart, end: SLICE.dayEnd, unit: 'cpm', limit: 5000, bbox: SLICE.bbox });
const fetchBody = body => async () => ({ ok: true, json: async () => body });
describe('map slice integration', () => {
  it('preserves every real CPM record, coordinate, time and value', async () => {
    const fetchImpl = sliceFetch();
    const data = await loadMapSlice({ fetchImpl });
    const originals = sliceRecords.filter(r => r.unit === 'cpm');
    expect(data.rows).toHaveLength(556);
    const byId = new Map(originals.map(r => [r.id, r]));
    for (const row of data.rows) {
      const raw = byId.get(row.id);
      expect([row.lat, row.lon, row.cpm, row.t.getTime()]).toEqual([raw.latitude, raw.longitude, raw.value, Date.parse(raw.captured_at)]);
    }
    expect(data.note).toContain('not truncated');
    expect(fetchImpl.calls).toHaveLength(1);
    expect(fetchImpl.calls[0]).toContain('/measurements?');
    expect(fetchImpl.calls[0]).toContain('unit=cpm');
  });
  it('rejects a different data source and never substitutes sample rows', async () => {
    const body = response(); body.source = 'supabase_storage';
    await expect(loadMapSlice({ fetchImpl: fetchBody(body) })).rejects.toMatchObject({ code: 'source_mismatch' });
    await expect(loadMapSlice({ fetchImpl: sliceFetch({ status: 503, body: { code: 'supabase_unavailable' } }) })).rejects.toMatchObject({ code: 'supabase_unavailable' });
  });
  it('distinguishes empty, partial and unknown responses', async () => {
    const empty = response(); empty.measurements = []; empty.count = 0;
    expect((await loadMapSlice({ fetchImpl: fetchBody(empty) })).rows).toEqual([]);
    const partial = response(); partial.truncated = true;
    expect((await loadMapSlice({ fetchImpl: fetchBody(partial) })).note).toContain('Partial response');
    delete partial.truncated;
    expect((await loadMapSlice({ fetchImpl: fetchBody(partial) })).note).toContain('completeness unknown');
  });
  it('excludes invalid coordinates and out-of-window rows with an explicit count', async () => {
    const body = response(); body.measurements[0].latitude = 91;
    body.measurements[1].captured_at = '2025-01-15T01:00:00Z';
    const data = await loadMapSlice({ fetchImpl: fetchBody(body) });
    expect(data.rows).toHaveLength(554);
    expect(data.note).toContain('2 invalid or out-of-scope rows excluded');
  });
});
