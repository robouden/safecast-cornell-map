import { describe, expect, it } from 'vitest';
import {
  MIN_N, filterByDevice, histogram, hourlyCoverage, modeOf, niceStep, quantile,
  summarize, summarizeByDevice,
} from '../modules/insights/stats.js';
import { sliceRecords } from './sliceResponse.js';

// Real slice rows in the shape modules/lib/measurements.js produces.
const rows = sliceRecords
  .filter((r) => r.unit === 'cpm')
  .map((r) => ({ id: r.id, t: Date.parse(r.captured_at), value: r.value, unit: r.unit, deviceId: r.device_id }));

describe('quantile / modeOf / summarize', () => {
  it('quantile interpolates like R type 7', () => {
    expect(quantile([1, 2, 3, 4], 0.5)).toBe(2.5);
    expect(quantile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.95)).toBeCloseTo(9.55, 10);
    expect(quantile([], 0.5)).toBeNull();
  });
  it('mode is null when nothing repeats and lists every tie', () => {
    expect(modeOf([1, 2, 3])).toBeNull();
    expect(modeOf([4, 1, 4, 1, 2])).toEqual({ values: [1, 4], count: 2 });
  });
  it('withholds P95 below MIN_N and flags Low n', () => {
    const s = summarize([1, 2, 3]);
    expect(s.p95).toBeNull();
    expect(s.lowN).toBe(true);
    expect(summarize(Array.from({ length: MIN_N }, (_, i) => i)).p95).not.toBeNull();
  });
  it('empty input gives n 0 and no numbers', () => {
    expect(summarize([])).toMatchObject({ n: 0, mean: null, median: null });
  });
});

describe('summarizeByDevice on the real slice', () => {
  const groups = summarizeByDevice(rows);
  it('keeps every reading and never pools devices', () => {
    expect(groups.reduce((a, g) => a + g.n, 0)).toBe(556);
    expect(groups).toHaveLength(12);
  });
  it('lists the two fixed stations first, each with 272 readings', () => {
    expect(groups.slice(0, 2).map((g) => [g.key, g.n])).toEqual([['100131', 272], ['100132', 272]]);
  });
  it('matches an independent computation for device 100131', () => {
    const v = rows.filter((r) => r.deviceId === 100131).map((r) => r.value);
    const g = groups.find((x) => x.key === '100131');
    expect(g.mean).toBeCloseTo(v.reduce((a, b) => a + b, 0) / v.length, 10);
    expect(g.min).toBe(Math.min(...v));
    expect(g.max).toBe(Math.max(...v));
    expect(g.lowN).toBe(false);
  });
  it('flags the single-reading devices as Low n', () => {
    expect(groups.filter((g) => g.lowN)).toHaveLength(10);
  });
});

describe('histogram', () => {
  it('uses a 1-2-5 step and counts every value once', () => {
    expect(niceStep(18, 12)).toBe(2);
    const v = filterByDevice(rows, '100131').map((r) => r.value);
    const h = histogram(v);
    expect(h.bins.reduce((a, b) => a + b.count, 0)).toBe(v.length);
    expect(h.bins[0].lo).toBeLessThanOrEqual(Math.min(...v));
    expect(h.bins.at(-1).hi).toBeGreaterThan(Math.max(...v));
  });
  it('handles a single repeated value', () => {
    expect(histogram([5, 5, 5]).bins).toEqual([{ lo: 5, hi: 6, count: 3 }]);
  });
});

describe('hourlyCoverage', () => {
  const day0 = Date.parse('2024-01-15T00:00:00Z');
  it('has 24 hours on the slice day and data in every one of them', () => {
    const c = hourlyCoverage(rows, day0, day0 + 24 * 3600e3);
    expect(c.totalHours).toBe(24);
    expect(c.hoursWithData).toBe(24);
    expect(c.devices.reduce((a, d) => a + d.total, 0)).toBe(556);
  });
  it('ignores rows outside the window', () => {
    const c = hourlyCoverage(rows, day0, day0 + 6 * 3600e3);
    expect(c.totalHours).toBe(6);
    expect(c.devices.reduce((a, d) => a + d.total, 0)).toBe(rows.filter((r) => r.t < day0 + 6 * 3600e3).length);
  });
});
