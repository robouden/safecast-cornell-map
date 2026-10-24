// modules/archive/HexMap.jsx — the historical hexagon map (M-03, T-042 part a).
//
// A MapLibre GL map showing the archive's H3 hexagon tiles over an Esri raster
// basemap. MapLibre (about 1 MB) is loaded with a dynamic import() inside an
// effect, so a page that never mounts this component does not pay for it.
//
// Rendering: one GeoJSON source `hex` (promoteId 'h3') with one polygon per
// on-screen record; `fill-color` interpolates the feature's `pos` (0..1) over
// the diverging blue-to-red ramp (DIVERGING_RAMP), with 0.5 at the national
// (Japan) median of the active window and unit (D17; divergingScale and
// nationalReference in lib/tiles.js, wired in useHexTiles), so colours do not
// change when the viewer pans. There is one colour scheme: the rank mode and
// the dose-token ramp were removed. Alpha follows sqrt(n)
// so sparse cells look lighter. A second source `hex-prev` holds the previous resolution for the
// 250 ms crossfade. Values shown are derived aggregates of Safecast readings,
// never raw readings. Data: Safecast (CC0 1.0), https://safecast.org

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { cellToParent } from 'h3-js';
import { BASEMAPS, DEFAULT_BASEMAP, HEXAGON_CREDIT } from './basemaps.js';
import { useHexTiles } from './useHexTiles.js';
import { DIVERGING_RAMP, RES2_PARENT, cellPolygon, parentRes, tilePath } from '../lib/tiles.js';
import './hexmap.css';

const DEFAULT_VIEW = { center: [138.6, 37.4], zoom: 5 };
const FADE_MS = 250;

function readToken(el, name, fallback) {
  try { return getComputedStyle(el).getPropertyValue(name).trim() || fallback; } catch { return fallback; }
}

const prefersReducedMotion = () => {
  try { return Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches); } catch { return false; }
};

// ---------------------------------------------------------------------------
// Style expressions

/** Colour from `pos`, with the n-based alpha multiplied in (so layer fill-opacity can crossfade). */
function fillColorExpression(stops) {
  const last = stops.length - 1;
  const interp = ['interpolate', ['linear'], ['coalesce', ['get', 'pos'], 0]];
  stops.forEach((c, i) => { interp.push(i / last, ['to-color', c]); });
  const nAlpha = ['interpolate', ['linear'], ['sqrt', ['to-number', ['get', 'n'], 1]], 1, 0.35, 100, 0.9];
  const hoverBoost = ['case', ['boolean', ['feature-state', 'hover'], false], 1.25, 1];
  const rgba = (i) => ['at', i, ['to-rgba', ['var', 'c']]];
  return [
    'let', 'c', interp,
    ['rgba', rgba(0), rgba(1), rgba(2), ['*', rgba(3), ['min', 1, ['*', nAlpha, hoverBoost]]]],
  ];
}

const hoverNumber = (hover, rest) => ['case', ['boolean', ['feature-state', 'hover'], false], hover, rest];
const selectedNumber = (on, rest) => ['case', ['boolean', ['feature-state', 'selected'], false], on, rest];

const EMPTY_FC = { type: 'FeatureCollection', features: [] };

// Polygons are pure functions of the cell id; cache them across pans.
const polygonCache = new Map();
function polygonFor(h3) {
  let coords = polygonCache.get(h3);
  if (!coords) {
    coords = cellPolygon(h3);
    if (polygonCache.size > 30000) polygonCache.clear();
    polygonCache.set(h3, coords);
  }
  return coords;
}

function toFeatureCollection(records) {
  return {
    type: 'FeatureCollection',
    features: records.map((r) => ({
      type: 'Feature',
      properties: { h3: r.h3, pos: r.pos, p50: r.p50, n: r.n },
      geometry: { type: 'Polygon', coordinates: polygonFor(r.h3) },
    })),
  };
}

// ---------------------------------------------------------------------------
// Map layers

function addHexLayers(map, { colors, lineColor, selectColor, casingColor, reduced }) {
  const fillColor = fillColorExpression(colors);
  const transition = { duration: reduced ? 0 : FADE_MS, delay: 0 };
  for (const id of ['hex-prev', 'hex']) {
    map.addSource(id, { type: 'geojson', data: EMPTY_FC, promoteId: 'h3' });
    map.addLayer({
      id: `${id}-fill`,
      type: 'fill',
      source: id,
      paint: {
        'fill-color': fillColor,
        'fill-opacity': id === 'hex' ? 1 : 0,
        'fill-opacity-transition': transition,
        'fill-antialias': false,
      },
    });
    map.addLayer({
      id: `${id}-line`,
      type: 'line',
      source: id,
      paint: {
        'line-color': lineColor,
        'line-opacity': id === 'hex' ? 0.55 : 0,
        'line-opacity-transition': transition,
        'line-width': id === 'hex' ? hoverNumber(2, 0.6) : 0.6,
      },
    });
  }
  // Selected cell: a light casing under a dark line so it reads over any basemap.
  map.addLayer({
    id: 'hex-selected-casing',
    type: 'line',
    source: 'hex',
    paint: { 'line-color': casingColor, 'line-width': selectedNumber(6, 0), 'line-opacity': 0.9 },
  });
  map.addLayer({
    id: 'hex-selected',
    type: 'line',
    source: 'hex',
    paint: { 'line-color': selectColor, 'line-width': selectedNumber(3, 0) },
  });
}

function applyBasemap(map, key) {
  const bm = BASEMAPS[key] || BASEMAPS[DEFAULT_BASEMAP];
  for (const id of ['basemap-ref', 'basemap-base']) {
    if (map.getLayer(id)) map.removeLayer(id);
    if (map.getSource(id)) map.removeSource(id);
  }
  map.addSource('basemap-base', {
    type: 'raster', tiles: bm.tiles, tileSize: 256, maxzoom: bm.maxzoom, attribution: bm.attribution,
  });
  // Under the hexagons.
  map.addLayer({ id: 'basemap-base', type: 'raster', source: 'basemap-base' }, map.getLayer('hex-prev-fill') ? 'hex-prev-fill' : undefined);
  if (bm.reference) {
    map.addSource('basemap-ref', {
      type: 'raster', tiles: bm.reference.tiles, tileSize: 256, maxzoom: bm.reference.maxzoom,
    });
    // Labels above the hexagons.
    map.addLayer({ id: 'basemap-ref', type: 'raster', source: 'basemap-ref' });
  }
}

const frame = (fn) => {
  if (typeof requestAnimationFrame === 'function') {
    const id = requestAnimationFrame(fn);
    return () => cancelAnimationFrame(id);
  }
  const id = setTimeout(fn, 16);
  return () => clearTimeout(id);
};

// ---------------------------------------------------------------------------

export default function HexMap({
  initialView = DEFAULT_VIEW,
  unit = 'cpm',
  basemap = DEFAULT_BASEMAP,
  window: windowId,
  today,
  selectedCell = null,
  onCellClick,
  onCellHover,
  onViewData,
  retryToken = 0,
  tilesBase,
  fetchImpl,
}) {
  const rootRef = useRef(null);
  const mapRef = useRef(null);
  const [ready, setReady] = useState(false);
  const [mapView, setMapView] = useState(null); // {zoom, bbox}
  const [loadError, setLoadError] = useState(null);
  const appliedBasemap = useRef(null);

  // Latest props for map event handlers (which are registered once).
  const live = useRef({});
  live.current = { onCellClick, onCellHover, basemap, unit };
  const view0 = useRef(initialView);

  const data = useHexTiles(mapView, {
    unit, window: windowId, today, tilesBase, fetchImpl, retryToken,
  });

  const dataRef = useRef(data);
  dataRef.current = data;
  const recordsById = useRef(new Map());

  // --- create the map (lazy) --------------------------------------------------
  useEffect(() => {
    let cancelled = false;
    let map = null;
    const root = rootRef.current;

    (async () => {
      let mod;
      let workerUrl;
      try {
        // MapLibre 6 runs tile parsing in a worker that bundlers must emit
        // themselves: Vite's ?worker&url gives a self-contained worker chunk.
        [mod, { default: workerUrl }] = await Promise.all([
          import('maplibre-gl'),
          import('./maplibreWorker.js'),
          import('maplibre-gl/dist/maplibre-gl.css'),
        ]);
      } catch (err) {
        if (!cancelled) setLoadError(`The map library could not be loaded: ${(err && err.message) || err}`);
        return;
      }
      if (cancelled || !root) return;
      const ml = mod.default && mod.default.Map ? mod.default : mod;
      const setWorkerUrl = mod.setWorkerUrl || ml.setWorkerUrl;
      if (setWorkerUrl && workerUrl) setWorkerUrl(workerUrl);
      const reduced = prefersReducedMotion();
      const v = view0.current || DEFAULT_VIEW;

      map = new ml.Map({
        container: root,
        style: {
          version: 8,
          sources: {},
          layers: [{ id: 'background', type: 'background', paint: { 'background-color': readToken(root, '--surface-2', '#f4f4f4') } }],
        },
        center: v.center || DEFAULT_VIEW.center,
        zoom: v.zoom ?? DEFAULT_VIEW.zoom,
        attributionControl: false,
        fadeDuration: reduced ? 0 : 300,
        dragRotate: false,
        pitchWithRotate: false,
        maxZoom: 18,
      });
      mapRef.current = map;
      map.addControl(new ml.AttributionControl({ compact: false, customAttribution: HEXAGON_CREDIT }), 'bottom-right');
      map.addControl(new ml.NavigationControl({ showCompass: false }), 'top-right');
      if (map.touchZoomRotate?.disableRotation) map.touchZoomRotate.disableRotation();

      const snapshot = () => {
        const b = map.getBounds();
        setMapView({ zoom: map.getZoom(), bbox: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()] });
      };

      map.on('load', () => {
        if (cancelled) return;
        addHexLayers(map, {
          colors: DIVERGING_RAMP,
          lineColor: readToken(root, '--hex-line', '#6b6b6b'),
          selectColor: readToken(root, '--fg', '#1a1a1a'),
          casingColor: '#ffffff',
          reduced,
        });
        applyBasemap(map, live.current.basemap);
        appliedBasemap.current = live.current.basemap;

        let hovered = null;
        const setHover = (id) => {
          if (hovered === id) return;
          if (hovered !== null) map.setFeatureState({ source: 'hex', id: hovered }, { hover: false });
          hovered = id;
          if (id !== null) map.setFeatureState({ source: 'hex', id }, { hover: true });
          live.current.onCellHover?.(id === null ? null : (recordsById.current.get(id) || null));
        };
        map.on('mousemove', 'hex-fill', (e) => {
          const h3 = e.features?.[0]?.properties?.h3;
          if (h3 !== undefined) { map.getCanvas().style.cursor = 'pointer'; setHover(h3); }
        });
        map.on('mouseleave', 'hex-fill', () => { map.getCanvas().style.cursor = ''; setHover(null); });
        map.on('click', 'hex-fill', (e) => {
          const h3 = e.features?.[0]?.properties?.h3;
          const record = h3 !== undefined ? recordsById.current.get(h3) : null;
          if (!record) return;
          const { res, build, window: shownWindow } = dataRef.current;
          const parent = res === 2 ? RES2_PARENT : cellToParent(h3, parentRes(res));
          live.current.onCellClick?.(record, {
            res, parent, window: shownWindow, tilePath: tilePath(build, res, shownWindow, parent), build,
          });
        });
        map.on('moveend', snapshot);
        // The container can change size after load (phone layout, panel resize): MapLibre
        // fires 'resize', not 'moveend', so the visible area must be re-read here too.
        map.on('resize', snapshot);
        snapshot();
        setReady(true);
      });
    })();

    return () => {
      cancelled = true;
      if (map) {
        try { map.remove(); } catch { /* already gone */ }
      }
      mapRef.current = null;
      setReady(false);
    };
    // The map is created once; props reach it through the effects below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // --- basemap swap (same map, new sources) ------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    if (appliedBasemap.current === basemap) return;
    appliedBasemap.current = basemap;
    applyBasemap(map, basemap);
  }, [ready, basemap]);

  // --- data -> sources, with the resolution crossfade -------------------------------
  const shown = useRef({ res: null, fc: EMPTY_FC });
  const anim = useRef({ cancel: null, timer: null });
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    const fc = toFeatureCollection(data.records);
    recordsById.current = new Map(data.records.map((r) => [r.h3, r]));
    const prev = shown.current;
    const resChanged = prev.res !== null && data.res !== prev.res && prev.fc.features.length > 0;
    const reduced = prefersReducedMotion();
    const ms = reduced ? 0 : FADE_MS;
    const set = (id, collection) => map.getSource(id)?.setData(collection);
    const fade = (layerId, opacity, duration) => {
      const kind = layerId.endsWith('-fill') ? 'fill-opacity' : 'line-opacity';
      map.setPaintProperty(layerId, `${kind}-transition`, { duration, delay: 0 });
      map.setPaintProperty(layerId, kind, opacity);
    };
    anim.current.cancel?.();
    clearTimeout(anim.current.timer);

    if (resChanged) {
      // Old resolution to `hex-prev` at full strength, new one in `hex` at zero; then fade across.
      set('hex-prev', prev.fc);
      fade('hex-prev-fill', 1, 0); fade('hex-prev-line', 0.55, 0);
      fade('hex-fill', 0, 0); fade('hex-line', 0, 0);
      set('hex', fc);
      const go = () => {
        fade('hex-prev-fill', 0, ms); fade('hex-prev-line', 0, ms);
        fade('hex-fill', 1, ms); fade('hex-line', 0.55, ms);
        anim.current.timer = setTimeout(() => set('hex-prev', EMPTY_FC), ms + 50);
      };
      if (reduced) go();
      else {
        const c1 = frame(() => { anim.current.cancel = frame(go); });
        anim.current.cancel = c1;
      }
    } else {
      set('hex', fc);
    }
    shown.current = { res: data.res, fc };
  }, [ready, data.records, data.res]);

  // --- selected cell ------------------------------------------------------------
  const selectedApplied = useRef(null);
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    if (selectedApplied.current !== null) map.setFeatureState({ source: 'hex', id: selectedApplied.current }, { selected: false });
    if (selectedCell) map.setFeatureState({ source: 'hex', id: selectedCell }, { selected: true });
    selectedApplied.current = selectedCell || null;
  }, [ready, selectedCell, data.res]);

  // --- report what is on screen -----------------------------------------------------
  live.current.onViewData = onViewData;
  const viewData = useMemo(() => ({
    status: loadError ? 'error' : data.status,
    error: loadError || data.error,
    records: data.records,
    scale: data.scale,
    res: data.res ?? null,
    window: data.window ?? null,
    windows: data.windows,
    zoom: data.zoom ?? mapView?.zoom ?? null,
    bbox: data.bbox ?? mapView?.bbox ?? null,
    build: data.build,
    builtAt: data.builtAt,
    tileNote: data.tileNote,
    pointer: data.pointer,
  }), [data, mapView, loadError]);
  useEffect(() => { live.current.onViewData?.(viewData); }, [viewData]);

  useEffect(() => () => {
    anim.current.cancel?.();
    clearTimeout(anim.current.timer);
  }, []);

  return (
    <div
      className="hexmap"
      data-status={viewData.status}
      role="region"
      aria-label="Safecast historical hexagon map (derived aggregates, not raw readings)"
      ref={rootRef}
    />
  );
}
