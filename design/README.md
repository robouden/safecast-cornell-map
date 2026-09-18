# A real-time radiation mapping Design System

Reusable Open Design package for Safecast-adjacent radiation mapping and environmental data insight products.

## Product Overview

**What it is:** A design system for a real-time ambient radiation mapping and data insights platform. It provides reusable tokens, components, and preview cards that help teams build Safecast-adjacent map and assistant interfaces. The system supports intuitive, accessible visualizations for local residents, municipal governments, environmental monitoring groups, and the general public.

## Product Context

**Source product:** Safecast — a global volunteer network publishing ambient radiation measurements under CC0. This package captures UI from the production map platform ([Safecast/safecast-new-map](https://github.com/Safecast/safecast-new-map)) and the Cornell MEng revamp starter ([timothyfraser/safecast](https://github.com/timothyfraser/safecast)).

**Primary surfaces evidenced in source files:**
- Interactive map with dose-colored markers, layer sidebar, and vertical legend (`context/github/.../map.html`)
- Home/location search onboarding modal (`home.html`)
- Realtime sensor device rail with bGeigie IDs (`map.html` realtime handlers)
- Dashboard tiles and API health panels (`context/github/timothyfraser-safecast/files/app/app.jsx`)
- Radiation assistant chat with dark slate chrome (`context/github/Safecast-safecast-new-map-files/assistant.html`)

**Core capabilities:** Safecast/Chicha dose color schemes, dual light/dark themes, unit filtering (µSv/h, cpm), Safecast CC0 attribution, MCP assistant integration.

**Primary UI surfaces:**
- Full-screen interactive map with layer controls, dose legend, and floating metric cards
- Sensor/device status rail with live/offline pills
- Summary dashboard with distribution and coverage stats
- Location search onboarding modal
- API health and configuration tiles (starter SPA)
- Optional radiation assistant chat (dark slate variant)

**Core capabilities (from source evidence):**
- Pan/zoom map with Safecast scientific or Chicha safety color schemes
- Realtime bGeigie and AirSensor device monitoring
- Time-range and unit filtering (µSv/h, µR/h, cpm)
- Dual light/dark adaptive themes
- Safecast CC0 data attribution on every measurement view
- Path-relative API integration pattern

## Source Repositories

| Repository | Role | Evidence |
|---|---|---|
| [Safecast/safecast-new-map](https://github.com/Safecast/safecast-new-map) | Production map platform, color schemes, brand assets | `context/github/Safecast-safecast-new-map.md` |
| [timothyfraser/safecast](https://github.com/timothyfraser/safecast) | Cornell MEng revamp: React SPA, API, Supabase | `context/github/timothyfraser-safecast.md` + `context_local-code_safecast_*` |

Local browser snapshots: 130+ files from timothyfraser/safecast at project root (`context_local-code_safecast_*`).

## Package Contents

```
├── DESIGN.md                 Canonical design rules
├── SKILL.md                  Agent skill entry (YAML frontmatter)
├── colors_and_type.css       All CSS tokens + utilities
├── README.md                 This guide
├── build/                    Runtime brand assets (favicons, logos)
├── assets/                   Convenience asset aliases (5 logos/icons)
├── source_examples/          Original source component copies
│   └── app.jsx               timothyfraser/safecast starter SPA
├── preview/                  Review cards (see manifest below)
├── ui_kits/app/              Runnable map dashboard prototype
│   ├── index.html
│   ├── README.md
│   └── components/           Map shell + ChatArea, MessageBubble, InputBar
└── context/
    ├── source-context.md     Intake provenance
    └── github/               Repository evidence notes
```

## Preview Manifest

| Path | Inspect for |
|---|---|
| `preview/colors-primary.html` | Light-blue accent family, colorblind-safe status (cyan-blue success, amber warning, red danger), isotope highlight |
| `preview/colors-theme-light.html` | Light surface tokens (`--bg`, `--surface`, `--card-bg`) and text hierarchy |
| `preview/colors-theme-dark.html` | Dark slate surfaces from Radiation Assistant UI; assistant chrome sample |
| `preview/colors-radiation-scale.html` | Safecast 15-step dose gradient + Chicha 4-bin safety scheme |
| `preview/typography-specimens.html` | Display, heading, body, caption, mono scales and font stacks |
| `preview/spacing-tokens.html` | 4px spacing grid and tile padding pattern from app.jsx |
| `preview/spacing-radius.html` | Radius tokens: map controls (4px) through modals (20px) |
| `preview/spacing-shadows.html` | Elevation levels for controls, cards, modals |
| `preview/components-buttons.html` | Primary/secondary/ghost buttons, map controls, status pills |
| `preview/components-inputs.html` | Location search, unit/scheme selects, time filter |
| `preview/brand-assets.html` | Real preserved files from `build/` — logos, favicons, touch icons |

## Reuse Workflow

1. **Activate** this design system in an Open Design project
2. **Read** `DESIGN.md` + `colors_and_type.css` before generating artifacts
3. **Import tokens** — `<link rel="stylesheet" href="colors_and_type.css">` or paste `:root` block
4. **Match components** — use preview cards and `ui_kits/app/components/` as reference
5. **Preserve attribution** — every measurement view credits Safecast + links safecast.org
6. **Use brand assets** from `build/` — do not redraw logos when these files exist
7. **Consult** `source_examples/app.jsx` for HealthTile/SupabaseTile starter patterns

## Brand Assets

Runtime files preserved in `build/` (from safecast-new-map `public_html/images/`):

- `favicon.ico`, `favicon-16x16.png`, `favicon-32x32.png`
- `apple-touch-icon.png`, `android-chrome-192x192.png`, `android-chrome-512x512.png`
- `logo.png` (safecast-logo-squared), `safecast-heart-logo.png`, `chicha-isotope-map-round-logo.png`

## UI Kit

Open `ui_kits/app/index.html` for a runnable prototype with two product tabs:

**Map tab:**
- Collapsible layer sidebar
- Sensor device rail with status pills
- Map canvas with dose-colored markers and vertical legend
- Floating metric cards
- Filter bar with search, unit/scheme selects, theme toggle

**Assistant tab:**
- Radiation assistant chat (dark slate chrome from assistant.html)
- MessageBubble with user/bot roles and copy action
- InputBar composer with CC0 disclaimer

See `ui_kits/app/README.md` for component documentation.

## Provenance

Generated from Open Design setup inputs + GitHub/local evidence intake. Canonical rules in `DESIGN.md`. Draft until published for cross-project reuse.
