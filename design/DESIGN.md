# A real-time radiation mapping Design System

> Category: Custom · Surface: Web (responsive)  
> Sources: [Safecast/safecast-new-map](https://github.com/Safecast/safecast-new-map), [timothyfraser/safecast](https://github.com/timothyfraser/safecast)

A design system for real-time ambient radiation mapping and environmental data insights — built for local residents, municipal governments, environmental monitoring groups, and the general public. Transforms complex environmental sensing into intuitive, accessible, transparent visualizations.

---

## Product context

**Product:** Safecast-adjacent real-time radiation mapping platform — a public web map and dashboard over CC0 ambient dose measurements from bGeigie detectors, AirSensors, and community uploads.

**Primary UI surfaces (evidence-backed):**
- Full-screen interactive map with layer controls, dose legend, floating metric cards (`context/github/Safecast-safecast-new-map/files/cmd/unified-server/public_html/map.html`)
- Location search and onboarding modal (`home.html`)
- Sensor/device status rail and realtime device list (`map.html` realtime handlers)
- Summary dashboard tiles and API health panels (`context/github/timothyfraser-safecast/files/app/app.jsx`)
- Radiation assistant chat with dark slate chrome (`context/github/Safecast-safecast-new-map-files/assistant.html`, `cmd/web-chat/index.html`)

**Core capabilities:**
- Pan/zoom map with Safecast 15-step scientific or Chicha 4-bin safety color schemes
- Realtime bGeigie and AirSensor monitoring with dose popups
- Time-range, unit (µSv/h, µR/h, cpm), and layer filtering
- Dual light/dark themes with manual override
- Safecast CC0 attribution on every measurement view
- MCP/AI assistant for radiation queries (safecast-new-map)

**Audience:** Local residents, municipal governments, environmental monitoring groups, Safecast volunteers, general public.

---

## Source context

| Source | Evidence path | What we extracted |
|---|---|---|
| Safecast/safecast-new-map | `context/github/Safecast-safecast-new-map.md` + `context/github/Safecast-safecast-new-map/files/` | Map UI tokens (`map.html`), home modal, assistant chat, brand assets in `build/`, `schemeSafecast` dose gradient |
| timothyfraser/safecast | `context/github/timothyfraser-safecast.md` + `context_local-code_safecast_*` | React SPA shell (`app.jsx`), status colors `#157f3b` / `#b3261e`, tile layout, SPEC/architecture |
| Local browser snapshots | `context_local-code_safecast_app_*`, `context_local-code_safecast_docs_*` | Vite/React app structure, Supabase integration, deployment docs |

**Intake runbook:** `context/source-context.md`

**Preserved package artifacts outside `context/`:**
- `colors_and_type.css` — hex tokens from map.html + app.jsx
- `build/` — runtime favicons and logos from safecast-new-map `public_html/images/`
- `assets/` — convenience aliases (heart logo, Chicha logo, touch icons)
- `source_examples/app.jsx` — original starter SPA
- `ui_kits/app/` — composed map + assistant prototype

---

## 1. Visual Theme & Atmosphere

**Mood:** Calm, scientific, trustworthy. Elegant and professional without alarmist or industrial tropes. The interface should reduce telemetry fatigue — clarity over density.

**Product surfaces:**
- Full-screen interactive map with layer controls, legend, and floating metric cards
- Summary dashboard with distribution charts and coverage stats
- Location search / onboarding modal
- Sensor status rail and device list
- API health and configuration tiles (starter SPA pattern)
- Optional radiation assistant chat (dark slate variant from safecast-new-map)

**Dual theme:** Light mode for outdoor mobile visibility; dark mode for analytical nighttime viewing. Respect `prefers-color-scheme` and support manual override via `data-theme="light|dark"`.

---

## 2. Color

All tokens live in `colors_and_type.css`. Bind `:root` or import the file — do not invent ad-hoc hex values.

### Core palette

| Token | Role | Source |
|---|---|---|
| `--bg`, `--surface` | Page and panel backgrounds | map.html light/dark |
| `--fg`, `--muted` | Primary and secondary text | map.html, app.jsx |
| `--accent`, `--action`, `--link` | Interactive blue family | static/index.html `#1e88e5`, revised light-blue tokens |
| `--success`, `--danger`, `--warning` | Status (colorblind-safe) | cyan-blue `#0288d1` / red `#b3261e` / amber `#ff9800` |
| `--isotope` | Isotope / spectrum highlight | map.html `#FF6B00` / `#FFD700` |

### Radiation dose scale

Use the Safecast scientific gradient (`--dose-0` … `--dose-14`) for map markers, legends, and chart lines. Never mix units (cpm vs µSv/h) in a single visualization. The Chicha 4-bin safety scheme (green → yellow → red → black) is available as an alternate coloring mode for public-facing safety communication.

### Rules

- Cool blues, teals, slates, cool grays dominate chrome — not warm beige/peach washes
- **Colorblind-friendly UI:** use the blue accent family for interactive chrome and cyan-blue (`--success`) for positive status — not green. Reserve green only inside data-encoded Chicha safety bins on the map
- One accent color per screen at most twice (excluding data-driven dose colors)
- Dose colors are data-encoded, not decorative — always pair with unit labels
- Status colors are semantic only — pair blue-teal success with red danger and amber warning; never rely on green/red alone for UI feedback

---

## 3. Typography

| Role | Stack | Size |
|---|---|---|
| Display / headings | `--font-display` (Segoe UI, Noto Sans, system-ui) | `--text-display` to `--text-2xl` |
| Body | `--font-body` | `--text-base` (15px) |
| Captions / metadata | `--font-body` | `--text-sm`, `--text-xs` |
| Code / IDs / coords | `--font-mono` | `--text-sm`, tabular-nums |

**Scale source:** map.html `--font-size-base: 12px` through `--font-size-display: 28px`; app.jsx 15px body.

Tight letter-spacing on display sizes (`-0.02em`). Map attribution uses `--text-xxs` on mobile, `--text-xs` on tablet+.

---

## 4. Spacing

4px base grid: `--space-1` (4px) through `--space-12` (48px).

| Context | Rhythm |
|---|---|
| Tile/card padding | `--space-4` (16px) |
| Section gaps | `--space-4` to `--space-6` |
| Map control inset | 10–20px from edges |
| Modal padding | `--space-10` (40px) vertical |

**Radius:** `--radius-sm` (4px) map controls · `--radius-md` (8px) tiles · `--radius-lg` (12px) inputs/bubbles · `--radius-xl` (20px) modals.

---

## 5. Layout & Composition

### Map-first shell

```
┌─────────────────────────────────────────────────┐
│ Nav bar (persistent)                    [theme] │
├──────────┬──────────────────────────────────────┤
│ Sidebar  │  Map canvas (full bleed)             │
│ (layers, │  ┌─────────┐  ┌─────────┐           │
│  filters)│  │ Metric  │  │ Metric  │  floating │
│          │  │ card    │  │ card    │  cards    │
│ Sensor   │  └─────────┘  └─────────┘           │
│ list     │              [Legend]                │
└──────────┴──────────────────────────────────────┘
```

- **Collapsible sidebar** for layer toggles, time range, unit selection
- **Floating metric cards** over map — semi-transparent `--card-bg`
- **Legend** anchored bottom-right, vertical gradient bar
- **Sensor status indicators** in list rail — pill badges

### Responsive breakpoints

| Width | Behavior |
|---|---|
| ≤430px | Sidebar collapses to sheet; legend compact; single metric card |
| 768px+ | Sidebar visible; legend full height |
| 1024px+ | Dashboard split-pane alongside map |
| 1440px+ | Max content width with generous map canvas |

### Starter SPA (app.jsx pattern)

Centered column, max-width 46rem, stacked `.tile` sections with dashed placeholder for map revamp.

---

## 6. Components

### Buttons
- **Primary:** `--action` blue (`#1e88e5`), white text — uploads, confirmations, send
- **Secondary:** bordered `--surface` — cancel, alternate actions
- **Ghost:** link-colored — tertiary actions
- Min height 36px; map controls use `--radius-sm`

### Inputs
- 12px radius, focus ring in `--accent` light blue at ~14% opacity
- Search inputs in modals: large padding (16px 20px), 1.1rem text

### Cards / tiles
- Standard: 1px `--border`, 8px radius, `--space-4` padding
- Placeholder: dashed border (starter revamp areas)
- Info cards on map: `--card-bg` at 90%+ opacity, subtle shadow

### Navigation
- Persistent top bar: logo 32px, title 16px/600, subtitle 12px muted
- Sidebar nav items: 44px min touch target

### Map-specific
- **Legend:** vertical gradient + µSv/h labels, unit toggle (µSv / µR)
- **Layer controls:** frosted `--control-bg`, 4px radius, shadow
- **Dose popup:** primary value in dose color, secondary unit line, status pill
- **Theme toggle:** bottom-right, matches legend styling

### Tables / data
- Definition lists for API health (app.jsx): 8rem label column
- Tabular numerics for coordinates, dose values, timestamps

---

## 7. Motion & Interaction

| Interaction | Treatment |
|---|---|
| Theme toggle | 150ms background/color transition |
| Layer toggle | Subtle opacity fade on marker clusters |
| Map pan/zoom | Smooth Leaflet transitions; no jarring jumps |
| Modal entry | fadeIn 300ms + slideIn 400ms (home.html) |
| Hover (controls) | `--control-bg-hover`, 150ms |
| Heatmap updates | Fluid opacity crossfade, not instant swap |

**Reduced motion:** disable animations when `prefers-reduced-motion: reduce`.

Loading states: "Checking…" text (app.jsx) or progress bar with `--progress-bar-bg`.

---

## 8. Voice & Brand

**Tone:** Plain, factual, non-alarmist. Credit Safecast on every measurement view. Link to https://safecast.org. Name CC0 dedication.

**Terminology:**
- "Dose rate" not "radiation level" in technical contexts
- Units: µSv/h (microsieverts per hour), cpm (counts per minute) — always labeled
- "bGeigie" for Safecast detectors; "measurement" not "reading" in UI copy
- "Derived" label for interpolations, tile means, unit conversions

**Capitalization:** Sentence case for UI labels. "Safecast" as proper noun.

**Avoid:** Health advice, dose modeling language, "safe/unsafe" binary labels without context.

---

## 9. Anti-patterns

- ❌ Warm beige/cream/peach page backgrounds (not brand-led)
- ❌ Alarmist red full-page washes for normal background levels
- ❌ Mixing cpm and µSv/h in one chart or legend
- ❌ Generic purple gradient hero backgrounds
- ❌ Emoji as feature icons
- ❌ Invented uptime/stats without source
- ❌ Dosimetry or health-advice framing (out of scope per SPEC.md)
- ❌ Demo controls, viewport selectors, or design-metadata in product UI
- ❌ Left-border-accent card trope
- ❌ Inter/Roboto as display face
- ❌ Monochrome greyscale UI without semantic color system
- ❌ Hard-coded absolute API URLs (use path-relative `/safecast-api`)

---

## File references

| File | Purpose |
|---|---|
| `colors_and_type.css` | All CSS custom properties + utility classes |
| `preview/` | Review cards for tokens and components |
| `ui_kits/app/` | Runnable map dashboard prototype |
| `build/` | Preserved Safecast brand assets (favicons, logos) |
| `source_examples/app.jsx` | Original starter SPA from timothyfraser/safecast |
| `context/github/` | Evidence notes from source repositories |
