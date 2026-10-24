# Handoff YYYY-MM-DD: <short title>

Copy this file to `docs/HANDOFF-YYYY-MM-DD.md` at the end of a session. Newest filename date
wins; CLAUDE.md sends every session to it first. Keep it under 900 words. No credential,
NetID or email address, ever; refer to people by first name.

| Field | Value |
|---|---|
| Branch | `<branch>` (cut from `<base>`) |
| PR | `<org/repo#N>`, `<state>`, `<merge commit or "none yet">` |
| Datetime (UTC) | `<YYYY-MM-DDTHH:MMZ>` |
| Supabase project | `<ref>` |
| Prior handoff | `<link to the previous docs/HANDOFF-*.md, or "None">` |
| Session type | `<local, Claude Code desktop | cloud | other>`; `<who orchestrates, which subagents, how many heartbeats>` |

## Description

<Two to five sentences: what this session set out to do, what state it left the work in,
which CONTRACT tasks moved and to which status.>

## Requirements

- <Plan, spec or decision records this work answers to, with links.>
- <Standing rules that bind this work, for example non-destructive scope, no `main`.>
- <Anything an incoming session must not rediscover.>

## Checklist

Done and in flight (tick with `- [x]` only when the task has reached `pending_review` or `done`):

- [ ] <task id and one-line title>

Planned next:

- [ ] <task id and one-line title, with its gate>

Outstanding for a human (mark each with a warning sign and give the exact command or place):

- [ ] ⚠️ <item, who owns it, exact command or URL, what stays blocked until it is done>

## How to start the next session

```bash
git fetch origin
git checkout <branch>
git pull --ff-only
git log --oneline -5
```

1. Read this file, then `<the one document that says what to do next>`.
2. Run `broker_whoami` and confirm the scopes you hold.
3. Load `/safecast-agent` (and `/superagent` if orchestrating).
4. `<the first concrete action, and the condition that blocks the next wave>`.
5. At the end, copy this template to a new dated file and link this one as the prior handoff.
