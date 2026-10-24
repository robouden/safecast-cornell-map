// maplibreWorker.js — the MapLibre 6 worker URL, emitted by Vite as a
// self-contained chunk (?worker&url; plain ?url would ship the worker without
// its shared sibling module). Kept apart so tests can mock this one import.
export { default } from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
