# hexagon-maps — reference snippets

Copied from the real module (`app/modules/archive/`, `app/modules/lib/tiles.js`,
`app/insights-embed.jsx`) as of 2026-10-24. If the source differs, the source
wins. Data: Safecast (CC0), <https://safecast.org>.

## Tile / API record (one per cell and unit)

```json
{ "h3": "862f5a32fffffff", "unit": "cpm", "n": 1840, "n_devices": 12, "n_device_null": 0,
  "mean": 31.4, "p50": 29.0, "p95": 52.0, "min": 8, "max": 410,
  "last_captured_at": "2026-10-23T09:12:00Z" }
```

## GeoJSON feature (HexMap.jsx `toFeatureCollection`)

```js
{
  type: 'Feature',
  properties: { h3: r.h3, rank: r.rank, pos: r.pos, p50: r.p50, n: r.n },
  geometry: { type: 'Polygon', coordinates: cellPolygon(r.h3) }, // cached per cell id
}
// source: map.addSource('hex', { type: 'geojson', data: EMPTY_FC, promoteId: 'h3' });
```

`pos` is 0..1 from `divergingScale(...).position(p50)`; 0.5 is the reference.

## fill-color expression (HexMap.jsx `fillColorExpression`)

Colour from `pos` over the ramp, alpha from `n` (sqrt, 0.35 to 0.9), hover boost.

```js
function fillColorExpression(colors) {
  const last = colors.length - 1;
  const interp = ['interpolate', ['linear'], ['coalesce', ['get', 'pos'], 0]];
  colors.forEach((c, i) => { interp.push(i / last, ['to-color', c]); });
  const nAlpha = ['interpolate', ['linear'], ['sqrt', ['to-number', ['get', 'n'], 1]], 1, 0.35, 100, 0.9];
  const hoverBoost = ['case', ['boolean', ['feature-state', 'hover'], false], 1.25, 1];
  const rgba = (i) => ['at', i, ['to-rgba', ['var', 'c']]];
  return ['let', 'c', interp,
    ['rgba', rgba(0), rgba(1), rgba(2), ['*', rgba(3), ['min', 1, ['*', nAlpha, hoverBoost]]]]];
}
```

Hover / selected are feature-state, never data updates:

```js
map.setFeatureState({ source: 'hex', id: h3 }, { hover: true });
// line-width: ['case', ['boolean', ['feature-state', 'hover'], false], 2, 0.6]
```

## Lazy MapLibre and the version 6 worker

```js
// maplibreWorker.js
export { default } from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';

// inside an effect
const [mod, { default: workerUrl }] = await Promise.all([
  import('maplibre-gl'),
  import('./maplibreWorker.js'),
  import('maplibre-gl/dist/maplibre-gl.css'),
]);
const ml = mod.default && mod.default.Map ? mod.default : mod;
(mod.setWorkerUrl || ml.setWorkerUrl)?.(workerUrl);
const map = new ml.Map({ container: root, style: { version: 8, sources: {}, layers: [] },
  center: [138.6, 37.4], zoom: 5, attributionControl: false, dragRotate: false, maxZoom: 18 });
map.addControl(new ml.AttributionControl({ compact: false, customAttribution: HEXAGON_CREDIT }), 'bottom-right');
```

Shadow-root embed (CSS must be injected into the shadow root):

```js
import maplibreCss from 'maplibre-gl/dist/maplibre-gl.css?inline';
import hexmapCss from './modules/archive/hexmap.css?inline';
```

## View snapshot: both events

```js
const snapshot = () => {
  const b = map.getBounds();
  setMapView({ zoom: map.getZoom(), bbox: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()] });
};
map.on('moveend', snapshot);
map.on('resize', snapshot); // container size changes fire 'resize', not 'moveend'
```

## Data hook skeleton (useHexTiles.js shape)

```js
export function useHexTiles(view, { unit = 'cpm', debounceMs = 250, fetchImpl } = {}) {
  const [target, setTarget] = useState(null);
  const first = useRef(true);
  useEffect(() => {                       // debounce: first view at once
    if (!view?.bbox) return undefined;
    if (first.current) { first.current = false; setTarget(view); return undefined; }
    const t = setTimeout(() => setTarget(view), debounceMs);
    return () => clearTimeout(t);
  }, [view, debounceMs]);

  useEffect(() => {                       // one AbortController per view
    if (!target) return undefined;
    const ctl = new AbortController();
    const res = resForZoom(target.zoom);
    fetchHexes({ res, bbox: target.bbox, unit, signal: ctl.signal }) // your lib/<feature>.js
      .then((records) => { if (!ctl.signal.aborted) setLoaded({ res, records, ...target }); })
      .catch((err) => { if (err?.name !== 'AbortError' && !ctl.signal.aborted) setError(err.message); });
    return () => ctl.abort();
  }, [target, unit]);
  // derive: recordsInView(...), then pos = divergingScale(REFERENCE).position(r.p50)
  // return { status, error, records, scale, res, window, bbox, build, ... }
}
```

Return shape to keep: `status` (`loading|ready|empty|error`), `error`, `records`
(each `normaliseUnit(r)` plus `pos`), `scale` (`{median, lo, hi}` of the
reference), `res`, `window`, `zoom`, `bbox`.

## Test mocks (app/tests/hexmap.test.jsx)

```js
vi.mock('../modules/archive/maplibreWorker.js', () => ({ default: 'maplibre-worker.js' }));
vi.mock('maplibre-gl', () => ({
  default: { Map: fake.FakeMap, AttributionControl: fake.Control, NavigationControl: fake.Control },
  setWorkerUrl: fake.setWorkerUrl,
}));
// FakeMap records addSource / addLayer / setData / setFeatureState and exposes fire(type, layer, event)
```
