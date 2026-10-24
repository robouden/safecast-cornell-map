// modules/insights/stats.js — pure statistics for Measurement Insights.
//
// No React, no fetch. Every function takes rows already validated by
// modules/lib/measurements.js, all in ONE unit (the API returns one unit per
// response). Nothing here converts units: cpm stays cpm.
//
// cpm depends on the detector, so values from different devices are not
// comparable and are summarised per device. A pooled summary is only offered
// when the filter holds a single device.

/** Fewer measurements than this and a group is flagged "Low n". */
export const MIN_N = 20;

/** Quantile by linear interpolation between order statistics (R type 7). */
export function quantile(sortedValues, p) {
  const n = sortedValues.length;
  if (n === 0) return null;
  const i = (n - 1) * p;
  const lo = Math.floor(i);
  const hi = Math.ceil(i);
  return sortedValues[lo] + (sortedValues[hi] - sortedValues[lo]) * (i - lo);
}

/**
 * Most frequent value. null when no value repeats (a "mode" of a set of
 * distinct readings means nothing). Ties: every tied value is returned.
 */
export function modeOf(values) {
  const counts = new Map();
  for (const v of values) counts.set(v, (counts.get(v) ?? 0) + 1);
  let best = 1;
  for (const c of counts.values()) if (c > best) best = c;
  if (best < 2) return null;
  const tied = [...counts].filter(([, c]) => c === best).map(([v]) => v).sort((a, b) => a - b);
  return { values: tied, count: best };
}

/**
 * n, mean, median, mode, P95, min, max and sample standard deviation.
 * P95 is null below MIN_N: the 95th percentile of a handful of readings is
 * one of those readings, not a typical upper value.
 */
export function summarize(values) {
  const n = values.length;
  if (n === 0) return { n: 0, mean: null, median: null, mode: null, p95: null, min: null, max: null, sd: null, lowN: true };
  const s = [...values].sort((a, b) => a - b);
  const mean = s.reduce((a, b) => a + b, 0) / n;
  const sd = n > 1 ? Math.sqrt(s.reduce((a, v) => a + (v - mean) ** 2, 0) / (n - 1)) : null;
  return {
    n,
    mean,
    median: quantile(s, 0.5),
    mode: modeOf(s),
    p95: n >= MIN_N ? quantile(s, 0.95) : null,
    min: s[0],
    max: s[n - 1],
    sd,
    lowN: n < MIN_N,
  };
}

/** Device key for grouping; readings without a device id stay their own group. */
export const deviceKey = (row) => (row.deviceId === null ? 'none' : String(row.deviceId));
export const deviceLabel = (key) => (key === 'none' ? 'No device id' : `Device ${key}`);

/** Per-device summaries, most measurements first, then by device id. */
export function summarizeByDevice(rows) {
  const groups = new Map();
  for (const r of rows) {
    const k = deviceKey(r);
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(r);
  }
  return [...groups].map(([key, rs]) => ({
    key,
    label: deviceLabel(key),
    first: rs.reduce((a, r) => (r.t < a ? r.t : a), Infinity),
    last: rs.reduce((a, r) => (r.t > a ? r.t : a), -Infinity),
    ...summarize(rs.map((r) => r.value)),
  })).sort((a, b) => b.n - a.n || a.key.localeCompare(b.key, 'en', { numeric: true }));
}

/** Keep the rows of one device, or all rows when deviceKey is 'all'. */
export function filterByDevice(rows, key) {
  return key === 'all' ? rows : rows.filter((r) => deviceKey(r) === key);
}

/** "Nice" bin width (1, 2 or 5 x 10^k) giving about `target` bins. */
export function niceStep(span, target = 12) {
  if (!(span > 0)) return 1;
  const raw = span / target;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw);
  return Math.max(step, Number.EPSILON);
}

/**
 * Histogram of values: bins [lo, hi) except the last, which includes its
 * upper edge. Returns { step, bins: [{ lo, hi, count }] }.
 */
export function histogram(values, target = 12) {
  if (values.length === 0) return { step: null, bins: [] };
  const min = Math.min(...values);
  const max = Math.max(...values);
  const step = niceStep(max - min, target);
  const start = Math.floor(min / step) * step;
  const nBins = Math.max(1, Math.floor((max - start) / step) + 1);
  const bins = Array.from({ length: nBins }, (_, i) => ({ lo: start + i * step, hi: start + (i + 1) * step, count: 0 }));
  for (const v of values) {
    const i = Math.min(nBins - 1, Math.floor((v - start) / step));
    bins[i].count += 1;
  }
  return { step, bins };
}

/**
 * Measurements per device per UTC hour inside [startMs, endMs).
 * Returns { hours: [ms...], devices: [{ key, label, counts: [n...] }], hoursWithData, totalHours }.
 * hoursWithData counts hours with at least one measurement from ANY device.
 */
export function hourlyCoverage(rows, startMs, endMs) {
  const HOUR = 3600e3;
  const first = Math.floor(startMs / HOUR) * HOUR;
  const totalHours = Math.max(0, Math.ceil((endMs - first) / HOUR));
  const hours = Array.from({ length: totalHours }, (_, i) => first + i * HOUR);
  const byDevice = new Map();
  const any = new Array(totalHours).fill(0);
  for (const r of rows) {
    if (r.t < startMs || r.t >= endMs) continue;
    const i = Math.floor((r.t - first) / HOUR);
    const k = deviceKey(r);
    if (!byDevice.has(k)) byDevice.set(k, new Array(totalHours).fill(0));
    byDevice.get(k)[i] += 1;
    any[i] += 1;
  }
  const devices = [...byDevice]
    .map(([key, counts]) => ({ key, label: deviceLabel(key), counts, total: counts.reduce((a, b) => a + b, 0) }))
    .sort((a, b) => b.total - a.total || a.key.localeCompare(b.key, 'en', { numeric: true }));
  return { hours, devices, hoursWithData: any.filter((c) => c > 0).length, totalHours };
}

/** Format a value in its own unit; cpm readings are integers upstream. */
export function formatValue(v, digits = 1) {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—';
  return Number.isInteger(v) ? v.toLocaleString('en-US') : v.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits });
}

/** "2024-01-15 06:00 UTC" */
export function formatUtc(ms) {
  if (!Number.isFinite(ms)) return '—';
  return `${new Date(ms).toISOString().slice(0, 16).replace('T', ' ')} UTC`;
}
