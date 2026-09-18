# Design System Source Context

This file is generated during setup and should be treated as source evidence for the design-system project. Use it before writing or revising DESIGN.md, previews, tokens, UI kit examples, or assets.

## Company / Product

Canonical design-system title: A real-time radiation mapping Design System

A real-time radiation mapping and data insights platform built for local residents, municipal governments, environmental monitoring groups, and the general public. The application transforms complex environmental sensing into intuitive, accessible, and transparent visualizations, empowering communities with actionable insights on real-time ambient radiation exposure.

## GitHub Repositories

- https://github.com/Safecast/safecast-new-map
- https://github.com/timothyfraser/safecast

Connector status: Composio key is configured, but GitHub is not connected; repository intake can still use local git credentials or authenticated GitHub CLI when possible.

### GitHub Connector Intake Runbook

GitHub repository intake is required before drafting the design system:
1. For each linked repository, run the bounded intake command before writing design-system files. The command tries this-device access first (`git clone`, then authenticated GitHub CLI via `gh auth login --web`) and uses the Composio GitHub connector only as a connector-platform fallback.
   - `"$OD_NODE_BIN" "$OD_BIN" tools connectors github-design-context --repo 'https://github.com/Safecast/safecast-new-map' --output context/github/Safecast-safecast-new-map.md`
   - `"$OD_NODE_BIN" "$OD_BIN" tools connectors github-design-context --repo 'https://github.com/timothyfraser/safecast' --output context/github/timothyfraser-safecast.md`
2. Do not call GitHub connector tree/content/raw tools directly from the agent. Large repositories can trigger `CONNECTOR_OUTPUT_TOO_LARGE`; the bounded intake command is the only allowed GitHub repository intake path for this workflow.
3. The intake command selects design-system-relevant source files plus available logos/icons/fonts and writes a reviewable evidence note plus file snapshots under `context/github/`; keep those files as the source evidence for this design-system project.
4. If you already hit `CONNECTOR_OUTPUT_TOO_LARGE` or `CONNECTOR_RATE_LIMITED` from a direct connector call, do not stop and do not retry the same direct tool. Run the bounded intake command above, then inspect the written snapshots.
5. Treat `Read method: git-clone` as the preferred this-device path. Treat `Read method: connector` as valid connector-platform fallback evidence when local git/GitHub CLI could not read the repository.
6. The command is strict: if the bounded intake command cannot write snapshot files, stop and explain the permission, GitHub CLI login, connection, rate-limit, or clone problem. Do not use ad-hoc public GitHub browsing, memory, or URL-only inference for design-system files.
7. Inspect the generated evidence note plus snapshots for README, package manifests, Tailwind/theme/token files, global CSS, font declarations, component source for buttons/forms/navigation/cards/tables, layout shells, icons/logos/assets, and representative app entry files.
8. Use that evidence to create or update `DESIGN.md`, `colors_and_type.css`, `README.md`, `SKILL.md`, `preview/`, `ui_kits/app/`, `assets/`, and `fonts/` so the Design System tab can review the output as a reusable package.

## Local Code

Linked folders readable by the local agent: none.

Copied browser-selected code snapshot files under `context/local-code/`:
- context_local-code_safecast_.gitignore
- context_local-code_safecast_.mcp.example.json
- context_local-code_safecast_AGENTS.md
- context_local-code_safecast_CLAUDE.md
- context_local-code_safecast_connect-target.yaml
- context_local-code_safecast_CONTRACT.yaml
- context_local-code_safecast_README.md
- context_local-code_safecast_skills-lock.json
- context_local-code_safecast_SPEC.md
- context_local-code_safecast_scripts_provision_connect_content.sh
- context_local-code_safecast_scripts_README.md
- context_local-code_safecast_posit-dlc_.gitleaks.toml
- context_local-code_safecast_posit-dlc_connect-target.example.yaml
- context_local-code_safecast_posit-dlc_README.md
- context_local-code_safecast_posit-dlc_scripts_check-manifest.sh
- context_local-code_safecast_posit-dlc_scripts_preflight.sh
- context_local-code_safecast_posit-dlc_scripts_publish-async.sh
- context_local-code_safecast_posit-dlc_scripts_verify.sh
- context_local-code_safecast_posit-dlc_scripts__common.sh
- context_local-code_safecast_posit-dlc_core_00-workflow.md
- context_local-code_safecast_posit-dlc_core_01-connect-target.md
- context_local-code_safecast_posit-dlc_core_02-publisher-credentials.md
- context_local-code_safecast_posit-dlc_core_03-manifest-hygiene.md
- context_local-code_safecast_posit-dlc_core_04-deploy-verify.md
- context_local-code_safecast_posit-dlc_core_05-content-scaffolds.md
- context_local-code_safecast_posit-dlc_core_06-generation-discipline.md
- context_local-code_safecast_old_README.md
- context_local-code_safecast_docs_architecture.md
- context_local-code_safecast_docs_deploy.md
- context_local-code_safecast_docs_local-dev.md
- context_local-code_safecast_docs_onboarding.md
- context_local-code_safecast_docs_overview.md
- context_local-code_safecast_app_.env.example
- context_local-code_safecast_app_app.jsx
- context_local-code_safecast_app_index.html
- context_local-code_safecast_app_main.jsx
- context_local-code_safecast_app_package-lock.json
- context_local-code_safecast_app_package.json
- context_local-code_safecast_app_README.md
- context_local-code_safecast_app_vite.config.js
- ...and 80 more files.

## Design And Brand Resources

Figma files selected: none.

Locally parsed Figma summaries under `context/figma/`: none.
Fonts, logos, and assets selected: none.

Uploaded brand asset files under `assets/`: none.

## Notes

### OpenDesign Master Prompt: Safecast Radiation Mapping App

#### 1. Brand & Core Purpose

* **Product:** A real-time ambient radiation mapping and environmental data insights application.
* **Target Audience:** Local residents, municipal governments, environmental monitoring organizations, and the general public.
* **Core Philosophy:** Extreme simplicity and clarity over information overload. Eliminate telemetry fatigue by delivering actionable, intuitive visual data.

#### 2. Visual & UI Design Direction

* **Aesthetic & Vibe:** Elegant, modern, clean, professional, and conservative. Calm, scientific, and trustworthy—avoiding high-stress, alarmist, or overly industrial tropes.
* **Color System:** Cool colors (calming blues, teals, slates, and cool grays). Adaptive dual-theme supporting both **Light Mode** (high contrast for outdoor mobile visibility) and **Dark Mode** (low glare for detailed analytical or nighttime viewing).
* **Layout & Structure:** Modular UI incorporating collapsible sidebars, floating metric cards, a persistent navigation bar, and recurring sensor status indicators.
* **Motion & Animation:** Polished micro-interactions with smooth map transitions, subtle layer toggling, and fluid heatmap updates.

#### 3. Technical & Architectural Requirements

* **Frontend:** Optimized for React + Vite.
* **Backend:** Ready for Supabase authentication and data pipelines.
* **Mapping Frameworks:** Compatible with popular React mapping libraries (e.g., Mapbox GL, MapLibre, or Leaflet).
* **Performance:** Clean, component-driven architecture prioritized for fast initial render and low-latency interactive mapping.

## Review Contract

- `/design-systems/create` only collected setup inputs. All GitHub extraction, local evidence intake, source reading, design-system construction, package audit, and artifact writes should happen inside this project workspace.
- DESIGN.md is the canonical source of truth.
- Use the canonical design-system title above for headings, README/SKILL names, preview labels, and UI-kit copy unless inspected evidence proves a more accurate product name. Never title the system from URL protocol text such as `https`.
- colors_and_type.css should hold concrete reusable tokens when the source evidence supports them; if fonts/ contains preserved font files, colors_and_type.css must bind those files with @font-face, @import, or url(...) references so typography does not fall back to substitute fonts.
- README.md and SKILL.md should make the extracted system reusable as a real Open Design design-system package.
- README.md should include a source-backed Product Overview/Product Context section, source repository or source folder references, package contents, a concrete `## Preview Manifest` listing every generated `preview/*.html` card, and reuse workflow, similar to Claude Design exports.
- SKILL.md should include YAML frontmatter with `name`, `description`, and `user-invocable`, plus Claude-style reusable skill sections: What is inside, Source context, When to use this skill, How to use, and Design system highlights. The usage guidance should point agents at README.md, DESIGN.md, colors_and_type.css, preview/, assets/, build/, fonts/, source_examples/, and ui_kits/app/.
- README.md, SKILL.md, DESIGN.md, and ui_kits/app/README.md must describe the final focused preview cards and `ui_kits/app/` paths, not old scaffold names such as `preview/typography-scale.html` or `ui_kits/generated_interface/`.
- preview/ should contain small reviewable HTML cards for typography, color themes, spacing, radius, shadows, brand assets, and component evidence.
- source_examples/ or equivalent root/nested source files should preserve selected high-signal original components when snapshots include substantial app/component source, similar to Claude Design exports that keep files like SelectModelButton.tsx or ChatNavBar/index.tsx alongside the package. These examples should contain substantive original implementation code, not tiny stubs that only share the component name.
- ui_kits/app/ should contain an applied interface example, plus substantive role-based files under `ui_kits/app/components/` when the source snapshots include representative app shells, navigation, chat/input surfaces, or reusable components. `ui_kits/app/README.md` should explain structure, component files, usage, design notes, and source basis. `ui_kits/app/index.html` must load `../../colors_and_type.css`, must load/import/compose the modular component files, and must mount/render the composed interface instead of staying as a standalone generic static mock or disconnected script list. If the entry directly loads `.jsx`/`.tsx` files, include React, ReactDOM, and Babel standalone scripts and expose each loaded component as `window.ComponentName` / `globalThis.ComponentName`, or write compiled browser-ready JavaScript instead. For chat/workspace evidence, cover app shell, sidebar/navigation, assistant/list rail, chat area, input bar/composer, and message bubble/comment roles; the app shell component must compose those roles into one product-like surface. Placeholder component shells are not sufficient.
Claude-style UI-kit entry contract:
- When `ui_kits/app/components/*.jsx` or `*.tsx` files exist, `ui_kits/app/index.html` must behave like a runnable browser entry, not a static mock.
- Use the same structure as Claude Design exports: load React, ReactDOM, and Babel standalone scripts, load `../../colors_and_type.css`, create a `#root`, load each component script from `components/`, then render the composed `App` component.
- `App.jsx` must assign `window.App = App` (or `globalThis.App = App`), and every directly loaded component file must expose the same browser global for its component name.
- Use this skeleton for direct JSX component kits, replacing the component list only when evidence supports different names:
```html
<script src="https://unpkg.com/react@18.3.1/umd/react.development.js"></script>
<script src="https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js"></script>
<script src="https://unpkg.com/@babel/standalone@7.29.0/babel.min.js"></script>
<link rel="stylesheet" href="../../colors_and_type.css">
<div id="root"></div>
<script type="text/babel" src="components/Sidebar.jsx"></script>
<script type="text/babel" src="components/AssistantsList.jsx"></script>
<script type="text/babel" src="components/ChatArea.jsx"></script>
<script type="text/babel" src="components/MessageBubble.jsx"></script>
<script type="text/babel" src="components/InputBar.jsx"></script>
<script type="text/babel" src="components/App.jsx"></script>
<script type="text/babel">
const { App } = window;
const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(<App />);
</script>
```
- Preview cards and UI-kit visuals should explicitly label or model source-backed modules from the captured evidence instead of generic placeholder modules.
- assets/, build/, fonts/, and context/ should preserve logos, app icons, tray icons, installer/runtime icons, wordmarks, font files, provenance, and source notes for future projects.
Claude-style build asset contract:
- When evidence includes `context/.../files/build/...`, create a root `build/` directory and copy representative runtime assets there with their original filenames and path intent, such as `build/icon.png`, `build/logo.png`, `build/tray_icon.png`, and `build/icon.ico`.
- Copy those runtime assets byte-for-byte from the captured `context/.../files/...` snapshots. Do not redraw, re-encode, optimize, or substitute generated placeholders for files that the evidence already captured.
- Do not satisfy build/runtime icon evidence by only renaming those files into `assets/`. `assets/` may include convenience aliases, but root `build/` must preserve the source runtime files for future agents and package consumers.
- `preview/brand-assets.html` should reference at least some real preserved files from `build/` or `assets/` with `<img>`, `<picture>`, `<object>`, or CSS `url(...)`, and README.md / SKILL.md should mention `build/` in the package manifest when it exists.
- preview/brand-assets.html should visibly reference preserved files from assets/ or build/ instead of recreating logos/icons as inline placeholder drawings.
- GitHub evidence must come from the bounded `github-design-context` command, not direct connector tree/content/raw tool calls. The command tries this-device git first, authenticated GitHub CLI second, and connector-platform fallback only when local access cannot read the repository.
- Linked local folder evidence should come from the bounded `local-design-context` command, which writes a local evidence note and snapshots under `context/local-code/` before final design-system rules are drafted.
- Before marking the design system ready, run `"$OD_NODE_BIN" "$OD_BIN" tools connectors design-system-package-audit --path . --fail-on-warnings` and fix every reported error or warning.
- Draft design systems cannot be used by other projects until published.
