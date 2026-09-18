# Safecast Map UI Kit

Applied interface kit for the **A real-time radiation mapping Design System**. Demonstrates the map-first product shell and the radiation assistant chat surface from safecast-new-map evidence.

## Structure

```
ui_kits/app/
├── index.html              ← Runnable browser entry (React + Babel)
├── README.md               ← This file
└── components/
    ├── App.jsx             ← Shell: Map / Assistant view switch + composition
    ├── Sidebar.jsx         ← Collapsible layer controls (map.html pattern)
    ├── SensorList.jsx      ← Device/sensor rail with status pills
    ├── MapWorkspace.jsx    ← Map canvas, markers, legend, metric cards
    ├── MetricCard.jsx      ← Floating dose/summary cards
    ├── FilterBar.jsx       ← Search, unit/scheme selects, theme toggle
    ├── AssistantsList.jsx  ← Thread rail for radiation assistant
    ├── ChatArea.jsx        ← Assistant workspace (messages + composer)
    ├── MessageBubble.jsx   ← User/bot message with copy action
    └── InputBar.jsx        ← Chat composer with send + disclaimer
```

## Usage workflow

1. Open `ui_kits/app/index.html` in a browser or Open Design preview pane.
2. Tokens load from `../../colors_and_type.css` — do not duplicate hex values in components.
3. Each `.jsx` file exposes `window.ComponentName` for Babel standalone loading (see `index.html` script order).
4. Use the **Map** tab for the full map shell; use **Assistant** for the dark-slate chat variant from `assistant.html`.
5. To reuse in a new artifact: copy component files, keep the global export pattern, and adapt mock data to your API routes.

## Component roles

| Role | File | Product purpose |
|---|---|---|
| App shell | `App.jsx` | Top nav, Map/Assistant tabs, composes all surfaces |
| Navigation / sidebar | `Sidebar.jsx` | Layer toggles, time range, collapsible panel |
| List / rail | `SensorList.jsx` | bGeigie device list with live/offline pills |
| Assistant list rail | `AssistantsList.jsx` | Chat thread selector (web-chat pattern) |
| Main workspace | `MapWorkspace.jsx` | Map canvas, dose markers, legend, metric cards |
| Main workspace (chat) | `ChatArea.jsx` | Message thread + composer for radiation assistant |
| Message / card | `MessageBubble.jsx` | User/bot bubbles, bot copy button, avatars |
| Composer / input | `InputBar.jsx` | Multiline send bar, Enter-to-send, CC0 disclaimer |
| Filter / controls | `FilterBar.jsx` | Location search, unit/scheme, theme toggle |
| Metric card | `MetricCard.jsx` | Floating dose summary over map |

## Design notes

- **Map-first layout** from DESIGN.md §5: sidebar + sensor rail + full-bleed map
- **Assistant dark chrome** uses `--chat-*` tokens from `colors_and_type.css` (sourced from `assistant.html`)
- **Dose colors** use `--dose-*` hex tokens from `schemeSafecast` in map.html
- **Status pills** use colorblind-safe tokens: cyan-blue `--success`, red `--danger`, amber `--warning`
- **Theme toggle** (Map view) sets `data-theme` on `<html>` — matches map.html manual override
- **Attribution** — assistant disclaimer and map popups credit Safecast CC0

## Source basis

| Component | Evidence |
|---|---|
| Sidebar | `context/github/.../map.html` layer controls |
| SensorList | safecast-new-map realtime device list, bGeigie IDs |
| MapWorkspace | map.html legend, markers, floating cards |
| MetricCard | map.html live-popup-dose, app.jsx HealthTile |
| FilterBar | home.html search, map.html unit/scheme toggles |
| ChatArea | `context/github/Safecast-safecast-new-map-files/assistant.html`, `cmd/web-chat/index.html` |
| MessageBubble | assistant.html `.msg` / `.bubble` / `.copy-btn` patterns |
| InputBar | assistant.html composer bar + send button |
| App | timothyfraser/safecast app.jsx tile shell + map revamp placeholder |

## Extending

- Replace mock markers with Leaflet/MapLibre integration
- Wire FilterBar search to geocoding API
- Connect SensorList to `/devices` Plumber route when available
- Wire ChatArea `onSend` to MCP `/chat` endpoint from safecast-new-map
- Add `AssistantsList.jsx` if multi-assistant routing is needed (web-chat pattern)
