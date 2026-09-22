// Vite config for the Safecast SPA.
//
// base: './' keeps every emitted asset URL RELATIVE to index.html. Posit
// Connect serves static content from a vanity path (/safecast/ in prod,
// /safecast-dev/ in dev) and, behind a fronting domain, from yet another
// prefix. An absolute '/assets/...' href would 404 under every one of those.
//
// server.proxy: `npm run dev` only serves the SPA — it does not run the API.
// In prod/dev-tier Connect, both the SPA and the API sit behind the same
// vanity host, so a path-relative fetch to VITE_API_BASE (e.g.
// /safecast-api/health) reaches the API same-origin with no proxy involved.
// Locally there is no shared host: the SPA is Vite on :5173 and the API is a
// standalone Plumber process on 127.0.0.1:8000 (started by api/runme.R), so
// without this proxy a fetch to VITE_API_BASE falls through to Vite's SPA
// fallback and returns index.html instead of JSON. The proxy forwards
// VITE_API_BASE requests to the local Plumber process and strips the prefix,
// since Plumber's own routes (plumber.R) are mounted at the root, not under
// /safecast-api.
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_');
  const apiBase = (env.VITE_API_BASE || '/safecast-api').replace(/\/+$/, '');

  return {
    base: './',
    plugins: [react()],
    build: {
      outDir: 'dist',
      emptyOutDir: true,
    },
    server: {
      proxy: {
        [apiBase]: {
          target: 'http://127.0.0.1:8000',
          changeOrigin: true,
          rewrite: (path) => path.replace(new RegExp(`^${apiBase}`), ''),
        },
      },
    },
  };
});
