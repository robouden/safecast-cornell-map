# Local Evidence — timothyfraser/safecast

**Read method:** browser snapshot (private repository; git clone unavailable)  
**Repository:** https://github.com/timothyfraser/safecast  
**Snapshot path:** `context_local-code_safecast_*` (130+ files at project root)

## Product summary

Cornell MEng team project: public web map and dashboard over Safecast CC0 radiation measurements. React + Vite SPA on Posit Connect, R Plumber API, Supabase Postgres. Target surfaces: interactive map, summary dashboard, API health tiles.

## Design-relevant files captured

| Path | Relevance |
|---|---|
| `app/app.jsx` | Starter SPA shell: tile layout, status colors `#157f3b` / `#b3261e`, system-ui typography, placeholder for map+dashboard revamp |
| `app/index.html` | Minimal Vite entry |
| `app/modules/lib/api.js` | Path-relative API pattern |
| `SPEC.md` | Product scope: map, dashboard, ingest; not dosimetry/health advice |
| `docs/architecture.md` | System shape: static SPA → Plumber API → Supabase |
| `README.md` | Team, deploy URLs, product positioning |

## Extracted UI tokens (app.jsx)

- Status good: `#157f3b`
- Status error: `#b3261e`
- Muted: `rgba(128,128,128,1)`
- Tile border: `rgba(128,128,128,.4)`, radius `8px`
- Font: `15px/1.5 system-ui, sans-serif`
- Max content width: `46rem`

## Intended UI direction (from master prompt in source-context)

- Calm, scientific, trustworthy — cool blues, teals, slates
- Dual light/dark themes
- Collapsible sidebars, floating metric cards, persistent nav, sensor status indicators
- Map transitions, layer toggles, heatmap updates

## Source examples preserved

`source_examples/app.jsx` — HealthTile, SupabaseTile, starter layout patterns.
