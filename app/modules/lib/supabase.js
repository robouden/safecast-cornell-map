// modules/lib/supabase.js — lazily-created Supabase browser client.
//
// The client is created ONLY when both VITE_SUPABASE_URL and
// VITE_SUPABASE_ANON_KEY are present at build time. A missing value is a
// normal, reportable state ("not configured"), not a crash: the starter app
// must build and run before anyone has wired Supabase up.
//
// The anon key is public-by-design — it ships inside the JS bundle where
// anyone can read it. RLS on project xnbyvefosvgdnvuxmhir is the boundary.
// Never put a service-role key anywhere near this file.

import { createClient } from '@supabase/supabase-js';

function env(name, overrides) {
  if (overrides && Object.prototype.hasOwnProperty.call(overrides, name)) {
    return overrides[name];
  }
  if (typeof import.meta !== 'undefined' && import.meta.env) {
    return import.meta.env[name];
  }
  return undefined;
}

/** { configured: boolean, missing: string[] } — what the bundle actually has. */
export function supabaseConfigStatus(overrides) {
  const url = (env('VITE_SUPABASE_URL', overrides) ?? '').trim();
  const key = (env('VITE_SUPABASE_ANON_KEY', overrides) ?? '').trim();
  const missing = [];
  if (url === '') missing.push('VITE_SUPABASE_URL');
  if (key === '') missing.push('VITE_SUPABASE_ANON_KEY');
  return { configured: missing.length === 0, missing, url, key };
}

let cached = null;

/** The client, or null when the build had no Supabase config. */
export function getSupabaseClient(overrides) {
  const status = supabaseConfigStatus(overrides);
  if (!status.configured) return null;
  if (cached === null) {
    cached = createClient(status.url, status.key, {
      auth: { persistSession: true, autoRefreshToken: true },
    });
  }
  return cached;
}

/** Test seam: drop the memoized client. */
export function resetSupabaseClient() {
  cached = null;
}
