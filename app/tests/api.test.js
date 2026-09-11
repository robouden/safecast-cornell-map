import { describe, it, expect } from 'vitest';
import { resolveApiBase, apiUrl, getJson, DEFAULT_API_BASE } from '../modules/lib/api.js';

describe('resolveApiBase', () => {
  it('falls back to the path-relative default when unset or blank', () => {
    expect(resolveApiBase(undefined)).toBe(DEFAULT_API_BASE);
    expect(resolveApiBase('')).toBe(DEFAULT_API_BASE);
    expect(resolveApiBase('   ')).toBe(DEFAULT_API_BASE);
    expect(resolveApiBase('/')).toBe(DEFAULT_API_BASE);
  });

  it('keeps each tier path-relative and strips trailing slashes', () => {
    expect(resolveApiBase('/safecast-api')).toBe('/safecast-api');
    expect(resolveApiBase('/safecast-dev-api/')).toBe('/safecast-dev-api');
    // a bare path gains a leading slash so it never resolves against the route
    expect(resolveApiBase('safecast-dev-api')).toBe('/safecast-dev-api');
  });

  it('passes an absolute base through unchanged', () => {
    expect(resolveApiBase('https://connect.systems-apps.com/safecast-api/'))
      .toBe('https://connect.systems-apps.com/safecast-api');
  });
});

describe('apiUrl', () => {
  it('joins base and route with exactly one slash', () => {
    expect(apiUrl('/health', '/safecast-api')).toBe('/safecast-api/health');
    expect(apiUrl('health', '/safecast-api/')).toBe('/safecast-api/health');
    expect(apiUrl('/health', '')).toBe('/safecast-api/health');
  });
});

describe('getJson', () => {
  it('requests the joined URL and returns parsed JSON', async () => {
    let seen = null;
    const fetchImpl = async (url) => {
      seen = url;
      return { ok: true, status: 200, json: async () => ({ status: 'ok' }) };
    };
    const body = await getJson('/health', { base: '/safecast-dev-api', fetchImpl });
    expect(seen).toBe('/safecast-dev-api/health');
    expect(body).toEqual({ status: 'ok' });
  });

  it('throws on a non-2xx instead of returning a half-truth', async () => {
    const fetchImpl = async () => ({ ok: false, status: 502, json: async () => ({}) });
    await expect(getJson('/health', { base: '/safecast-api', fetchImpl }))
      .rejects.toThrow(/502/);
  });
});
