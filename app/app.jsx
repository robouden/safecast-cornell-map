// app.jsx — the Safecast SPA: Measurement Insights (T-009) over the T-008
// slice, plus the starter's /health and Supabase status tiles.
import React, { Suspense, lazy, useEffect, useState } from 'react';
import { API_BASE, apiUrl, getHealth } from './modules/lib/api.js';
import { supabaseConfigStatus } from './modules/lib/supabase.js';
import InsightsPage from './modules/insights/InsightsPage.jsx';
import './modules/insights/insights.css';
import './modules/archive/archive.css';

// #historical renders the historical hexagon map (T-042); lazy, so the map code stays out of the main chunk.
const HistoricalMapPage = lazy(() => import('./modules/archive/HistoricalMapPage.jsx'));
const isHistoricalHash = () => (globalThis.location?.hash ?? '').startsWith('#historical');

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
  const [historical, setHistorical] = useState(isHistoricalHash);
  useEffect(() => {
    const onHash = () => setHistorical(isHistoricalHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  if (historical) {
    return <Suspense fallback={null}><HistoricalMapPage /></Suspense>;
  }
  return (
    <>
      <InsightsPage />
      <main className="status">
        <style>{`
          .status { margin: 0 auto; max-width: 46rem; padding: 0 1rem 2rem; }
          .tile { border: 1px solid var(--border); border-radius: 8px; margin: 1rem 0; padding: 1rem; background: var(--surface); }
          .tile h2 { font-size: 1rem; margin: 0 0 .25rem; }
          .muted { color: var(--muted); font-size: .85rem; }
          .good { color: #157f3b; } .bad { color: var(--danger); }
          .tile dl { display: grid; grid-template-columns: 8rem 1fr; gap: .25rem 1rem; margin: 0; }
          .tile dt { font-weight: 600; } .tile dd { margin: 0; }
          code { font-size: .85em; }
        `}</style>
        <p className="muted">Service status · API base <code>{API_BASE}</code></p>
        <HealthTile />
        <SupabaseTile />
      </main>
    </>
  );
}
