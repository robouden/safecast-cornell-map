---
name: radiation-mapping-design-system
description: Design system for Safecast real-time radiation mapping — map UI, dose scales, dual themes, dashboard and assistant chat components. Use when building radiation map prototypes, environmental monitoring dashboards, or Safecast-adjacent product UI.
user-invocable: true
---

# A real-time radiation mapping Design System

## What's inside

| Path | Contents |
|---|---|
| `DESIGN.md` | Canonical rules: product context, source context, color, type, spacing, layout, components, motion, voice, anti-patterns |
| `colors_and_type.css` | Source hex tokens, utility classes, light/dark themes, Safecast dose scale, chat chrome tokens |
| `preview/` | 11 review cards — colors, themes, radiation scale, typography, spacing, components, brand assets |
| `ui_kits/app/` | Runnable React prototype: map shell + radiation assistant chat (10 composed components) |
| `fonts/` | (none captured — system UI stacks used) |
| `build/` | Preserved Safecast runtime brand assets (favicons, logos) from safecast-new-map |
| `assets/` | Convenience aliases — heart logo, Chicha logo, touch icons, squared wordmark |
| `source_examples/` | Original timothyfraser/safecast `app.jsx` starter SPA |
| `context/github/` | Evidence notes + file snapshots from GitHub intake |
| `context/source-context.md` | Setup provenance and intake runbook |

## Source context

Evidence extracted from two linked repositories:

- **Safecast/safecast-new-map** — production map UI (`map.html`), home modal, radiation assistant (`assistant.html`, `cmd/web-chat/`), brand assets, `schemeSafecast` 15-step dose gradient, Chicha 4-bin safety scheme. Evidence: `context/github/Safecast-safecast-new-map.md`.
- **timothyfraser/safecast** — Cornell MEng revamp: React SPA (`app.jsx`), status colors `#157f3b` / `#b3261e`, tile layout, Plumber API, Supabase. Evidence: `context/github/timothyfraser-safecast.md` + `context_local-code_safecast_*`.

Product: public web map and dashboard over Safecast CC0 radiation measurements. Audience: residents, municipalities, environmental groups, general public.

## When to use

- Building interactive radiation / environmental monitoring maps
- Designing dose legend, sensor status, or layer control UI
- Creating Safecast-attributed dashboards with calm, scientific visual tone
- Prototyping dual light/dark theme environmental data products
- Building radiation assistant chat surfaces (MCP/AI integration)
- Any Open Design project referencing "Safecast", "radiation mapping", or this design system title

## How to use

1. Read `DESIGN.md` — start with **Product context** and **Source context** sections
2. Import or copy `colors_and_type.css` into your artifact (`<link>` or paste `:root` block)
3. Bind hex tokens — do not invent colors outside the palette; dose colors are data-encoded
4. Review `preview/` cards for token and component reference
5. For full product shells, start from `ui_kits/app/index.html`:
   - Map tab: Sidebar, SensorList, MapWorkspace, FilterBar
   - Assistant tab: ChatArea, MessageBubble, InputBar
6. Use real Safecast attribution on any measurement view (link safecast.org, CC0)
7. Preserve dose unit labels — never mix cpm and µSv/h in one visualization
8. Load brand assets from `build/` or `assets/` — do not redraw logos
9. Check `source_examples/app.jsx` for HealthTile/SupabaseTile starter patterns

## Design System Highlights

- **Cool scientific palette** — light-blue accent family (`#42a5f5` / `#1e88e5`), cool slate surfaces; colorblind-safe status uses cyan-blue not green
- **Dual theme** — light (`#ffffff` / `#333333`) for outdoor mobile; dark (`#1a1a1a` / `#ffffff`) for analytical viewing
- **Safecast dose gradient** — 15-step hex scale from `#00008b` (DarkBlue) to `#ffff00` (Yellow), sourced from map.html `schemeSafecast`
- **Chicha safety bins** — `#008000` / `#ffd700` / `#ff4500` / `#000000` for public-facing safety communication
- **Map-first shell** — collapsible sidebar, sensor rail, floating metric cards, vertical legend
- **Assistant chat chrome** — dark slate `#1a1e24` background, user bubble with `#1e88e5` border, bot copy button
- **Typography** — Segoe UI / Noto Sans / system-ui; mono for coordinates and dose values
- **Status semantics** — success `#0288d1` (cyan-blue), danger `#b3261e`, warning `#ff9800` — distinguishable without green/red reliance
