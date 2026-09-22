---
name: rmcp-signed-comment
description: How an agent posts a comment to a GitHub issue or PR in an Urban Systems Lab project repo — always through the research-mcp broker's signed comment tool, never a personal gh or PAT. Load when asked to comment on an issue, reply to a PR thread, post a weekly check-in or status update, tag a teammate, or whenever you are about to run `gh issue comment` / `gh pr comment` in cpportal, catdashboard, movesai or safecast.
---

# Posting a comment, so everyone can tell who said it

There is exactly one way for an agent to write a comment in a lab repo: the
broker's signed comment tool, `<team>_github_issue_comment` —
`safecast_github_issue_comment`, `cpportal_github_issue_comment`, and so on for
the team whose token you hold.

## 1. Never post as a person

**Do not use `gh issue comment`, `gh pr comment`, `gh api`, a `GITHUB_TOKEN`, a
personal access token, or any other path to the GitHub API to write a comment.**
Those all post as *the human whose credentials are sitting on the machine*. A
comment that looks like Cici typed it, but which an agent wrote, is a small lie
that quietly corrupts the record — and nobody can tell afterward which of the
two it was.

The broker tool posts from the lab's bot identity and appends a signature naming
the human on whose behalf you acted. That's the whole design: **every comment on
GitHub is attributable to a person, and distinguishable as agent-written.**

If the broker tool isn't available to you (scope missing, server not enabled),
the answer is not to fall back to `gh`. The answer is to write the comment text
out in chat and let the human paste it, and to mention that the scope seems to be
missing.

## 2. The signature is the tool's job, not yours

The tool appends a block like:

```
---
🤖 posted via research-mcp on behalf of **Cici** (@yucicifu · safecast · reader)
```

**Never write your own version of this.** Don't add "posted by an agent", don't
sign off with a model name, don't reproduce the block above in your body text.
The result would be two signatures, one of which is unverified — which makes the
real one worth less. Write the comment; let the tool sign it.

## 3. Dry run, then confirm, then post

A comment is public and permanent. The workflow is always three steps:

1. Call the tool with **`dry_run: true`**. It returns the exact body that would
   be posted, signature and all, without posting.
2. **Show the human that body and ask.** Not "shall I comment?" — show the text.
3. Only on a clear yes, call again with `dry_run: false`.

Do this even for a comment the human asked for in so many words. Reading the
rendered body is how you catch the wrong issue number, the wrong repo, a stale
claim, or a mention of someone who shouldn't be pulled in.

## 4. Tagging people

Get handles from the **`team_roster`** tool. Never from memory, never from a
guess at someone's name, never from a `.md` file you happened to read. Handles
change, people join late, and an `@` that lands on a stranger is a real thing
that happens.

The tool refuses to mention anyone outside `team_roster` ∪ Tim, so a wrong handle
is a failed call rather than a random GitHub user getting notified. Treat that
refusal as information: if a mention bounces, look the person up rather than
retrying.

Use first names in prose and handles in mentions — "Cici (@yucicifu) is picking
up T-004" reads like a person wrote it.

### Team mentions

You can tag a whole team with `@FRASER-LABS/<team>`, but only **your own team**
(the `team` on your broker grant) and `@FRASER-LABS/everyone`. The teams are
`safecast`, `movesai`, `cpportal`, `everyone`. Another project's team (for example
`@FRASER-LABS/movesai` from a safecast token) is refused, and so is a team that
doesn't exist. Tim (`@timothyfraser`) can tag any of them; if another team needs
to see something, tag Tim or a named person from `team_roster`.

A team mention only notifies people who have **accepted** the FRASER-LABS org
invite. Someone whose invite is still pending gets nothing, so if a specific
person must see the comment, tag their handle too.

## 5. Weekly check-in template

The standing use for this tool. Keep it to four short sections:

```markdown
**Week of <date> — <your name>**

**Done**
- <thing that is actually finished, with a link to the PR or the live URL>

**Next**
- <what you're picking up, and the CONTRACT.yaml task id if there is one>

**Blocked**
- <what is stopping you, and what would unblock it — or "nothing">

**Needs Tim**
- <decisions only a human can make: a scope, a credential, a merge to main —
  or "nothing">
```

Rules for it: claim only what actually works (a green deploy isn't a working
app — a health route answering is); put something concrete in **Blocked** or
write "nothing", because a blank section reads as unfinished; and keep **Needs
Tim** to things genuinely only he can do, so the section stays worth reading.

## 6. Never put these in a comment

- Tokens, API keys, `brk_…` values, passwords, connection strings — of any
  project, in any form, even redacted-looking ones
- NetIDs and email addresses (use GitHub handles; these repos are public-ish and
  NetIDs are personal identifiers)
- Full database rows containing personal data, or raw error output that carries
  credentials in a URL

If a comment needs a secret to make sense, the comment is the wrong medium. Say
what you need and who can provide it.
