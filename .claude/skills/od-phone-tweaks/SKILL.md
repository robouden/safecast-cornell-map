---
name: od-phone-tweaks
description: Tim's (or a reviewer's) phone tweak method on the Design Hub viewer - write a small JSON schema of the tokens/variants/copy being decided, inline the lab tweaks panel into the design, let the person try values on a phone at the design's hub_url, then pull the "Send to agent" feedback back with design_review_feedback and apply it. Use when someone says "tweak panel", "tweaks", "let me try values on my phone", "live controls for the tokens", "tune the spacing/colors on mobile", "slider for the font size", "option A/B/C", or asks you to pull tweak feedback off the Hub.
---

# od-phone-tweaks: tune a design live on a phone via the Design Hub, then write it back

Checked against Open Design v0.22.2. The tweaks panel is lab practice, not an
Open Design feature. Source of the panel: `tweaks/tweaks.js`, `tweaks/tweaks.css`,
schema reference `tweaks/SCHEMA.md`, working example `tweaks/demo.html`,
bundler `scripts/inline_tweaks.py`, all in FRASER-LABS/design. Do not
hand-roll a new panel and do not reuse the React `tweaks-panel.jsx` files
under `templates/` (they need React + Babel).

This flow now runs through the **Design Hub** viewer
(`https://connect.systems-apps.com/design/d/<slug>/`), not through a
Connect-redeployed review board. Publishing, pulling, and applying feedback
go through the broker tools in `skills/od-review-loop/SKILL.md` - read that
first if you haven't. This skill is specifically about the tweaks panel and
schema.

Tokens live in `colors_and_type.css` (or the app's own tokens file) as CSS
custom properties; `DESIGN.md` is the prose source of truth for a design
system. For a one-off design with no design-system home, the tokens live in
whatever CSS file the design already uses.

## 1. Write the schema (5-12 controls)

Read `tweaks/SCHEMA.md`. Pick only what the person is deciding and map each
to something the design already uses:

| Deciding | Control | Points at |
| --- | --- | --- |
| a color role | `color` | `"var": "--accent"` |
| size, spacing, radius, line-height, panel width | `range` | `"var"`, `min/max/step/unit` from DESIGN.md |
| layout variant (1/2/3 columns, panel left/bottom) | `select` | classes or `"attr": "data-..."` on a `target` |
| a feature on/off (outlines, legend, dense mode) | `toggle` | `"class"` on a `target` |
| headline / button / empty-state copy | `text` | `"target": "#id"` |
| light vs dark | `theme` | `data-theme` on `<html>` |
| whole directions | `presets` | "Option A / B / C" setting several controls |

Set `design` to the design/slug and `version` to the version you are about to
publish. If the design lacks a variable or class you need, add it to the
design first (a token, not a hard-coded value). Save the schema next to the
design source, e.g. `design/<screen>/tweaks.json` (not in the Hub - the
schema travels inside the published HTML, see step 2).

## 2. Bundle and publish it

```bash
python scripts/inline_tweaks.py design/<screen>/index.html \
  --schema design/<screen>/tweaks.json -o design/<screen>/index.tweaks.html
```

The output is one self-contained HTML file (no network, no dependencies) with
the panel and the postMessage bridge (`tweaks.js`) baked in. The helper
validates the schema and exits 2 with a list of problems. Then publish it to
the Hub per `skills/od-review-loop/SKILL.md` step 1 (`design_review_put`,
or `scripts/publish_review.py` once T-084 lands, which calls
`inline_tweaks.py` for you unless `--no-tweaks`).

## 3. Get it in front of the person (phone flow, J1)

- Send the design's `hub_url` exactly as returned by `design_review_put` (don't retype or
  rebuild it from the slug; see `skills/od-review-loop/SKILL.md` step 1-2). If they're not
  signed into Connect or aren't in the lab, mint a share link from the viewer instead
  (`docs/DESIGN-HUB.md` "Share links") - the share app is view-only but still carries the
  tweaks panel and pin bridge.
- On the phone: the Hub viewer wraps the design in a sandboxed iframe with a
  top bar (device-width buttons, version picker, open-in-new-tab, copy-link).
  The design itself shows the "Tweaks" pill in the corner - tap it for the
  bottom sheet (drag handle, search, collapsible groups, 44 px targets).
- Under a minute end to end: open the link, nudge two or three values, type a
  note in the quick-note box (built for dictation, autosaves a local draft),
  tap **Send to agent**. That single tap posts one `feedback` object of kind
  `tweaks` (the JSON preview + your note) via `POST /api/designs/<slug>/feedback` -
  you never see or touch that call, it's the viewer's job.
- The person can also tap a spot on the design itself to leave a **pin**: the
  wrapper asks the sandboxed design (by postMessage, through the same bridge)
  what's under the point and stores the selector, a text snippet, and the
  comment. Pins show as numbered markers.
- A version gets an **approve** / **needs_changes** verdict too (one per
  person per version, latest wins) - that's the fourth feedback kind, separate
  from tweaks/notes/pins, and there's nothing to "apply" for it.
- Copy JSON / Reset are still available in the panel itself for a purely
  local trial (no network) before committing to Send to agent.
- Every change updates the URL hash as before, so the person can also just
  send you the link with `#tweaks=<urlencoded JSON>` if they'd rather paste
  than tap Send.

LAN fallback for a quick loop with nobody on Connect: `python -m http.server
8080 --bind 0.0.0.0` in the folder that holds the bundled `*.tweaks.html`,
open `http://<pc-lan-ip>:8080/index.tweaks.html` on the phone (same network;
allow the Windows firewall prompt for private networks only, stop the server
when done). This bypasses the Hub entirely - there is no "Send to agent" here,
only Copy decisions, since there's no `/api/designs/<slug>/feedback` to post
to without the Hub.

Playwright on the PC (at 375x812): `browser_navigate` to the file, then
`browser_evaluate` with `LabTweaks.set('radius', 18)` / `LabTweaks.preset('b')`
/ `LabTweaks.decisions()`, and `browser_take_screenshot` for labelled
side-by-sides when the person can't be at the phone.

## 4. Pull and apply the feedback

Don't wait for a paste - pull it:

```json
{"name": "design_review_feedback", "arguments": {"slug": "safecast-dashboard", "status": "open", "kind": "tweaks"}}
```

Or, if they sent you a link whose hash is `#tweaks=<urlencoded JSON>` (decode
it; `v` = values, `p` = preset) or pasted the Copy-decisions JSON directly:

```json
{"design":"safecast-dashboard","version":"0.3.0","values":{"accent":"#1f5fa8","radius":18,"columns":"3"},"preset":"b"}
```

1. Check `design` and `version` match the schema you bundled; if the version
   is older than the current design, say so and confirm before applying.
2. For each key in `values`, look up the control in the schema:
   - `color` / `range` -> set that CSS variable in `colors_and_type.css` (or
     the design's tokens file) (range: value + unit). Don't add new tokens
     unless the person chose a genuinely new role.
   - `select` / `toggle` -> make the chosen class/attribute the default in
     the design's markup or component, and note it as the chosen variant.
   - `text` -> update the copy in the design.
   - `theme` -> record the default theme.
   - Keys not in `values` stay at their defaults: change nothing for them.
3. If the design system lives in FRASER-LABS/design, update `DESIGN.md`
   (token tables, prose, a dated changelog line: what changed, the preset if
   one was chosen, "tested on phone, YYYY-MM-DD") and bump the sidecar
   `version` and registry entry (`skills/od-library`). For a one-off design,
   just update its own tokens/markup.
4. Publish the next version (`skills/od-review-loop/SKILL.md` step 5), then
   mark the feedback applied (step 6): `design_review_feedback_mark(slug, id,
   applied_in_version, dry_run=TRUE)` then `FALSE`. The reviewer sees "applied
   in <version>" next time they open the viewer.
5. Re-bundle the tweaks page (step 2) if another round is needed.

## Don't

- Don't hard-code tweaked values into components; they belong in tokens.
- Don't ship the tweaks panel in an app's own `app/`; the bundled
  `*.tweaks.html` (or the version published to the Hub) is a review artifact
  only.
- Don't expose a LAN server beyond the session.
- Don't mark feedback applied without actually publishing the change first.
- Don't treat a `verdict` item as something to "apply" - it's a tally, not an
  instruction.
