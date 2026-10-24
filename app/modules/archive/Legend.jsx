// Legend.jsx — the floating legend card of the historical map (T-042 / M-04, T-048, T-049).
//
// <Legend scale={{median, lo, hi, source}} unit="cpm" onUnitChange={fn} res={6}
//         basemap="lightGray" onBasemapChange={fn}
//         windows={['all', 'y2025', ...]} window="y2025" onWindowChange={fn} today={Date} />
//
// One colour scheme (D17): the diverging blue-to-red ramp, with three labels:
// the lowest value that still gets full blue (lo), the reference median and the
// highest (hi). The reference is the national (Japan) median of the active
// window and unit (`scale.source === 'japan'`; the card says "Japan median X
// <unit>"); if the window has no national data the hook falls back to the
// on-screen scale (`scale.source === 'screen'`) and the card says so. Rank mode
// is gone. One unit at a time (cpm | µSv/h), never both. The window select lists
// the windows current.json publishes (windows prop); if only "all" is published
// that is all it shows. Basemap and window sit under a collapsed "Map options"
// disclosure so the card covers as little of the map as possible (T-046).
//
// A minimise button (aria-label "Minimise legend" / "Expand legend",
// aria-expanded) collapses the card to just the colour bar and its three
// labels. The choice is a per-viewer convenience kept in localStorage key
// "safecast.historical.legendMin" ("1" minimised, "0" expanded); with no stored
// choice the card opens expanded on desktop and minimised on a phone
// (< 720 px wide). Data: Safecast (CC0), https://safecast.org
import React, { useCallback, useState } from 'react';
import { DIVERGING_RAMP, windowLabel as labelOfWindow, windowOptions } from '../lib/tiles.js';
import { BASEMAPS } from './basemaps.js';
import { formatEdge, formatStat } from './CellCard.jsx';

export const LEGEND_MIN_KEY = 'safecast.historical.legendMin';

export const UNITS = [
  { id: 'cpm', label: 'cpm' },
  { id: 'usv', label: 'µSv/h' },
];

function readStoredMin() {
  try {
    const v = globalThis.localStorage?.getItem(LEGEND_MIN_KEY);
    if (v === '1') return true;
    if (v === '0') return false;
    return null;
  } catch { return null; }
}
function storeMin(min) {
  try { globalThis.localStorage?.setItem(LEGEND_MIN_KEY, min ? '1' : '0'); } catch { /* per-viewer convenience only */ }
}
function isPhone() {
  try { return Boolean(globalThis.matchMedia?.('(max-width: 719px)').matches); } catch { return false; }
}

export default function Legend({
  scale = null, unit = 'cpm', onUnitChange, res, basemap, onBasemapChange,
  windows = ['all'], window: windowId = 'all', onWindowChange, today,
}) {
  const [min, setMin] = useState(() => readStoredMin() ?? isPhone());
  const toggle = useCallback(() => {
    const next = !min;
    setMin(next);
    storeMin(next);
  }, [min]);

  const unitLabel = UNITS.find((u) => u.id === unit)?.label ?? unit;
  const options = windowOptions(windows?.length ? windows : [windowId], today ?? new Date());
  const hasScale = scale && Number.isFinite(scale.median);
  const national = hasScale && scale.source === 'japan';
  const winLabel = labelOfWindow(windowId, { windows, today: today ?? new Date() });
  const middle = !hasScale ? 'median'
    : `${national ? 'Japan median' : 'on-screen median'} ${formatStat(scale.median)} ${unitLabel}`;

  return (
    <aside className="hist-legend" data-min={min ? 'true' : 'false'} aria-label="Map legend and options">
      <button
        type="button"
        className="legend-min"
        onClick={toggle}
        aria-label={min ? 'Expand legend' : 'Minimise legend'}
        aria-expanded={!min}
        title={min ? 'Expand legend' : 'Minimise legend'}
      >
        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">
          {min
            ? <path d="M3 10l5-5 5 5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            : <path d="M3 6l5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />}
        </svg>
      </button>

      {!min && (
        <div className="legend-row">
          <span className="legend-title">Median ({unitLabel})</span>
          <div className="seg" role="group" aria-label="Unit">
            {UNITS.map((u) => (
              <button key={u.id} type="button" aria-pressed={unit === u.id} onClick={() => onUnitChange?.(u.id)}>{u.label}</button>
            ))}
          </div>
        </div>
      )}

      <div
        className="ramp"
        role="img"
        aria-label={`Colour ramp from blue (below the ${national ? 'Japan' : 'on-screen'} median) to red (above it)`}
        style={{ background: `linear-gradient(to right, ${DIVERGING_RAMP.join(', ')})` }}
      />
      <div className="ramp-labels mono" data-field="diverging-labels">
        <span data-field="low">{hasScale ? formatStat(scale.lo) : 'Lower'}</span>
        <span data-field="median">{middle}</span>
        <span data-field="high">{hasScale ? formatStat(scale.hi) : 'Higher'}</span>
      </div>

      {!min && (
        <>
          {national || !hasScale ? (
            <p className="legend-note" data-field="legend-note">
              Blue below the Japan median for {winLabel}, red above. Median of 26-km hexagon medians; values in {unitLabel}.
            </p>
          ) : (
            <p className="legend-note" data-field="legend-note">
              Blue below the on-screen median, red above. Reference: on-screen median, no national data for this window. Values in {unitLabel}.
            </p>
          )}
          {Number.isInteger(res) && (
            <p className="legend-note"><span className="chip" data-field="edge">Hexagon ≈ {formatEdge(res)} edge · res {res}</span></p>
          )}

          <details className="legend-opts">
            <summary>Map options</summary>
            <div className="legend-opt">
              <span id="hist-basemap-label">Basemap</span>
              <div className="seg" role="group" aria-labelledby="hist-basemap-label">
                {Object.values(BASEMAPS).map((b) => (
                  <button key={b.id} type="button" aria-pressed={basemap === b.id} onClick={() => onBasemapChange?.(b.id)}>{b.label}</button>
                ))}
              </div>
            </div>
            <label className="legend-opt">
              <span>Window</span>
              <select value={windowId} onChange={(e) => onWindowChange?.(e.target.value)} aria-label="Time window">
                {options.map((o) => (
                  <option key={o.id} value={o.id}>{o.label}</option>
                ))}
              </select>
            </label>
          </details>
        </>
      )}
    </aside>
  );
}
