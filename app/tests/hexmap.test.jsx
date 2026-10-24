// HexMap with a mocked maplibre-gl: real fixtures through the real data layer, no network, no WebGL.
import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const fake = vi.hoisted(() => {
  class FakeMap {
    constructor(opts) {
      this.opts = opts;
      this.handlers = [];
      this.sources = new Map();
      this.layers = [];
      this.setDataCalls = [];
      this.featureStates = [];
      this.controls = [];
      this.removed = false;
      this.zoom = opts.zoom;
      this.bounds = [139.5, 35.5, 140.0, 35.9];
      this.canvas = { style: {} };
      FakeMap.instances.push(this);
    }
    on(type, a, b) { this.handlers.push(b ? { type, layer: a, fn: b } : { type, fn: a }); return this; }
    fire(type, layer, event) {
      for (const h of this.handlers) if (h.type === type && (h.layer || undefined) === layer) h.fn(event);
    }
    addControl(c, pos) { this.controls.push({ c, pos }); }
    addSource(id, spec) {
      this.sources.set(id, { spec, setData: (d) => this.setDataCalls.push({ id, data: d }) });
    }
    getSource(id) { return this.sources.get(id); }
    removeSource(id) { this.sources.delete(id); }
    addLayer(layer, before) {
      const i = before ? this.layers.findIndex((l) => l.id === before) : -1;
      if (i >= 0) this.layers.splice(i, 0, layer); else this.layers.push(layer);
    }
    getLayer(id) { return this.layers.find((l) => l.id === id); }
    removeLayer(id) { this.layers = this.layers.filter((l) => l.id !== id); }
    setPaintProperty(id, prop, value) { const l = this.getLayer(id); if (l) l.paint[prop] = value; }
    setFeatureState(target, state) { this.featureStates.push({ target, state }); }
    getCanvas() { return this.canvas; }
    getZoom() { return this.zoom; }
    getBounds() {
      const [w, s, e, n] = this.bounds;
      return { getWest: () => w, getSouth: () => s, getEast: () => e, getNorth: () => n };
    }
    remove() { this.removed = true; }
  }
  FakeMap.instances = [];
  class Control { constructor(opts) { this.opts = opts; } }
  return { FakeMap, Control, setWorkerUrl: () => {} };
});

vi.mock('../modules/archive/maplibreWorker.js', () => ({ default: 'maplibre-worker.js' }));
vi.mock('maplibre-gl', () => ({
  default: { Map: fake.FakeMap, AttributionControl: fake.Control, NavigationControl: fake.Control },
  setWorkerUrl: fake.setWorkerUrl,
}));

import { cellToParent, latLngToCell } from 'h3-js';
import HexMap from '../modules/archive/HexMap.jsx';
import { BASEMAPS, DEFAULT_BASEMAP } from '../modules/archive/basemaps.js';

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const fixture = (name) => readFileSync(resolve(__dirname, 'fixtures', name), 'utf8');
const CURRENT = fixture('current.json');
const TILE = fixture('tile-822f5ffffffffff.json');
const PARENTS = JSON.stringify({ parents: { all: { 6: ['822f5ffffffffff'] } } });

function makeFetch() {
  const calls = [];
  const impl = async (url) => {
    calls.push(String(url));
    const u = String(url);
    const body = u.endsWith('/current.json') ? CURRENT
      : u.endsWith('/parents.json') ? PARENTS
        : u.endsWith('/r6/all/822f5ffffffffff.json') ? TILE
          : null;
    return body === null
      ? { ok: false, status: 404, json: async () => ({}) }
      : { ok: true, status: 200, json: async () => JSON.parse(body) };
  };
  impl.calls = calls;
  return impl;
}

let container, root, views;
beforeEach(() => {
  fake.FakeMap.instances.length = 0;
  views = [];
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});
afterEach(() => { act(() => root.unmount()); container.remove(); });

const last = () => views.at(-1);
const map = () => fake.FakeMap.instances.at(-1);
const sleep = (ms) => act(async () => { await new Promise((r) => setTimeout(r, ms)); });

async function mount(props = {}) {
  const fetchImpl = props.fetchImpl || makeFetch();
  await act(async () => {
    root.render(
      <HexMap
        initialView={{ center: [139.7, 35.7], zoom: 9 }}
        fetchImpl={fetchImpl}
        onViewData={(v) => views.push(v)}
        {...props}
      />,
    );
  });
  await vi.waitFor(() => expect(map()).toBeTruthy());
  return fetchImpl;
}

async function load(bounds, zoom) {
  const m = map();
  if (bounds) m.bounds = bounds;
  if (zoom !== undefined) m.zoom = zoom;
  await act(async () => { m.fire('load'); });
  await vi.waitFor(() => expect(last().status).not.toBe('loading'));
  return m;
}

const hexData = (m) => m.setDataCalls.filter((c) => c.id === 'hex').at(-1)?.data;

describe('HexMap (mocked maplibre-gl)', () => {
  it('reports loading, then puts one feature per cpm cell on the hex source (whole Tokyo parent in view)', async () => {
    await mount();
    expect(last().status).toBe('loading');
    // Cell centres in the fixture span lat 33.56-36.41, lng 138.07-141.51; this view contains them all.
    // (The default test bounds [139.5, 35.5, 140.0, 35.9] would select only a subset of the parent.)
    const m = await load([138, 33, 142, 37], 9);

    expect(m.opts.attributionControl).toBe(false);
    expect(m.sources.get('hex').spec.promoteId).toBe('h3');
    const cpm = JSON.parse(TILE).records.filter((r) => r.unit === 'cpm');
    expect(cpm).toHaveLength(1305); // 1,402 records in the tile = 1,305 cpm + 97 usv; one unit at a time
    const fc = hexData(m);
    expect(fc.features).toHaveLength(1305);
    expect(Object.keys(fc.features[0].properties).sort()).toEqual(['h3', 'n', 'p50', 'pos']);
    expect(fc.features[0].geometry.type).toBe('Polygon');

    expect(last().status).toBe('ready');
    expect(last().res).toBe(6);
    expect(last().records).toHaveLength(1305);
    expect(last().records.every((r) => r.unit === 'cpm' && r.pos >= 0 && r.pos <= 1)).toBe(true);
    expect(last().breaks).toBeUndefined(); // rank mode and its quantile breaks are gone (D17)
    expect(last().build).toBe('20261023T174011Z');
    expect(last().tileNote).toMatch(/not raw Safecast readings/);
    expect(last().bbox).toEqual([138, 33, 142, 37]);
  });

  it('the Tokyo view from the spec selects a subset of the parent tile, not all of it', async () => {
    await mount();
    await load([139.5, 35.5, 140.0, 35.9], 9);
    expect(last().status).toBe('ready');
    expect(last().res).toBe(6);
    expect(last().records.length).toBeGreaterThan(0);
    expect(last().records.length).toBeLessThan(1305);
    expect(hexData(map()).features).toHaveLength(last().records.length);
  });

  it('switches unit without refetching, and uses usv records only', async () => {
    const f = makeFetch();
    const props = { fetchImpl: f };
    await mount(props);
    await load([138, 33, 142, 37], 9);
    const calls = f.calls.length;
    await act(async () => {
      root.render(<HexMap initialView={{ center: [139.7, 35.7], zoom: 9 }} fetchImpl={f} unit="usv" onViewData={(v) => views.push(v)} />);
    });
    await vi.waitFor(() => expect(last().records).toHaveLength(97));
    expect(f.calls.length).toBe(calls);
    expect(hexData(map()).features).toHaveLength(97);
  });

  it('uses the zoom ladder: zoom 12 asks for res 8 (no res-8 parents listed -> empty)', async () => {
    await mount();
    const m = await load([138, 33, 142, 37], 9);
    expect(last().res).toBe(6);
    m.bounds = [139.6, 35.6, 139.8, 35.8];
    m.zoom = 12;
    await act(async () => { m.fire('moveend'); });
    await sleep(320); // 250 ms debounce
    await vi.waitFor(() => expect(last().res).toBe(8));
    expect(last().zoom).toBe(12);
    expect(last().status).toBe('empty');
    expect(last().records).toEqual([]);
    // The resolution changed, so the old hexagons were handed to the fade-out source.
    expect(m.setDataCalls.some((c) => c.id === 'hex-prev' && c.data.features.length === 1305)).toBe(true);
  });

  it('debounces moveend: several moves make one tile load', async () => {
    const f = makeFetch();
    await mount({ fetchImpl: f });
    const m = await load([138, 33, 142, 37], 9);
    const tileCalls = () => f.calls.filter((u) => u.includes('/r')).length;
    const before = tileCalls();
    await act(async () => { m.fire('moveend'); m.fire('moveend'); m.fire('moveend'); });
    await sleep(320);
    expect(tileCalls()).toBe(before); // same parent, served from the shared cache
    expect(last().status).toBe('ready');
  });

  it('reports an error with the failing request, and retryToken tries again', async () => {
    let fail = true;
    const f = makeFetch();
    const flaky = async (url) => (fail ? { ok: false, status: 503, json: async () => ({}) } : f(url));
    const render = (token) => act(async () => {
      root.render(<HexMap initialView={{ center: [139.7, 35.7], zoom: 9 }} fetchImpl={flaky} retryToken={token} onViewData={(v) => views.push(v)} />);
    });
    await render(0);
    await vi.waitFor(() => expect(map()).toBeTruthy());
    await act(async () => { map().fire('load'); });
    await vi.waitFor(() => expect(last().status).toBe('error'));
    expect(last().error).toMatch(/503/);
    expect(last().records).toEqual([]);

    fail = false;
    map().bounds = [138, 33, 142, 37];
    await render(1);
    await vi.waitFor(() => expect(last().status).toBe('ready'));
    expect(last().error).toBeNull();
  });

  it('adds the default light-gray basemap with labels above the hexagons, and swaps without a new map', async () => {
    await mount();
    const m = await load([138, 33, 142, 37], 9);
    const ids = () => m.layers.map((l) => l.id);
    expect(DEFAULT_BASEMAP).toBe('lightGray');
    expect(m.sources.get('basemap-base').spec.tiles).toEqual(BASEMAPS.lightGray.tiles);
    expect(ids().indexOf('basemap-base')).toBeLessThan(ids().indexOf('hex-fill'));
    expect(ids().indexOf('basemap-ref')).toBeGreaterThan(ids().indexOf('hex-fill'));
    // attribution: Safecast credit as a custom attribution, basemap credit on the source
    const attrib = m.controls.find((c) => c.c.opts?.customAttribution);
    expect(attrib.c.opts.customAttribution).toContain('Hexagons: derived from Safecast data (CC0)');
    expect(attrib.c.opts.customAttribution).toContain('https://safecast.org');
    expect(m.sources.get('basemap-base').spec.attribution).toContain('Esri');

    await act(async () => {
      root.render(<HexMap initialView={{ center: [139.7, 35.7], zoom: 9 }} fetchImpl={makeFetch()} basemap="imagery" onViewData={(v) => views.push(v)} />);
    });
    expect(fake.FakeMap.instances).toHaveLength(1);
    expect(m.sources.get('basemap-base').spec.tiles).toEqual(BASEMAPS.imagery.tiles);
    expect(m.sources.has('basemap-ref')).toBe(false);
    expect(ids()).not.toContain('basemap-ref');
  });

  it('sets selected / hover state and reports the click meta', async () => {
    const onCellClick = vi.fn();
    const onCellHover = vi.fn();
    await mount({ selectedCell: '862f5a32fffffff', onCellClick, onCellHover });
    const m = await load([138, 33, 142, 37], 9);
    expect(m.featureStates).toContainEqual({ target: { source: 'hex', id: '862f5a32fffffff' }, state: { selected: true } });

    const h3 = last().records[0].h3;
    await act(async () => { m.fire('mousemove', 'hex-fill', { features: [{ properties: { h3 } }] }); });
    expect(onCellHover).toHaveBeenLastCalledWith(expect.objectContaining({ h3, unit: 'cpm', unit_label: 'CPM' }));
    expect(m.canvas.style.cursor).toBe('pointer');
    await act(async () => { m.fire('mouseleave', 'hex-fill'); });
    expect(onCellHover).toHaveBeenLastCalledWith(null);

    await act(async () => { m.fire('click', 'hex-fill', { features: [{ properties: { h3 } }] }); });
    const [record, meta] = onCellClick.mock.calls[0];
    expect(record.h3).toBe(h3);
    expect(typeof record.pos).toBe('number');
    expect(meta).toMatchObject({ res: 6, parent: '822f5ffffffffff', build: '20261023T174011Z' });
    expect(meta.tilePath).toBe('b20261023T174011Z/r6/all/822f5ffffffffff.json');
    expect(meta.window).toBe('all');
  });

  it('removes the map on unmount', async () => {
    await mount();
    const m = await load([138, 33, 142, 37], 9);
    act(() => root.unmount());
    expect(m.removed).toBe(true);
    root = createRoot(container); // so afterEach can unmount cleanly
  });
});

// ---------------------------------------------------------------------------
// T-048 (D16): windows, per-window resolution, diverging colour.
// The pointer and parents below are TEST MOCKS shaped like the planned per-year
// build (current.json listing year windows; year windows have res 2/4/6 only);
// the tile body is the real Tokyo fixture served for any window.

const MOCK_POINTER = JSON.stringify({
  ...JSON.parse(CURRENT),
  windows: ['all', 'y2024', 'y2025', 'y2026', 'recent5y'],
});
const MOCK_PARENTS = JSON.stringify({
  parents: {
    all: { 2: ['all-cells'], 4: ['8029fffffffffff'], 6: ['822f5ffffffffff'], 8: [] },
    y2025: { 2: ['all-cells'], 4: ['8029fffffffffff'], 6: ['822f5ffffffffff'] },
    y2026: { 2: ['all-cells'], 4: ['8029fffffffffff'], 6: ['822f5ffffffffff'] },
  },
});

function makeWindowFetch() {
  const calls = [];
  const impl = async (url) => {
    const u = String(url);
    calls.push(u);
    const body = u.endsWith('/current.json') ? MOCK_POINTER
      : u.endsWith('/parents.json') ? MOCK_PARENTS
        : /\/r6\/(all|y2025|y2026)\/822f5ffffffffff\.json$/.test(u) ? TILE
          : null;
    return body === null
      ? { ok: false, status: 404, json: async () => ({}) }
      : { ok: true, status: 200, json: async () => JSON.parse(body) };
  };
  impl.calls = calls;
  return impl;
}

const TODAY = new Date('2026-10-23T12:00:00Z');
const TOKYO_VIEW = [139.6, 35.6, 139.8, 35.8];

describe('HexMap windows and colour modes (T-048)', () => {
  it('opens on the latest complete year (y2025) and keeps res 6 at zoom 12 for a year window', async () => {
    const f = makeWindowFetch();
    await mount({ fetchImpl: f, today: TODAY });
    await load(TOKYO_VIEW, 12);
    expect(last().window).toBe('y2025');
    expect(last().windows).toEqual(['all', 'y2024', 'y2025', 'y2026', 'recent5y']);
    expect(last().res).toBe(6); // zoom 12 would be res 8; year windows stop at res 6
    expect(last().zoom).toBe(12);
    const tileCalls = f.calls.filter((u) => /\/r\d\//.test(u));
    expect(tileCalls.length).toBeGreaterThan(0);
    expect(tileCalls.every((u) => u.includes('/r6/y2025/'))).toBe(true);
    expect(tileCalls).toContainEqual(expect.stringMatching(/\/b20261023T174011Z\/r6\/y2025\/822f5ffffffffff\.json$/));
    expect(f.calls.some((u) => u.includes('/r8/'))).toBe(false);
    expect(last().records.length).toBeGreaterThan(0);
  });

  it('uses an explicit window prop, falls back to the default for an unpublished one, and refetches on change', async () => {
    const f = makeWindowFetch();
    await mount({ fetchImpl: f, today: TODAY, window: 'y2026' });
    const m = await load(TOKYO_VIEW, 12);
    expect(last().window).toBe('y2026');
    expect(f.calls.some((u) => u.includes('/r6/y2026/822f5ffffffffff.json'))).toBe(true);

    await act(async () => {
      root.render(<HexMap initialView={{ center: [139.7, 35.7], zoom: 9 }} fetchImpl={f} today={TODAY} window="all" onViewData={(v) => views.push(v)} />);
    });
    await vi.waitFor(() => expect(last().window).toBe('all'));
    await vi.waitFor(() => expect(last().status).not.toBe('loading'));
    // "all" still has res 8 at zoom 12 (the mock lists no res-8 parent in view, so the view is empty)
    expect(last().res).toBe(8);
    expect(m.sources.get('hex')).toBeTruthy();

    await act(async () => {
      root.render(<HexMap initialView={{ center: [139.7, 35.7], zoom: 9 }} fetchImpl={f} today={TODAY} window="y1999" onViewData={(v) => views.push(v)} />);
    });
    await vi.waitFor(() => expect(last().window).toBe('y2025'));
  });

  it('colours by the diverging position: 11 stops, neutral midpoint; a window with no national data falls back to the on-screen scale', async () => {
    await mount({ fetchImpl: makeWindowFetch(), today: TODAY });
    const m = await load([138, 33, 142, 37], 9);
    const flat = JSON.stringify(m.getLayer('hex-fill').paint['fill-color']);
    for (const c of ['#313695', '#ffffbf', '#a50026']) expect(flat).toContain(c);
    expect(flat).toContain('"pos"');
    expect((flat.match(/"to-color"/g) || []).length).toBe(11);

    const { scale, records } = last();
    expect(scale.source).toBe('screen'); // this mock lists no res-4 parent over Japan
    expect(scale.median).toBeGreaterThan(0);
    expect(scale.lo).toBeLessThanOrEqual(scale.median);
    expect(scale.hi).toBeGreaterThanOrEqual(scale.median);
    const props = hexData(m).features.map((f) => f.properties);
    expect(props.every((p) => p.pos >= 0 && p.pos <= 1)).toBe(true);
    const below = props.filter((p) => p.p50 < scale.median);
    const above = props.filter((p) => p.p50 > scale.median);
    expect(below.length).toBeGreaterThan(0);
    expect(above.length).toBeGreaterThan(0);
    expect(below.every((p) => p.pos < 0.5)).toBe(true);
    expect(above.every((p) => p.pos > 0.5)).toBe(true);
    expect(records.every((r) => !('rank' in r))).toBe(true);
  });
});

// ---------------------------------------------------------------------------
// T-049 (D17): the diverging scale is fixed to the national (Japan) reference.
// The res-4 tiles below are TEST MOCKS (invented values, not Safecast data):
// five cpm cells inside Japan with p50 30, 45, 60, 90, 150 (median 60, p5 33,
// p95 138), one usv cell, and a Seoul cell (p50 5000) that the Japan polygon
// must leave out. The res-6 view tile is the real Tokyo fixture.

const cell4 = (lng, lat) => latLngToCell(lat, lng, 4);
const MOCK_JAPAN = [
  { h3: cell4(139.76, 35.68), unit: 'cpm', p50: 30 }, // Tokyo
  { h3: cell4(141.35, 43.06), unit: 'cpm', p50: 45 }, // Sapporo
  { h3: cell4(130.40, 33.59), unit: 'cpm', p50: 60 }, // Fukuoka
  { h3: cell4(127.68, 26.21), unit: 'cpm', p50: 90 }, // Naha
  { h3: cell4(140.87, 38.27), unit: 'cpm', p50: 150 }, // Sendai
  { h3: cell4(139.76, 35.68), unit: 'usv', p50: 0.1 },
  { h3: cell4(126.98, 37.57), unit: 'cpm', p50: 5000 }, // Seoul: outside the Japan polygon
].map((r) => ({ n: 100, ...r }));
const mockR4Parents = [...new Set(MOCK_JAPAN.map((r) => cellToParent(r.h3, 0)))];

function makeNationalFetch({ withJapan = true } = {}) {
  const calls = [];
  const impl = async (url) => {
    const u = String(url);
    calls.push(u);
    let body = null;
    const r4 = /\/r4\/all\/([0-9a-f]{15})\.json$/.exec(u);
    if (u.endsWith('/current.json')) body = CURRENT;
    else if (u.endsWith('/parents.json')) {
      body = JSON.stringify({ parents: { all: { 4: withJapan ? mockR4Parents : [], 6: ['822f5ffffffffff'] } } });
    } else if (/\/r6\/all\/822f5ffffffffff\.json$/.test(u)) body = TILE;
    else if (r4) {
      body = JSON.stringify({
        schema: 'tiles/h3/v1', res: 4, window: 'all', parent: r4[1], empty: false,
        records: MOCK_JAPAN.filter((r) => cellToParent(r.h3, 0) === r4[1]),
      });
    }
    return body === null
      ? { ok: false, status: 404, json: async () => ({}) }
      : { ok: true, status: 200, json: async () => JSON.parse(body) };
  };
  impl.calls = calls;
  return impl;
}

describe('HexMap national reference (T-049)', () => {
  it('fixes the scale to the Japan reference: positions follow it, not the cells on screen', async () => {
    const f = makeNationalFetch();
    await mount({ fetchImpl: f, window: 'all' });
    const m = await load([138, 33, 142, 37], 9);
    const { scale, records } = last();

    expect(scale).toMatchObject({ median: 60, source: 'japan', n_cells: 5 });
    expect(scale.lo).toBeCloseTo(33, 6);
    expect(scale.hi).toBeCloseTo(138, 6);
    expect(f.calls.some((u) => /\/r4\/all\/[0-9a-f]{15}\.json$/.test(u))).toBe(true);

    // The Tokyo cells (mostly 20-50 cpm) sit below the Japan median of 60. An on-screen
    // midpoint would have put half of them on the red side; the fixed one does not.
    const sorted = records.map((r) => r.p50).sort((a, b) => a - b);
    expect(sorted[Math.floor(sorted.length / 2)]).toBeLessThan(60);
    expect(records.filter((r) => r.pos > 0.5).length).toBeLessThan(records.length / 2);
    // Every position is the log ratio against the FIXED median and ends.
    let checked = 0;
    for (const r of records) {
      if (!(r.p50 > 0)) continue;
      const expected = r.p50 >= 60
        ? 0.5 + 0.5 * Math.min(1, Math.log(r.p50 / 60) / Math.log(138 / 60))
        : 0.5 - 0.5 * Math.min(1, Math.log(60 / r.p50) / Math.log(60 / 33));
      expect(r.pos).toBeCloseTo(expected, 9);
      checked += 1;
    }
    expect(checked).toBeGreaterThan(1000);
    expect(hexData(m).features.every((x) => x.properties.pos >= 0 && x.properties.pos <= 1)).toBe(true);
  });

  it('colours do not change when the viewer pans within Japan', async () => {
    const f = makeNationalFetch();
    await mount({ fetchImpl: f, window: 'all' });
    const m = await load([138, 33, 142, 37], 9);
    const before = new Map(last().records.map((r) => [r.h3, r.pos]));
    const scaleBefore = { ...last().scale };

    m.bounds = [139.0, 35.0, 140.5, 36.5];
    await act(async () => { m.fire('moveend'); });
    await sleep(320);
    await vi.waitFor(() => expect(last().bbox).toEqual([139.0, 35.0, 140.5, 36.5]));
    expect(last().records.length).toBeGreaterThan(0);
    expect(last().records.length).toBeLessThan(before.size);
    for (const r of last().records) expect(r.pos).toBe(before.get(r.h3));
    expect(last().scale).toEqual(scaleBefore);
  });

  it('computes the reference for the other unit without refetching', async () => {
    const f = makeNationalFetch();
    await mount({ fetchImpl: f, window: 'all' });
    await load([138, 33, 142, 37], 9);
    const calls = f.calls.length;
    await act(async () => {
      root.render(<HexMap initialView={{ center: [139.7, 35.7], zoom: 9 }} fetchImpl={f} window="all" unit="usv" onViewData={(v) => views.push(v)} />);
    });
    await vi.waitFor(() => expect(last().records).toHaveLength(97));
    expect(f.calls.length).toBe(calls);
    expect(last().scale).toMatchObject({ median: 0.1, source: 'japan', n_cells: 1 });
  });

  it('falls back to the on-screen scale when the window lists no Japan tiles', async () => {
    const f = makeNationalFetch({ withJapan: false });
    await mount({ fetchImpl: f, window: 'all' });
    await load([138, 33, 142, 37], 9);
    expect(f.calls.some((u) => u.includes('/r4/'))).toBe(false);
    expect(last().scale.source).toBe('screen');
    expect(last().scale.n_cells).toBeNull();
    const props = hexData(map()).features.map((x) => x.properties);
    expect(props.some((p) => p.pos > 0.5)).toBe(true); // the on-screen midpoint splits the cells
    expect(props.some((p) => p.pos < 0.5)).toBe(true);
  });

  it('falls back (no error state) when the national tiles cannot be fetched', async () => {
    const good = makeNationalFetch();
    const flaky = async (url) => (/\/r4\//.test(String(url)) ? { ok: false, status: 503, json: async () => ({}) } : good(url));
    await mount({ fetchImpl: flaky, window: 'all' });
    await load([138, 33, 142, 37], 9);
    expect(last().status).toBe('ready');
    expect(last().error).toBeNull();
    expect(last().scale.source).toBe('screen');
  });
});
