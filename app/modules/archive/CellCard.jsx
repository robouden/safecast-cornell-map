// CellCard.jsx — one clicked hexagon's statistics (T-042 / M-04).
//
// Props only, usable alone: <CellCard record={record} meta={meta} onClose={fn} />
//   record: a tile record (h3, unit, n, n_devices, n_device_null, mean, p50,
//           p95, min, max, last_captured_at) plus unit_label / unit_long.
//   meta:   { res, parent, tilePath, build, windowLabel, reference } (all optional;
//           windowLabel names the time window the statistics cover, e.g. "2025";
//           reference is the map's colour scale {median, source}, and when its
//           source is "japan" the card adds "Japan median for <window>: X <unit>").
// Every value is a derived aggregate of Safecast readings; the card says so.
// Data: Safecast (CC0), https://safecast.org
import React, { useEffect, useRef, useState } from 'react';
import { animate, motion, useReducedMotion } from 'motion/react';
import { getHexagonEdgeLengthAvg, getResolution } from 'h3-js';

/** Plain number formatting for statistics: whole numbers >= 100, otherwise 2-3 significant figures. */
export function formatStat(v) {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '—';
  const a = Math.abs(v);
  if (a >= 100) return Math.round(v).toLocaleString('en-US');
  if (a >= 10) return String(Number(v.toFixed(1)));
  if (a >= 1) return String(Number(v.toFixed(2)));
  if (a === 0) return '0';
  return String(Number(v.toPrecision(2)));
}

export const formatInt = (v) => (Number.isFinite(v) ? Math.round(v).toLocaleString('en-US') : '—');

/** "2026-07-24 UTC" from an ISO timestamp. */
export function formatDate(iso) {
  if (!iso || typeof iso !== 'string') return '—';
  return `${iso.slice(0, 10)} UTC`;
}

/** "3.2 km", "0.46 km", "158 km": approximate average edge length of an H3 hexagon. */
export function formatEdge(res) {
  if (!Number.isInteger(res) || res < 0 || res > 15) return '—';
  const km = getHexagonEdgeLengthAvg(res, 'km');
  if (km >= 100) return `${Math.round(km)} km`;
  if (km >= 10) return `${km.toFixed(0)} km`;
  if (km >= 1) return `${km.toFixed(1)} km`;
  return `${km.toFixed(2)} km`;
}

/** Fade/slide entry props for a card (300 ms); no entry animation under reduced motion. */
export function entryProps(reduce) {
  if (reduce) return { initial: false };
  return { initial: { opacity: 0, y: 8 }, animate: { opacity: 1, y: 0 }, transition: { duration: 0.3, ease: [0.4, 0, 0.2, 1] } };
}

/** A number that counts from its previous value to the new one in 300 ms (instant under reduced motion). */
export function CountUp({ value, format = formatStat, ...rest }) {
  const reduce = useReducedMotion();
  const [shown, setShown] = useState(value);
  const from = useRef(value);
  useEffect(() => {
    if (reduce || !Number.isFinite(value) || !Number.isFinite(from.current)) {
      from.current = value;
      setShown(value);
      return undefined;
    }
    const controls = animate(from.current, value, {
      duration: 0.3,
      ease: 'easeOut',
      onUpdate: (v) => { from.current = v; setShown(v); },
      onComplete: () => { from.current = value; setShown(value); },
    });
    return () => controls.stop();
  }, [value, reduce]);
  return <span className="mono" {...rest}>{format(shown)}</span>;
}

export default function CellCard({ record, meta, onClose }) {
  const reduce = useReducedMotion();
  if (!record) {
    return (
      <motion.section className="hist-card is-empty" aria-label="Selected hexagon" {...entryProps(reduce)}>
        <p className="hist-empty">Click a hexagon to see its readings</p>
      </motion.section>
    );
  }
  const res = meta?.res ?? getResolution(record.h3);
  const unit = record.unit_label ?? record.unit;
  return (
    <motion.section className="hist-card cell-card" aria-label="Selected hexagon" {...entryProps(reduce)}>
      <div className="card-top">
        <h2>Hexagon</h2>
        {onClose && (
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Clear selected hexagon">×</button>
        )}
      </div>

      <div className="hero">
        <span className="num"><CountUp value={record.p50} data-field="p50" /></span>
        <span className="unit"><span className="chip" title={record.unit_long}>{unit}</span> median (p50)</span>
      </div>
      <p className="sub">
        {meta?.windowLabel ? <><span data-field="window">{meta.windowLabel}</span> · </> : null}
        Resolution {res} · edge about {formatEdge(res)}
      </p>
      {meta?.reference?.source === 'japan' && Number.isFinite(meta.reference.median) && (
        <p className="sub" data-field="japan-median">
          Japan median for {meta.windowLabel ?? 'this window'}: {formatStat(meta.reference.median)} {unit}
        </p>
      )}
      <p className="cell-id mono" data-field="h3">{record.h3}</p>

      <dl className="rows">
        <dt>Readings</dt>
        <dd><CountUp value={record.n} format={formatInt} data-field="n" /></dd>
        <dt>Devices (with a device id)</dt>
        <dd><CountUp value={record.n_devices} format={formatInt} data-field="n_devices" /></dd>
        <dt>Readings without a device id</dt>
        <dd><CountUp value={record.n_device_null} format={formatInt} data-field="n_device_null" /></dd>
        <dt>Mean</dt>
        <dd><CountUp value={record.mean} data-field="mean" /></dd>
        <dt>p95</dt>
        <dd><CountUp value={record.p95} data-field="p95" /></dd>
        <dt>Min</dt>
        <dd><CountUp value={record.min} data-field="min" /></dd>
        <dt>Max</dt>
        <dd><CountUp value={record.max} data-field="max" /></dd>
        <dt>Last reading</dt>
        <dd className="mono" data-field="last">{formatDate(record.last_captured_at)}</dd>
      </dl>

      <p className="derived">Derived aggregate of Safecast readings, not a reading</p>
      {meta?.tilePath && <p className="path mono" data-field="tile-path">Tile object: {meta.tilePath}</p>}
      <p className="credit">
        Data: <a href="https://safecast.org" target="_blank" rel="noreferrer">Safecast</a> (CC0)
      </p>
    </motion.section>
  );
}
