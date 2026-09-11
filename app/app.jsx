// app.jsx — the whole Safecast starter SPA: a title, a placeholder panel for
// the map + dashboard revamp, and a live /health tile for the Plumber API.
import React, { useEffect, useState } from 'react';
import { API_BASE, apiUrl, getHealth } from './modules/lib/api.js';
import { supabaseConfigStatus } from './modules/lib/supabase.js';

function HealthTile() {
  const [state, setState] = useState({ phase: 'loading' });

  useEffect(() => {
    let live = true;
    getHealth()
      .then((payload) => { if (live) setState({ phase: 'ok', payload }); })
      .catch((error) => { if (live) setState({ phase: 'error', message: error.message }); });
    return () => { live = false; };
  }, []);

  return (
    <section className="tile" aria-labelledby="health-heading">
      <h2 id="health-heading">API health</h2>
      <p className="muted">
        GET <code>{apiUrl('/health')}</code> (path-relative — resolves against
        this page's origin, so the same bundle works on Connect and behind a
        fronting domain)
      </p>
      {state.phase === 'loading' && <p>Checking…</p>}
      {state.phase === 'error' && (
        <p className="bad">
          NOT REACHABLE — {state.message}. The API content may not be deployed
          yet, or <code>VITE_API_BASE</code> points at the wrong tier.
        </p>
      )}
      {state.phase === 'ok' && (
        <dl>
          <dt>status</dt><dd className="good">{String(state.payload.status)}</dd>
          <dt>time</dt><dd>{String(state.payload.time)}</dd>
          <dt>r_version</dt><dd>{String(state.payload.r_version)}</dd>
          <dt>deps</dt><dd>{[].concat(state.payload.deps ?? []).join(', ') || '—'}</dd>
        </dl>
      )}
    </section>
  );
}

function SupabaseTile() {
  const status = supabaseConfigStatus();
  return (
    <section className="tile" aria-labelledby="supabase-heading">
      <h2 id="supabase-heading">Supabase</h2>
      {status.configured ? (
        <p className="good">Configured — client available to modules/lib/supabase.js.</p>
      ) : (
        <p className="bad">
          Not configured. Missing build-time {status.missing.join(' and ')}.
          Copy <code>app/.env.example</code> to <code>app/.env.local</code> for
          local work, and set the same names as GitHub repo variables for CI.
        </p>
      )}
    </section>
  );
}

export default function App() {
  return (
    <main>
      <style>{`
        :root { color-scheme: light dark; }
        main { font: 15px/1.5 system-ui, sans-serif; margin: 0 auto; max-width: 46rem; padding: 2rem 1rem; }
        h1 { font-size: 1.6rem; margin-bottom: 0.25rem; }
        .tile { border: 1px solid rgba(128,128,128,.4); border-radius: 8px; margin: 1rem 0; padding: 1rem; }
        .placeholder { border-style: dashed; }
        .muted { color: rgba(128,128,128,1); font-size: .85rem; }
        .good { color: #157f3b; } .bad { color: #b3261e; }
        dl { display: grid; grid-template-columns: 8rem 1fr; gap: .25rem 1rem; margin: 0; }
        dt { font-weight: 600; } dd { margin: 0; }
        code { font-size: .85em; }
      `}</style>

      <h1>Safecast</h1>
      <p className="muted">Starter SPA · API base <code>{API_BASE}</code></p>

      <section className="tile placeholder" aria-labelledby="revamp-heading">
        <h2 id="revamp-heading">Safecast Map + Dashboard Revamp</h2>
        <p>
          Placeholder. The map and dashboard land here once the data layer is
          wired; this starter exists to prove the deploy path end to end first.
        </p>
      </section>

      <HealthTile />
      <SupabaseTile />
    </main>
  );
}
