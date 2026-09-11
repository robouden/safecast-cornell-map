---
name: team-roster
description: Call the research-mcp broker's team_roster tool to get a teammate's real GitHub handle before tagging, assigning, or naming them - never guess a handle from a name, never copy one out of a commit or a file. Load whenever you are about to @-mention someone, assign an issue or PR, write a name into a comment or a doc, or when someone asks "who is on this team".
---

# team-roster — get the handle from the tool, never from memory

## The rule

**Before you write any `@handle`, call `team_roster`.**

Not a handle you saw in a git log. Not one you inferred from a person's name.
Not one you remember from earlier in the session if the session has been long.
Not one from a README table — that table is for humans reading the page; the
tool is the source of truth for machines writing mentions.

```
team_roster          # scope: roster:read — in your `reader` token
```

It returns, per person, the fields the broker actually holds: name, GitHub
handle, team, and profile. It derives them from the broker's own grant records,
so there is exactly **one** source of truth and it cannot drift from who
actually holds a token.

## Why guessing fails here

Handles on this team are not derivable from names. They have been mistyped in
written rosters before, and a `@`-mention of a handle that does not exist is
silently dead — nobody is notified, and you will believe you asked someone a
question that they never saw. A mention of a handle that *does* exist but
belongs to a stranger is worse: you have pulled an uninvolved person into a
private repo's thread.

The broker also **refuses** to post a comment that `@`-mentions anyone outside
`team_roster` ∪ `@timothyfraser`. If you get that refusal, the fix is to call
`team_roster` and use a real handle — never to rephrase around the guard.

## When to call it

- Before any `@`-mention in an issue comment or a PR description.
- Before assigning an issue or requesting a review.
- Before writing someone's name into a doc, a commit trailer, or a
  `CONTRACT.yaml` `owner:` field.
- When someone asks "who is on this team", "who owns this", "who should I ask".
- At the start of a session where you expect to do any of the above — one call
  covers the whole session.

## What you may do with what comes back

- **Use the handle and the display name.** That is what it is for.
- **Do not write any other personal identifier into this repo or into a
  comment** — no email addresses, no NetIDs, no phone numbers, even if a field
  you can see contains one. Handles and names only. The repo is a public-shaped
  artifact and student records are not ours to publish.
- **Do not compile a roster file from the tool output.** A committed copy is a
  second source of truth that goes stale the first time a token is re-minted.
  Call the tool again instead.

## Pairs with

- [`/rmcp-signed-comment`](../rmcp-signed-comment/SKILL.md) — posting the
  comment the handle goes into. The order is always: `broker_whoami`, then
  `team_roster`, then read the thread, then post.
- `broker_whoami` — who *you* are, as opposed to who everyone else is. If
  `broker_whoami` and the signature on your comment disagree, stop and report
  it.

## If the tool is unavailable

If `team_roster` errors or the `roster:read` scope is missing, **do not fall
back to guessing**. Say which tool failed and what you were trying to do, and
ask the user for the handle in plain words. A comment that tags nobody is
recoverable; a comment that tags the wrong person is not.
