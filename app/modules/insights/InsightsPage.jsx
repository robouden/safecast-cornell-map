// modules/insights/InsightsPage.jsx — Measurement Insights, minimal slice (T-009).
//
// Cards follow the Measurement Insights page of the HTML prototype
// (docs/suprita/_demo/prototype-aizuwakamatsu-oct16.html): filters, key
// observations, summary statistics, measurement profile, data coverage,
// about this data. Cards that need more than one day of data (over time,
// range by week/month, compare periods) are left out on purpose.
//
// Every number comes from GET /measurements via modules/lib/measurements.js.
// One filter state drives every card. Nothing is converted between units.
import React, { useMemo, useState } from 'react';
import { RADIATION_UNITS, SLICE } from '../lib/measurements.js';
import { useMeasurements } from './useMeasurements.js';
import {
  MIN_N, deviceLabel, filterByDevice, formatUtc, formatValue,
  histogram, hourlyCoverage, summarize, summarizeByDevice,
} from './stats.js';
import { CoverageGrid, Histogram } from './charts.jsx';
// insights.css is imported by the host: app.jsx for the SPA, and
// insights-embed.jsx (inside a shadow root) for the prototype page.

/** UTC time windows inside the slice day. */
export const WINDOWS = [
  { id: 'day', label: 'Full day', from: 0, to: 24 },
  { id: 'h00', label: '00–06', from: 0, to: 6 },
  { id: 'h06', label: '06–12', from: 6, to: 12 },
  { id: 'h12', label: '12–18', from: 12, to: 18 },
  { id: 'h18', label: '18–24', from: 18, to: 24 },
];

export const DEFAULT_FILTERS = Object.freeze({ window: 'day', unit: 'cpm', device: 'all' });

const HOUR = 3600e3;
function windowRange(id) {
  const w = WINDOWS.find((x) => x.id === id) ?? WINDOWS[0];
  const day = Date.parse(SLICE.dayStart);
  return { ...w, startMs: day + w.from * HOUR, endMs: day + w.to * HOUR };
}

function Seg({ label, value, options, onChange }) {
  return (
    <div className="fg">
      <span>{label}</span>
      <div className="seg" role="group" aria-label={label}>
        {options.map((o) => (
          <button key={o.id} type="button" aria-pressed={value === o.id} onClick={() => onChange(o.id)}>{o.label}</button>
        ))}
      </div>
    </div>
  );
}

/**
 * What the rows on screen are, judged ONLY from the API's own signals
 * (meta.responseCompleteness). "Complete" means the API returned every row
 * of the slice table that matches the filter — not that the slice covers all
 * Safecast data.
 */
function Scope({ meta, n }) {
  const rows = n.toLocaleString('en-US');
  if (meta.responseCompleteness === 'truncated') {
    return <span className="scope partial">{`Partial: ${rows} rows; the API reports more match (limit ${meta.limit ?? 'unknown'})`}</span>;
  }
  if (meta.responseCompleteness === 'unknown') {
    return <span className="scope partial">{`${rows} rows; the API did not confirm the response is complete`}</span>;
  }
  return <span className="scope">{`${rows} rows: every slice row matching the filter (API: not truncated)`}</span>;
}

function SummaryTable({ groups, unitLabel, selected }) {
  return (
    <div className="table-wrap">
      <table className="cmp" data-od-id="summary-statistics">
        <caption className="sr">Summary statistics by device</caption>
        <thead>
          <tr>
            <th scope="col">Device</th><th scope="col">n</th><th scope="col">Mean</th><th scope="col">Median</th>
            <th scope="col">Mode</th><th scope="col">P95</th><th scope="col">Min</th><th scope="col">Max</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((g) => (
            <tr key={g.key} className={g.key === selected ? 'selected' : undefined}>
              <td>{g.label}{g.lowN && <span className="badge-low">Low n</span>}</td>
              <td className="mono">{g.n}</td>
              <td className="mono">{formatValue(g.mean)}</td>
              <td className="mono">{formatValue(g.median)}</td>
              <td className="mono">{g.mode ? `${g.mode.values.map((v) => formatValue(v)).join(', ')} (×${g.mode.count})` : 'none'}</td>
              <td className="mono">{g.p95 === null ? '—' : formatValue(g.p95)}</td>
              <td className="mono">{formatValue(g.min)}</td>
              <td className="mono">{formatValue(g.max)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="sub">
        {`All values in ${unitLabel}, as published. Each row is one device; devices are not pooled, because cpm depends on the detector. `}
        {`Mean is the arithmetic mean; median and P95 use linear interpolation between ordered values; mode is the most repeated value ("none" if no value repeats). `}
        {`P95 is shown only with at least ${MIN_N} measurements; "Low n" marks fewer than ${MIN_N}.`}
      </p>
    </div>
  );
}

function Observations({ groups, unitLabel, rangeLabel, rows }) {
  const solid = groups.filter((g) => !g.lowN);
  const items = [
    `${rows.length.toLocaleString('en-US')} ${unitLabel} measurements from ${groups.length} device${groups.length === 1 ? '' : 's'} in ${rangeLabel}.`,
    `${solid.length} of ${groups.length} devices have at least ${MIN_N} measurements in this window; the rest are single or occasional readings.`,
  ];
  for (const g of solid.slice(0, 3)) {
    items.push(`${g.label}: median ${formatValue(g.median)} ${unitLabel}, ${formatValue(g.min)} to ${formatValue(g.max)} across ${g.n} measurements.`);
  }
  return <ul className="obs">{items.map((t) => <li key={t}>{t}</li>)}</ul>;
}

function Profile({ rows, groups, device, unitLabel, onPick, range }) {
  if (device === 'all') {
    const candidates = groups.filter((g) => !g.lowN);
    return (
      <>
        <p className="sub">Select one device. Values from different detectors are not combined into one distribution.</p>
        {candidates.length > 0 && (
          <div className="pick">
            {candidates.map((g) => (
              <button key={g.key} type="button" className="btn" onClick={() => onPick(g.key)}>{`${g.label} (${g.n})`}</button>
            ))}
          </div>
        )}
      </>
    );
  }
  if (!rows.length) return <p className="state">{`No measurements from ${deviceLabel(device)} in this window.`}</p>;
  const values = rows.map((r) => r.value);
  const s = summarize(values);
  const hist = histogram(values);
  const cov = hourlyCoverage(rows, range.startMs, range.endMs);
  return (
    <>
      <p className="sub">{`${deviceLabel(device)} · ${unitLabel} · ${range.label} UTC`}</p>
      <Histogram
        hist={hist}
        unitLabel={unitLabel}
        refs={[{ label: 'Mean', value: s.mean }, { label: 'Median', value: s.median }]}
        title={`Distribution of ${s.n} ${unitLabel} measurements from ${deviceLabel(device)}`}
      />
      <p className="sub">{`Bars count measurements per value bin of width ${formatValue(hist.step)} ${unitLabel}. Measurement summary, not a safety assessment.`}</p>
      <dl className="rows" data-od-id="measurement-profile-rows">
        <dt>Mean</dt><dd className="mono">{`${formatValue(s.mean)} ${unitLabel}`}</dd>
        <dt>P95</dt><dd className="mono">{s.p95 === null ? `Not enough data (n < ${MIN_N})` : `${formatValue(s.p95)} ${unitLabel}`}</dd>
        <dt>Range</dt><dd className="mono">{`${formatValue(s.min)} to ${formatValue(s.max)} ${unitLabel}`}</dd>
        <dt>Standard deviation</dt><dd className="mono">{s.sd === null ? '—' : `${formatValue(s.sd)} ${unitLabel} (sample)`}</dd>
        <dt>Total observations</dt><dd className="mono">{s.n}</dd>
        <dt>First / latest</dt><dd className="mono">{`${formatUtc(rows[0].t)} / ${formatUtc(rows[rows.length - 1].t)}`}</dd>
        <dt>Hours with readings</dt><dd>{`Readings observed in ${cov.hoursWithData} of the ${cov.totalHours} UTC hours of the window (no expected sampling rate is assumed)`}</dd>
      </dl>
    </>
  );
}

function About({ meta, rejected, unit }) {
  return (
    <dl className="rows about">
      <dt>Source</dt><dd>{`Safecast REST API readings (fetched 2026-10-09), loaded into the Postgres table ${meta.table} and read via GET /measurements`}</dd>
      <dt>Source check</dt><dd>The API reported source, table and slice label matching the expected Postgres slice, and echoed this page's bbox, time window and unit. These are the API's own claims; any other source (for example Supabase Storage) is refused with an error.</dd>
      <dt>Slice</dt><dd>{meta.label ?? 'LIMITED DEVELOPMENT SLICE'}</dd>
      <dt>Area</dt><dd>{`${SLICE.radiusKm} km around ${SLICE.centerLat}, ${SLICE.centerLon} (Safecast's distance query); requested as the box around that circle`}</dd>
      <dt>Date</dt><dd>2024-01-15, 00:00 to 24:00 UTC (end exclusive)</dd>
      <dt>Unit</dt><dd>{`${RADIATION_UNITS[unit].long}. No conversion to dose rate is applied: the right cpm-to-µSv/h factor depends on the detector and the radionuclide.`}</dd>
      <dt>Not shown</dt><dd>Device status rows (unit "status") are not radiation and are never served by the API.</dd>
      <dt>Response</dt><dd>{{
        complete: `Complete for the filter: the API returned ${meta.returned} rows and reports truncated = false (it checks for one row beyond its limit). The API has no pagination.`,
        truncated: `Truncated: the API returned ${meta.returned} rows and reports truncated = true, so more rows match. The API has no pagination; statistics describe the returned rows only.`,
        unknown: `Not confirmed: the API ${meta.truncated === null ? 'did not report a truncated flag' : `reported count ${meta.count} for ${meta.returned} returned rows`}. Treat statistics as possibly partial.`,
      }[meta.responseCompleteness]}</dd>
      <dt>Data coverage</dt><dd>Only the T-008 slice: one Safecast REST API query (10 km, one day) fetched on 2026-10-09. It is not checked against the Safecast archive, so it may not hold every reading Safecast has for this area and day.</dd>
      <dt>Validation</dt><dd>{rejected.length ? `${rejected.length} row(s) failed validation and are excluded: ${rejected.slice(0, 3).map((r) => r.reason).join('; ')}` : 'Every returned row passed validation (id, ISO UTC time, numeric value, matching unit, coordinates).'}</dd>
      <dt>Trends</dt><dd>Not shown. One day of readings cannot support a trend or a comparison of periods.</dd>
      <dt>Licence</dt><dd><a href="https://safecast.org" target="_blank" rel="noopener noreferrer">Safecast</a>, CC0 1.0 (public domain dedication)</dd>
    </dl>
  );
}

export default function InsightsPage({ fetchImpl } = {}) {
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const range = windowRange(filters.window);
  const unitInfo = RADIATION_UNITS[filters.unit];
  const state = useMeasurements(
    { start: new Date(range.startMs).toISOString(), end: new Date(range.endMs).toISOString(), unit: filters.unit },
    { fetchImpl },
  );
  const set = (k) => (v) => setFilters((f) => ({ ...f, [k]: v }));

  const derived = useMemo(() => {
    if (state.phase !== 'ok') return null;
    const all = state.data.rows;
    const devices = summarizeByDevice(all).map((g) => ({ key: g.key, label: g.label, n: g.n }));
    const rows = filterByDevice(all, filters.device);
    return {
      all, rows, devices,
      groups: summarizeByDevice(rows),
      coverage: hourlyCoverage(rows, range.startMs, range.endMs),
    };
  }, [state, filters.device, range.startMs, range.endMs]);

  const rangeLabel = range.id === 'day' ? '2024-01-15 (full UTC day)' : `2024-01-15, ${range.label} UTC`;
  const deviceOptions = derived?.devices ?? [];
  const deviceMissing = filters.device !== 'all' && derived && !deviceOptions.some((d) => d.key === filters.device);

  return (
    <div className="insights" data-od-id="measurement-insights">
      <header>
        <h1>Measurement Insights</h1>
        <p className="sub">Statistics for the Safecast readings currently loaded. Summaries of measurements, not safety ratings.</p>
      </header>
      <p className="slice-banner warn" role="note">
        <b>Limited development slice.</b>{` One UTC day (2024-01-15) of Safecast readings within ${SLICE.radiusKm} km of ${SLICE.centerLat}, ${SLICE.centerLon} (Fukushima area). Not coverage of the Safecast archive.`}
      </p>

      <section className="card filters" data-od-id="insights-filters" aria-label="Filters">
        <Seg label="Time window (UTC)" value={filters.window} options={WINDOWS} onChange={set('window')} />
        <Seg label="Unit (as published)" value={filters.unit} options={Object.values(RADIATION_UNITS).map((u) => ({ id: u.code, label: u.label }))} onChange={set('unit')} />
        <label className="fg">
          <span>Device</span>
          <select value={filters.device} onChange={(e) => set('device')(e.target.value)}>
            <option value="all">All devices (listed separately)</option>
            {deviceMissing && <option value={filters.device}>{`${deviceLabel(filters.device)} (none in window)`}</option>}
            {deviceOptions.map((d) => <option key={d.key} value={d.key}>{`${d.label} (${d.n})`}</option>)}
          </select>
        </label>
        <button type="button" className="btn" onClick={() => setFilters(DEFAULT_FILTERS)}>Reset all filters</button>
      </section>

      {state.phase === 'loading' && <p className="state" role="status">Loading measurements from the API…</p>}
      {state.phase === 'error' && (
        <div className="state error" role="alert">
          <p><b>Could not load measurements.</b>{` ${state.error.message}`}</p>
          <p className="sub">{`Error code: ${state.error.code ?? 'unknown'}. No saved or sample data is shown in its place.`}</p>
        </div>
      )}
      {state.phase === 'ok' && derived.rows.length === 0 && (
        <div className="state" role="status">
          <p><b>{`No ${unitInfo.label} measurements match this filter.`}</b></p>
          <p className="sub">
            {filters.unit === 'usv'
              ? 'This slice holds no readings published in µSv/h; its radiation readings are all in cpm. Values are never converted from cpm.'
              : `The API returned 0 rows from ${state.data.meta.table} for ${filters.device === 'all' ? 'any device' : deviceLabel(filters.device)} in ${rangeLabel}. This describes what the table holds, not whether Safecast has readings for this window.`}
          </p>
        </div>
      )}

      {state.phase === 'ok' && derived.rows.length > 0 && (
        <>
          <p className="disc" data-od-id="observations-disclaimer">These statements describe only the measurements loaded for the selected window, unit and device. They are not area-wide characterizations, trends or safety ratings.</p>
          {state.data.meta.responseCompleteness !== 'complete' && (
            <p className="note-box warn" role="alert">{state.data.meta.responseCompleteness === 'truncated'
              ? `The API reports that more rows match this filter than the ${state.data.meta.returned} it returned. Every statistic below describes the returned rows only.`
              : 'The API did not confirm that this response is complete. Every statistic below may describe only part of the matching rows.'}</p>
          )}
          <div className="ins-grid">
            <section className="card wide" data-od-id="key-observations" aria-labelledby="h-obs">
              <h2 id="h-obs">{`Key observations · ${rangeLabel}`}</h2>
              <Scope meta={state.data.meta} n={derived.rows.length} />
              <Observations groups={derived.groups} unitLabel={unitInfo.label} rangeLabel={rangeLabel} rows={derived.rows} />
            </section>

            <section className="card wide" aria-labelledby="h-stats">
              <h2 id="h-stats">Summary statistics (mean, median, mode)</h2>
              <Scope meta={state.data.meta} n={derived.rows.length} />
              <SummaryTable groups={derived.groups} unitLabel={unitInfo.label} selected={filters.device} />
            </section>

            <section className="card" data-od-id="measurement-profile" aria-labelledby="h-prof">
              <h2 id="h-prof">Measurement Profile</h2>
              <p className="q">How are this device's readings distributed in the window?</p>
              <Scope meta={state.data.meta} n={derived.rows.length} />
              <Profile rows={derived.rows} groups={derived.groups} device={filters.device} unitLabel={unitInfo.label} onPick={set('device')} range={range} />
            </section>

            <section className="card" data-od-id="insights-coverage" aria-labelledby="h-cov">
              <h2 id="h-cov">Data Coverage</h2>
              <p className="q">How many readings sit behind each number?</p>
              <Scope meta={state.data.meta} n={derived.rows.length} />
              <CoverageGrid coverage={derived.coverage} selectedKey={filters.device} title={`Measurements per device per UTC hour, ${rangeLabel}`} />
              <p className="sub">{`Observed readings per device and UTC hour in this response; readings were observed in ${derived.coverage.hoursWithData} of the ${derived.coverage.totalHours} hours. No expected sampling rate is assumed, so no completeness percentage is computed. An empty cell means no reading from that device in this slice for that hour, not a low value.`}</p>
            </section>

            <section className="card wide" data-od-id="insights-about" aria-labelledby="h-about">
              <h2 id="h-about">About this data</h2>
              <About meta={state.data.meta} rejected={state.data.rejected} unit={filters.unit} />
            </section>
          </div>
        </>
      )}

      <footer className="credit">
        Data from <a href="https://safecast.org" target="_blank" rel="noopener noreferrer">Safecast</a> (CC0 1.0). Statistics on this page are derived from those readings.
      </footer>
    </div>
  );
}

