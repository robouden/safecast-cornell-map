---
name: od-review-loop
description: Publish a design to the Design Hub, get back a hub_url, pull open feedback (tweaks, notes, pins, verdicts) and apply it, then publish the next version and mark the feedback applied. Works from any agent that can reach the research-mcp broker - Claude Code, Cursor, Codex - Open Design is optional. Use when someone says "publish for review", "put it on the Hub", "share this design", "pull feedback", "what did the reviewer say", "apply the tweaks", "mark this applied", or "pull that design so I can build on it".
---

# od-review-loop: publish, share, pull feedback, apply, republish

The Design Hub is a private Posit Connect app backed by a Supabase Storage
bucket (`design-review`). It replaced the old Connect-redeploy review board
(`design-library`, R2) - do not use `review/`, `previews/site/`, or the old
`design-library` vanity URL for new work. Every design lives in the Hub; a
design normally has no on-disk copy in any app repo.

Two URLs, both on `https://connect.systems-apps.com`:
- `/design/` - the gated Hub (Reviews + Library shelves, sign-in required).
- `/design-share/` - the public, view-only share app (no listing, no API; see
  `docs/DESIGN-HUB.md` "Share links" if you need to mint one).

All Hub tools are research-mcp broker tools, scope `lab:design:review` (the
library shelf also needs `lab:design:library`; only the promote/notify flows
need `lab:design:promote` / `lab:design:notify`, and those are not part of
this loop). Every write tool defaults to `dry_run=TRUE`: call it once to see
the plan, then again with `dry_run=FALSE` to actually write. If you don't
have `lab:design:review` yet, see `docs/DESIGN-HUB.md` "Rotating the
Supabase keys" is not what you need - ask whoever runs the grant console to
add the scope; it needs no new token.

**The Hub is the source of truth.** When you need an existing design, read
it as reference (`design_review_get`) and rebuild it in the app's own stack
(its actual framework, its actual tokens). Only write a copy into
`design/reviews/<slug>/` in an app repo when a repo copy genuinely helps (for
example, a component you are porting piece by piece) - and then write it on
the feature branch you are already working on, so it rides along with that
feature's normal PR. **Never open a PR just to pull a design.**

## 1. Publish

Call the broker tool directly:

```json
{
  "name": "design_review_put",
  "arguments": {
    "slug": "safecast-dashboard-v2",
    "version": "0.1.0",
    "title": "Safecast dashboard v2",
    "repo": "FRASER-LABS/safecast",
    "files": [
      {"path": "index.html", "content_base64": "PGh0bWw+Li4uPC9odG1sPg=="},
      {"path": "app.css", "content_base64": "Ym9keXsuLi59"}
    ],
    "entry": "index.html",
    "description": "Second pass at the live dose map layout",
    "tags": ["safecast", "dashboard"],
    "issue": 42,
    "source": "agent",
    "notes": "First cut, awaiting Tim's tweaks",
    "shelf": "reviews",
    "dry_run": true
  }
}
```

- `repo` is required (`owner/name`), and must be on your team's GitHub
  allowlist (or you must be the operator). `issue` is optional - only add
  it when a real GitHub issue tracks this design; without one, `design_review_notify`
  never fires and you just poll for feedback instead.
- `files` is `[{path, content_base64}]`; `entry` defaults to `index.html`.
  Caps: 5 MB per file, 25 MB and 120 files per version. Allowed extensions:
  `html css js json png jpg jpeg webp svg woff2 txt md`.
- `team` is never an argument - it comes from your broker grant. You cannot
  overwrite another team's slug (the operator can).
- `shelf` defaults to `"reviews"`; only use `"library"` (needs
  `lab:design:library`) for design systems/templates/archetypes, not for
  ordinary review designs.
- Run it once with `dry_run: true` (the default) to see the planned keys and
  sizes, then again with `dry_run: false` to actually publish.
- Response includes `hub_url` (e.g. `https://connect.systems-apps.com/design/d/safecast-dashboard-v2/`)
  and `version`. **Use `hub_url` exactly as returned — never build it yourself** from the
  slug. The viewer also answers at the hash-router form,
  `https://connect.systems-apps.com/design/#/d/<slug>` (a deep link into the same client-side
  route), if you ever need to construct a link with only the slug in hand — but the literal
  `hub_url` string from the response is always correct and is what you should hand to a
  person or paste into an issue.
- Publishing to a slug that was soft-deleted (trashed from `/design/`, or via a broker delete
  call) restores it automatically, as long as you're on the design's own team (or you're
  Tim/admin) — the response then includes `restored: true`. A publish from any other team to a
  deleted slug is refused, the same as any other cross-team write.

Or, once T-084 lands on `main` (it is currently only on branch
`claude/s6d-publish`), the equivalent from a folder on disk:

```bash
python scripts/publish_review.py <folder> --slug safecast-dashboard-v2 \
  --title "Safecast dashboard v2" --repo FRASER-LABS/safecast [--issue 42] \
  [--description "..."] [--tags safecast,dashboard] [--no-tweaks] [--live]
```

It is a dry run by default (prints the plan, makes no network call); pass
`--live` to actually call `design_review_put` with `dry_run=false`. It also
inlines the lab tweaks panel (`scripts/inline_tweaks.py`) and renders a
thumbnail, best-effort, unless `--no-tweaks`.

## 2. Share the link

Give the person the literal `hub_url` string from the response — don't retype or
reconstruct it from the slug. They need to be signed in to Connect and on the lab, or be an
outsider with a share link minted from the viewer (see `docs/DESIGN-HUB.md`). Don't hand out
`/design-share/` links yourself unless someone with team or admin rights minted one for you -
the viewer's share button does the minting and the "anyone with this link" confirm.

## 3. Pull open feedback

```json
{"name": "design_review_feedback", "arguments": {"slug": "safecast-dashboard-v2", "status": "open"}}
```

`status` is `open` (default), `applied`, or `all`. `kind` optionally filters
to one of `tweaks`, `note`, `pin`, `verdict`. Each item carries `id`, `kind`,
`author`, `team`, `at`, `note`, `status`, and for `tweaks`:
`tweaks: {schema_id, values, changed}`; for `pin`:
`{selector, text_snippet, x_pct, y_pct, viewport, comment}`; for `verdict`:
`{verdict: "approve"|"needs_changes"}` (one per user per version, latest
wins - the card shows the tally, don't try to "apply" a verdict).

## 4. Apply each kind

- **tweaks** - for each key in `values`, look up what it controls (see
  `skills/od-phone-tweaks/SKILL.md` for the schema shapes) and set that
  design's token or prop to the new value. Don't hard-code the tweaked value;
  it belongs in a token/variable so the next round can change it again.
- **note** - free text. Read it, decide what it implies, and fold the
  decision into the design or reply with a plan; there's nothing structural
  to "apply".
- **pin** - `selector` (and `x_pct`/`y_pct` as a fallback) tells you where on
  the page the comment is about; `text_snippet` is what was under the pin
  when it was made. Treat it like a code review comment anchored to an
  element.
- **verdict** - informational; don't mark it applied (there's nothing to
  apply). Wait for `approve`, or keep iterating on `needs_changes` feedback.

## 5. Publish the next version

Repeat step 1 with a new `version` (semver or a timestamp - anything
matching `^[0-9A-Za-z._-]{1,40}$`) and the updated files. `design.json`
tracks `versions[]` and `latest_version` automatically.

## 6. Mark applied

For every `tweaks`, `note`, or `pin` item you actually acted on:

```json
{
  "name": "design_review_feedback_mark",
  "arguments": {"slug": "safecast-dashboard-v2", "id": "20260921T101500Z-a1b2c3", "applied_in_version": "0.2.0", "dry_run": true}
}
```

This writes a new `<id>.applied.json` object (append-only - it never rewrites
the original feedback). The reviewer sees "applied in 0.2.0" on their next
visit. Run with `dry_run: true` first, then `dry_run: false`.

## Pulling a design to build on

```json
{"name": "design_review_get", "arguments": {"slug": "safecast-dashboard-v2", "version": "latest", "include_files": true, "max_bytes": 2000000}}
```

Returns a manifest (`slug, version, repo, issue, team, hub_url, entry,
files: [{path, bytes, sha256}], open_feedback`) plus the files themselves, as a **separate**
top-level `files: [{path, encoding, content}]` array (text as UTF-8, binaries as base64,
paged with `cursor`/`next_cursor` when large). These are two differently-shaped arrays with
the same name at different levels — `manifest.files[]` is metadata only (no content), the
top-level `files[]` is what you actually read. Read it, then rebuild in the app's own stack
per the source-of-truth
rule above. Do not write it into the repo unless a repo copy genuinely
helps, and then only into `design/reviews/<slug>/` on the feature branch
already in use - never a standalone PR for the pull.

## Sandbox rules for Hub designs

Every design you publish here runs inside `<iframe sandbox="allow-scripts">` on the Hub — no
`allow-same-origin`, so the frame's origin is opaque. Check these before you publish (or
republish) a version, not after a reviewer reports dead buttons:

- **Opaque origin.** Storage and same-origin APIs behave as if every load were a fresh,
  untrusted site — nothing about the design's own page carries over.
- **No `localStorage`, `sessionStorage`, cookies, or `indexedDB` for real state.** These throw
  in an opaque origin. `publish_review.py` / `design_review_put`'s pipeline can inline a small
  storage shim so a stray read doesn't crash the script — that shim is a safety net, not
  somewhere to put real state.
- **Wrap any storage access in try/catch anyway,** so a read at load time can never take down
  every click handler with it.
- **No `window.parent` except the tweaks bridge** (skill `od-phone-tweaks`'s postMessage
  contract) — no other parent-frame access works in the sandbox.
- **No form posts, popups, or top navigation**, and **no external network** — inline or bundle
  fonts, images, and JS libraries into the files you publish; the sandbox can't fetch a CDN.
- **Gate before hand-over.** Run `python app/www/tests/gate_artifact.py <folder>` against the
  folder you're about to publish and confirm 0 dead controls first.
- **Never publish with `--force-publish`.** A dead-control result means fix the design and
  gate it again, not bypass the check.

## Don't

- Don't use the old `design-library` board, `review/`, or `previews/site/`
  for anything new.
- Don't put `team` in a `design_review_put` call - it's derived from your
  grant.
- Don't open a PR just to pull a design.
- Don't mark feedback applied unless you actually changed the design because
  of it.
