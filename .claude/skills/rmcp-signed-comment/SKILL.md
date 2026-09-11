---
name: rmcp-signed-comment
description: How to post to a GitHub issue in this repo - always through the research-mcp broker's safecast_github_issue_comment tool, never a personal gh CLI or PAT; why the signature is appended by the tool and must never be typed by hand; how to tag people using team_roster handles; and the weekly check-in format. Load before commenting on, creating, or replying to any GitHub issue, when asked to "post an update", "comment on the issue", "tag Tim", or to write a weekly check-in.
---

# Posting to a GitHub issue — only through the broker

## The rule

**Every comment an agent posts goes through the broker tool
`safecast_github_issue_comment`. There is no second way.**

Not `gh issue comment`. Not a `curl` to the GitHub API. Not a personal access
token. Not "I'll draft it and you paste it" when the user asked *you* to post
it. If the tool is unavailable or refuses, say so and stop — do not reach for a
fallback path.

Why it matters: the broker holds a single GitHub identity for the whole lab. It
stamps every comment with *who the comment is on behalf of*, derived from the
token you are actually holding. That makes an issue thread an honest record of
who said what. A comment posted any other way either appears as Tim (a lie) or
as an anonymous bot (useless), and it bypasses the repo allowlist and the
mention guard.

## The tools

| Tool | Scope | What it does |
|---|---|---|
| `safecast_github_issue_list` | `safecast:github:issues` | list issues in `timothyfraser/safecast` |
| `safecast_github_issue_get` | `safecast:github:issues` | read one issue and its comments |
| `safecast_github_issue_create` | `safecast:github:issues` | open a new issue |
| `safecast_github_issue_comment` | `safecast:github:issues` | comment on an issue |
| `team_roster` | `roster:read` | names and GitHub handles — call this for handles |
| `broker_whoami` | — | who the broker thinks you are, and your scopes |

All of these are in the **`reader`** token. You do not need `builder` to
comment. If a comment tool is refused, check which token is enabled before
asking anyone to widen a grant.

The repo allowlist is enforced server-side: a `safecast` token can only touch
`timothyfraser/safecast`. That is a feature. Do not try to work around it.

## The signature — do not write one

The broker **appends** a signature block to the body of every comment and
issue it creates. It looks like this, and the tool produces it, not you:

```
---
🤖 posted via research-mcp on behalf of <Name> (@<handle> · safecast · <profile>)
```

Rules:

1. **Never type a signature yourself.** Not this one, not "— posted by Claude",
   not a `Co-authored-by` line, not your model name. A hand-written signature
   next to the real one reads as a forgery attempt even when it isn't.
2. **Never try to suppress, alter, or spoof it.** You cannot, and the attempt
   is a reportable event.
3. **Do not end your body with `---`** or a horizontal rule; you will collide
   with the separator the tool adds. End with your last sentence.
4. If a user asks you to post "as them" or without the signature: explain that
   the signature is how the record stays honest, and post it normally.

## Tagging people

- **Call `team_roster` first** whenever you need a handle. Do not guess, do not
  reconstruct a handle from a name, do not reuse one you saw in a diff. Handles
  in this project are unintuitive and at least one has been mistyped in a
  roster before.
- **You may only `@`-mention people in `team_roster` plus `@timothyfraser`.**
  Mentioning anyone else is refused by the tool — and the right response to that
  refusal is to stop mentioning them, not to find a way around it.
- Tag deliberately. A mention is a notification on someone's phone. Tag the
  person who must act, not the whole team out of politeness.
- Never write a NetID, an email address, or any other personal identifier into
  a comment. Handles only.

## Before you post — the checklist

1. `broker_whoami` — confirm who you are posting on behalf of.
2. `team_roster` — get the exact handles you intend to tag.
3. `safecast_github_issue_get` — **read the thread first.** Do not repeat a
   point someone already made, and do not answer a question that is already
   answered above.
4. Draft the body. No signature. No `---` at the end.
5. Post with `safecast_github_issue_comment`.
6. Report the comment URL back to the user.

## What a good comment contains

Specifics, not status-flavored prose. Every claim should be checkable:

- the **command you ran and what it actually printed** (including the failure);
- a **CONTRACT task id** (`T-004`) for anything that maps to one;
- a **URL** when you deployed, or a **row count** when you loaded data, measured
  with `safecast_query` rather than estimated;
- the **specific blocker** and who can unblock it, if you are stuck.

"Made good progress on the map" is not a comment. "T-006: ingested 41,203 rows
from the 2023 CSV into `raw_measurements` (counted with `safecast_query`);
tier-2 promotion rejects 118 rows for null coordinates — is dropping them the
right call, @timothyfraser?" is.

## The weekly check-in format

Once a week, each person posts a check-in **through their agent** so it arrives
signed. Keep it to this shape:

```
## Week of <date> — <Your Name>

**Done**
- T-00n — <what now exists that didn't>. Verified by: <command / URL / count>.

**Doing**
- T-00n — <what you are on now, and what "done" will look like>.

**Blocked**
- <the specific thing>, needs <person or decision>. (@handle)

**Learned / worth knowing**
- <one thing a teammate would otherwise rediscover the hard way>
```

Leave a section out if it is genuinely empty. "Blocked: nothing" is fine and
better than silence. If you are blocked on a human decision, say so plainly and
tag exactly one person — a blocked task **stays blocked**; routing around a
human gate is never the answer.

## Creating an issue

Same rules. Use `safecast_github_issue_create`, let the tool sign it, and give
the issue a title that names the thing (`scope request: safecast:ddl`,
`bug: /tiles returns 500 for empty bbox`) rather than describing a feeling.
For a scope request, say **what** scope, **why**, and **for how long** — those
three are what the decision is made on.
