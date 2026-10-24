// modules/archive/basemaps.js — the raster basemaps under the historical hexagons (decision D12).
//
// All four are Esri ArcGIS tile services, the same provider and credit string
// the Real-time prototype already uses (docs/suprita/_demo/prototype-aizuwakamatsu-oct16.html).
// Default is the Light Gray Canvas: a quiet base so the dose colours carry the map.
// Canvas styles come as a base layer plus a separate labels ("Reference")
// layer, which HexMap draws ABOVE the hexagons so place names stay readable.

const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services/';
const esri = (path) => `${ESRI}${path}/MapServer/tile/{z}/{y}/{x}`;

// Same wording as the prototype's ESRI_ATTR (HTML, rendered by MapLibre's attribution control).
const ESRI_ATTR = 'Tiles © Esri. Source: Esri, HERE, Garmin, © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors';
const ESRI_IMAGERY_ATTR = 'Tiles © Esri. Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community';

export const BASEMAPS = Object.freeze({
  lightGray: {
    id: 'lightGray',
    label: 'Light gray',
    tiles: [esri('Canvas/World_Light_Gray_Base')],
    attribution: ESRI_ATTR,
    maxzoom: 16,
    reference: { tiles: [esri('Canvas/World_Light_Gray_Reference')], maxzoom: 16 },
  },
  darkGray: {
    id: 'darkGray',
    label: 'Dark gray',
    tiles: [esri('Canvas/World_Dark_Gray_Base')],
    attribution: ESRI_ATTR,
    maxzoom: 16,
    reference: { tiles: [esri('Canvas/World_Dark_Gray_Reference')], maxzoom: 16 },
  },
  imagery: {
    id: 'imagery',
    label: 'Imagery',
    tiles: [esri('World_Imagery')],
    attribution: ESRI_IMAGERY_ATTR,
    maxzoom: 19,
  },
  street: {
    id: 'street',
    label: 'Street',
    tiles: [esri('World_Street_Map')],
    attribution: ESRI_ATTR,
    maxzoom: 18,
  },
});

export const DEFAULT_BASEMAP = 'lightGray';

/** The credit for the hexagon layer itself (CC0, courtesy, always shown). */
export const HEXAGON_CREDIT = '<a href="https://safecast.org" target="_blank" rel="noopener">Hexagons: derived from Safecast data (CC0)</a>';
