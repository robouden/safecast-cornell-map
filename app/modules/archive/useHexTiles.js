// modules/archive/useHexTiles.js — React glue between the map's viewport and the tile data layer.
//
//   const data = useHexTiles({ zoom, bbox }, { unit, window, today, tilesBase, fetchImpl, retryToken });
//
// Fetches current.json once (again when retryToken changes), picks the active
// window (the requested one if published, else the latest complete calendar
// year, else "all"; D16), fetches that window's parents list (cached per
// window), then on each (debounced) viewport change works out the resolution
// (resForZoom, clamped to what the window has), the parent tiles in view
// (parentsInView), fetches them through one shared LRU cache with an
// AbortController per view (a newer view aborts the older one), and derives
// the on-screen records of the active unit and the diverging colour position
// of each (divergingScale in lib/tiles.js).
//
// The colour scale is NOT the viewport's (D17). Alongside every view the hook
// fetches, once per window, the res-4 tiles that cover Japan (fetchNationalTiles,
// through the same cache) and computes the national reference of the active unit
// (nationalReference: the median of the res-4 cell medians inside JAPAN_POLYGON,
// and their 5th / 95th percentiles), memoised per (build, window, unit). The
// reference is the scale's median and ends, so colours do not change when the
// viewer pans. If a window has no Japan data (or those tiles cannot be fetched)
// the scale falls back to the on-screen one and `scale.source` says so
// ('screen' instead of 'japan'). A global historical median is the planned
// replacement for the national one.
//
// Nothing here is a raw Safecast reading: every number comes from a published
// derived tile. There is no fallback data; failures surface as status 'error'.

import { useEffect, useMemo, useRef, useState } from 'react';
import {
  availableRes, clampRes, createTileCache, defaultWindow, divergingScale, fetchNationalTiles,
  fetchParents, fetchPointer, nationalReference, normaliseUnit, parentsInView, recordsInView,
  resForZoom, tilePath,
} from '../lib/tiles.js';

const isAbort = (err, signal) => signal?.aborted || err?.name === 'AbortError';
const messageOf = (err) => (err && err.message) || String(err);

export function useHexTiles(view, {
  unit = 'cpm', window: requestedWindow, today,
  tilesBase, fetchImpl, retryToken = 0, debounceMs = 250,
} = {}) {
  const [base, setBase] = useState(null); // {pointer} | {error}
  const [parentsState, setParentsState] = useState(null); // {window, parents} | {window, error}
  const [target, setTarget] = useState(null); // debounced view
  const [loaded, setLoaded] = useState(null); // {res, window, zoom, bbox, tiles, build, national}
  const [loading, setLoading] = useState(true);
  const [tileError, setTileError] = useState(null);
  const parentsCache = useRef(new Map());
  const referenceCache = useRef(new Map()); // `${build}|${window}|${unit}` -> nationalReference()

  const cache = useMemo(
    () => createTileCache({ fetch: fetchImpl, base: tilesBase }),
    [fetchImpl, tilesBase],
  );

  // 1. Pointer (once, and again on retry).
  useEffect(() => {
    const ctl = new AbortController();
    setBase(null);
    setParentsState(null);
    setTileError(null);
    setLoading(true);
    parentsCache.current = new Map();
    referenceCache.current = new Map();
    (async () => {
      try {
        const pointer = await fetchPointer({ base: tilesBase, fetch: fetchImpl, signal: ctl.signal });
        if (!ctl.signal.aborted) setBase({ pointer });
      } catch (err) {
        if (!isAbort(err, ctl.signal)) setBase({ error: messageOf(err) });
      }
    })();
    return () => ctl.abort();
  }, [tilesBase, fetchImpl, retryToken]);

  // The active window: the requested one when published, else the D16 default.
  const pointer = base?.pointer ?? null;
  const windows = pointer?.windows ?? null;
  const activeWindow = useMemo(() => {
    if (!windows) return null;
    return requestedWindow && windows.includes(requestedWindow) ? requestedWindow : defaultWindow(windows, today);
  }, [windows, requestedWindow, today]);

  // 2. That window's parents list (fetched once per window, then cached).
  useEffect(() => {
    if (!pointer || !activeWindow) return undefined;
    const cached = parentsCache.current.get(activeWindow);
    if (cached) { setParentsState({ window: activeWindow, parents: cached }); return undefined; }
    const ctl = new AbortController();
    setParentsState(null);
    setLoading(true);
    (async () => {
      try {
        const parents = await fetchParents(pointer, { window: activeWindow, base: tilesBase, fetch: fetchImpl, signal: ctl.signal });
        parentsCache.current.set(activeWindow, parents);
        if (!ctl.signal.aborted) setParentsState({ window: activeWindow, parents });
      } catch (err) {
        if (!isAbort(err, ctl.signal)) setParentsState({ window: activeWindow, error: messageOf(err) });
      }
    })();
    return () => ctl.abort();
  }, [pointer, activeWindow, tilesBase, fetchImpl]);

  // 3. Debounce the viewport: the first view applies at once, later ones after debounceMs.
  const first = useRef(true);
  useEffect(() => {
    if (!view?.bbox) return undefined;
    if (first.current) { first.current = false; setTarget(view); return undefined; }
    const t = setTimeout(() => setTarget(view), debounceMs);
    return () => clearTimeout(t);
  }, [view, debounceMs]);

  // 4. Fetch the tiles for the (debounced) view; a newer view or window aborts this one.
  const parentsReady = parentsState && parentsState.window === activeWindow && parentsState.parents ? parentsState.parents : null;
  useEffect(() => {
    if (!pointer || !target || !parentsReady) return undefined;
    const ctl = new AbortController();
    const available = availableRes({ [activeWindow]: parentsReady }, activeWindow, pointer.resolutions);
    const res = clampRes(resForZoom(target.zoom), available);
    const build = pointer.current_build;
    const parents = parentsInView(target.bbox, res, parentsReady[res]);
    // The national reference's tiles (res 4 over Japan) load with the view so the first
    // paint already has its final colours. A failure there is not fatal: no reference.
    const national = fetchNationalTiles({
      cache, build, window: activeWindow, parentsSet: parentsReady[4], signal: ctl.signal,
    }).catch((err) => {
      if (isAbort(err, ctl.signal)) throw err;
      return null;
    });
    setLoading(true);
    setTileError(null);
    Promise.all([
      Promise.all(parents.map((p) => cache.get(tilePath(build, res, activeWindow, p), ctl.signal))),
      national,
    ])
      .then(([tiles, nationalTiles]) => {
        if (ctl.signal.aborted) return;
        setLoaded({ res, window: activeWindow, zoom: target.zoom, bbox: target.bbox, tiles, build, national: nationalTiles });
        setLoading(false);
      })
      .catch((err) => {
        if (isAbort(err, ctl.signal)) return;
        setTileError(messageOf(err));
        setLoading(false);
      });
    return () => ctl.abort();
  }, [pointer, target, parentsReady, activeWindow, cache]);

  // 5. Derive records and colour positions for the active unit (a unit change does not refetch).
  //    The scale is the national reference when the window has one, else the on-screen scale.
  const derived = useMemo(() => {
    if (!loaded) return { records: [], scale: null };
    const recs = recordsInView(loaded.tiles, loaded.bbox, unit);
    const key = `${loaded.build}|${loaded.window}|${unit}`;
    let reference = referenceCache.current.get(key);
    if (!reference && loaded.national) {
      reference = nationalReference(loaded.national, unit);
      referenceCache.current.set(key, reference);
    }
    const fixed = reference && reference.n_cells > 0 ? reference : null;
    const div = divergingScale(recs.map((r) => r.p50), fixed);
    return {
      scale: {
        median: div.median, lo: div.lo, hi: div.hi,
        source: fixed ? 'japan' : 'screen',
        n_cells: fixed ? fixed.n_cells : null,
      },
      records: recs.map((r) => ({ ...normaliseUnit(r), pos: div.position(r.p50) })),
    };
  }, [loaded, unit]);

  return useMemo(() => {
    const error = base?.error ?? parentsState?.error ?? tileError ?? null;
    let status;
    if (error) status = 'error';
    else if (loading || !loaded) status = 'loading';
    else status = derived.records.length > 0 ? 'ready' : 'empty';
    const showData = !error && loaded;
    return {
      status,
      error,
      records: showData ? derived.records : [],
      scale: showData ? derived.scale : null,
      res: loaded?.res ?? null,
      window: loaded?.window ?? activeWindow,
      windows: windows ?? [],
      zoom: loaded?.zoom ?? null,
      bbox: loaded?.bbox ?? null,
      build: pointer?.current_build ?? null,
      builtAt: pointer?.built_at ?? null,
      tileNote: loaded?.tiles?.find((t) => t?.note)?.note ?? null,
      pointer,
    };
  }, [base, parentsState, tileError, loading, loaded, derived, activeWindow, windows, pointer]);
}
