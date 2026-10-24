import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { cellToBoundary, cellToLatLng, cellToParent, getResolution, latLngToCell } from 'h3-js';
import { describe, expect, it, vi } from 'vitest';
import {
  DIVERGING_RAMP, JAPAN_BBOX, JAPAN_POLYGON, RES2_PARENT, TILES_BASE, TilesError, availableRes,
  cellPolygon, clampRes, createTileCache, defaultWindow, divergingScale, fetchNationalTiles,
  fetchParents, fetchPointer, histogram, inJapan, japanCells, nationalReference, normaliseUnit,
  parentRes, parentsInView, pointInPolygon, quantileBreaks, recordsInView, resForZoom, tilePath,
  urlFor, windowLabel, windowOptions, windowYear,
} from '../modules/lib/tiles.js';

const load = (name) => JSON.parse(readFileSync(resolve(__dirname, 'fixtures', name), 'utf8'));
const tokyo = load('tile-822f5ffffffffff.json');
const pointer = load('current.json');

const TOKYO_BBOX = [139.5, 35.5, 140.0, 35.9]; // [west, south, east, north]
const WORLD = [-180, -90, 180, 90];
const jsonResponse = (body, status = 200) => ({ ok: status >= 200 && status < 300, status, json: async () => body });

describe('fixtures', () => {
  it('the Tokyo res-6 tile is the real object, with the CC0 credit and build id', () => {
    expect(tokyo.schema).toBe('tiles/h3/v1');
    expect(tokyo.res).toBe(6);
    expect(tokyo.parent).toBe('822f5ffffffffff');
    expect(tokyo.credit).toBe('Safecast (CC0)');
    expect(tokyo.credit_url).toBe('https://safecast.org');
    expect(tokyo.run_id).toBe('20261023T174011Z');
    expect(tokyo.records).toHaveLength(1402);
  });
  it('the pointer matches the build', () => {
    expect(pointer.current_build).toBe(tokyo.run_id);
    expect(pointer.resolutions).toEqual([2, 4, 6, 8]);
    expect(pointer.total_objects).toBe(33457);
  });
});

describe('resForZoom and parentRes', () => {
  it('follows the zoom ladder 0-4 r2, 5-7 r4, 8-10 r6, 11+ r8', () => {
    const table = [[0, 2], [4, 2], [4.9, 2], [5, 4], [7.9, 4], [8, 6], [10.9, 6], [11, 8], [18, 8]];
    for (const [z, r] of table) expect(resForZoom(z), `zoom ${z}`).toBe(r);
    expect(resForZoom(NaN)).toBe(2);
  });
  it('parent resolution is res - 4', () => {
    expect([4, 6, 8].map(parentRes)).toEqual([0, 2, 4]);
  });
});

describe('tilePath and urlFor', () => {
  it('matches the real layout, relative to TILES_BASE', () => {
    expect(tilePath('20261023T174011Z', 6, 'all', '822f5ffffffffff'))
      .toBe('b20261023T174011Z/r6/all/822f5ffffffffff.json');
    expect(tilePath('b20261023T174011Z', 8, 'all', '842f5a3ffffffff'))
      .toBe('b20261023T174011Z/r8/all/842f5a3ffffffff.json');
  });
  it('res 2 is the single all-cells object whatever parent is passed', () => {
    expect(tilePath('20261023T174011Z', 2, 'all')).toBe('b20261023T174011Z/r2/all/all-cells.json');
    expect(tilePath('20261023T174011Z', 2, 'all', 'x')).toBe('b20261023T174011Z/r2/all/all-cells.json');
  });
  it('needs a parent below res 2', () => {
    expect(() => tilePath('20261023T174011Z', 6, 'all')).toThrow(TilesError);
  });
  it('urlFor accepts relative paths and full bucket paths', () => {
    const rel = 'b20261023T174011Z/r2/all/all-cells.json';
    expect(urlFor(rel)).toBe(TILES_BASE + rel);
    expect(urlFor(`tiles/h3/v1/${rel}`)).toBe(TILES_BASE + rel);
    expect(urlFor(rel, 'http://x.test/t')).toBe(`http://x.test/t/${rel}`);
  });
  it('TILES_BASE is the public bucket with no key', () => {
    expect(TILES_BASE).toBe('https://xnbyvefosvgdnvuxmhir.supabase.co/storage/v1/object/public/safecast-tiles/tiles/h3/v1/');
  });
});

describe('fetchPointer and fetchParents', () => {
  it('GETs current.json under an overridable base', async () => {
    const f = vi.fn(async () => jsonResponse(pointer));
    const got = await fetchPointer({ base: 'http://x.test/t/', fetch: f });
    expect(got).toEqual(pointer);
    expect(f.mock.calls[0][0]).toBe('http://x.test/t/current.json');
  });
  it('rejects a non-OK answer and a pointer with missing fields', async () => {
    await expect(fetchPointer({ fetch: async () => jsonResponse({}, 500) })).rejects.toMatchObject({ name: 'TilesError', status: 500 });
    await expect(fetchPointer({ fetch: async () => jsonResponse({ current_build: 'x' }) })).rejects.toThrow(/missing/);
  });
  it('turns parents.json into a Set per resolution, reading the pointer path', async () => {
    const f = vi.fn(async () => jsonResponse({ 2: ['all-cells'], 4: ['8029fffffffffff'], 6: ['822f5ffffffffff', '822f57fffffffff'] }));
    const parents = await fetchParents(pointer, { fetch: f });
    expect(f.mock.calls[0][0]).toBe(`${TILES_BASE}b20261023T174011Z/parents.json`);
    expect(parents[6]).toEqual(new Set(['822f5ffffffffff', '822f57fffffffff']));
    expect(parents[4].has('8029fffffffffff')).toBe(true);
    expect(parents[8]).toEqual(new Set());
  });
  it('reads the served shape, keyed by window then resolution', async () => {
    const body = { schema: 'tiles/h3/v1/parents', build: '20261023T174011Z', parents: { all: { 2: ['all-cells'], 6: ['822f5ffffffffff'] } } };
    const parents = await fetchParents(pointer, { fetch: async () => jsonResponse(body) });
    expect(parents[2]).toEqual(new Set(['all-cells']));
    expect(parents[6]).toEqual(new Set(['822f5ffffffffff']));
    expect(parents[8]).toEqual(new Set());
    const none = await fetchParents(pointer, { window: '2024', fetch: async () => jsonResponse(body) });
    expect(none[6]).toEqual(new Set());
  });
  it('rejects a non-OK parents.json', async () => {
    await expect(fetchParents(pointer, { fetch: async () => jsonResponse({}, 404) })).rejects.toBeInstanceOf(TilesError);
  });
});

describe('parentsInView', () => {
  it('a Tokyo bbox at zoom 9 selects parent 822f5ffffffffff only', () => {
    expect(resForZoom(9)).toBe(6);
    expect(parentsInView(TOKYO_BBOX, 6)).toEqual(['822f5ffffffffff']);
    expect(parentsInView(TOKYO_BBOX, 6, new Set(['822f5ffffffffff', '820017fffffffff']))).toEqual(['822f5ffffffffff']);
  });
  it('filters to the parents that have an object', () => {
    expect(parentsInView(TOKYO_BBOX, 6, new Set(['820017fffffffff']))).toEqual([]);
  });
  it('res 2 is always the single all-cells object', () => {
    expect(parentsInView(TOKYO_BBOX, 2)).toEqual([RES2_PARENT]);
    expect(parentsInView(WORLD, 2, new Set())).toEqual([RES2_PARENT]);
  });
  it('a view smaller than one parent still finds it (polygonToCells alone returns none)', () => {
    expect(parentsInView([139.70, 35.68, 139.71, 35.69], 8)).toHaveLength(1);
  });
  it('finds a parent that overlaps the view without its centre inside', () => {
    // Res-0 cells are ~1000 km wide; a 0.5 degree box sits inside one of them, far from its centre.
    expect(parentsInView(TOKYO_BBOX, 4)).toEqual([latLngToCell(35.7, 139.75, 0)]);
  });
  it('a box straddling a res-2 border returns both sides', () => {
    const wide = parentsInView([135, 33, 142, 38], 6);
    expect(wide).toContain(latLngToCell(35.7, 139.75, 2));
    expect(wide.length).toBeGreaterThan(1);
  });
  it('splits at the antimeridian', () => {
    const out = parentsInView([178, -19, -178, -16], 6); // west > east: crosses 180
    expect(out).toContain(latLngToCell(-17.5, 179, 2));
    expect(out).toContain(latLngToCell(-17.5, -179, 2));
  });
  it('handles a whole-world view without throwing', () => {
    expect(parentsInView(WORLD, 4).length).toBeGreaterThan(50);
  });
});

describe('recordsInView', () => {
  it('returns the 1,402 Tokyo records for a world bbox', () => {
    expect(recordsInView(tokyo, WORLD)).toHaveLength(1402);
    expect(recordsInView([tokyo], WORLD)).toHaveLength(1402);
  });
  it('filters by unit', () => {
    const cpm = recordsInView(tokyo, WORLD, 'cpm');
    const usv = recordsInView(tokyo, WORLD, 'usv');
    expect(cpm.length + usv.length).toBe(1402);
    expect(cpm.every((r) => r.unit === 'cpm')).toBe(true);
    expect(usv.every((r) => r.unit === 'usv')).toBe(true);
  });
  it('keeps only cells whose centre is inside the bbox', () => {
    const inside = recordsInView(tokyo, TOKYO_BBOX);
    expect(inside.length).toBeGreaterThan(0);
    expect(inside.length).toBeLessThan(1402);
    expect(recordsInView(tokyo, [0, 0, 1, 1])).toEqual([]);
  });
  it('cell 862f5a32fffffff has cpm n 521,274 and p50 33', () => {
    const rec = recordsInView(tokyo, TOKYO_BBOX, 'cpm').find((r) => r.h3 === '862f5a32fffffff');
    expect(rec.n).toBe(521274);
    expect(rec.p50).toBe(33);
  });
  it('handles a view that crosses the antimeridian', () => {
    const rec = { h3: latLngToCell(-17.5, 179.9, 6), unit: 'cpm', n: 1 };
    expect(recordsInView({ records: [rec] }, [178, -19, -178, -16])).toEqual([rec]);
    expect(recordsInView({ records: [rec] }, [-178, -19, -170, -16])).toEqual([]);
  });
  it('tolerates a missing tile', () => {
    expect(recordsInView([undefined, { records: [] }], TOKYO_BBOX)).toEqual([]);
  });
});

describe('quantileBreaks', () => {
  it('returns the k-1 interior cut points of a known array', () => {
    const v = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
    expect(quantileBreaks(v, 4)).toEqual([3.5, 6, 8.5]);
    expect(quantileBreaks(v, 2)).toEqual([6]);
    expect(quantileBreaks([...v].reverse(), 4)).toEqual([3.5, 6, 8.5]);
  });
  it('ignores non-finite values and handles degenerate input', () => {
    expect(quantileBreaks([1, NaN, Infinity, 3, 5], 2)).toEqual([3]);
    expect(quantileBreaks([], 4)).toEqual([]);
    expect(quantileBreaks([1, 2], 1)).toEqual([]);
  });
});

describe('histogram', () => {
  const p50 = tokyo.records.filter((r) => r.unit === 'cpm').map((r) => r.p50);
  it('log bins: counts sum to the number of finite positive values', () => {
    const positive = p50.filter((x) => x > 0);
    const bins = histogram(p50, { log: true, bins: 12 });
    expect(bins).toHaveLength(12);
    expect(bins.reduce((s, b) => s + b.count, 0)).toBe(positive.length);
    for (let i = 1; i < bins.length; i += 1) expect(bins[i].x0).toBeCloseTo(bins[i - 1].x1, 9);
    expect(bins[0].x0).toBe(Math.min(...positive));
    expect(bins[11].x1).toBe(Math.max(...positive));
  });
  it('log bins drop zeros, negatives, NaN and Infinity (they have no place on a log axis)', () => {
    const bins = histogram([0, -3, NaN, Infinity, 1, 10, 100, 1000], { log: true, bins: 3 });
    expect(bins.reduce((s, b) => s + b.count, 0)).toBe(4);
    expect(bins.map((b) => b.count)).toEqual([1, 1, 2]); // 1 | 10 | 100 and 1000 (last bin closed)
  });
  it('is equal-width in log10', () => {
    const bins = histogram([1, 10, 100, 1000], { log: true, bins: 3 });
    expect(bins[0].x1).toBeCloseTo(10, 6);
    expect(bins[1].x1).toBeCloseTo(100, 6);
  });
  it('linear bins count every finite value, including zeros', () => {
    const bins = histogram([0, 0, 5, 10], { log: false, bins: 2 });
    expect(bins.map((b) => b.count)).toEqual([2, 2]);
    expect(bins[0].x0).toBe(0);
    expect(bins[1].x1).toBe(10);
  });
  it('all-equal values land in one bin; empty input gives []', () => {
    const bins = histogram([7, 7, 7], { log: true, bins: 4 });
    expect(bins.reduce((s, b) => s + b.count, 0)).toBe(3);
    expect(histogram([], { log: true })).toEqual([]);
    expect(histogram([0, -1], { log: true })).toEqual([]);
  });
  it('defaults to 12 log bins', () => {
    expect(histogram([1, 2, 3, 4])).toHaveLength(12);
  });
});

describe('cellPolygon', () => {
  const jump = (ring) => Math.max(...ring.slice(1).map((p, i) => Math.abs(p[0] - ring[i][0])));
  it('is a closed GeoJSON ring of [lng, lat] for an ordinary cell', () => {
    const coords = cellPolygon('862f5a32fffffff');
    expect(coords).toHaveLength(1);
    const [ring] = coords;
    expect(ring).toHaveLength(7);
    expect(ring[0]).toEqual(ring[6]);
    expect(ring[0][0]).toBeGreaterThan(139);
    expect(ring[0][1]).toBeGreaterThan(35);
  });
  it('a cell crossing 180 gets continuous longitudes (no jump above 180)', () => {
    const cell = latLngToCell(-17.5, 180, 4);
    const raw = cellToBoundary(cell, true);
    const rawJump = Math.max(...raw.slice(1).map((p, i) => Math.abs(p[0] - raw[i][0])));
    expect(rawJump).toBeGreaterThan(180); // the h3 output really does wrap
    const [ring] = cellPolygon(cell);
    expect(jump(ring)).toBeLessThan(180);
    expect(ring[0]).toEqual(ring[ring.length - 1]);
  });
  it('also fixes a crossing seen from the west side', () => {
    const [ring] = cellPolygon(latLngToCell(-17.5, -180, 4));
    expect(jump(ring)).toBeLessThan(180);
  });
});

describe('createTileCache', () => {
  const tileFor = (p) => ({ schema: 'tiles/h3/v1', parent: p, records: [{ h3: 'x' }] });
  it('fetches once for concurrent callers and serves the next from memory', async () => {
    const f = vi.fn(async (url) => jsonResponse(tileFor(url)));
    const cache = createTileCache({ fetch: f, base: 'http://x.test/t/' });
    const [a, b] = await Promise.all([cache.get('b1/r6/all/a.json'), cache.get('b1/r6/all/a.json')]);
    expect(a).toBe(b);
    await cache.get('b1/r6/all/a.json');
    expect(f).toHaveBeenCalledTimes(1);
    expect(f.mock.calls[0][0]).toBe('http://x.test/t/b1/r6/all/a.json');
  });
  it('evicts the least recently used path beyond max', async () => {
    const f = vi.fn(async (url) => jsonResponse(tileFor(url)));
    const cache = createTileCache({ fetch: f, max: 2 });
    await cache.get('a');
    await cache.get('b');
    await cache.get('a'); // touch a; b is now oldest
    await cache.get('c');
    expect(cache.has('a')).toBe(true);
    expect(cache.has('b')).toBe(false);
    expect(cache.has('c')).toBe(true);
    expect(cache.size).toBe(2);
    cache.clear();
    expect(cache.size).toBe(0);
  });
  it('an aborted signal rejects with AbortError and does not poison the cache', async () => {
    let calls = 0;
    const f = vi.fn((url, { signal }) => new Promise((res, rej) => {
      calls += 1;
      if (calls === 1) {
        signal.addEventListener('abort', () => rej(new DOMException('aborted', 'AbortError')));
      } else {
        res(jsonResponse(tileFor(url)));
      }
    }));
    const cache = createTileCache({ fetch: f });
    const ctl = new AbortController();
    const pending = cache.get('p', ctl.signal);
    ctl.abort();
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' });
    expect(cache.has('p')).toBe(false);
    const tile = await cache.get('p'); // retried, not stuck on the aborted request
    expect(tile.records).toHaveLength(1);
    expect(calls).toBe(2);
  });
  it('rejects at once when the signal is already aborted, without fetching', async () => {
    const f = vi.fn();
    const cache = createTileCache({ fetch: f });
    const ctl = new AbortController();
    ctl.abort();
    await expect(cache.get('p', ctl.signal)).rejects.toMatchObject({ name: 'AbortError' });
    expect(f).not.toHaveBeenCalled();
  });
  it('one caller aborting leaves the shared request alive for the other', async () => {
    let release;
    const f = vi.fn((url, { signal }) => new Promise((res, rej) => {
      release = () => res(jsonResponse(tileFor(url)));
      signal.addEventListener('abort', () => rej(new DOMException('aborted', 'AbortError')));
    }));
    const cache = createTileCache({ fetch: f });
    const ctl = new AbortController();
    const first = cache.get('p', ctl.signal);
    const second = cache.get('p');
    ctl.abort();
    await expect(first).rejects.toMatchObject({ name: 'AbortError' });
    release();
    expect((await second).records).toHaveLength(1);
    expect(f).toHaveBeenCalledTimes(1);
  });
  it('a missing object (HTTP 400 or 404) resolves to an empty tile, not an error', async () => {
    for (const status of [400, 404]) {
      const cache = createTileCache({ fetch: async () => jsonResponse({}, status) });
      const tile = await cache.get('b1/r6/all/822f5ffffffffff.json');
      expect(tile).toMatchObject({ empty: true, records: [], res: 6, window: 'all', parent: '822f5ffffffffff' });
    }
  });
  it('other failures reject and are not cached', async () => {
    let status = 500;
    const f = vi.fn(async () => (status === 500 ? jsonResponse({}, 500) : jsonResponse(tileFor('p'))));
    const cache = createTileCache({ fetch: f });
    await expect(cache.get('p')).rejects.toMatchObject({ name: 'TilesError', status: 500 });
    status = 200;
    expect((await cache.get('p')).records).toHaveLength(1);
  });
  it('rejects a body that is not a tile object', async () => {
    const cache = createTileCache({ fetch: async () => jsonResponse({ nope: true }) });
    await expect(cache.get('p')).rejects.toBeInstanceOf(TilesError);
  });
});

describe('normaliseUnit', () => {
  it('passes the numbers through and adds labels', () => {
    const rec = tokyo.records.find((r) => r.unit === 'cpm');
    expect(normaliseUnit(rec)).toMatchObject({ ...rec, unit_label: 'CPM' });
    expect(normaliseUnit({ unit: 'usv', p50: 0.09 })).toMatchObject({ p50: 0.09, unit_label: 'µSv/h' });
  });
  it('labels usv values derived from nSv/h when the record carries the flag', () => {
    const out = normaliseUnit({ unit: 'usv', p50: 0.09, normalised_from: 'nSv/h' });
    expect(out.unit_long).toMatch(/nSv\/h/);
    expect(out.p50).toBe(0.09);
  });
  it('does not mutate its input', () => {
    const rec = { unit: 'cpm', p50: 1 };
    normaliseUnit(rec);
    expect(rec).toEqual({ unit: 'cpm', p50: 1 });
  });
});

// ---------------------------------------------------------------------------
// T-048 (D16). The window lists below are test mocks shaped like the planned
// per-year current.json; they are not Safecast data.

const YEARS = Array.from({ length: 16 }, (_, i) => `y${2011 + i}`);
const WINDOWS = ['all', ...YEARS, 'recent5y'];

describe('windows: defaultWindow, windowLabel, windowOptions', () => {
  it('windowYear reads only y<YYYY> ids', () => {
    expect(windowYear('y2025')).toBe(2025);
    for (const bad of ['all', 'recent5y', 'y25', '2025', 'y20255', null, undefined]) expect(windowYear(bad)).toBeNull();
  });

  it('defaults to the latest COMPLETE calendar year (y2025 on 2026-10-23)', () => {
    expect(defaultWindow(WINDOWS, new Date('2026-10-23T12:00:00Z'))).toBe('y2025');
    expect(defaultWindow(WINDOWS, new Date('2027-01-02T00:00:00Z'))).toBe('y2026');
    expect(defaultWindow(WINDOWS, '2026-01-01T00:00:00Z')).toBe('y2025'); // ISO strings work too
  });

  it('skips a missing complete year and falls back to the latest year window, then to all', () => {
    expect(defaultWindow(['all', 'y2024', 'y2026'], new Date('2026-10-23'))).toBe('y2024');
    expect(defaultWindow(['all', 'y2026'], new Date('2026-10-23'))).toBe('y2026'); // no complete year: latest year present
    expect(defaultWindow(['all', 'recent5y'], new Date('2026-10-23'))).toBe('all');
    expect(defaultWindow(['all'], new Date('2026-10-23'))).toBe('all');
    expect(defaultWindow([], new Date('2026-10-23'))).toBe('all');
    expect(defaultWindow(['recent5y'], new Date('2026-10-23'))).toBe('recent5y');
  });

  it('labels windows, marking the current year and deriving the span of "all" from the year windows', () => {
    const today = new Date('2026-10-23T12:00:00Z');
    const o = { windows: WINDOWS, today };
    expect(windowLabel('y2025', o)).toBe('2025');
    expect(windowLabel('y2026', o)).toBe('2026 (to date)');
    expect(windowLabel('recent5y', o)).toBe('Last 5 years');
    expect(windowLabel('all', o)).toBe('All years (2011–2026)');
    expect(windowLabel('all', { windows: ['all'], today })).toBe('All years');
  });

  it('orders options: years newest first, then Last 5 years, then All years', () => {
    const opts = windowOptions(['all', 'y2011', 'y2025', 'y2026', 'recent5y', 'y2024'], new Date('2026-10-23T12:00:00Z'));
    expect(opts.map((o) => o.id)).toEqual(['y2026', 'y2025', 'y2024', 'y2011', 'recent5y', 'all']);
    expect(opts.map((o) => o.label)).toEqual(['2026 (to date)', '2025', '2024', '2011', 'Last 5 years', 'All years (2011–2026)']);
    expect(windowOptions(['all']).map((o) => o.label)).toEqual(['All years']);
  });
});

describe('availableRes and clampRes', () => {
  const sets = (o) => Object.fromEntries([2, 4, 6, 8].map((r) => [r, new Set(o[r] ?? [])]));
  const byWindow = {
    all: sets({ 2: ['all-cells'], 4: ['a'], 6: ['b'], 8: ['c'] }),
    y2025: sets({ 2: ['all-cells'], 4: ['a'], 6: ['b'] }), // D7: no res 8 for a year window
  };

  it('a year window serves what its parents file lists (res 2/4/6)', () => {
    expect(availableRes(byWindow, 'y2025')).toEqual([2, 4, 6]);
    expect(availableRes({ y2025: sets({}) }, 'y2025')).toEqual([]);
    expect(availableRes({}, 'y2025')).toEqual([]);
  });

  it('all and recent5y are trusted from the declared resolutions, even before parents are known', () => {
    expect(availableRes(byWindow, 'all')).toEqual([2, 4, 6, 8]);
    expect(availableRes({}, 'recent5y', [2, 4, 6, 8])).toEqual([2, 4, 6, 8]);
    expect(availableRes(byWindow, 'all', [6, 4, 2])).toEqual([2, 4, 6]);
  });

  it('clampRes keeps a wanted resolution that exists, else the finest below it, else the coarsest above', () => {
    expect(clampRes(8, [2, 4, 6])).toBe(6);
    expect(clampRes(6, [2, 4, 6])).toBe(6);
    expect(clampRes(4, [2, 4, 6, 8])).toBe(4);
    expect(clampRes(8, [2, 4, 6, 8])).toBe(8);
    expect(clampRes(4, [6, 8])).toBe(6);
    expect(clampRes(8, [])).toBe(8);
  });

  it('zoom 11+ on a year window stays at res 6 for every zoom', () => {
    const avail = availableRes(byWindow, 'y2025');
    const res = [0, 4, 5, 7, 8, 10, 11, 14, 18].map((z) => clampRes(resForZoom(z), avail));
    expect(res).toEqual([2, 2, 4, 4, 6, 6, 6, 6, 6]);
    expect(clampRes(resForZoom(12), availableRes(byWindow, 'all'))).toBe(8);
  });
});

describe('divergingScale', () => {
  it('has an 11-colour blue-to-red ramp with the light midpoint in the middle', () => {
    expect(DIVERGING_RAMP).toHaveLength(11);
    expect(DIVERGING_RAMP[0]).toBe('#313695');
    expect(DIVERGING_RAMP[5]).toBe('#ffffbf');
    expect(DIVERGING_RAMP[10]).toBe('#a50026');
  });

  it('puts exactly the median of the values at 0.5, lower values below and higher values above', () => {
    const values = [1, 2, 4, 8, 16, 32, 64, 128, 256]; // median 16
    const s = divergingScale(values);
    expect(s.median).toBe(16);
    expect(s.position(16)).toBe(0.5);
    expect(s.position(8)).toBeLessThan(0.5);
    expect(s.position(32)).toBeGreaterThan(0.5);
    // log ratio: equal ratios give equal distances from the middle
    expect(0.5 - s.position(8)).toBeCloseTo(s.position(32) - 0.5, 1);
    const pos = values.map(s.position);
    for (let i = 1; i < pos.length; i += 1) expect(pos[i]).toBeGreaterThanOrEqual(pos[i - 1]);
  });

  it('lo and hi are the 5th and 95th percentiles; they map to the ends and outliers clip to [0, 1]', () => {
    const values = Array.from({ length: 101 }, (_, i) => 10 + i); // 10..110, median 60
    const s = divergingScale(values);
    expect(s.median).toBe(60);
    expect(s.lo).toBeCloseTo(15, 6);
    expect(s.hi).toBeCloseTo(105, 6);
    expect(s.position(s.lo)).toBeCloseTo(0, 6);
    expect(s.position(s.hi)).toBeCloseTo(1, 6);
    expect(s.position(10)).toBe(0); // below p5: clipped
    expect(s.position(110)).toBe(1); // above p95: clipped
    expect(s.position(1e9)).toBe(1);
    expect(s.position(1e-9)).toBe(0);
  });

  it('one huge outlier does not wash out the rest of the map', () => {
    const values = [...Array.from({ length: 99 }, (_, i) => 20 + i * 0.2), 1e7];
    const s = divergingScale(values);
    expect(s.hi).toBeLessThan(100);
    expect(s.position(values[98])).toBeGreaterThan(0.9);
    expect(s.position(1e7)).toBe(1);
  });

  it('puts everything at 0.5 when all values are equal, and when nothing is positive', () => {
    const same = divergingScale([5, 5, 5, 5]);
    expect(same.median).toBe(5);
    expect(same.position(5)).toBe(0.5);
    const single = divergingScale([42]);
    expect(single.position(42)).toBe(0.5);
    const none = divergingScale([]);
    expect(none.median).toBeNull();
    expect(none.position(3)).toBe(0.5);
    expect(divergingScale([0, -1, NaN]).median).toBeNull();
  });

  it('ignores non-positive and non-finite values when shaping the scale; a value <= 0 sits at 0, NaN at 0.5', () => {
    const s = divergingScale([0, -3, NaN, Infinity, 10, 20, 40]);
    expect(s.median).toBe(20);
    expect(s.position(0)).toBe(0);
    expect(s.position(-5)).toBe(0);
    expect(s.position(NaN)).toBe(0.5);
    expect(s.position(20)).toBe(0.5);
  });

  it('works on the real Tokyo res-6 cpm medians: both sides of the median are populated, all positions in [0, 1]', () => {
    const p50 = tokyo.records.filter((r) => r.unit === 'cpm').map((r) => r.p50);
    const s = divergingScale(p50);
    expect(s.lo).toBeLessThan(s.median);
    expect(s.hi).toBeGreaterThan(s.median);
    const pos = p50.map(s.position);
    expect(pos.every((x) => x >= 0 && x <= 1)).toBe(true);
    expect(pos.some((x) => x < 0.5)).toBe(true);
    expect(pos.some((x) => x > 0.5)).toBe(true);
  });
});

describe('divergingScale with a fixed reference (D17)', () => {
  const fixed = { median: 60, lo: 33, hi: 138 };

  it('uses the fixed median and ends and ignores the values entirely', () => {
    const a = divergingScale([1, 2, 3, 4, 5], fixed);
    const b = divergingScale([1000, 2000, 3000], fixed);
    const c = divergingScale([], fixed);
    for (const s of [a, b, c]) {
      expect(s).toMatchObject({ median: 60, lo: 33, hi: 138 });
      expect(s.position(60)).toBe(0.5);
      expect(s.position(33)).toBeCloseTo(0, 9);
      expect(s.position(138)).toBeCloseTo(1, 9);
    }
    for (const v of [10, 25, 40, 60, 80, 120, 400]) expect(a.position(v)).toBe(b.position(v));
  });

  it('the same value gets the same position wherever it sits on screen (pan-proof)', () => {
    const calm = divergingScale([22, 25, 28, 30, 33, 37], fixed); // a calm city
    const busy = divergingScale([60, 90, 150, 300], fixed);
    expect(calm.position(30)).toBe(busy.position(30));
    expect(calm.position(30)).toBeLessThan(0.5); // below the national median: blue, not red
    expect(calm.position(37)).toBeLessThan(0.5);
    // Without the reference, the on-screen median would put the upper half of the calm city on the red side.
    const screen = divergingScale([22, 25, 28, 30, 33, 37]);
    expect(screen.position(37)).toBeGreaterThan(0.5);
  });

  it('clips beyond the fixed ends, keeps value <= 0 at 0 and NaN at 0.5', () => {
    const s = divergingScale([], fixed);
    expect(s.position(1)).toBe(0);
    expect(s.position(1e9)).toBe(1);
    expect(s.position(0)).toBe(0);
    expect(s.position(NaN)).toBe(0.5);
  });

  it('a fixed scale without a usable median is ignored (falls back to the values); a missing end collapses that side', () => {
    expect(divergingScale([10, 20, 40], { median: null, lo: null, hi: null }).median).toBe(20);
    expect(divergingScale([10, 20, 40], { median: 0, lo: 1, hi: 2 }).median).toBe(20);
    const oneSided = divergingScale([], { median: 50, lo: null, hi: 200 });
    expect(oneSided.position(10)).toBe(0);
    expect(oneSided.position(200)).toBeCloseTo(1, 9);
  });
});

describe('JAPAN_POLYGON, inJapan and japanCells', () => {
  const inside = {
    Tokyo: [139.76, 35.68], Sapporo: [141.35, 43.06], Fukuoka: [130.40, 33.59], Naha: [127.68, 26.21],
    Fukushima: [140.47, 37.75], Kagoshima: [130.56, 31.6], Hiroshima: [132.46, 34.39], Niigata: [139.02, 37.92],
    Akita: [140.1, 39.72], Wakkanai: [141.67, 45.41], Nemuro: [145.58, 43.33], Ishigaki: [124.16, 24.34],
    Nagasaki: [129.87, 32.75], Matsue: [133.05, 35.47], Kochi: [133.53, 33.56],
  };
  const outside = {
    Seoul: [126.98, 37.57], Busan: [129.08, 35.18], Vladivostok: [131.89, 43.12], Shanghai: [121.47, 31.23],
    Taipei: [121.56, 25.03], Jeju: [126.53, 33.5], Pyongyang: [125.75, 39.02], Wonsan: [127.43, 39.15],
    Ulsan: [129.31, 35.54], Gangneung: [128.9, 37.75], 'Yuzhno-Sakhalinsk': [142.73, 46.96], Qingdao: [120.38, 36.07],
  };

  it('is a closed [lng, lat] ring of a coarse hand-drawn shape', () => {
    expect(JAPAN_POLYGON[0]).toEqual(JAPAN_POLYGON[JAPAN_POLYGON.length - 1]);
    expect(JAPAN_POLYGON.length).toBeGreaterThanOrEqual(10);
    expect(JAPAN_POLYGON.length).toBeLessThan(40);
    for (const [lng, lat] of JAPAN_POLYGON) {
      expect(lng).toBeGreaterThan(120);
      expect(lng).toBeLessThan(150);
      expect(lat).toBeGreaterThan(20);
      expect(lat).toBeLessThan(50);
    }
    expect(JAPAN_BBOX).toEqual([122.8, 24, 146, 45.75]);
  });

  it.each(Object.entries(inside))('%s is inside', (_name, [lng, lat]) => {
    expect(pointInPolygon(lng, lat, JAPAN_POLYGON)).toBe(true);
    expect(inJapan(lng, lat)).toBe(true);
  });

  it.each(Object.entries(outside))('%s is outside', (_name, [lng, lat]) => {
    expect(inJapan(lng, lat)).toBe(false);
  });

  it('pointInPolygon is a plain ray-cast: a unit square', () => {
    const sq = [[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]];
    expect(pointInPolygon(1, 1, sq)).toBe(true);
    expect(pointInPolygon(3, 1, sq)).toBe(false);
    expect(pointInPolygon(1, -0.5, sq)).toBe(false);
  });

  it('japanCells(4): res-4 cells whose centre is in the polygon, memoised, with Japan in and Korea out', () => {
    const cells = japanCells(4);
    expect(japanCells(4)).toBe(cells); // memoised: the same Set
    expect(cells.size).toBeGreaterThan(300);
    expect(cells.size).toBeLessThan(3000);
    for (const id of cells) expect(getResolution(id)).toBe(4);
    for (const [lng, lat] of [inside.Tokyo, inside.Sapporo, inside.Fukuoka, inside.Naha, inside.Fukushima]) {
      expect(cells.has(latLngToCell(lat, lng, 4))).toBe(true);
    }
    for (const [lng, lat] of [outside.Seoul, outside.Busan, outside.Vladivostok, outside.Shanghai]) {
      expect(cells.has(latLngToCell(lat, lng, 4))).toBe(false);
    }
    for (const id of cells) {
      const [lat, lng] = cellToLatLng(id);
      expect(inJapan(lng, lat)).toBe(true);
    }
  });
});

describe('nationalReference', () => {
  // TEST MOCKS: res-4 records with invented p50 values, not Safecast data.
  const at = (lng, lat) => latLngToCell(lat, lng, 4);
  const rec = (lng, lat, p50, unit = 'cpm') => ({ h3: at(lng, lat), unit, p50, n: 10 });
  const mockTile = {
    schema: 'tiles/h3/v1', res: 4, window: 'all', parent: 'mock',
    records: [
      rec(139.76, 35.68, 30), // Tokyo
      rec(141.35, 43.06, 45), // Sapporo
      rec(130.40, 33.59, 60), // Fukuoka
      rec(127.68, 26.21, 90), // Naha
      rec(140.87, 38.27, 150), // Sendai
      rec(139.76, 35.68, 0.1, 'usv'),
      rec(126.98, 37.57, 5000), // Seoul: outside Japan
      rec(129.08, 35.18, 7000), // Busan: outside Japan
      rec(139.0, 36.0, 0), // inside Japan but p50 not positive
    ],
  };

  it('median and p5 / p95 of the p50s of the unit\'s cells inside Japan', () => {
    const r = nationalReference(mockTile, 'cpm');
    expect(r.n_cells).toBe(5);
    expect(r.median).toBe(60);
    expect(r.lo).toBeCloseTo(33, 9); // 30 + (45 - 30) * 0.2: same linear quantile as divergingScale
    expect(r.hi).toBeCloseTo(138, 9); // 90 + (150 - 90) * 0.8
    const viaScale = divergingScale([30, 45, 60, 90, 150]);
    expect(r).toMatchObject({ median: viaScale.median, lo: viaScale.lo, hi: viaScale.hi });
  });

  it('is per unit, ignores cells outside Japan and non-res-4 / non-positive records, and accepts an array of tiles', () => {
    expect(nationalReference(mockTile, 'usv')).toMatchObject({ median: 0.1, n_cells: 1 });
    const split = [
      { records: mockTile.records.slice(0, 3) },
      { records: mockTile.records.slice(3) },
    ];
    expect(nationalReference(split, 'cpm')).toEqual(nationalReference(mockTile, 'cpm'));
    const res6 = { records: [{ h3: latLngToCell(35.68, 139.76, 6), unit: 'cpm', p50: 9999 }] };
    expect(nationalReference([mockTile, res6], 'cpm').median).toBe(60);
  });

  it('gives n_cells 0 and null statistics when nothing qualifies', () => {
    const none = { median: null, lo: null, hi: null, n_cells: 0 };
    expect(nationalReference({ records: [] }, 'cpm')).toEqual(none);
    expect(nationalReference([], 'cpm')).toEqual(none);
    expect(nationalReference({ records: [rec(126.98, 37.57, 5000)] }, 'cpm')).toEqual(none); // Seoul only
    expect(nationalReference(mockTile, 'nsv')).toEqual(none);
  });

  it('the fixed scale built from it is the one the map uses', () => {
    const r = nationalReference(mockTile, 'cpm');
    const s = divergingScale([1, 2, 3], r);
    expect(s.median).toBe(60);
    expect(s.position(60)).toBe(0.5);
    expect(s.position(30)).toBeLessThan(0.5);
  });
});

describe('fetchNationalTiles', () => {
  it('fetches only the res-4 parents over Japan that the window lists, through the cache', async () => {
    const calls = [];
    const fetchImpl = async (url) => {
      calls.push(String(url));
      return { ok: true, status: 200, json: async () => ({ records: [{ h3: latLngToCell(35.68, 139.76, 4), unit: 'cpm', p50: 30 }] }) };
    };
    const cache = createTileCache({ fetch: fetchImpl });
    const tokyoParent = cellToParent(latLngToCell(35.68, 139.76, 4), 0);
    const tiles = await fetchNationalTiles({
      cache, build: '20261023T174011Z', window: 'y2025', parentsSet: new Set([tokyoParent, '8029fffffffffff']),
    });
    expect(tiles).toHaveLength(1);
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(new RegExp(`/b20261023T174011Z/r4/y2025/${tokyoParent}\\.json$`));
    expect(nationalReference(tiles, 'cpm').median).toBe(30);
    // A window that lists no res-4 parent over Japan fetches nothing.
    expect(await fetchNationalTiles({ cache, build: '20261023T174011Z', window: 'y2011', parentsSet: new Set() })).toEqual([]);
    expect(calls).toHaveLength(1);
  });
});
