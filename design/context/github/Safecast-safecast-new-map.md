# GitHub Evidence — Safecast/safecast-new-map

**Read method:** git-clone (shallow clone via local git)  
**Repository:** https://github.com/Safecast/safecast-new-map  
**Snapshot path:** `context/github/Safecast-safecast-new-map-files/`

## Product summary

Self-hosted radiation monitoring platform with interactive map, multiple coloring schemes (Safecast scientific gradient, Chicha safety-focused), dual light/dark themes, device upload, realtime monitoring, and REST API. Live demo at simplemap.safecast.org.

## Design-relevant files captured

| Path | Relevance |
|---|---|
| `cmd/unified-server/public_html/map.html` | Primary UI: CSS variables, light/dark themes, radiation color schemes (`schemeSafecast`, `schemeChicha`), legend, controls, typography scale |
| `cmd/unified-server/public_html/home.html` | Landing/search modal, overlay tokens, button green `#4caf50` |
| `cmd/unified-server/static/index.html` | Radiation Assistant chat UI: dark slate palette, blue accent `#1e88e5` |
| `cmd/unified-server/static/swagger-theme.css` | API docs theme: navy `#1a3a5c`, blue `#0066cc` |
| `cmd/unified-server/public_html/images/` | Brand assets: favicons, safecast-logo-squared, safecast-heart-logo, chicha-isotope-map-round-logo |

## Extracted color tokens

- **Primary blue:** `#1e88e5`, `#1565c0`, `#0066cc`, `#007bff`
- **Action green:** `#4caf50`, hover `#388e3c`
- **Dark surfaces:** `#1a1e24`, `#242930`, `#1a1a1a`
- **Light surfaces:** `#ffffff`, text `#333333`
- **Muted text:** `#7a8494`, `#666666`
- **Links:** `#007bff` (light), `#64b5f6` (dark)
- **Isotope highlight:** `#FF6B00` (light), `#FFD700` (dark)
- **Error:** `#e17055`

## Radiation dose color scale (schemeSafecast)

15-step gradient from dark blue (0.03 µSv/h) through cyan, purple, magenta, red, orange to yellow (65.54 µSv/h). See `map.html` lines 3043–3059.

## Typography

`"Segoe UI", "Noto Sans", system-ui, -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif`  
Mono: `'SF Mono', Monaco, 'Cascadia Code', monospace`  
Scale: 6px–28px base system in map controls.

## Brand assets preserved

Copied to project `build/` from `public_html/images/`.
