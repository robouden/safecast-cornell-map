---
name: open-design
description: How this team works with Open Design (nexu-io/open-design), the local design app Tim uses to build the SAFECAST design system. Load when someone mentions Open Design, "OD", the design system, DESIGN.md, design tokens, colors_and_type.css, the ui_kits prototype, or asks to change how the Safecast map looks; and before editing anything under design/.
---


> **Superseded 2026-09-19.** The canonical Open Design skills now live in [FRASER-LABS/design](https://github.com/FRASER-LABS/design/tree/main/skills) and are copied here: `od-setup`, `od-library`, `od-design-loop`, `od-phone-tweaks`, `od-handoff`. The folder rules below (design/ vs app/ vs slides/) still hold.

# Open Design, and where design work lives

## Three folders, three jobs

| Folder | What it is | Who writes it |
|---|---|---|
| `design/` | The **design system**: rules (`DESIGN.md`), tokens (`colors_and_type.css`), preview cards, a clickable UI-kit prototype, brand assets. Built in Open Design. | Exported from Open Design, then PR'd |
| `app/` | The **real product**: the Vite + React SPA that ships to Posit Connect. | Hand/agent-written code |
| `slides/` | Presentations (not created yet). | — |

`design/` is a reference the app **follows**; nothing in `app/` imports from
`design/` at build time, and `design/` never deploys. When you build a screen in
`app/`, read `design/DESIGN.md` first and take colors and type from
`design/colors_and_type.css`. See the `safecast-design-system` skill.

## Stay on the current Open Design

Open Design ships often and older versions expose different tools. Everyone
works on the **latest release** so what Tim sees and what you see match.

- Releases: https://github.com/nexu-io/open-design/releases — latest checked
  2026-09-18 is **v0.22.2**. If the app offers an update, take it.
- Agent integration: this repo's `.claude/settings.json` registers the
  **official** `open-design` plugin from the `nexu-io/open-design` marketplace.
  Claude Code offers to install it when you trust the repo. Accept. Because it
  comes from upstream, `/plugin marketplace update open-design` always pulls the
  current version; never copy the plugin into this repo.
- Manual install, if you were not prompted:
  `/plugin marketplace add nexu-io/open-design`, then
  `/plugin install open-design@open-design`.
- The plugin runs `od mcp`, so the `od` CLI must be on your PATH and the Open
  Design app must be running. "cannot reach the Open Design daemon" means the
  app is closed, or your MCP entry points at a daemon port the app is no longer
  using. Restart the app, then restart your agent.

## The MCP tools (read-mostly)

`list_projects`, `get_project`, `get_active_context`, `list_files`, `get_file`,
`get_artifact`, `search_files`, `create_artifact`. The project argument is
optional and defaults to whatever is open in Open Design right now, so "the
design I have open" needs no id. Prefer `get_artifact` over many `get_file`
calls: it returns the entry file plus everything it references.

## Changing the design system

1. Make the change **in Open Design** (the design-system project is titled
   "A real-time radiation mapping Design System"), not by hand-editing
   `design/`. Hand edits get overwritten on the next export.
2. Copy the package into `design/`: `DESIGN.md`, `SKILL.md`, `README.md`,
   `colors_and_type.css`, `preview/`, `ui_kits/`, `assets/`, `build/`,
   `source_examples/`, `context/source-context.md`, `context/github/*.md`.
3. **Do not commit** Open Design's intake copies: `context/github/*-files/`
   (full clones of other repos, hundreds of MB) or `context_local-code_*`
   (snapshots of this repo).
4. Branch from `dev`, PR into `dev`, and say in the PR which preview cards
   changed. Screenshots of the affected `preview/*.html` help reviewers.

On Windows the app keeps projects under
`%APPDATA%\Open Design\namespaces\release-stable-win\data\projects\`; the
design system is the folder whose name starts with `ds-`.

## Rules the design system sets (short version)

Calm, scientific, trustworthy; never alarmist. Cool palette, light and dark
themes. Dose colors encode data, so never restyle them. Never mix cpm and
µSv/h in one view. Credit Safecast and link safecast.org (CC0) on every
measurement view. Use the logos in `design/build/`; do not redraw them.
