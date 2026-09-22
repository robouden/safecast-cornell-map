---
name: od-design-loop
description: The Fraser Labs design loop in Open Design, from brief to PR. Use when someone says "design this screen", "make a prototype", "mock up the dashboard", "run the design loop", "new page design", "critique this design", or "export the design into the repo", in any lab app (safecast, cpportal, catdashboard, movesai...).
---

# od-design-loop: brief -> direction -> system -> prototype -> critique -> export -> PR

Checked against: Open Design v0.22.2 (tag `open-design-v0.22.2`).
Upstream files to re-check: `plugins/spec/SPEC.md` (sections 3-4: lanes, modes,
atoms `discovery-question-form`, `direction-picker`, `critique-theater`),
`docs/plugins-spec.md` (apply/run), the open-design MCP server instructions.

Prereq: OD running and its MCP connected (skill `od-setup`); the right design
system installed (skill `od-library`).

## The loop

1. **Brief.** One paragraph: who, which screen, what data, what decision it
   supports, phone or desktop first. Put it in the app's `design/briefs/<slug>.md`.
   Ask only for genuinely missing inputs.
2. **Direction.** In OD, start from the design system (not a blank project)
   and let the direction picker offer 2-3 directions. Pick one; note why in the brief.
3. **Design system.** Lab systems come from FRASER-LABS/design. If the screen
   needs a token the system lacks, add it to the app's copy first, then PR it to
   the library if a second app would use it.
4. **Prototype.** To *generate* a prototype, use skill `design-generate` (Opus plans, Cursor Composer builds, the gate proves it); it replaced generating inside Open Design on 2026-09-21. Otherwise: Generate the artifact in OD (`prototype` for one screen,
   `live-artifact` for dashboards/reports, `deck` for slides). Use real field
   names and realistic data ranges from the app's API/SPEC, not lorem.
5. **Critique.** Run OD's critique pass (critique theater repeats until
   score >= 4 or 3 iterations). Then check yourself: phone width 375px, contrast,
   empty/loading/error states, no text overflow. For token and layout tuning on a
   phone, switch to skill `od-phone-tweaks`.
6. **Export into the app's `design/`.** Pull the accepted artifact over MCP
   (`get_artifact` returns the entry file plus referenced tokens/JSX/assets in
   one call; `get_file` for one file) and write it to
   `design/<screen>/` in the app repo with a README (OD project name, design
   system + version, date, brief link). Never commit `.mcp.json` or local paths.
7. **PR into dev.** Branch, commit `design/` only, open a PR against `dev`.
   Implementation into `app/` is a separate step and PR (skill `od-handoff`).

## Org-wide vs app-specific

| Goes to FRASER-LABS/design | Stays in the app's `design/` |
| --- | --- |
| A new or changed design system, token, shared component | This app's screens and prototypes |
| A shell other apps will reuse (map, dashboard, deck, report) | Briefs, critiques, app copy |

If unsure, keep it in the app and open a follow-up task to promote it.

## MCP quick reference (open-design server)

- `get_active_context`: what project/file Tim has open right now.
- `list_projects`, `get_project`, `list_files`, `search_files`.
- `get_artifact` (preferred for "extend this design"), `get_file` (paged at 2000 lines).
- `create_artifact(name, content)`: new entry file in a project; refuses to overwrite.
- Project args take a UUID or a name substring; confirm `resolvedProject` if unexpected.

## Sandbox rules for Hub designs

The Hub loads every design inside `<iframe sandbox="allow-scripts">` — no `allow-same-origin`,
so the frame's origin is opaque. A prototype that assumes a normal page origin will silently
fail there even though it works fine from disk. Build every prototype as if this is already
true, from the first line of script:

- **Opaque origin.** The frame has no origin of its own; storage and same-origin APIs behave
  as if every load were a fresh, untrusted site.
- **No `localStorage`, `sessionStorage`, cookies, or `indexedDB` for real state.** In an opaque
  origin these throw on first touch. The publish pipeline injects a small shim so a stray read
  doesn't crash the script — that shim is a safety net for scripts that weren't written with
  this in mind, not a place to put real state. Keep state in JS variables / React state instead.
- **Wrap any storage access in try/catch anyway.** Even a "harmless" read at the top of a
  script can throw before a single click handler attaches — that is exactly how the last
  prototype died silently (0 of 6 controls worked, nothing rendered). If you must touch
  storage, guard it.
- **No `window.parent` except the tweaks bridge.** The one sanctioned parent-frame contact is
  the phone-tweaks postMessage bridge (skill `od-phone-tweaks`); anything else assumes access
  the sandbox doesn't grant.
- **No form posts, popups, or top navigation.** The sandbox doesn't allow them; don't build
  interactions that depend on any of the three.
- **No external network.** Fonts, images, icon sets, JS libraries — inline them or bundle them
  into the artifact. A design that fetches from a CDN has nothing to fetch inside the sandbox.
- **Gate before hand-over.** Run `python app/www/tests/gate_artifact.py <folder>` (design repo)
  against the exported artifact and get 0 dead controls before calling the design done.
- **Never publish with `--force-publish`.** If the gate finds dead controls, fix the prototype
  and re-run the gate — don't bypass it.

## Done means

Brief file exists; `design/<screen>/` holds the exported artifact + README;
the PR is open against `dev` with a phone screenshot.
