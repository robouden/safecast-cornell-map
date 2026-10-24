// From a stored-row-shaped GET /measurements response to what the page renders.
import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import InsightsPage from '../modules/insights/InsightsPage.jsx';
import { formatValue } from '../modules/insights/stats.js';
import { sliceFetch, sliceRecords } from './sliceResponse.js';

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let container, root;
beforeEach(() => { container = document.createElement('div'); document.body.appendChild(container); root = createRoot(container); });
afterEach(() => { act(() => root.unmount()); container.remove(); });

const settle = () => act(async () => { for (let i = 0; i < 5; i += 1) await Promise.resolve(); });
async function render(fetchImpl) {
  await act(async () => { root.render(<InsightsPage fetchImpl={fetchImpl} />); });
  await settle();
}
const click = async (el) => { await act(async () => { el.dispatchEvent(new MouseEvent('click', { bubbles: true })); }); await settle(); };
const button = (label) => [...container.querySelectorAll('button')].find((b) => b.textContent === label);
const rowFor = (device) => [...container.querySelectorAll('table.cmp tbody tr')].find((tr) => tr.cells[0].textContent.startsWith(device));

describe('InsightsPage', () => {
  it('renders per-device statistics computed from the real slice rows', async () => {
    await render(sliceFetch());
    const v = sliceRecords.filter((r) => r.unit === 'cpm' && r.device_id === 100131).map((r) => r.value);
    const tr = rowFor('Device 100131');
    expect(tr).toBeTruthy();
    expect(tr.cells[1].textContent).toBe(String(v.length));
    expect(tr.cells[2].textContent).toBe(formatValue(v.reduce((a, b) => a + b, 0) / v.length));
    expect(container.textContent).toContain('556 rows: every slice row matching the filter (API: not truncated)');
    expect(container.textContent).toContain('It is not checked against the Safecast archive');
    expect(container.textContent).toContain('Limited development slice');
    const credit = container.querySelector('footer a');
    expect(credit.getAttribute('href')).toBe('https://safecast.org');
    expect(container.textContent).toContain('CC0');
  });

  it('one time-window filter drives the request and every card', async () => {
    const f = sliceFetch();
    await render(f);
    await click(button('06–12'));
    const last = new URL(f.calls.at(-1), 'http://x').searchParams;
    expect(last.get('start')).toBe('2024-01-15T06:00:00Z');
    expect(last.get('end')).toBe('2024-01-15T12:00:00Z');
    const n = sliceRecords.filter((r) => r.unit === 'cpm' && r.captured_at >= '2024-01-15T06' && r.captured_at < '2024-01-15T12').length;
    expect(container.textContent).toContain(`${n} rows: every slice row matching the filter`);
    expect(container.textContent).toContain('of the 6 hours. No expected sampling rate is assumed, so no completeness percentage is computed.');
    expect(container.textContent).not.toMatch(/\d+(\.\d+)?\s?% /);
  });

  it('shows the distribution only for one device, never pooled', async () => {
    await render(sliceFetch());
    expect(container.querySelector('svg[aria-label^="Distribution"]')).toBeNull();
    await click(button('Device 100131 (272)'));
    expect(container.querySelector('svg[aria-label^="Distribution of 272 CPM measurements from Device 100131"]')).toBeTruthy();
    expect(container.querySelectorAll('table.cmp tbody tr')).toHaveLength(1);
  });

  it('µSv/h is an explained empty state, not a conversion of cpm', async () => {
    await render(sliceFetch());
    await click(button('µSv/h'));
    expect(container.textContent).toContain('No µSv/h measurements match this filter');
    expect(container.textContent).toContain('never converted');
    expect(container.querySelector('table.cmp')).toBeNull();
  });

  it('an API failure is an error with its code and no numbers', async () => {
    await render(sliceFetch({ status: 503, body: { code: 'supabase_unavailable', error: 'Supabase request failed: HTTP 404' } }));
    const alert = container.querySelector('[role="alert"]');
    expect(alert.textContent).toContain('supabase_unavailable');
    expect(alert.textContent).toContain('No saved or sample data is shown');
    expect(container.querySelector('table.cmp')).toBeNull();
  });

  it('a response from another source is an error, not data', async () => {
    const f = async (url) => {
      const body = await (await sliceFetch()(url)).json();
      return { ok: true, status: 200, json: async () => ({ ...body, source: 'supabase_storage', table: null }) }; // FAKE DATA: altered source metadata
    };
    await render(f);
    const alert = container.querySelector('[role="alert"]');
    expect(alert.textContent).toContain('source_mismatch');
    expect(alert.textContent).toContain('not from the expected source');
    expect(container.querySelector('table.cmp')).toBeNull();
  });

  it('an empty table reads as "the API returned 0 rows", not "no readings exist"', async () => {
    const f = async (url) => {
      const body = await (await sliceFetch()(url)).json();
      return { ok: true, status: 200, json: async () => ({ ...body, count: 0, measurements: [] }) };
    };
    await render(f);
    expect(container.textContent).toContain('The API returned 0 rows from public.measurements_slice');
    expect(container.textContent).toContain('not whether Safecast has readings for this window');
    expect(container.querySelector('table.cmp')).toBeNull();
  });

  it('labels statistics as partial when the API truncated the page', async () => {
    const f = async (url) => {
      const res = await sliceFetch()(url);
      const body = await res.json();
      return { ok: true, status: 200, json: async () => ({ ...body, truncated: true, query: { ...body.query, limit: body.count } }) };
    };
    await render(f);
    expect(container.textContent).toContain('Partial: 556 rows; the API reports more match');
    expect(container.textContent).toContain('describe the returned rows only');
    expect(container.textContent).not.toContain('every slice row matching the filter');
  });

  it('does not call a response complete when the API sends no truncated flag', async () => {
    const f = async (url) => {
      const body = await (await sliceFetch()(url)).json();
      delete body.truncated;
      return { ok: true, status: 200, json: async () => body };
    };
    await render(f);
    expect(container.textContent).toContain('the API did not confirm the response is complete');
    expect(container.textContent).toContain('did not report a truncated flag');
    expect(container.textContent).not.toContain('every slice row matching the filter');
  });
});
