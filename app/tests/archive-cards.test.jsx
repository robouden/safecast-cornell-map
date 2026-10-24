// The historical map's cards and page (T-042 / M-04), rendered from the real
// Tokyo res-6 tile object (tests/fixtures/tile-822f5ffffffffff.json).
// HexMap (MapLibre) is mocked for the page test; it has its own suite.
import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { normaliseUnit } from '../modules/lib/tiles.js';
import CellCard from '../modules/archive/CellCard.jsx';
import DistributionCard from '../modules/archive/DistributionCard.jsx';
import Legend from '../modules/archive/Legend.jsx';
import SourceNote from '../modules/archive/SourceNote.jsx';
import HistoricalMapPage, { parseHistoricalHash } from '../modules/archive/HistoricalMapPage.jsx';

// The mock hands the page whatever view data a test put on globalThis.__hexView (a test mock, not real data).
vi.mock('../modules/archive/HexMap.jsx', () => ({
  default: (props) => (
    <div
      data-testid="hexmap-mock"
      data-unit={props.unit}
      data-basemap={props.basemap}
      data-colormode={props.colorMode ?? ''}
      data-colors={props.colors ? 'set' : ''}
      data-window={props.window ?? ''}
      ref={(el) => { if (el && globalThis.__hexView) props.onViewData?.(globalThis.__hexView); }}
    />
  ),
}));

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const tokyo = JSON.parse(readFileSync(resolve(__dirname, 'fixtures', 'tile-822f5ffffffffff.json'), 'utf8'));
const CELL = '862f5a32fffffff';
const cell = normaliseUnit(tokyo.records.find((r) => r.h3 === CELL && r.unit === 'cpm'));
const META = { res: 6, parent: '822f5ffffffffff', tilePath: 'b20261023T174011Z/r6/all/822f5ffffffffff.json', build: '20261023T174011Z' };

let container, root;
beforeEach(() => {
  // jsdom has no matchMedia: ask for reduced motion so numbers render at once.
  const mm = (query) => ({
    matches: /prefers-reduced-motion/.test(query) || /min-width/.test(query),
    media: query, onchange: null,
    addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, dispatchEvent: () => false,
  });
  globalThis.matchMedia = mm;
  window.matchMedia = mm;
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});
afterEach(() => {
  act(() => root.unmount());
  container.remove();
  window.location.hash = '';
  delete globalThis.__hexView;
  try { localStorage.clear(); } catch { /* ignore */ }
});

const settle = () => act(async () => { for (let i = 0; i < 6; i += 1) await Promise.resolve(); });
async function render(el) { await act(async () => { root.render(el); }); await settle(); }
const field = (name) => container.querySelector(`[data-field="${name}"]`)?.textContent;
const click = (el) => act(async () => { el.dispatchEvent(new MouseEvent('click', { bubbles: true })); });
const choose = (select, value) => act(async () => {
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
  setter.call(select, value);
  select.dispatchEvent(new Event('change', { bubbles: true }));
});
const buttonNamed = (label) => [...container.querySelectorAll('button')].find((b) => b.textContent === label);
const phoneMatchMedia = (query) => ({
  matches: /max-width/.test(query), media: query, onchange: null,
  addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, dispatchEvent: () => false,
});
const TODAY = new Date('2026-10-23T12:00:00Z');
// Test mocks shaped like the planned per-year current.json; not Safecast data.
const YEAR_WINDOWS = ['all', 'y2011', 'y2024', 'y2025', 'y2026', 'recent5y'];

describe('CellCard', () => {
  it('shows the real Tokyo cell with its derived-aggregate and CC0 lines', async () => {
    await render(<CellCard record={cell} meta={META} onClose={() => {}} />);
    expect(field('h3')).toBe(CELL);
    expect(field('n')).toBe('521,274');
    expect(field('p50')).toBe('33');
    expect(field('n_devices')).toBe('11');
    expect(field('n_device_null')).toBe('519,843');
    expect(field('p95')).toBe('50');
    expect(field('max')).toBe('20,296');
    expect(field('last')).toBe('2026-07-24 UTC');
    expect(field('tile-path')).toContain(META.tilePath);
    const text = container.textContent;
    expect(text).toContain('Resolution 6');
    expect(text).toContain('CPM');
    expect(text).toContain('Derived aggregate of Safecast readings, not a reading');
    expect(container.querySelector('a[href="https://safecast.org"]')).toBeTruthy();
    expect(text).toContain('(CC0)');
  });

  it('names the window and the actual resolution of the tile it came from', async () => {
    await render(<CellCard record={cell} meta={{ ...META, window: 'y2025', windowLabel: '2025' }} />);
    expect(field('window')).toBe('2025');
    expect(container.textContent).toContain('Resolution 6');
    expect(field('tile-path')).toContain('r6/all/');
  });

  it('shows the empty state without a record', async () => {
    await render(<CellCard record={null} />);
    expect(container.textContent).toContain('Click a hexagon to see its readings');
  });
});

describe('DistributionCard', () => {
  it('bars sum to the positive-p50 records and the caption counts every record', async () => {
    const records = tokyo.records; // 1,402 records (1,305 cpm + 97 usv); the card trusts the caller's unit
    const positive = records.filter((r) => r.p50 > 0).length;
    await render(<DistributionCard records={records} unit="cpm" selectedCell={CELL} />);
    const bars = [...container.querySelectorAll('.bar')];
    expect(bars).toHaveLength(12);
    expect(bars.reduce((s, b) => s + Number(b.dataset.count), 0)).toBe(positive);
    expect(field('caption')).toContain('1,402 cells on screen');
    expect(field('caption')).toContain('median of cell medians');
    expect(container.querySelectorAll('.bar.sel')).toHaveLength(1);
  });

  it('the cpm subset: 1,305 cells, all on the log axis', async () => {
    const cpm = tokyo.records.filter((r) => r.unit === 'cpm');
    await render(<DistributionCard records={cpm} unit="cpm" />);
    expect(cpm).toHaveLength(1305);
    expect([...container.querySelectorAll('.bar')].reduce((s, b) => s + Number(b.dataset.count), 0)).toBe(1305);
    expect(field('caption')).toContain('1,305 cells on screen');
    expect(field('caption')).toContain('cpm');
    expect(container.querySelectorAll('.bar.sel')).toHaveLength(0);
  });

  it('colours each bar by the fixed scale at the centre of its bin (the national reference), not by the cells on screen', async () => {
    const cpm = tokyo.records.filter((r) => r.unit === 'cpm');
    const scale = { median: 60, lo: 33, hi: 138, source: 'japan' };
    await render(<DistributionCard records={cpm} unit="cpm" scale={scale} />);
    const bars = [...container.querySelectorAll('.bar')];
    const color = (b) => b.style.backgroundColor;
    expect(bars.every((b) => color(b))).toBe(true);
    // Bins are equal in log10; the bins below the Japan median of 60 are on the blue side (blue channel > red),
    // and the colour of a bin follows its centre, so the colours step monotonically from blue towards red.
    const rgb = (c) => c.match(/\d+/g).map(Number);
    const lowest = rgb(color(bars[0]));
    const highest = rgb(color(bars[bars.length - 1]));
    expect(lowest[2]).toBeGreaterThan(lowest[0]); // blue-ish
    expect(highest[0]).toBeGreaterThan(highest[2]); // red-ish
    // The same bars with a different (higher) reference change colour: the scale, not the data, decides.
    const first = bars.map(color);
    act(() => root.unmount());
    root = createRoot(container);
    await render(<DistributionCard records={cpm} unit="cpm" scale={{ median: 15, lo: 8, hi: 40 }} />);
    expect([...container.querySelectorAll('.bar')].map(color)).not.toEqual(first);
  });

  it('handles zero records', async () => {
    await render(<DistributionCard records={[]} unit="usv" />);
    expect(field('caption')).toBe('0 cells on screen');
    expect(container.querySelectorAll('.bar')).toHaveLength(0);
  });
});

describe('Legend', () => {
  it('offers the four basemaps and one unit at a time, with no Rank control', async () => {
    const onUnit = vi.fn();
    const onBase = vi.fn();
    await render(
      <Legend scale={{ median: 33, lo: 12, hi: 95, source: 'japan' }} unit="cpm" onUnitChange={onUnit} res={6} basemap="lightGray" onBasemapChange={onBase} window="all" />,
    );
    const baseButtons = [...container.querySelectorAll('.legend-opt .seg button')];
    expect(baseButtons.map((b) => b.textContent)).toEqual(['Light gray', 'Dark gray', 'Imagery', 'Street']);
    expect(container.textContent).not.toContain('Colour is rank on screen');
    expect(container.querySelector('[data-field="breaks"]')).toBeNull();
    expect(container.querySelector('#hist-colormode-label')).toBeNull();
    expect(buttonNamed('Rank')).toBeUndefined();
    expect(buttonNamed('Diverging')).toBeUndefined();
    expect(container.querySelector('[data-field="edge"]').textContent).toMatch(/Hexagon ≈ 3\.\d km edge · res 6/);
    const unitButtons = [...container.querySelectorAll('[aria-label="Unit"] button')];
    expect(unitButtons.map((b) => b.textContent)).toEqual(['cpm', 'µSv/h']);
    await click(unitButtons[1]);
    expect(onUnit).toHaveBeenCalledWith('usv');
    await click(baseButtons[2]);
    expect(onBase).toHaveBeenCalledWith('imagery');
  });

  it('labels the lo end, "Japan median X unit" and the hi end, and names the window in the note', async () => {
    await render(<Legend scale={{ median: 33, lo: 12, hi: 95, source: 'japan' }} unit="cpm" res={6} basemap="lightGray" windows={YEAR_WINDOWS} window="y2025" today={TODAY} />);
    expect(field('low')).toBe('12');
    expect(field('median')).toBe('Japan median 33 cpm');
    expect(field('high')).toBe('95');
    expect(field('legend-note')).toBe('Blue below the Japan median for 2025, red above. Median of 26-km hexagon medians; values in cpm.');
    const ramp = container.querySelector('.ramp');
    expect(ramp.getAttribute('style')).toContain('#313695');
    expect(ramp.getAttribute('style')).toContain('#ffffbf');
    expect(ramp.getAttribute('style')).toContain('#a50026');
  });

  it('names the unit in the labels and note for µSv/h', async () => {
    await render(<Legend scale={{ median: 0.11, lo: 0.05, hi: 0.2, source: 'japan' }} unit="usv" window="all" />);
    expect(field('median')).toBe('Japan median 0.11 µSv/h');
    expect(container.textContent).toContain('values in µSv/h.');
  });

  it('says so when it falls back to the on-screen median (no national data for the window)', async () => {
    await render(<Legend scale={{ median: 41, lo: 15, hi: 90, source: 'screen' }} unit="cpm" window="y2011" windows={YEAR_WINDOWS} today={TODAY} />);
    expect(field('median')).toBe('on-screen median 41 cpm');
    expect(field('legend-note')).toContain('on-screen median, no national data for this window');
    expect(container.textContent).not.toContain('Japan median');
  });

  it('minimises to the colour bar and its three labels, expands again, and remembers the choice', async () => {
    const el = () => <Legend scale={{ median: 33, lo: 12, hi: 95, source: 'japan' }} unit="cpm" res={6} basemap="lightGray" window="all" />;
    await render(el());
    const toggle = () => container.querySelector('button.legend-min');
    expect(toggle().getAttribute('aria-label')).toBe('Minimise legend');
    expect(toggle().getAttribute('aria-expanded')).toBe('true');
    expect(container.querySelector('[aria-label="Unit"]')).toBeTruthy();

    await click(toggle());
    expect(toggle().getAttribute('aria-label')).toBe('Expand legend');
    expect(toggle().getAttribute('aria-expanded')).toBe('false');
    expect(localStorage.getItem('safecast.historical.legendMin')).toBe('1');
    expect(container.querySelector('.ramp')).toBeTruthy();
    expect(field('low')).toBe('12');
    expect(field('median')).toBe('Japan median 33 cpm');
    expect(field('high')).toBe('95');
    for (const gone of ['[aria-label="Unit"]', '.legend-opts', '[data-field="legend-note"]', '[data-field="edge"]', 'select']) {
      expect(container.querySelector(gone)).toBeNull();
    }
    expect(container.querySelector('.hist-legend').dataset.min).toBe('true');

    // A fresh mount starts minimised from the stored choice; expanding stores "0".
    act(() => root.unmount());
    root = createRoot(container);
    await render(el());
    expect(toggle().getAttribute('aria-expanded')).toBe('false');
    await click(toggle());
    expect(toggle().getAttribute('aria-expanded')).toBe('true');
    expect(localStorage.getItem('safecast.historical.legendMin')).toBe('0');
    expect(container.querySelector('[aria-label="Unit"]')).toBeTruthy();
  });

  it('the minimise control is a real, tabbable button, and a stored "0" wins over the phone default', async () => {
    localStorage.setItem('safecast.historical.legendMin', '0');
    globalThis.matchMedia = phoneMatchMedia;
    window.matchMedia = phoneMatchMedia;
    await render(<Legend scale={{ median: 33, lo: 12, hi: 95, source: 'japan' }} unit="cpm" window="all" />);
    const b = container.querySelector('button.legend-min');
    expect(b.tagName).toBe('BUTTON');
    expect(b.type).toBe('button');
    expect(b.tabIndex).toBe(0);
    expect(b.getAttribute('aria-expanded')).toBe('true');
  });

  it('opens minimised on a phone-width screen when the viewer has not chosen', async () => {
    globalThis.matchMedia = phoneMatchMedia;
    window.matchMedia = phoneMatchMedia;
    await render(<Legend scale={{ median: 33, lo: 12, hi: 95, source: 'japan' }} unit="cpm" window="all" />);
    expect(container.querySelector('button.legend-min').getAttribute('aria-expanded')).toBe('false');
    expect(container.querySelector('[aria-label="Unit"]')).toBeNull();
    expect(localStorage.getItem('safecast.historical.legendMin')).toBeNull(); // not stored until the viewer chooses
  });

  it('opens expanded on desktop when the viewer has not chosen', async () => {
    await render(<Legend scale={{ median: 33, lo: 12, hi: 95, source: 'japan' }} unit="cpm" window="all" />);
    expect(container.querySelector('button.legend-min').getAttribute('aria-expanded')).toBe('true');
  });

  it('lists the windows the pointer publishes, newest year first, All years last; no greyed entries', async () => {
    const onWindow = vi.fn();
    await render(<Legend windows={YEAR_WINDOWS} window="y2025" onWindowChange={onWindow} today={TODAY} />);
    const select = container.querySelector('select');
    const options = [...select.options];
    expect(options.map((o) => o.value)).toEqual(['y2026', 'y2025', 'y2024', 'y2011', 'recent5y', 'all']);
    expect(options.map((o) => o.textContent)).toEqual(['2026 (to date)', '2025', '2024', '2011', 'Last 5 years', 'All years (2011–2026)']);
    expect(options.every((o) => !o.disabled && !o.textContent.includes('coming soon'))).toBe(true);
    expect(select.value).toBe('y2025');
    await choose(select, 'y2024');
    expect(onWindow).toHaveBeenCalledWith('y2024');
  });

  it('shows only "All years" when the pointer only lists "all"', async () => {
    await render(<Legend windows={['all']} window="all" today={TODAY} />);
    const options = [...container.querySelector('select').options];
    expect(options.map((o) => o.textContent)).toEqual(['All years']);
  });
});

describe('SourceNote', () => {
  it('credits Safecast and names the build', async () => {
    await render(<SourceNote build="20261023T174011Z" builtAt="2026-10-23T18:24:55Z" tileNote="Values are derived." windowLabel="All years (2011–2026)" />);
    expect(container.textContent).toContain('Historical hexagons · All years (2011–2026)');
    expect(field('build')).toBe('b20261023T174011Z');
    expect(container.textContent).toContain('derived from Safecast readings');
    expect(container.textContent).toContain('Data: Safecast (CC0)');
    expect(container.querySelector('a').getAttribute('href')).toBe('https://safecast.org');
    expect(field('tile-note')).toContain('Values are derived.');
  });

  it('names the active window', async () => {
    await render(<SourceNote build="20261023T174011Z" windowLabel="2025" />);
    expect(container.textContent).toContain('Historical hexagons · 2025');
    expect(container.textContent).not.toContain('2011');
  });
});

describe('parseHistoricalHash', () => {
  it('reads theme, view and cell; drops invalid values', () => {
    expect(parseHistoricalHash('#historical?theme=dark&lat=35.7&lng=139.7&z=9&cell=862F5A32FFFFFFF')).toEqual({
      theme: 'dark', view: { center: [139.7, 35.7], zoom: 9 }, cell: CELL,
    });
    expect(parseHistoricalHash('#historical?theme=color-safe')).toEqual({ theme: 'colour-safe' });
    expect(parseHistoricalHash('#historical?theme=pink&lat=99&lng=0')).toEqual({});
    expect(parseHistoricalHash('#historical')).toEqual({});
  });

  it('reads window; ignores the retired color= parameter (no error); drops anything unknown', () => {
    expect(parseHistoricalHash('#historical?window=y2024&color=rank')).toEqual({ window: 'y2024' });
    expect(parseHistoricalHash('#historical?window=recent5y&color=Diverging')).toEqual({ window: 'recent5y' });
    expect(parseHistoricalHash('#historical?color=rank')).toEqual({});
    expect(parseHistoricalHash('#historical?window=all')).toEqual({ window: 'all' });
    expect(parseHistoricalHash('#historical?window=2024&color=rainbow')).toEqual({});
    expect(parseHistoricalHash('#historical?window=y24')).toEqual({});
  });
});

describe('HistoricalMapPage', () => {
  it('renders the shell with the empty card, the legend and the Safecast credit', async () => {
    window.location.hash = '#historical?theme=colour-safe';
    await render(<HistoricalMapPage />);
    expect(container.querySelector('[data-testid="hexmap-mock"]')).toBeTruthy();
    expect(container.querySelector('.hist').getAttribute('data-theme')).toBe('colour-safe');
    expect(container.textContent).toContain('Click a hexagon to see its readings');
    expect(container.textContent).toContain('0 cells on screen');
    expect(container.textContent).toContain('Hover a hexagon to see its median');
    expect(container.textContent).toContain('Data: Safecast (CC0)');
    expect(container.querySelector('[aria-label="Map legend and options"]')).toBeTruthy();
  });

  it('defaults to the dark basemap in dark mode unless the viewer chose one', async () => {
    await render(<HistoricalMapPage theme="dark" />);
    expect(container.querySelector('[data-testid="hexmap-mock"]').dataset.basemap).toBe('darkGray');
  });

  it('persists the viewer basemap choice', async () => {
    await render(<HistoricalMapPage theme="light" />);
    const street = [...container.querySelectorAll('.legend-opt .seg button')].find((b) => b.textContent === 'Street');
    await click(street);
    expect(container.querySelector('[data-testid="hexmap-mock"]').dataset.basemap).toBe('street');
    expect(localStorage.getItem('safecast.historical.basemap')).toBe('street');
  });

  it('has one colour scheme: no Rank or Diverging control, and a stored colour mode or &color= is ignored', async () => {
    localStorage.setItem('safecast.historical.colorMode', 'rank');
    window.location.hash = '#historical?color=rank';
    await render(<HistoricalMapPage theme="light" />);
    expect(buttonNamed('Rank')).toBeUndefined();
    expect(buttonNamed('Diverging')).toBeUndefined();
    const mock = container.querySelector('[data-testid="hexmap-mock"]');
    expect(mock.dataset.colormode).toBe('');
    expect(mock.dataset.colors).toBe('');
    expect(container.textContent).not.toContain('Colour is rank on screen');
    expect(container.querySelector('.ramp').getAttribute('style')).toContain('#ffffbf');
  });

  it('keeps the same diverging ramp in the colour-safe theme', async () => {
    await render(<HistoricalMapPage theme="colour-safe" />);
    expect(container.querySelector('.ramp').getAttribute('style')).toContain('#ffffbf');
  });

  it('shows the Japan median in the legend and the cell card when the view data carries a national scale', async () => {
    globalThis.__hexView = {
      status: 'ready', records: [cell], scale: { median: 60, lo: 33, hi: 138, source: 'japan', n_cells: 5 },
      res: 6, window: 'y2025', windows: YEAR_WINDOWS, build: '20261023T174011Z', pointer: {},
    };
    window.location.hash = `#historical?cell=${CELL}`;
    await render(<HistoricalMapPage theme="light" today={TODAY} />);
    expect(field('median')).toBe('Japan median 60 cpm');
    expect(field('legend-note')).toContain('Blue below the Japan median for 2025, red above.');
    expect(field('japan-median')).toBe('Japan median for 2025: 60 CPM');
  });

  it('names the active window in the legend, the source note and the distribution caption; changing it passes the window on', async () => {
    globalThis.__hexView = {
      status: 'ready', records: [], breaks: [], scale: { median: 33, lo: 12, hi: 95 },
      res: 6, window: 'y2025', windows: YEAR_WINDOWS, build: '20261023T174011Z', pointer: {},
    };
    await render(<HistoricalMapPage theme="light" today={TODAY} />);
    const select = container.querySelector('select');
    expect([...select.options].map((o) => o.value)).toEqual(['y2026', 'y2025', 'y2024', 'y2011', 'recent5y', 'all']);
    expect(select.value).toBe('y2025');
    expect(container.querySelector('.source-note').textContent).toContain('Historical hexagons · 2025');
    expect(field('median')).toBe('on-screen median 33 cpm'); // no `source` in this mock view data
    const mock = () => container.querySelector('[data-testid="hexmap-mock"]');
    expect(mock().dataset.window).toBe('');
    await choose(select, 'all');
    expect(mock().dataset.window).toBe('all');
    expect(container.querySelector('select').value).toBe('all');
  });

  it('&window= in the hash is passed to the map', async () => {
    window.location.hash = '#historical?window=y2024';
    await render(<HistoricalMapPage theme="light" today={TODAY} />);
    expect(container.querySelector('[data-testid="hexmap-mock"]').dataset.window).toBe('y2024');
  });
});
