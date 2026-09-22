---
name: od-library
description: Install, upgrade or publish Fraser Labs design systems, templates and archetypes from FRASER-LABS/design into Open Design. Use when someone says "install the Safecast design system", "get the lab design systems", "od plugin install", "od marketplace add", "upgrade our design system", "add a design system to the library", or "publish this to FRASER-LABS/design".
---

# od-library: the shared library in FRASER-LABS/design

Checked against: Open Design v0.22.2 (tag `open-design-v0.22.2`).
Upstream files to re-check: `docs/plugins-spec.md` (install sources, marketplace
and plugin verbs, trust), `plugins/spec/SPEC.md`, `docs/schemas/open-design.plugin.v1.json`,
`docs/schemas/open-design.marketplace.v1.json`, `docs/publishing-a-plugin.md`.

## What is in the library

`registry/open-design-marketplace.json` is the index. Today:
`safecast-radiation-mapping`,
`timothy-fraser-academic` (all under `design-systems/`). Archetypes and
templates are added as they are made.

## Install

Install sources in v0.22.2: local folder, `github:owner/repo[@ref][/subpath]`,
HTTPS archive, or a name from a configured marketplace.

```bash
od plugin install github:FRASER-LABS/design/design-systems/safecast-radiation-mapping
od plugin install github:FRASER-LABS/design/design-systems/safecast-radiation-mapping@v0.1.0   # pinned
# private-repo fallback: clone with your own gh auth, install the folder
gh repo clone FRASER-LABS/design && od plugin install ./design/design-systems/safecast-radiation-mapping
# whole catalog
od marketplace add https://raw.githubusercontent.com/FRASER-LABS/design/main/registry/open-design-marketplace.json
od marketplace search "radiation"
od plugin install safecast-radiation-mapping
od plugin info safecast-radiation-mapping --json
```

Trust: user-added marketplaces and GitHub installs start `restricted` (the
plugin gets `prompt:inject` only). Our sidecars ask for `prompt:inject` and
`fs:write`. Granting more is a human decision:
`od plugin trust <id> --capabilities fs:write` or
`od marketplace trust <id> --trust trusted`. Ask Tim before trusting.

**Proven on the lab PC, 2026-09-19 (Open Design 0.22.2, Windows desktop app):**
the local-folder install works, with a Windows quirk. The daemon resolves a
local source **relative to its own runtime folder**
(`%APPDATA%\Open Design\namespaces\release-stable-win\runtime`), and a drive
path such as `C:\...` or `C:/...` is *not* recognized as local (it is looked
up as a marketplace name and fails with `plugin-not-found`). What worked:

```powershell
# repo cloned at C:\Users\<you>\w\design ; six ".." climbs from runtime\ to C:\Users\<you>
od plugin install "./../../../../../../w/design/design-systems/safecast-radiation-mapping" --json
```

Note: a LOCAL install was granted `trusted` with broad capabilities
(`connector:*`, `fs:write`, `mcp:*`, ...), unlike the restricted default for
GitHub and marketplace installs described above. Only install folders you
cloned from FRASER-LABS/design. `github:` installs against this private repo
are not yet proven; if one fails, record the exact error in CONTRACT.yaml.

On the Windows desktop app there is no `od` on PATH. Call the app's own CLI:
`$env:ELECTRON_RUN_AS_NODE=1; & "$env:LOCALAPPDATA\Programs\Open Design\Open Design.exe" "$env:LOCALAPPDATA\Programs\Open Design\resources\app\prebundled\daemon\daemon-cli.mjs" plugin ...`
with `OD_DAEMON_URL` set to the running daemon (see od-setup).

## Upgrade

```bash
od marketplace refresh <marketplace-id>
od plugin upgrade safecast-radiation-mapping --policy latest
```

## Add or change something in the library

1. Edit in a branch of FRASER-LABS/design, never in the app's copy.
2. Folder shape (plugins/spec/SPEC.md): `SKILL.md` (optional for pure design
   systems; upstream first-party design systems ship DESIGN.md + sidecar only),
   `open-design.json`, `DESIGN.md`, `colors_and_type.css`, `preview/`,
   `assets/`, `README.md` with provenance. Folder, SKILL `name` and manifest
   `name` match; lowercase-hyphen.
3. Sidecar: `specVersion: "1.0.0"`, bump plugin `version` on any behavior
   change, `od.mode: "design-system"`, `od.context.designSystem.ref` = slug.
4. Add or update the entry in `registry/open-design-marketplace.json`
   (`name`, `source`, `version` required) and bump the catalog `version`.
5. `od plugin validate ./design-systems/<slug> --no-daemon` if available, and
   `python scripts/validate.py <schema dir>`.
6. Privacy scan before committing: no `context/` intake snapshots,
   `context_local-code_*`, `.mcp.json`, `.od-skills`, local paths
   (`C:\Users`, `AppData`, `/home/`), credentials, or files over 2 MB.
   `metadata.json` keeps only title/category/surface/status/dates.
7. PR into main; tag a release (`vX.Y.Z`) so apps can pin `@vX.Y.Z`.

## Org-wide vs app-specific

Library: anything a second app would reuse. App `design/`: that app's
prototypes and screens. See the repo README table.
