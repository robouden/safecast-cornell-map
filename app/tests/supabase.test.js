import { describe, it, expect, beforeEach } from 'vitest';
import {
  supabaseConfigStatus,
  getSupabaseClient,
  resetSupabaseClient,
} from '../modules/lib/supabase.js';

beforeEach(() => resetSupabaseClient());

describe('supabaseConfigStatus', () => {
  it('reports a clear not-configured state when either value is missing', () => {
    const none = supabaseConfigStatus({ VITE_SUPABASE_URL: '', VITE_SUPABASE_ANON_KEY: '' });
    expect(none.configured).toBe(false);
    expect(none.missing).toEqual(['VITE_SUPABASE_URL', 'VITE_SUPABASE_ANON_KEY']);

    const keyOnly = supabaseConfigStatus({
      VITE_SUPABASE_URL: 'https://xnbyvefosvgdnvuxmhir.supabase.co',
      VITE_SUPABASE_ANON_KEY: '   ',
    });
    expect(keyOnly.configured).toBe(false);
    expect(keyOnly.missing).toEqual(['VITE_SUPABASE_ANON_KEY']);
  });
});

describe('getSupabaseClient', () => {
  it('returns null rather than throwing when the build had no config', () => {
    expect(getSupabaseClient({ VITE_SUPABASE_URL: '', VITE_SUPABASE_ANON_KEY: '' })).toBe(null);
  });

  it('creates and memoizes a client when both values are present', () => {
    const overrides = {
      VITE_SUPABASE_URL: 'https://xnbyvefosvgdnvuxmhir.supabase.co',
      VITE_SUPABASE_ANON_KEY: 'placeholder-anon-key-for-tests',
    };
    const first = getSupabaseClient(overrides);
    expect(first).not.toBe(null);
    expect(getSupabaseClient(overrides)).toBe(first);
  });
});
