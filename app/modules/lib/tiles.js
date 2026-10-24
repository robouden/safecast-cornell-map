// modules/lib/tiles.js — the historical hexagon map's data layer (T-044).
//
// Pure functions plus fetch helpers; no React. Reads the H3 tile objects the
// archive builder publishes to the PUBLIC `safecast-tiles` bucket
// (docs/historical/archive-spec.md section 5, tile schema tiles/h3/v1). No
// key is involved, and there is deliberately NO fallback data here: a missing
// object is an empty tile, a failed request is an error.
//
// Paths: every tile path this module builds is RELATIVE TO TILES_BASE, e.g.
//   b20261023T174011Z/r6/all/822f5ffffffffff.json
// Paths copied from current.json / index.json carry the full prefix
// (`tiles/h3/v1/...`); urlFor() accepts either form.
//
// The values in a tile are statistics of raw readings in their native unit
// (cpm or usv), derived by the archive build; they are not raw Safecast
// readings and callers must label them that way.
//
// Data: Safecast (CC0 1.0), https://safecast.org

import {
  cellToBoundary, cellToLatLng, getHexagonEdgeLengthAvg, latLngToCell, polygonToCells,
} from 'h3-js';

/** Public bucket, tiles/h3/v1 prefix. Anonymous GET, no key. */
export const TILES_BASE = 'https://xnbyvefosvgdnvuxmhir.supabase.co/storage/v1/object/public/safecast-tiles/tiles/h3/v1/';

/** Prefix that full bucket paths (current.json, index.json) carry. */
export const TILES_PREFIX = 'tiles/h3/v1/';

/** Resolutions the builder publishes, coarse to fine. */
export const RESOLUTIONS = Object.freeze([2, 4, 6, 8]);

/** The single res-2 object is named by this "parent". */
export const RES2_PARENT = 'all-cells';

export class TilesError extends Error {
  constructor(message, { status } = {}) {
    super(message);
    this.name = 'TilesError';
    this.status = status ?? null;
  }
}

function abortError() {
  return new DOMException('The operation was aborted.', 'AbortError');
}

function defaultFetch(...args) {
  return globalThis.fetch(...args);
}

/** Absolute URL for a path given relative to base or with the full tiles/h3/v1/ prefix. */
export function urlFor(path, base = TILES_BASE) {
  const root = base.endsWith('/') ? base : `${base}/`;
  const rel = path.startsWith(TILES_PREFIX) ? path.slice(TILES_PREFIX.length) : path.replace(/^\/+/, '');
  return root + rel;
}

// ---------------------------------------------------------------------------
// Pointer and parents

const POINTER_FIELDS = ['current_build', 'built_at', 'resolutions', 'windows', 'parents_path', 'index_path', 'credit'];

/** GET current.json: the tiny pointer to the live build (Cache-Control max-age 60). */
export async function fetchPointer({ base = TILES_BASE, fetch: fetchFn = defaultFetch, signal } = {}) {
  const res = await fetchFn(urlFor('current.json', base), { signal });
  if (!res.ok) throw new TilesError(`current.json answered HTTP ${res.status}`, { status: res.status });
  const pointer = await res.json();
  for (const field of POINTER_FIELDS) {
    if (pointer?.[field] === undefined) throw new TilesError(`current.json is missing "${field}"`);
  }
  return pointer;
}

/**
 * GET the build's parents.json: for each resolution, the parent ids that have
 * an object in one window. Returns {2: Set, 4: Set, 6: Set, 8: Set} (a
 * resolution the file does not list gets an empty Set). The served shape is
 * `{parents: {<window>: {"6": [...]}}}` (archive-spec 5.4); a flat
 * `{parents: {"6": [...]}}` or `{"6": [...]}` is also accepted.
 */
export async function fetchParents(pointer, { window = 'all', base = TILES_BASE, fetch: fetchFn = defaultFetch, signal } = {}) {
  const res = await fetchFn(urlFor(pointer.parents_path, base), { signal });
  if (!res.ok) throw new TilesError(`parents.json answered HTTP ${res.status}`, { status: res.status });
  const body = await res.json();
  const top = body?.parents ?? body;
  const lists = top?.[window] ?? top;
  const out = {};
  for (const r of RESOLUTIONS) out[r] = new Set(Array.isArray(lists?.[r]) ? lists[r] : []);
  return out;
}

// ---------------------------------------------------------------------------
// Zoom ladder and paths

/** Map zoom to tile resolution: 0-4 -> 2, 5-7 -> 4, 8-10 -> 6, 11+ -> 8. */
export function resForZoom(z) {
  if (!(z >= 5)) return 2;
  if (z < 8) return 4;
  if (z < 11) return 6;
  return 8;
}

/**
 * The parent resolution of a tile resolution: res - 4 (r4 -> 0, r6 -> 2, r8 -> 4).
 * Res 2 has no parent resolution (-2): its one object is "all-cells".
 */
export function parentRes(res) {
  return res - 4;
}

/** Path of one tile object, relative to TILES_BASE. Res 2 ignores `parent` ("all-cells"). */
export function tilePath(build, res, window, parent) {
  const name = res === 2 ? RES2_PARENT : parent;
  if (!name) throw new TilesError(`tilePath: res ${res} needs a parent cell`);
  const b = String(build).startsWith('b') ? build : `b${build}`;
  return `${b}/r${res}/${window}/${name}.json`;
}

// ---------------------------------------------------------------------------
// Windows (D16)

/** The window ids the archive publishes: "all", "recent5y" and one "y<YYYY>" per calendar year. */
export const ALL_WINDOW = 'all';
export const RECENT_WINDOW = 'recent5y';

/** Calendar year of a year window ("y2025" -> 2025), else null. */
export function windowYear(id) {
  const m = /^y(\d{4})$/.exec(String(id ?? ''));
  return m ? Number(m[1]) : null;
}

const yearOf = (today) => {
  const d = today instanceof Date ? today : new Date(today);
  return Number.isNaN(d.getTime()) ? new Date().getUTCFullYear() : d.getUTCFullYear();
};

/**
 * The window the map opens on: the latest COMPLETE calendar year present (y2025
 * on 2026-10-23), else the latest year window present, else "all" (else the
 * first window listed). `today` is injectable for tests.
 */
export function defaultWindow(windows, today = new Date()) {
  const list = Array.isArray(windows) ? windows : [];
  const years = list.map(windowYear).filter((y) => y !== null).sort((a, b) => b - a);
  const current = yearOf(today);
  const complete = years.find((y) => y < current);
  if (complete !== undefined) return `y${complete}`;
  if (years.length > 0) return `y${years[0]}`;
  if (list.includes(ALL_WINDOW)) return ALL_WINDOW;
  return list[0] ?? ALL_WINDOW;
}

/**
 * Human label for a window: "2025", "2026 (to date)" for the current calendar
 * year, "Last 5 years", "All years (2011–2026)" (span derived from the year
 * windows in `windows`; plain "All years" when there are none).
 */
export function windowLabel(id, { windows = [], today = new Date() } = {}) {
  const y = windowYear(id);
  if (y !== null) return y === yearOf(today) ? `${y} (to date)` : String(y);
  if (id === RECENT_WINDOW) return 'Last 5 years';
  if (id === ALL_WINDOW) {
    const years = windows.map(windowYear).filter((v) => v !== null);
    return years.length > 0 ? `All years (${Math.min(...years)}–${Math.max(...years)})` : 'All years';
  }
  return String(id ?? '');
}

/** Select options [{id, label}] for the published windows: years newest first, then Last 5 years, then All years. */
export function windowOptions(windows, today = new Date()) {
  const list = [...new Set(Array.isArray(windows) ? windows : [])];
  const rank = (id) => {
    const y = windowYear(id);
    if (y !== null) return [0, -y];
    if (id === RECENT_WINDOW) return [1, 0];
    if (id === ALL_WINDOW) return [2, 0];
    return [3, 0];
  };
  list.sort((a, b) => {
    const [ga, va] = rank(a);
    const [gb, vb] = rank(b);
    return ga - gb || va - vb;
  });
  return list.map((id) => ({ id, label: windowLabel(id, { windows: list, today }) }));
}

// ---------------------------------------------------------------------------
// Resolution per window

/**
 * Resolutions a window can serve, ascending. `parentsByWindow` is
 * `{[window]: {2: Set, 4: Set, 6: Set, 8: Set}}` (the fetchParents result per
 * window). Year windows are published at res 2/4/6 only (D7), so for them the
 * parents file decides: a resolution counts when it lists at least one parent.
 * "all" and "recent5y" are trusted from `declared` (the pointer's
 * `resolutions`); an empty parent list there just means no data in view.
 */
export function availableRes(parentsByWindow, window, declared = RESOLUTIONS) {
  const lists = parentsByWindow?.[window];
  const isYear = windowYear(window) !== null;
  return [...declared]
    .filter((r) => (isYear ? (lists?.[r]?.size ?? 0) > 0 : true))
    .sort((a, b) => a - b);
}

/**
 * Clamp a wanted resolution to one that exists: itself, else the finest
 * available below it (zoom 11+ on a year window stays at res 6), else the
 * coarsest above it. An empty `available` leaves `res` unchanged.
 */
export function clampRes(res, available) {
  const list = [...(available ?? [])].sort((a, b) => a - b);
  if (list.length === 0 || list.includes(res)) return res;
  const below = list.filter((r) => r < res);
  return below.length > 0 ? below[below.length - 1] : list[0];
}

// ---------------------------------------------------------------------------
// Viewport -> parents

/** bbox is [west, south, east, north] in degrees (or {west,south,east,north}). east < west = crosses 180. */
function normaliseBbox(bbox) {
  const [w, s, e, n] = Array.isArray(bbox) ? bbox : [bbox.west, bbox.south, bbox.east, bbox.north];
  const clampLat = (v) => Math.max(-89.9, Math.min(89.9, v));
  return { w, s: clampLat(Math.min(s, n)), e, n: clampLat(Math.max(s, n)) };
}

const wrapLng = (lng) => ((((lng + 180) % 360) + 360) % 360) - 180;

/**
 * Split a bbox into non-wrapping boxes of at most 90 degrees of longitude
 * (polygonToCells misbehaves on huge polygons, and east < west means the view
 * crosses the antimeridian). Longitudes stay within [-180, 180].
 */
function splitBbox({ w, s, e, n }) {
  let east = e;
  if (east < w) east += 360; // crosses 180
  if (east - w > 360) east = w + 360;
  if (east === w) return [{ w, e: w, s, n }];
  const out = [];
  let a = w;
  while (a < east) {
    // cut at the next antimeridian and at 90 degree chunks
    const b = Math.min(east, a + 90);
    out.push(...splitSpan(wrapLng(a), wrapLng(a) + (b - a), s, n));
    a = b;
  }
  return out;
}

function splitSpan(w, e, s, n) {
  if (e <= 180) return [{ w, e, s, n }];
  return [{ w, e: 180, s, n }, { w: -180, e: e - 360, s, n }];
}

function sampleEdges({ w, s, e, n }, step) {
  const pts = [];
  const nx = Math.min(400, Math.max(1, Math.ceil((e - w) / step)));
  const ny = Math.min(400, Math.max(1, Math.ceil((n - s) / step)));
  for (let i = 0; i <= nx; i += 1) {
    const lng = w + ((e - w) * i) / nx;
    pts.push([s, lng], [n, lng]);
  }
  for (let j = 0; j <= ny; j += 1) {
    const lat = s + ((n - s) * j) / ny;
    pts.push([lat, w], [lat, e]);
  }
  return pts;
}

/**
 * Parent cells (at res - 4) whose area touches the viewport, as an array of
 * ids ("all-cells" for res 2). Method: polygonToCells (cells whose centre is
 * inside the view) UNION the cells that contain sampled points along the view
 * edge, so a large parent that overlaps the view without its centre inside is
 * still found. When `parentsSet` is given the result is filtered to parents
 * that have an object (a parent with no data is absent, never an error).
 */
export function parentsInView(bbox, res, parentsSet) {
  if (res === 2) return [RES2_PARENT];
  const p = parentRes(res);
  const found = new Set();
  const edgeDeg = getHexagonEdgeLengthAvg(p, 'km') / 111.32 / 2;
  const step = Math.max(edgeDeg, 1e-4);
  for (const box of splitBbox(normaliseBbox(bbox))) {
    const ring = [[box.w, box.s], [box.e, box.s], [box.e, box.n], [box.w, box.n], [box.w, box.s]];
    try {
      for (const c of polygonToCells(ring, p, true)) found.add(c);
    } catch {
      // degenerate (zero-area) box: the edge samples below still cover it
    }
    for (const [lat, lng] of sampleEdges(box, step)) found.add(latLngToCell(lat, lng, p));
  }
  const all = [...found].sort();
  return parentsSet ? all.filter((c) => parentsSet.has(c)) : all;
}

// ---------------------------------------------------------------------------
// Tile cache

function emptyTile(path) {
  const m = /(?:^|\/)r(\d+)\/([^/]+)\/([^/]+)\.json$/.exec(path);
  return {
    schema: 'tiles/h3/v1',
    res: m ? Number(m[1]) : null,
    window: m ? m[2] : null,
    parent: m ? m[3] : null,
    empty: true,
    records: [],
  };
}

/**
 * LRU cache of tile objects, keyed by path. get(path, signal):
 * - concurrent callers for one path share a single request;
 * - an aborted signal rejects THAT caller with AbortError; the shared request
 *   is cancelled only when every caller has aborted, and an aborted or failed
 *   request is never stored (the next get retries);
 * - HTTP 400 and 404 (Supabase answers 400 for a missing object) resolve to an
 *   empty tile `{records: [], empty: true}`, which is cached: builds are
 *   immutable.
 */
export function createTileCache({ max = 64, fetch: fetchFn = defaultFetch, base = TILES_BASE } = {}) {
  const store = new Map(); // insertion order = recency (oldest first)
  const inflight = new Map();

  const remember = (path, tile) => {
    store.delete(path);
    store.set(path, tile);
    while (store.size > max) store.delete(store.keys().next().value);
  };

  async function load(path, signal) {
    const res = await fetchFn(urlFor(path, base), { signal });
    if (res.status === 400 || res.status === 404) return emptyTile(path);
    if (!res.ok) throw new TilesError(`${path} answered HTTP ${res.status}`, { status: res.status });
    const tile = await res.json();
    if (!Array.isArray(tile?.records)) throw new TilesError(`${path} is not a tile object (no records array)`);
    return tile;
  }

  function get(path, signal) {
    if (signal?.aborted) return Promise.reject(abortError());
    if (store.has(path)) {
      const tile = store.get(path);
      remember(path, tile); // touch
      return Promise.resolve(tile);
    }
    let entry = inflight.get(path);
    if (!entry) {
      const controller = new AbortController();
      entry = { controller, subscribers: 0, promise: null };
      entry.promise = load(path, controller.signal).then(
        (tile) => {
          if (inflight.get(path) === entry) inflight.delete(path);
          if (!controller.signal.aborted) remember(path, tile);
          return tile;
        },
        (err) => {
          if (inflight.get(path) === entry) inflight.delete(path);
          throw err;
        },
      );
      entry.promise.catch(() => {}); // callers handle it; never an unhandled rejection
      inflight.set(path, entry);
    }
    const shared = entry;
    shared.subscribers += 1;
    return new Promise((resolve, reject) => {
      let settled = false;
      const release = () => {
        if (settled) return false;
        settled = true;
        signal?.removeEventListener('abort', onAbort);
        shared.subscribers -= 1;
        return true;
      };
      function onAbort() {
        if (!release()) return;
        if (shared.subscribers === 0) {
          if (inflight.get(path) === shared) inflight.delete(path);
          shared.controller.abort();
        }
        reject(abortError());
      }
      signal?.addEventListener('abort', onAbort);
      shared.promise.then(
        (tile) => { if (release()) resolve(tile); },
        (err) => { if (release()) reject(err); },
      );
    });
  }

  return {
    get,
    has: (path) => store.has(path),
    get size() { return store.size; },
    clear() { store.clear(); },
  };
}

// ---------------------------------------------------------------------------
// Records, statistics

/**
 * Records whose cell CENTRE lies inside bbox ([w, s, e, n]; east < west =
 * crosses 180), optionally only one unit ("cpm" or "usv"). `tiles` is one
 * tile object or an array of them. Records are returned as stored (not copied).
 */
export function recordsInView(tiles, bbox, unit) {
  const list = Array.isArray(tiles) ? tiles : [tiles];
  const { w, s, e, n } = normaliseBbox(bbox);
  const wraps = e < w;
  const out = [];
  for (const tile of list) {
    for (const rec of tile?.records ?? []) {
      if (unit && rec.unit !== unit) continue;
      const [lat, lng] = cellToLatLng(rec.h3);
      if (lat < s || lat > n) continue;
      const inLng = wraps ? (lng >= w || lng <= e) : (lng >= w && lng <= e);
      if (inLng) out.push(rec);
    }
  }
  return out;
}

const finite = (values) => values.filter((v) => typeof v === 'number' && Number.isFinite(v));

/**
 * k-class quantile breaks: the k - 1 interior cut points, ascending, using
 * linear interpolation between order statistics. Non-finite values are
 * ignored; no values (or k < 2) gives [].
 */
export function quantileBreaks(values, k) {
  const v = finite(values).sort((a, b) => a - b);
  if (v.length === 0 || !(k >= 2)) return [];
  const out = [];
  for (let i = 1; i < k; i += 1) {
    const pos = (v.length - 1) * (i / k);
    const lo = Math.floor(pos);
    const hi = Math.ceil(pos);
    out.push(v[lo] + (v[hi] - v[lo]) * (pos - lo));
  }
  return out;
}

/**
 * Histogram as [{x0, x1, count}], `bins` equal-width bins (default 12), the
 * last bin closed on the right. With {log: true} (default) bins are equal in
 * log10 and ONLY finite values > 0 are counted: zeros, negatives, NaN and
 * Infinity cannot be placed on a log axis and are dropped, so the counts sum
 * to the number of finite positive values. With {log: false} every finite
 * value is counted. All values equal gives bins spanning value +/- 10%.
 */
export function histogram(values, { log = true, bins = 12 } = {}) {
  const v = finite(values).filter((x) => (log ? x > 0 : true));
  if (v.length === 0 || !(bins >= 1)) return [];
  let min = Infinity;
  let max = -Infinity;
  for (const x of v) { if (x < min) min = x; if (x > max) max = x; }
  if (min === max) {
    const pad = log ? min * 0.1 : Math.abs(min) * 0.1 || 0.5;
    min -= pad;
    max += pad;
  }
  const f = log ? Math.log10 : (x) => x;
  const inv = log ? (x) => 10 ** x : (x) => x;
  const lo = f(min);
  const step = (f(max) - lo) / bins;
  const out = Array.from({ length: bins }, (_, i) => ({
    x0: i === 0 ? min : inv(lo + step * i),
    x1: i === bins - 1 ? max : inv(lo + step * (i + 1)),
    count: 0,
  }));
  for (const x of v) {
    const i = Math.min(bins - 1, Math.max(0, Math.floor((f(x) - lo) / step)));
    out[i].count += 1;
  }
  return out;
}

// ---------------------------------------------------------------------------
// Diverging colour (D16)

/**
 * ColorBrewer RdYlBu reversed, 11 colours blue to red; the light-yellow middle
 * (#ffffbf) is the reference median (the Japan median, D17). Colour-blind safe, so every theme uses it.
 */
export const DIVERGING_RAMP = Object.freeze([
  '#313695', '#4575b4', '#74add1', '#abd9e9', '#e0f3f8', '#ffffbf',
  '#fee090', '#fdae61', '#f46d43', '#d73027', '#a50026',
]);

function quantileSorted(sorted, q) {
  const pos = (sorted.length - 1) * q;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}

/**
 * Diverging position of a value against a scale. Only finite values > 0 shape
 * a scale (cpm spans orders of magnitude, so the mapping is a log ratio).
 *   median = p50 of the values; lo / hi = their 5th / 95th percentiles.
 *   position(v) = 0.5 + 0.5 * clip(ln(v / median) / ln(hi / median), 0, 1)   for v >= median
 *               = 0.5 - 0.5 * clip(ln(median / v) / ln(median / lo), 0, 1)   for v <  median
 * so 0.5 is exactly the median, lo maps to 0 and hi to 1, and anything beyond
 * is clipped (one outlier cannot wash out the map). Edge cases: no positive
 * values or all values equal -> everything at 0.5; a value <= 0 -> 0; a
 * non-finite value -> 0.5. Returns {median, lo, hi, position}.
 *
 * `fixed` (optional, D17) is a ready-made {median, lo, hi}, e.g. the national
 * reference from nationalReference(): when its median is a finite number > 0
 * the scale uses it and ignores `values`, so positions no longer depend on
 * what is on screen. A fixed lo or hi that is missing or not finite collapses
 * that side to the median.
 */
export function divergingScale(values, fixed = null) {
  let median;
  let lo;
  let hi;
  if (fixed && Number.isFinite(fixed.median) && fixed.median > 0) {
    median = fixed.median;
    lo = Number.isFinite(fixed.lo) && fixed.lo > 0 ? fixed.lo : median;
    hi = Number.isFinite(fixed.hi) && fixed.hi > 0 ? fixed.hi : median;
  } else {
    const v = finite(values).filter((x) => x > 0).sort((a, b) => a - b);
    if (v.length === 0) return { median: null, lo: null, hi: null, position: () => 0.5 };
    median = quantileSorted(v, 0.5);
    lo = quantileSorted(v, 0.05);
    hi = quantileSorted(v, 0.95);
  }
  const up = hi > median ? Math.log(hi / median) : 0;
  const down = lo < median ? Math.log(median / lo) : 0;
  const clip01 = (t) => Math.min(1, Math.max(0, t));
  const position = (x) => {
    if (typeof x !== 'number' || !Number.isFinite(x)) return 0.5;
    if (x <= 0) return 0;
    if (x === median) return 0.5;
    if (x > median) return up > 0 ? 0.5 + 0.5 * clip01(Math.log(x / median) / up) : 1;
    return down > 0 ? 0.5 - 0.5 * clip01(Math.log(median / x) / down) : 0;
  };
  return { median, lo, hi, position };
}

// ---------------------------------------------------------------------------
// National reference (D17): the interim midpoint of the diverging scale

/**
 * A coarse, hand-drawn outline of the Japanese archipelago as a GeoJSON ring
 * ([lng, lat], closed): Hokkaido, Honshu, Shikoku, Kyushu and the Ryukyu arc to
 * Okinawa and the Yaeyama islands. It is deliberately generous over open sea
 * (cells there hold no readings) and deliberately stays off the Korean
 * peninsula, Sakhalin / the Russian mainland and China: its north edge stops at
 * 45.75 N (Sakhalin starts at about 45.9 N), its Tsushima-strait edge runs from
 * 129.2 E 33.9 N to 130.9 E 35.0 N (Busan sits at 129.08 E 35.18 N, to the
 * north-west of it) and its Sea of Japan edge keeps well east of Vladivostok.
 * It is a reference region for a statistic, not a boundary of any country.
 */
export const JAPAN_POLYGON = Object.freeze([
  [141.0, 45.75], [142.3, 45.75], [145.9, 44.6], [146.0, 43.0], [143.8, 41.6],
  [142.6, 39.0], [141.9, 36.2], [141.0, 34.5], [137.0, 33.4], [134.5, 32.9],
  [132.6, 32.4], [131.9, 30.8], [130.9, 29.8], [129.0, 26.0], [127.5, 25.4],
  [125.0, 24.2], [122.8, 24.0], [122.8, 25.2], [126.8, 26.0], [126.8, 27.5],
  [128.4, 29.3], [128.2, 32.9], [129.2, 33.9], [130.9, 35.0], [133.8, 36.8],
  [137.6, 38.2], [139.0, 41.0], [139.0, 43.5], [141.0, 45.75],
].map((pt) => Object.freeze(pt)));

/** [west, south, east, north] of JAPAN_POLYGON. */
export const JAPAN_BBOX = Object.freeze([
  Math.min(...JAPAN_POLYGON.map((p) => p[0])), Math.min(...JAPAN_POLYGON.map((p) => p[1])),
  Math.max(...JAPAN_POLYGON.map((p) => p[0])), Math.max(...JAPAN_POLYGON.map((p) => p[1])),
]);

/** Ray-casting point-in-polygon: is (lng, lat) inside `ring` (array of [lng, lat], closed or not)? */
export function pointInPolygon(lng, lat, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    if ((yi > lat) !== (yj > lat) && lng < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

/** Is (lng, lat) inside JAPAN_POLYGON? */
export function inJapan(lng, lat) {
  return pointInPolygon(lng, lat, JAPAN_POLYGON);
}

let japanCellSet = null;

/** The res-4 cells whose centre is inside JAPAN_POLYGON, as a Set of ids (computed once, then memoised). */
export function japanCells(res = 4) {
  if (res !== 4) return new Set(polygonToCells([JAPAN_POLYGON.map((p) => [...p])], res, true));
  if (!japanCellSet) japanCellSet = new Set(polygonToCells([JAPAN_POLYGON.map((p) => [...p])], 4, true));
  return japanCellSet;
}

/**
 * The national (Japan) reference for the diverging colour scale, derived from
 * res-4 tile objects (one tile or an array): over the records of `unit` whose
 * cell is in japanCells(4) and whose p50 is finite and > 0,
 *   median = median of those cells' p50
 *   lo / hi = their 5th / 95th percentiles (same linear-interpolation quantile
 *             divergingScale uses)
 *   n_cells = how many cells that is.
 * No such cell gives {median: null, lo: null, hi: null, n_cells: 0}. This is a
 * statistic of derived hexagon medians, not a raw Safecast reading; it is the
 * interim stand-in for a global historical median.
 */
export function nationalReference(tiles, unit) {
  const list = Array.isArray(tiles) ? tiles : [tiles];
  const cells = japanCells(4);
  const p50s = [];
  for (const tile of list) {
    for (const rec of tile?.records ?? []) {
      if (unit && rec.unit !== unit) continue;
      if (!cells.has(rec.h3)) continue;
      if (typeof rec.p50 === 'number' && Number.isFinite(rec.p50) && rec.p50 > 0) p50s.push(rec.p50);
    }
  }
  if (p50s.length === 0) return { median: null, lo: null, hi: null, n_cells: 0 };
  p50s.sort((a, b) => a - b);
  return {
    median: quantileSorted(p50s, 0.5),
    lo: quantileSorted(p50s, 0.05),
    hi: quantileSorted(p50s, 0.95),
    n_cells: p50s.length,
  };
}

/**
 * Fetch (through `cache`, from createTileCache) the res-4 tiles of one window
 * that cover JAPAN_POLYGON: the res-0 parents touching JAPAN_BBOX, filtered to
 * those listed in `parentsSet` (the window's res-4 parent list). Returns an
 * array of tile objects (empty when the window lists none there).
 */
export function fetchNationalTiles({ cache, build, window, parentsSet, signal }) {
  const parents = parentsInView(JAPAN_BBOX, 4, parentsSet);
  return Promise.all(parents.map((p) => cache.get(tilePath(build, 4, window, p), signal)));
}

// ---------------------------------------------------------------------------
// Geometry

/**
 * GeoJSON Polygon `coordinates` ([ring]) for an H3 cell, [lng, lat], closed.
 * Longitudes are made continuous along the ring (a cell crossing 180 gets
 * longitudes beyond +/-180 instead of a world-spanning jump), which MapLibre
 * draws correctly. Cells containing a pole are not handled (no archive data).
 */
export function cellPolygon(h3) {
  const raw = cellToBoundary(h3, true);
  const ring = [];
  let prev = null;
  for (const [lng0, lat] of raw) {
    let lng = lng0;
    if (prev !== null) {
      while (lng - prev > 180) lng -= 360;
      while (lng - prev < -180) lng += 360;
    }
    ring.push([lng, lat]);
    prev = lng;
  }
  const [fx, fy] = ring[0];
  const [lx, ly] = ring[ring.length - 1];
  if (fx !== lx || fy !== ly) ring.push([fx, fy]);
  return [ring];
}

// ---------------------------------------------------------------------------
// Units

const UNIT_LABELS = Object.freeze({
  cpm: { unit_label: 'CPM', unit_long: 'counts per minute (cpm), as published' },
  usv: { unit_label: 'µSv/h', unit_long: 'µSv/h, as published by the device' },
});

/**
 * Tiles are already normalised (cpm and usv, never converted between each
 * other), so the numbers pass through unchanged. Adds display labels. If a
 * record carries `normalised_from: "nSv/h"` the long label says the value was
 * divided by 1000. (Today's tiles carry that fact only in the tile-level
 * `note`, not per record.)
 */
export function normaliseUnit(record) {
  const base = UNIT_LABELS[record.unit];
  if (!base) return { ...record, unit_label: String(record.unit), unit_long: String(record.unit) };
  if (record.unit === 'usv' && record.normalised_from === 'nSv/h') {
    return {
      ...record,
      unit_label: base.unit_label,
      unit_long: 'µSv/h, derived from nSv/h by dividing by 1000 (not a raw reading)',
    };
  }
  return { ...record, ...base };
}
