// insights-embed.jsx — Measurement Insights (T-009) as a module the HTML
// prototype (docs/suprita/_demo/prototype-aizuwakamatsu-oct16.html) mounts
// into its Measurement Insights tab (T-010).
//
// Built by vite.embed.config.js into one IIFE file, safecast-insights.js,
// which sets window.SafecastInsights = { mount, mountHistoricalMap, apiBase,
// loadMapSlice }. The same InsightsPage, data module and source guard as the
// SPA; nothing is forked. The MapLibre worker (assets/*.js) is emitted next to
// the bundle and found relative to the script, so ship the whole folder.
//
// The page renders inside a SHADOW ROOT on the host element: the prototype
// and insights.css share class names (.card, .seg, .legend, ...), and the
// shadow root keeps each side's rules off the other. CSS custom properties
// still inherit in, so the prototype's tokens and colour modes apply.
//
// The API base is baked in at build time from VITE_API_BASE (path-relative,
// see modules/lib/api.js); build-insights-preview.mjs checks it.
import React from 'react';
import { createRoot } from 'react-dom/client';
import InsightsPage from './modules/insights/InsightsPage.jsx';
import { API_BASE } from './modules/lib/api.js';
import pageCss from './modules/insights/insights.css?inline';
import embedCss from './modules/insights/insights-embed.css?inline';
import HistoricalMapPage from './modules/archive/HistoricalMapPage.jsx';
import archiveCss from './modules/archive/archive.css?inline';
import hexmapCss from './modules/archive/hexmap.css?inline';
// A plain `import('maplibre-gl/dist/maplibre-gl.css')` (as HexMap.jsx does)
// lands in document.head, which a shadow root cannot see; inject this copy.
import maplibreCss from 'maplibre-gl/dist/maplibre-gl.css?inline';

const roots = new WeakMap();

/** Render Measurement Insights into `host` once; later calls are no-ops. */
export function mount(host) {
  if (!host || typeof host.attachShadow !== 'function') {
    throw new Error('SafecastInsights.mount needs an element');
  }
  if (roots.has(host)) return roots.get(host);
  const shadow = host.shadowRoot ?? host.attachShadow({ mode: 'open' });
  const style = document.createElement('style');
  style.textContent = `${pageCss}\n${embedCss}`;
  const container = document.createElement('div');
  shadow.replaceChildren(style, container);
  const root = createRoot(container);
  root.render(<React.StrictMode><InsightsPage /></React.StrictMode>);
  roots.set(host, root);
  return root;
}

// ---- Historical hexagon map (T-045) --------------------------------------
const histEntries = new WeakMap();
const HIST_THEMES = { light: 'light', dark: 'dark', colorblind: 'colour-safe', 'colour-safe': 'colour-safe', 'color-safe': 'colour-safe' };
// hexmap.css keys one rule on :root[data-theme], which matches nothing inside
// a shadow root; the page root is .hist[data-theme].
const histCss = [maplibreCss, archiveCss, hexmapCss.replaceAll(":root[data-theme='dark']", ".hist[data-theme='dark']")].join(String.fromCharCode(10))
  + ':host { display: block; width: 100%; height: 100%; min-height: 0; } .hist-page { height: 100%; }';

/** Leaflet centre ({lat, lng} or [lat, lng]) and zoom -> HistoricalMapPage's initialView ([lng, lat]; MapLibre zoom = Leaflet zoom - 1). */
function toInitialView(center, zoom) {
  const lat = Array.isArray(center) ? center[0] : center?.lat;
  const lng = Array.isArray(center) ? center[1] : center?.lng;
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return undefined;
  return { center: [lng, lat], zoom: Number.isFinite(zoom) ? Math.max(0, zoom - 1) : undefined };
}

/**
 * Render the historical hexagon map into `host` (shadow root, like mount()).
 * `center` is Leaflet's ({lat, lng} or [lat, lng]); `theme` is the prototype's
 * data-theme (light | dark | colorblind). Returns an unmount function. A second
 * call for the same host re-uses it: only the theme is updated and the same
 * unmount function comes back (the viewer keeps their place on the map).
 */
export function mountHistoricalMap(host, { center, zoom, theme } = {}) {
  if (!host || typeof host.attachShadow !== 'function') {
    throw new Error('SafecastInsights.mountHistoricalMap needs an element');
  }
  const themeName = HIST_THEMES[String(theme ?? '').toLowerCase()];
  const initialView = toInitialView(center, zoom);
  const existing = histEntries.get(host);
  if (existing) {
    existing.render(themeName);
    return existing.unmount;
  }
  const shadow = host.shadowRoot ?? host.attachShadow({ mode: 'open' });
  const style = document.createElement('style');
  style.textContent = histCss;
  const container = document.createElement('div');
  container.style.cssText = 'height:100%';
  shadow.replaceChildren(style, container);
  const root = createRoot(container);
  // No StrictMode: its double effect would create two WebGL maps.
  const render = (t) => root.render(<HistoricalMapPage initialView={initialView} theme={t} />);
  const unmount = () => {
    if (histEntries.get(host)?.unmount !== unmount) return;
    root.unmount();
    shadow.replaceChildren();
    histEntries.delete(host);
  };
  histEntries.set(host, { render, unmount });
  render(themeName);
  return unmount;
}

export const apiBase = API_BASE;

// Shared map adapter exported in the same tier-configured browser bundle.
export { loadMapSlice } from './modules/lib/mapMeasurements.js';
