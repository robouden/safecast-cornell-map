// HistoricalMapPage.jsx — the historical hexagon map page (T-042 / M-04).
//
// Map on the left with a floating legend, a side panel on the right (cell card,
// distribution card, source note), and a stats dock for the hovered hexagon.
// On a phone (< 720 px) the panel stacks under the map.
//
// Hash parameters (#historical?...): theme=light|dark|colour-safe, lat, lng, z
// (initial view), cell=<h3 id> (preselect once its tile is on screen),
// window=all|recent5y|y2024 (time window; default the latest complete calendar
// year the build publishes). A `color=` parameter from the retired Rank mode is
// ignored. Props `theme`, `initialView` and `today` (tests: the date the default
// window is computed from) win over the hash.
//
// Every number shown comes from the published tiles (derived aggregates of
// Safecast readings). Data: Safecast (CC0), https://safecast.org
import React, { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { MotionConfig } from 'motion/react';
import { cellToParent, getResolution } from 'h3-js';
import { RES2_PARENT, normaliseUnit, tilePath, windowLabel } from '../lib/tiles.js';
import { BASEMAPS, DEFAULT_BASEMAP } from './basemaps.js';
import CellCard, { formatDate, formatInt, formatStat } from './CellCard.jsx';
import DistributionCard from './DistributionCard.jsx';
import Legend from './Legend.jsx';
import SourceNote from './SourceNote.jsx';

const HexMap = lazy(() => import('./HexMap.jsx'));

export const BASEMAP_KEY = 'safecast.historical.basemap';
const WINDOW_RE = /^(all|recent5y|y\d{4})$/;
const THEMES = ['light', 'dark', 'colour-safe'];
const THEME_ALIASES = { 'color-safe': 'colour-safe', colorblind: 'colour-safe', 'colour-blind': 'colour-safe' };
const DEFAULT_VIEW = Object.freeze({ center: [138.0, 37.0], zoom: 5 }); // an opening frame (Japan), not data

/** Parse `#historical?theme=...&lat=...&lng=...&z=...&cell=...`. Unknown or invalid values are dropped. */
export function parseHistoricalHash(hash) {
  const raw = String(hash ?? '').replace(/^#/, '');
  const q = raw.includes('?') ? raw.slice(raw.indexOf('?') + 1) : '';
  const p = new URLSearchParams(q);
  const out = {};
  const t = (p.get('theme') ?? '').toLowerCase();
  const theme = THEME_ALIASES[t] ?? t;
  if (THEMES.includes(theme)) out.theme = theme;
  const num = (k, lo, hi) => {
    const v = p.get(k);
    const n = v === null || v.trim() === '' ? NaN : Number(v);
    return Number.isFinite(n) && n >= lo && n <= hi ? n : undefined;
  };
  const lat = num('lat', -90, 90);
  const lng = num('lng', -180, 180);
  const z = num('z', 0, 22);
  if (lat !== undefined && lng !== undefined) out.view = { center: [lng, lat], zoom: z ?? DEFAULT_VIEW.zoom };
  else if (z !== undefined) out.view = { center: [...DEFAULT_VIEW.center], zoom: z };
  const cell = p.get('cell');
  if (cell && /^[0-9a-f]{15}$/i.test(cell)) out.cell = cell.toLowerCase();
  const win = (p.get('window') ?? '').trim();
  if (WINDOW_RE.test(win)) out.window = win;
  return out;
}

function readStoredBasemap() {
  try {
    const v = globalThis.localStorage?.getItem(BASEMAP_KEY);
    return v && BASEMAPS[v] ? v : null;
  } catch { return null; }
}
function storeBasemap(id) {
  try { globalThis.localStorage?.setItem(BASEMAP_KEY, id); } catch { /* per-viewer convenience only */ }
}
function systemPrefersDark() {
  try { return Boolean(globalThis.matchMedia?.('(prefers-color-scheme: dark)').matches); } catch { return false; }
}

function Skeleton() {
  return <div className="skel" aria-hidden="true">{Array.from({ length: 18 }, (_, i) => <i key={i} />)}</div>;
}

export default function HistoricalMapPage({ initialView, theme, today }) {
  const [params, setParams] = useState(() => parseHistoricalHash(globalThis.location?.hash));
  useEffect(() => {
    const onHash = () => setParams(parseHistoricalHash(globalThis.location?.hash));
    globalThis.addEventListener?.('hashchange', onHash);
    return () => globalThis.removeEventListener?.('hashchange', onHash);
  }, []);

  const themeName = theme ?? params.theme ?? (systemPrefersDark() ? 'dark' : 'light');
  const [view0] = useState(() => initialView ?? params.view ?? DEFAULT_VIEW);

  const [chosenBasemap, setChosenBasemap] = useState(readStoredBasemap);
  const basemap = chosenBasemap ?? (themeName === 'dark' ? 'darkGray' : DEFAULT_BASEMAP);
  const onBasemapChange = useCallback((id) => { if (BASEMAPS[id]) { setChosenBasemap(id); storeBasemap(id); } }, []);

  // Window: the hash picks one; otherwise the map opens on its default (latest complete year). Not persisted.
  const [chosenWindow, setChosenWindow] = useState(params.window ?? null);
  const onWindowChange = useCallback((w) => { setChosenWindow(w); setSelected(null); setHovered(null); }, []);

  const [unit, setUnit] = useState('cpm');
  const [selected, setSelected] = useState(null); // { record, meta }
  const [hovered, setHovered] = useState(null);
  const [data, setData] = useState({ status: 'loading', records: [] });
  const [retryToken, setRetryToken] = useState(0);
  const preselect = useRef(params.cell ?? null);

  const onUnitChange = useCallback((u) => { setUnit(u); setSelected(null); setHovered(null); }, []);
  const onCellClick = useCallback((record, meta) => setSelected({ record, meta }), []);
  const onViewData = useCallback((v) => setData(v ?? { status: 'loading', records: [] }), []);

  // &cell=<h3>: select it once a view containing it is ready (once).
  useEffect(() => {
    const id = preselect.current;
    if (!id || data.status !== 'ready') return;
    const rec = (data.records ?? []).find((r) => r.h3 === id);
    if (!rec) return;
    preselect.current = null;
    const res = data.res ?? getResolution(id);
    let path;
    try {
      const parent = res === 2 ? RES2_PARENT : cellToParent(id, res - 4);
      path = tilePath(data.build, res, data.window ?? 'all', parent);
    } catch { path = undefined; }
    setSelected({ record: normaliseUnit(rec), meta: { res, tilePath: path, build: data.build, window: data.window } });
  }, [data]);

  const windows = data.windows?.length ? data.windows : ['all'];
  const activeWindow = data.window ?? 'all';
  const selectedWindow = chosenWindow && windows.includes(chosenWindow) ? chosenWindow : activeWindow;
  const activeLabel = windowLabel(activeWindow, { windows, today: today ?? new Date() });
  const cellMeta = useMemo(() => (selected ? {
    ...selected.meta,
    windowLabel: windowLabel(selected.meta.window ?? activeWindow, { windows, today: today ?? new Date() }),
    reference: data.scale ?? undefined,
  } : undefined), [selected, activeWindow, windows, today, data.scale]);
  const unitLabel = unit === 'usv' ? 'µSv/h' : 'cpm';
  const records = data.records ?? [];
  const tilesOffline = data.status === 'error' && !data.pointer;
  const map = useMemo(() => (
    <Suspense fallback={null}>
      <HexMap
        initialView={view0}
        unit={unit}
        basemap={basemap}
        window={chosenWindow ?? undefined}
        today={today}
        selectedCell={selected?.record?.h3 ?? null}
        onCellClick={onCellClick}
        onCellHover={setHovered}
        onViewData={onViewData}
        retryToken={retryToken}
      />
    </Suspense>
  ), [view0, unit, basemap, chosenWindow, today, selected, onCellClick, onViewData, retryToken]);

  return (
    <MotionConfig reducedMotion="user">
      <div className="hist hist-page" data-theme={themeName}>
        <div className="hist-main">
          <section className="hist-map" aria-label="Historical hexagon map">
            <div className="hist-map-canvas">{map}</div>
            {data.status === 'loading' && <Skeleton />}
            {data.status === 'loading' && <p className="sr" role="status">Loading hexagons</p>}
            {data.status === 'empty' && (
              <div className="hist-state" role="status">
                <h2>No Safecast readings in this view</h2>
                <p className="hist-empty">Pan or zoom out to find hexagons.</p>
              </div>
            )}
            {data.status === 'error' && (
              <div className="hist-state error" role="alert">
                <h2>{tilesOffline ? 'Historical tiles unavailable' : 'Could not load hexagons'}</h2>
                <p>
                  {tilesOffline
                    ? 'The tile pointer did not answer, so no hexagons can be drawn. No placeholder data is shown.'
                    : 'The hexagons for this view could not be fetched.'}
                  {data.error?.message ? <> <span className="mono">{String(data.error.message)}</span></> : null}
                </p>
                <button type="button" className="btn" onClick={() => setRetryToken((t) => t + 1)}>Retry</button>
              </div>
            )}
            <Legend
              scale={data.scale}
              unit={unit}
              onUnitChange={onUnitChange}
              res={data.res}
              basemap={basemap}
              onBasemapChange={onBasemapChange}
              windows={windows}
              window={selectedWindow}
              onWindowChange={onWindowChange}
              today={today}
            />
          </section>

          <aside className="hist-panel" aria-label="Hexagon details">
            <header className="hist-head">
              <h1>Historical hexagons</h1>
              <p className="hist-lede">Safecast readings summarised by H3 hexagon.</p>
            </header>
            <CellCard record={selected?.record ?? null} meta={cellMeta} onClose={() => setSelected(null)} />
            <DistributionCard records={records} unit={unit} selectedCell={selected?.record?.h3 ?? null} windowLabel={activeLabel} scale={data.scale} />
            <SourceNote build={data.build} builtAt={data.builtAt} tileNote={data.tileNote} windowLabel={activeLabel} />
          </aside>
        </div>

        <footer className="hist-dock" aria-label="Hovered hexagon" aria-live="off">
          <span className="label">Hovered hexagon</span>
          {hovered ? (
            <span className="dock-vals" data-field="dock">
              <span>Median <b className="mono">{formatStat(hovered.p50)} {hovered.unit_label ?? unitLabel}</b></span>
              <span>Readings <b className="mono">{formatInt(hovered.n)}</b></span>
              <span>Last reading <b className="mono">{formatDate(hovered.last_captured_at)}</b></span>
            </span>
          ) : (
            <span className="dock-vals">Hover a hexagon to see its median, readings and last reading.</span>
          )}
          <span className="dock-credit">Derived from Safecast readings · Data: Safecast (CC0)</span>
        </footer>
      </div>
    </MotionConfig>
  );
}
