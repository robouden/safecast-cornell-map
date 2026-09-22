---
name: od-handoff
description: Hand an accepted Open Design artifact from an app's design/ folder into its app/ code - copy tokens, build components, never import design/ at build time; includes the od-react-export path. Use when someone says "implement this design", "turn the prototype into React", "hand off the design", "port the tokens into the app", "od-react-export", or "the design is approved, build it".
---

# od-handoff: design/ -> app/

Checked against: Open Design v0.22.2 (tag `open-design-v0.22.2`).
Upstream files to re-check: `plugins/_official/scenarios/od-react-export/SKILL.md`
and its `open-design.json`, `plugins/spec/SPEC.md` (section 3, `export` lane),
`docs/plugins-spec.md` (`od plugin export`).

Input: an accepted artifact in the app repo's `design/<screen>/` (skill
`od-design-loop`). Output: a PR against `dev` that changes `app/` only.

## Rules

1. **Never import `design/` at build time.** No `import '../design/...'`, no
   bundler alias into `design/`, no `<link>` to `design/`. `design/` is a record;
   `app/` is the product.
2. **Tokens are copied, not shared.** Copy the custom properties from
   `design/.../colors_and_type.css` (or the library's) into the app's own tokens
   file (e.g. `app/src/styles/tokens.css`). Keep token names identical so a later
   diff shows drift. Note the source + version in a header comment.
3. **Components use tokens only.** No raw hex/px that duplicates a token.
4. **Assets:** copy the needed files into `app/public/` (or the app's asset
   dir); don't redraw logos.
5. **Behavior is the app's:** wire real API calls, loading/empty/error states;
   the artifact's fake data stays in `design/`.

## Path A: od-react-export (OD does the first cut)

Upstream `od-react-export` is an OD scenario plugin: "Use this plugin when the
user wants to hand an accepted OpenDesign artifact to a React app." Its
workflow: find the smallest component boundary; React 18 + TypeScript with
props only for content/state that varies; Tailwind only if the target already
uses it, else local styles; keep accessibility semantics; finish with file
placement notes, required assets, assumptions. Quality bar: no generic-div
flattening, no new component library, minimal props.

Run it on the accepted artifact in OD, then treat the output as a draft: move
it into `app/`, swap literal values for the app's tokens, connect data.

## Path B: by hand from MCP

1. `get_artifact` on the accepted artifact (entry + tokens + JSX + assets).
2. Identify components; map each to an existing app component or a new one.
3. Write components against the app's tokens; match the app's stack (lab
   React apps: Vite + React; check the app's AGENTS.md/SPEC.md).
4. Compare at 375px and desktop against the artifact (Playwright screenshots).

## Checklist before the PR

- [ ] `grep -r "design/" app/` finds no imports.
- [ ] Tokens file header names source design system + version.
- [ ] Phone and desktop screenshots in the PR body.
- [ ] Loading, empty and error states exist.
- [ ] If a token changed, the design system (app copy and, if shared,
      FRASER-LABS/design) changed first.
