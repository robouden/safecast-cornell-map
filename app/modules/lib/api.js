// modules/lib/api.js — the one place the SPA learns where the API lives.
//
// The base is baked in at build time from VITE_API_BASE and MUST stay
// path-relative ('/safecast-api', not 'https://connect.systems-apps.com/...').
// A path-relative base resolves against window.location.origin, so one bundle
// works same-origin on Connect's vanity path AND behind a fronting custom
// domain. An absolute URL forces a cross-origin request that CORS blocks.

export const DEFAULT_API_BASE = '/safecast-api';

/**
 * Normalize an API base: default when unset/blank, strip trailing slashes,
 * and add a leading slash to a bare path so it never resolves relative to the
 * current route. Absolute http(s) bases are passed through unchanged (they are
 * legal, just discouraged — see the note above).
 */
export function resolveApiBase(raw) {
  const value = (raw ?? '').trim();
  if (value === '') return DEFAULT_API_BASE;
  const noTrailing = value.replace(/\/+$/, '');
  if (noTrailing === '') return DEFAULT_API_BASE;
  if (/^https?:\/\//i.test(noTrailing)) return noTrailing;
  return noTrailing.startsWith('/') ? noTrailing : `/${noTrailing}`;
}

export const API_BASE = resolveApiBase(
  typeof import.meta !== 'undefined' && import.meta.env
    ? import.meta.env.VITE_API_BASE
    : undefined
);

/** Join the resolved base and a route into one URL with exactly one slash. */
export function apiUrl(route, base = API_BASE) {
  const path = route.startsWith('/') ? route : `/${route}`;
  return `${resolveApiBase(base)}${path}`;
}

/** GET a JSON route. Throws on a non-2xx so callers can render a real error. */
export async function getJson(route, { base = API_BASE, fetchImpl = fetch } = {}) {
  const url = apiUrl(route, base);
  const response = await fetchImpl(url, { headers: { Accept: 'application/json' } });
  if (!response.ok) {
    throw new Error(`GET ${url} failed: ${response.status}`);
  }
  return response.json();
}

/** GET /health. Returns the Plumber payload {status, time, r_version, deps}. */
export function getHealth(options = {}) {
  return getJson('/health', options);
}
