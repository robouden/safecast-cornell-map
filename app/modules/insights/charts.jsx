// modules/insights/charts.jsx — small SVG charts for Measurement Insights.
// Presentational only: they draw what they are given, in the unit they are told.
import React from 'react';
import { formatValue, formatUtc } from './stats.js';

/** Value histogram with mean / median reference lines. */
export function Histogram({ hist, unitLabel, refs = [], title }) {
  const W = 560, H = 220, L = 44, R = 12, T = 24, B = 40;
  const bins = hist.bins;
  if (!bins.length) return null;
  const maxCount = Math.max(...bins.map((b) => b.count));
  const lo = bins[0].lo, hi = bins[bins.length - 1].hi;
  const x = (v) => L + ((v - lo) / (hi - lo)) * (W - L - R);
  const y = (c) => T + (1 - c / maxCount) * (H - T - B);
  const yTicks = [0, Math.ceil(maxCount / 2), maxCount];
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
      <title>{title}</title>
      {yTicks.map((c) => (
        <g key={`y${c}`}>
          <line className="axis" x1={L} x2={W - R} y1={y(c)} y2={y(c)} opacity={c === 0 ? 1 : 0.25} />
          <text x={L - 6} y={y(c) + 4} textAnchor="end">{c}</text>
        </g>
      ))}
      {bins.map((b) => (
        <rect key={b.lo} className="bar" x={x(b.lo) + 1} y={y(b.count)} width={Math.max(1, x(b.hi) - x(b.lo) - 2)} height={y(0) - y(b.count)}>
          <title>{`${formatValue(b.lo)} to ${formatValue(b.hi)} ${unitLabel}: ${b.count} measurements`}</title>
        </rect>
      ))}
      {bins.filter((_, i) => i % Math.ceil(bins.length / 8) === 0).concat([{ lo: hi }]).map((b) => (
        <text key={`x${b.lo}`} x={x(b.lo)} y={H - B + 16} textAnchor="middle">{formatValue(b.lo)}</text>
      ))}
      <text x={(L + W - R) / 2} y={H - 6} textAnchor="middle">{`Value (${unitLabel})`}</text>
      <text x={4} y={14}>Measurements</text>
      {refs.filter((r) => Number.isFinite(r.value)).map((r, i) => (
        <g key={r.label}>
          <line className="ref" x1={x(r.value)} x2={x(r.value)} y1={T - 4} y2={y(0)} />
          <text className="ref-label" x={x(r.value) + 4} y={T + 8 + i * 13}>{`${r.label} ${formatValue(r.value)}`}</text>
        </g>
      ))}
    </svg>
  );
}

const COV_BINS = [
  { min: 1, label: '1 to 5', alpha: 0.25 },
  { min: 6, label: '6 to 10', alpha: 0.5 },
  { min: 11, label: '11 or more', alpha: 0.9 },
];
const covAlpha = (n) => COV_BINS.filter((b) => n >= b.min).pop()?.alpha ?? 0;

/** Devices down, UTC hours across; each cell is a count of measurements. */
export function CoverageGrid({ coverage, selectedKey, title }) {
  const { hours, devices } = coverage;
  if (!hours.length || !devices.length) return null;
  const L = 104, T = 22, h = 18, g = 3, W = Math.max(560, L + hours.length * 18), cw = (W - L - 4) / hours.length;
  const H = T + devices.length * (h + g) + 4;
  return (
    <>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
        <title>{title}</title>
        {hours.map((ms, c) => (c % 3 === 0 ? (
          <text key={ms} x={L + c * cw + cw / 2} y={14} textAnchor="middle">{new Date(ms).toISOString().slice(11, 13)}</text>
        ) : null))}
        {devices.map((d, i) => {
          const yy = T + i * (h + g);
          return (
            <g key={d.key}>
              <text x={L - 6} y={yy + h / 2 + 4} textAnchor="end" fontWeight={d.key === selectedKey ? 700 : 400}>{d.label}</text>
              {d.counts.map((n, c) => (
                <rect key={c} x={L + c * cw} y={yy} width={Math.max(1, cw - 2)} height={h} rx={2}
                  className={n ? 'cov-cell' : 'cov-none'}
                  style={n ? { fill: 'var(--accent-deep)', fillOpacity: covAlpha(n) } : undefined}>
                  <title>{`${d.label} · ${formatUtc(hours[c])}: ${n} measurements`}</title>
                </rect>
              ))}
            </g>
          );
        })}
      </svg>
      <div className="legend" aria-hidden="true">
        <span><b>Readings observed per hour</b></span>
        {COV_BINS.map((b) => (
          <span key={b.label}><i style={{ background: 'var(--accent-deep)', opacity: b.alpha }} />{b.label}</span>
        ))}
        <span><i style={{ background: 'var(--surface)', borderStyle: 'dashed', borderColor: 'var(--border-strong)' }} />None</span>
      </div>
    </>
  );
}
