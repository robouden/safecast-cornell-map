// DistributionCard.jsx — how the on-screen hexagons' medians are spread (T-042 / M-04).
//
// <DistributionCard records={records} unit="cpm" selectedCell={h3|null} windowLabel="2025"
//                   scale={{median, lo, hi}|null} />
//   records: the tile records currently on screen, ALREADY of the active unit
//            (the card never mixes units; it does not filter by unit itself).
//   unit:    "cpm" | "usv" (label only).
// Log-x histogram (12 bins, tiles.js histogram) of each cell's p50; bars animate
// with Motion layout; the selected cell's bin is highlighted. Cells whose p50 is
// not positive cannot sit on a log axis and are left off the bars (they are
// still counted in the caption). Each bar wears the map's colour for the value at
// the centre of its bin (geometric centre on the log axis), read off the same
// fixed scale the map uses (`scale`, the national reference, D17), so the chart
// reads as the map's key. Without a usable `scale` a bar takes the mean `pos` of
// its cells, and a bar with neither stays neutral. Derived from Safecast readings (CC0).
import React, { useMemo } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import { DIVERGING_RAMP, divergingScale, histogram } from '../lib/tiles.js';
import { entryProps, formatInt, formatStat } from './CellCard.jsx';

const BINS = 12;
const UNIT_LABEL = { cpm: 'cpm', usv: 'µSv/h' };

const HEX = /^#([0-9a-f]{6})$/i;
const rgbOf = (c) => { const m = HEX.exec(c); if (!m) return null; const n = parseInt(m[1], 16); return [n >> 16, (n >> 8) & 255, n & 255]; };

/** The ramp colour at t in [0, 1]: interpolated between hex stops, nearest stop otherwise (CSS variables). */
export function rampColor(stops, t) {
  if (!stops?.length) return undefined;
  const x = Math.min(1, Math.max(0, t)) * (stops.length - 1);
  const i = Math.floor(x);
  const j = Math.min(stops.length - 1, i + 1);
  const a = rgbOf(stops[i]);
  const b = rgbOf(stops[j]);
  if (!a || !b) return stops[Math.round(x)];
  const f = x - i;
  const mix = a.map((v, k) => Math.round(v + (b[k] - v) * f));
  return `rgb(${mix.join(', ')})`;
}

function median(values) {
  const v = values.filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return null;
  const mid = v.length >> 1;
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2;
}

export default function DistributionCard({ records, unit = 'cpm', selectedCell = null, windowLabel, scale = null }) {
  const reduce = useReducedMotion();
  const list = records ?? [];
  const p50s = useMemo(() => list.map((r) => r.p50), [list]);
  const bins = useMemo(() => histogram(p50s, { log: true, bins: BINS }), [p50s]);
  const med = useMemo(() => median(p50s), [p50s]);
  const label = UNIT_LABEL[unit] ?? unit;

  const selected = selectedCell ? list.find((r) => r.h3 === selectedCell) : null;
  let selBin = -1;
  if (selected && selected.p50 > 0 && bins.length) {
    selBin = bins.findIndex((b, i) => selected.p50 >= b.x0 && (selected.p50 < b.x1 || i === bins.length - 1));
  }
  const peak = Math.max(1, ...bins.map((b) => b.count));
  // The map colour of each bin: the fixed scale's position of the bin centre, else the cells' mean map position.
  const binColors = useMemo(() => {
    if (!bins.length) return [];
    if (scale && Number.isFinite(scale.median) && scale.median > 0) {
      const { position } = divergingScale([], scale);
      return bins.map((b) => rampColor(DIVERGING_RAMP, position(Math.sqrt(b.x0 * b.x1))));
    }
    const sum = bins.map(() => 0);
    const cnt = bins.map(() => 0);
    for (const r of list) {
      if (!(r.p50 > 0) || !Number.isFinite(r.pos)) continue;
      const k = bins.findIndex((b, i) => r.p50 >= b.x0 && (r.p50 < b.x1 || i === bins.length - 1));
      if (k >= 0) { sum[k] += r.pos; cnt[k] += 1; }
    }
    return bins.map((_, k) => (cnt[k] ? rampColor(DIVERGING_RAMP, sum[k] / cnt[k]) : undefined));
  }, [bins, list, scale]);
  const transition = { duration: reduce ? 0 : 0.3, ease: [0.4, 0, 0.2, 1] };

  return (
    <motion.section className="hist-card dist-card" aria-label="Distribution of cell medians" {...entryProps(reduce)}>
      <h2>Spread of cell medians</h2>
      {list.length === 0 ? (
        <p className="hist-empty" data-field="caption">0 cells on screen</p>
      ) : (
        <>
          <figure
            className="dist-bars"
            role="img"
            aria-label={`Histogram of cell medians in ${label}, log scale, ${bins.length} bins`}
          >
            {bins.map((b, i) => (
              <motion.div
                key={i}
                layout
                className={i === selBin ? 'bar sel' : 'bar'}
                data-bin={i}
                data-count={b.count}
                style={binColors[i] ? { backgroundColor: binColors[i] } : undefined}
                title={`${formatInt(b.count)} cells, ${formatStat(b.x0)} to ${formatStat(b.x1)} ${label}`}
                initial={reduce ? false : { height: 0 }}
                animate={{ height: `${b.count ? Math.max(3, (b.count / peak) * 100) : 0}%` }}
                transition={transition}
              />
            ))}
          </figure>
          {bins.length > 0 && (
            <div className="dist-axis mono" aria-hidden="true">
              <span>{formatStat(bins[0].x0)}</span>
              <span>{label} (log scale)</span>
              <span>{formatStat(bins[bins.length - 1].x1)}</span>
            </div>
          )}
          <p className="dist-cap" data-field="caption">
            {formatInt(list.length)} cells on screen · median of cell medians {formatStat(med)} {label}{windowLabel ? ` · ${windowLabel}` : ''}
          </p>
        </>
      )}
    </motion.section>
  );
}
