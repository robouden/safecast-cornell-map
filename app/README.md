# safecast/app — Vite + React SPA

Minimal starter for the Safecast front end. One page: a title, a placeholder
panel for the Map + Dashboard revamp, a live `/health` tile that calls the
Plumber API, and a Supabase configuration tile.

## Commands

```bash
cd app
npm ci          # install exactly what package-lock.json pins
npm test        # Vitest — unit suite, gates the CI build
npm run build   # -> app/dist/index.html (+ assets)
npm run dev     # local dev server
npm run preview # serve the built dist/
```

## Environment

Copy `.env.example` to `.env.local` (gitignored) for local work.

| Variable | Purpose |
| --- | --- |
| `VITE_API_BASE` | Path-relative base of the Plumber API. `/safecast-api` (prod, from `main`) or `/safecast-dev-api` (dev, from `dev`). Baked into the bundle at build time. |
| `VITE_SUPABASE_URL` | Supabase project SAFECAST (`xnbyvefosvgdnvuxmhir`). |
| `VITE_SUPABASE_ANON_KEY` | Publishable anon key. Public-by-design — it ships in the JS bundle; RLS is the boundary. Never a service-role key. |

Both Supabase values must be present or `modules/lib/supabase.js` returns
`null` and the app renders an explicit "not configured" state instead of
crashing.

## Why the API base must stay path-relative

`VITE_API_BASE` is a path (`/safecast-api`), never an absolute
`https://connect.systems-apps.com/...` URL. A path-relative base resolves
against `window.location.origin`, so one bundle calls the API same-origin on
Connect's vanity path and behind any fronting custom domain. An absolute URL
forces a cross-origin request that CORS then blocks. `tests/api.test.js` pins
this behavior.

## Layout

```
app/
  index.html          entry document
  main.jsx            React root
  app.jsx             the single page
  modules/lib/api.js        API base resolution + fetch helpers
  modules/lib/supabase.js   lazily-created Supabase client
  tests/              Vitest unit suite
  vite.config.js      base: './' so emitted asset URLs stay relative
  vitest.config.js    jsdom environment
```
