---
name: od-docs
description: Where to read current Open Design (OD) docs instead of guessing. Use before writing an od CLI command, plugin manifest, design system, MCP config or agent-adapter setting; when someone asks "how does Open Design do X", "od plugin flags", "plugin spec", or when an od command fails with "unknown flag".
---

# od-docs: read real Open Design docs

Checked 2026-09-19 against Open Design v0.22.2 (desktop app on the lab PC).

## 1. The installed CLI is the ground truth for flags

```bash
od --help                    # all verbs (od = FRASER-LABS/design tools/od or C:\Users\tmf77\bin\od.cmd)
od plugin --help             # plugin verbs
od project --help
```
Known v0.22.2 gotchas: `plugin apply` takes `--inputs '<json>'` (there is no `--input k=v`);
`od-default`'s input is named `prompt`; `plugin apply` only previews, `plugin run <id> --project <id>`
starts a model run; `project create --design-system` wants a design-system id, not a plugin id.

## 2. Context7 (indexed)

Context7 indexes the upstream repo. Library id: **`/nexu-io/open-design`** (source reputation High).
Ignore `/thelandinlook/open-design` (a mirror) and `/websites/open-design_ai_de_tutorials`.

```bash
npx ctx7@latest docs /nexu-io/open-design "od plugin install local folder"
npx ctx7@latest docs /nexu-io/open-design "od mcp install cursor sidecar mode"
npx ctx7@latest docs /nexu-io/open-design "plugin manifest open-design.json spec"
```
Context7 tracks upstream main, which can be ahead of the installed app; if a flag it shows is
rejected, trust `od <verb> --help` and the pinned files below.

## 3. Pinned upstream files for the installed version (tag open-design-v0.22.2)

```bash
T=open-design-v0.22.2; R=repos/nexu-io/open-design/contents
gh api "$R/plugins/spec/SPEC.md?ref=$T"         --jq .content | base64 -d   # plugin spec
gh api "$R/docs/plugins-spec.md?ref=$T"         --jq .content | base64 -d   # plugin spec (docs)
gh api "$R/docs/agent-adapters.md?ref=$T"       --jq .content | base64 -d   # which agent CLIs OD drives
gh api "$R/skills?ref=$T"                       --jq '.[].name'             # skills index
gh api "$R/docs/wsl-setup.md?ref=$T"            --jq .content | base64 -d
gh api "$R/apps/daemon/src/mcp-install-info.ts?ref=$T" --jq .content | base64 -d
```
When the app is upgraded, change `T` to the new tag and re-check section 1's gotchas.
