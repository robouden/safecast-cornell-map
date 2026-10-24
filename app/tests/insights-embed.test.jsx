// The prototype's mount point (T-010): Measurement Insights rendered into a
// shadow root on the host element, with its styles inside that root only.
import React, { act } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiBase, mount, mountHistoricalMap } from '../insights-embed.jsx';
import { sliceFetch } from './sliceResponse.js';

// MapLibre needs WebGL; the page itself is covered in hexmap.test.jsx. Here it only has to receive its props.
vi.mock('../modules/archive/HistoricalMapPage.jsx', () => ({
  default: ({ initialView, theme }) => <div className="hist" data-testid="hist" data-theme={theme ?? ''} data-view={JSON.stringify(initialView ?? null)} />,
}));

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let host, root;
beforeEach(() => { host = document.createElement('main'); document.body.appendChild(host); vi.stubGlobal('fetch', sliceFetch()); });
afterEach(() => { if (root) act(() => root.unmount()); root = undefined; host.remove(); vi.unstubAllGlobals(); });

const settle = () => act(async () => { for (let i = 0; i < 5; i += 1) await Promise.resolve(); });

describe('insights-embed mount', () => {
  it('renders the real page into a shadow root, with its styles inside it', async () => {
    await act(async () => { root = mount(host); });
    await settle();
    const sr = host.shadowRoot;
    expect(sr).toBeTruthy();
    expect(sr.querySelector('style').textContent).toContain('.slice-banner');
    expect(sr.querySelector('style').textContent).toContain(':host');
    expect(sr.textContent).toContain('Measurement Insights');
    expect(sr.textContent).toContain('rows: every slice row matching the filter');
    expect(sr.querySelector('footer a[href="https://safecast.org"]')).toBeTruthy();
    // Nothing leaks into the host document.
    expect(host.childNodes).toHaveLength(0);
    expect([...document.querySelectorAll('style')].some((s) => s.textContent.includes('.slice-banner'))).toBe(false);
  });

  it('mounts once per host and asks the API path-relatively', async () => {
    await act(async () => { root = mount(host); });
    await settle();
    expect(mount(host)).toBe(root);
    expect(host.shadowRoot.querySelectorAll('.insights')).toHaveLength(1);
    expect(apiBase.startsWith('/')).toBe(true);
    expect(fetch.calls[0].startsWith(`${apiBase}/measurements?`)).toBe(true);
  });

  it('refuses a missing host', () => {
    expect(() => mount(null)).toThrow('needs an element');
  });
});

describe('insights-embed mountHistoricalMap', () => {
  it('mounts the page into a shadow root with the map styles inside it, at the Leaflet view', async () => {
    let unmount;
    await act(async () => { unmount = mountHistoricalMap(host, { center: { lat: 37.42, lng: 141.03 }, zoom: 9, theme: 'colorblind' }); });
    const sr = host.shadowRoot;
    const page = sr.querySelector('[data-testid="hist"]');
    expect(page).toBeTruthy();
    expect(page.dataset.theme).toBe('colour-safe');
    // Leaflet zoom z is MapLibre zoom z - 1 (512 px tiles); centre goes in as [lng, lat].
    expect(JSON.parse(page.dataset.view)).toEqual({ center: [141.03, 37.42], zoom: 8 });
    const css = sr.querySelector('style').textContent;
    expect(css).toContain('.maplibregl-map');
    expect(css).toContain('.hist-page');
    expect(css).toContain('.hexmap');
    expect(css).toContain(".hist[data-theme='dark'] .hexmap .maplibregl-ctrl-icon");
    expect(host.childNodes).toHaveLength(0);
    expect([...document.querySelectorAll('style')].some((s) => s.textContent.includes('.maplibregl-map'))).toBe(false);
    await act(async () => { unmount(); });
    expect(host.shadowRoot.childNodes).toHaveLength(0);
  });

  it('re-uses the host: a second call updates the theme and returns the same unmount', async () => {
    let first; let second;
    await act(async () => { first = mountHistoricalMap(host, { center: [37.42, 141.03], zoom: 9, theme: 'light' }); });
    await act(async () => { second = mountHistoricalMap(host, { center: [0, 0], zoom: 3, theme: 'dark' }); });
    expect(second).toBe(first);
    const pages = host.shadowRoot.querySelectorAll('[data-testid="hist"]');
    expect(pages).toHaveLength(1);
    expect(pages[0].dataset.theme).toBe('dark');
    expect(JSON.parse(pages[0].dataset.view).center).toEqual([141.03, 37.42]);
    await act(async () => { first(); });
  });

  it('refuses a missing host', () => {
    expect(() => mountHistoricalMap(null, {})).toThrow('needs an element');
  });
});
