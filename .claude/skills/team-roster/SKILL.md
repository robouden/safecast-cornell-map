---
name: team-roster
description: Look up who is on a lab team and what their GitHub handle is, using the research-mcp `team_roster` tool. Load before @-mentioning anyone in an issue, PR or commit, before assigning work, before writing a name into a CONTRACT.yaml owner field, or whenever you need to know who a teammate is.
---

# team_roster — who is on the team, and what to call them

Call **`team_roster`** before you write anyone's name or handle anywhere.

## Why it matters

Handles are not guessable. Two people on the SAFECAST roster have handles that
differ from their names in non-obvious ways, and at least one handle was recorded
with a typo that a human had to catch. An `@`-mention that misses lands on a
stranger's notifications; an `@`-mention that's merely wrong means your teammate
never hears you.

`team_roster` reads from `BROKER_GRANTS`, the same place the broker reads tokens
from. That makes it the **one** source of truth: if someone holds a token, they
are in the roster; if they aren't in the roster, they don't have access yet, and
tagging them won't help them.

## Fields it returns

| Field | Use it for |
|---|---|
| `name` | Prose. "Cici is picking this up." Preferred name, not a legal name. |
| `github` | `@`-mentions, PR reviewers, `CONTRACT.yaml` `owner` fields. |
| `team` | Which project someone works on — `safecast`, `cpportal`, `movesai`. |
| `profile` | `reader` or `builder` — which token identity is talking. |
| `scopes` | What that person can actually do, when you're deciding who to hand something to. |

## Never write NetIDs into a repository

`team_roster` may carry a `netid`. It exists so the broker can match a person to
the Drive folder shared with them. **It does not go into any file, commit
message, issue, PR, comment, log line, or code sample.**

A NetID is a personal identifier tied to a real person's university account, and
these repos are read by people outside the lab. Use the GitHub handle in
anything public and the preferred name in anything human-facing. Same for email
addresses — the broker has them so you don't need to.

If you find a NetID already written into a repo file, don't quietly leave it:
say so.

## In practice

- **Before tagging:** call `team_roster`, take the `github` value verbatim.
- **Before assigning a task:** check `team` and `scopes` — assigning a write task
  to someone whose bundle is read-only just creates a blocked person.
- **When a mention is refused:** the comment tool only mentions people in
  `team_roster` ∪ Tim. A refusal means the handle is wrong or the person isn't
  on-boarded yet. Look it up; don't retry with a variant.
- **Tagging a whole team:** use `@FRASER-LABS/<team>` (`safecast`, `movesai`,
  `cpportal`, `everyone`). You may tag only your own team and `everyone`;
  another project's team or an unknown team is refused (Tim may tag any).
  `team_roster`'s `mentionable` list shows the team handles open to you. A team
  mention only notifies people who have **accepted** the FRASER-LABS org invite,
  so tag anyone with a pending invite by handle.
- **When someone seems missing:** don't invent them. Report that they aren't in
  the roster — that's usually a real finding (a token not yet minted), not an
  error in the tool.
