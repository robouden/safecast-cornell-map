// Same source validation and API contract as Insights; never use saved samples.
import { fetchMeasurements, SLICE } from './measurements.js';

export async function loadMapSlice(options = {}) {
  const data = await fetchMeasurements({ start: SLICE.dayStart, end: SLICE.dayEnd, unit: 'cpm' }, options);
  const rows = [], rejected = [...data.rejected];
  for (const r of data.rows) {
    if (r.latitude < SLICE.bbox.minLat || r.latitude > SLICE.bbox.maxLat ||
        r.longitude < SLICE.bbox.minLon || r.longitude > SLICE.bbox.maxLon ||
        r.t < Date.parse(SLICE.dayStart) || r.t >= Date.parse(SLICE.dayEnd)) {
      rejected.push({ reason: 'measurement outside requested slice' });
      continue;
    }
    rows.push({ id: r.id, lat: r.latitude, lon: r.longitude, cpm: r.value,
      t: new Date(r.t), dev: r.deviceId == null ? null : String(r.deviceId),
      height: r.height, loc: null, track: null, uploader: null, region: 'Fukushima slice' });
  }
  const completeness = data.meta.responseCompleteness;
  const note = completeness === 'complete' ? 'API response not truncated.'
    : completeness === 'truncated' ? 'Partial response: API limit reached.' : 'Response completeness unknown.';
  return { rows, meta: data.meta, note: `${note} ${rejected.length} invalid or out-of-scope rows excluded. Historical slice; not a live feed.` };
}
