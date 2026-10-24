# safecast/app — Vite + React SPA

The Safecast front end. The standalone React page is: **Measurement Insights** (T-009) over the
T-008 limited development slice, then a live `/health` tile that calls the
Plumber API and a Supabase configuration tile.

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

## Measurement Insights (T-009)

A minimal slice of the prototype's Measurement Insights page
(`docs/suprita/_demo/prototype-aizuwakamatsu-oct16.html`): filters, key
observations, summary statistics, measurement profile, data coverage
(the prototype's "Data Coverage and Completeness", renamed because it only
counts observed readings), and about this data. It reads **only** `GET /measurements`, for the T-008 slice
(2024-01-15 UTC, 10 km around 37.42, 141.03).

- `modules/lib/measurements.js` builds the request, validates every row, and
  throws a `MeasurementsError` carrying the API's error code. No fallback data.
- **Source guard.** Only the Postgres slice is accepted: the response's
  `source` must be `supabase`, `table` must be `public.measurements_slice`,
  `label` must equal `measurements_label` in `api/R/measurements.R` (a test
  keeps them equal), and the echoed `query` (bbox, start, end, unit) must equal
  the request. Anything else, including the Supabase Storage source, is a
  `source_mismatch` error and no numbers are shown. These fields are the
  API's own claims, so they rule out the wrong source but are not, alone,
  proof of provenance; that comes from the T-008 load and `safecast_query`.
- `modules/insights/stats.js` holds the pure statistics (per-device summary,
  quantiles, mode, histogram, hourly coverage). No React, no fetch.
- `modules/insights/InsightsPage.jsx` renders the cards; one filter state
  (UTC time window, unit, device) drives all of them.

Rules the page keeps: one unit per view, values as published (cpm is never
converted to µSv/h), devices summarized separately (cpm depends on the
detector), and P95 only when n >= 20. Whether a response is complete is
decided only from the API's `truncated` flag and `count` (the API has no
pagination): `truncated: true` is labeled "Partial", a missing flag or a count
mismatch is "not confirmed", and never inferred from the limit or a known row
count. "Complete" means every slice row matching the filter was returned, not
that the slice holds every Safecast reading. The coverage grid counts observed
readings only; no expected sampling rate is assumed, so no completeness
percentage is shown. Trends are not shown: one day cannot support them.

### Run it locally

```bash
Rscript api/runme.R   # terminal 1: the API on 127.0.0.1:8000
cd app && npm run dev # terminal 2: http://localhost:5173/ (proxies VITE_API_BASE to :8000)
```

State on 2026-10-20: the T-008 migration is applied, so with `SUPABASE_URL` and
`SUPABASE_PUBLISHABLE_KEY` in `.Renviron` the API answers `GET /measurements`
from Supabase (HTTP 200, source check passes). The 828-row load is not done,
so the table is empty and the page shows the "API returned 0 rows" state.
Without those settings the API answers `503 supabase_unavailable`. There is no
sample data to fall back on.

The tests in `tests/insights-*.test.*` and `tests/measurements.test.js` use the
committed real slice file (`data/slices/fukushima-10km-2024-01-15/raw/`),
filtered the way the database function filters it, as a stand-in for the API.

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
  modules/lib/measurements.js  GET /measurements: request, validation, errors
  modules/insights/         Measurement Insights page, stats, charts, CSS
  tests/              Vitest unit suite
  vite.config.js      base: './' so emitted asset URLs stay relative
  vitest.config.js    jsdom environment
```

## Published entrypoints

Run `npm run build` then `npm run build:insights-preview -- --tier dev`
(or `--tier prod` for the production bundle). The second step assembles the
complete interface at the content root, so opening Safecast (dev) in Connect
shows all four tabs without changing the URL. `prototype/` remains compatible
with existing links; `insights/` contains the standalone React page and its
relative assets. Both use the same Insights component. Data sources are unchanged.
Run both commands again when rebuilding; `npm run dev` still serves the standalone
React development page. Publishing follows the existing reviewed deployment flow.
