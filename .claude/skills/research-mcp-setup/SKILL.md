---
name: research-mcp-setup
description: Get a person connected to the Urban Systems Lab research-mcp broker, and diagnose it when it won't connect. Load when someone says "connect to research-mcp", "set up the broker", "which token do I use", "broker_whoami fails", "broker_whoami says unknown", "401 Unauthorized from connect.systems-apps.com", "no tools showing" / "my tool list is empty", or when a first session starts in any lab repo (research-mcp, cpportal, catdashboard, movesai, safecast) and there are no research-mcp entries configured.
---

# research-mcp-setup — getting the broker connected

The canonical, human-readable text is
**[docs/CONNECT-SETUP.md](https://github.com/timothyfraser/research-mcp/blob/main/docs/CONNECT-SETUP.md)**.
Send a person there. This file is the agent-facing wrapper: the config blocks and the
symptom table, so you can act without a round trip. Everything else — the reasoning, the
mint-your-own-Connect-key walkthrough, the never-do list — lives in that doc. Do not
restate it here and do not let the two drift.

**Your team's tools.** In this repo the broker surfaces the SAFECAST tools — `safecast_query`, `safecast_execute`, `safecast_ddl`, `safecast_storage_*`, `safecast_connect_*`, `safecast_github_issue_*` — plus the shared `broker_whoami` and `team_roster`. You will only see the ones your scopes cover.

## The three credentials

| What | Job | Source |
|---|---|---|
| Posit Connect API key | the **door** into Connect | the person mints their own: <https://connect.systems-apps.com> → avatar → API Keys → New API Key (shown once) |
| reader token `brk_…` | **who they are**, read-only | Tim, privately |
| builder token `brk_…` | **same person, with writes** | Tim, privately |

Endpoint: `https://connect.systems-apps.com/research-mcp/mcp`
Headers: `Authorization: Key <connect key>` and `X-Broker-Key: brk_…`

Keep all three in `.env` at the repo root (`CONNECT_API_KEY`, `RESEARCH_MCP_READER_TOKEN`,
`RESEARCH_MCP_BUILDER_TOKEN`), with `.env` in `.gitignore`. **Claude Code does not read
`.env`**: `${VAR}` in `.mcp.json` expands only from exported environment variables, so a
`${VAR}` header with the value only in `.env` reaches Connect literally → 401 "Invalid API
key". That is why this repo uses a `headersHelper` instead.
**Never** print, echo, log or commit a token; never put one in an issue, a commit message
or a message you draft. If you are ever about to, stop and say so instead.

## Config blocks

Always two entries: `research-mcp-reader` and `research-mcp-builder`.

**Claude Code — project `.mcp.json` (recommended in a repo; copy `.mcp.example.json`).**
`headersHelper` runs `scripts/mcp-headers.mjs` (Node, no dependencies) from the project
directory; it reads the repo-root `.env` (real environment variables win) and prints the two
headers as JSON. `"type"` is required or the entry is skipped. The helper only runs in a
**trusted** folder: after copying, restart Claude Code and accept the folder-trust prompt once.
If a value is missing the helper exits non-zero naming the missing variable (never a value).

```json
{
  "mcpServers": {
    "research-mcp-reader": {
      "type": "http",
      "url": "https://connect.systems-apps.com/research-mcp/mcp",
      "headersHelper": "node scripts/mcp-headers.mjs reader"
    },
    "research-mcp-builder": {
      "type": "http",
      "url": "https://connect.systems-apps.com/research-mcp/mcp",
      "headersHelper": "node scripts/mcp-headers.mjs builder"
    }
  }
}
```

Check the helper without printing secrets: `node scripts/mcp-headers.mjs reader | node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>console.log(Object.keys(JSON.parse(s))))"`.

**Claude Code — one-off, local scope only:**

```bash
claude mcp add --transport http research-mcp-reader https://connect.systems-apps.com/research-mcp/mcp \
  --header "Authorization: Key $CONNECT_API_KEY" \
  --header "X-Broker-Key: $RESEARCH_MCP_READER_TOKEN"
```

**Claude Desktop** — the app cannot send custom headers to a custom connector, so bridge
via `mcp-remote` in `claude_desktop_config.json`. No space after the colon in `--header`
(Windows arg escaping); carry the space in the env var.

```json
{
  "mcpServers": {
    "research-mcp-reader": {
      "command": "npx",
      "args": [
        "mcp-remote@latest",
        "https://connect.systems-apps.com/research-mcp/mcp",
        "--header", "Authorization:${CONNECT_AUTH}",
        "--header", "X-Broker-Key:${READER_TOKEN}"
      ],
      "env": {
        "CONNECT_AUTH": "Key <connect api key>",
        "READER_TOKEN": "brk_<reader token>"
      }
    },
    "research-mcp-builder": {
      "command": "npx",
      "args": [
        "mcp-remote@latest",
        "https://connect.systems-apps.com/research-mcp/mcp",
        "--header", "Authorization:${CONNECT_AUTH}",
        "--header", "X-Broker-Key:${BUILDER_TOKEN}"
      ],
      "env": {
        "CONNECT_AUTH": "Key <connect api key>",
        "BUILDER_TOKEN": "brk_<builder token>"
      }
    }
  }
}
```

**Cursor** — `~/.cursor/mcp.json` or `.cursor/mcp.json`; `${env:VAR}` interpolation.

```json
{
  "mcpServers": {
    "research-mcp-reader": {
      "type": "http",
      "url": "https://connect.systems-apps.com/research-mcp/mcp",
      "headers": {
        "Authorization": "Key ${env:CONNECT_API_KEY}",
        "X-Broker-Key": "${env:RESEARCH_MCP_READER_TOKEN}"
      }
    },
    "research-mcp-builder": {
      "type": "http",
      "url": "https://connect.systems-apps.com/research-mcp/mcp",
      "headers": {
        "Authorization": "Key ${env:CONNECT_API_KEY}",
        "X-Broker-Key": "${env:RESEARCH_MCP_BUILDER_TOKEN}"
      }
    }
  }
}
```

**Codex CLI** — `~/.codex/config.toml`. In `env_http_headers` the key is the header name
and the value is the **name of the env var** to read; `CONNECT_AUTH_HEADER` must hold the
whole value, `Key <connect api key>`.

```toml
[mcp_servers.research-mcp-reader]
url = "https://connect.systems-apps.com/research-mcp/mcp"
env_http_headers = { "Authorization" = "CONNECT_AUTH_HEADER", "X-Broker-Key" = "RESEARCH_MCP_READER_TOKEN" }

[mcp_servers.research-mcp-builder]
url = "https://connect.systems-apps.com/research-mcp/mcp"
env_http_headers = { "Authorization" = "CONNECT_AUTH_HEADER", "X-Broker-Key" = "RESEARCH_MCP_BUILDER_TOKEN" }
```

## Smoke test and symptom table

Run `broker_whoami` first, every time. It returns name, team, profile, scopes and
capabilities. A short tool list is correct — the caller only sees what their scopes cover.

| Symptom | Means | Who fixes it |
|---|---|---|
| `401` "Invalid API key" with a key you know is valid | the literal `${CONNECT_API_KEY}` was sent: a `${VAR}` header whose value is only in `.env` (Claude Code doesn't read `.env`) | switch to the `headersHelper` template in `.mcp.example.json`, restart, accept folder trust |
| `401 Unauthorized` from `connect.systems-apps.com` | Connect's door: bad/expired API key, or the person is not in their Connect group (CPPORTAL / MOVESAI / SAFECAST) | re-mint the key; still 401 → **tell Tim**, it's a group membership step |
| `broker_whoami` → `unknown`, or empty scopes | Connect let them in; the broker does not recognise the `brk_…` token (unregistered or rotated) | **tell Tim** — there is no other way in |
| expected tool missing | reader token on a write tool, or that scope isn't granted | switch to builder; if still missing, open an issue `scope request: <scope>` with what for and for how long |
| `CONFIRMATION REQUIRED` + preview | student DDL guard caught a CREATE / DROP / TRUNCATE | show the preview to the human; only after they say yes, re-send the identical call with `confirm: true`. Never on your own initiative |
| "protected table" / flat refusal | table is on the project's protected list — never droppable/truncatable/renameable by a student token | open an issue `core table change: <table>` |

## Switching reader ↔ builder

Default to reader; turn builder on only for the write task, off after.
Claude Code: `/mcp` → disable `research-mcp-builder` (or leave `RESEARCH_MCP_BUILDER_TOKEN`
unset). Claude Desktop: Settings → Developer, toggle off, restart. Cursor: Settings → MCP,
toggle off. Codex: unset `RESEARCH_MCP_BUILDER_TOKEN` — a blank env var makes Codex drop
the header. When both are live, say which one you are using for a given call.

## Related

[`rmcp-signed-comment`](../rmcp-signed-comment/SKILL.md) (posting to issues through the
broker), [`team-roster`](../team-roster/SKILL.md) (who is on which team),
[`superagent`](../superagent/SKILL.md) (the operating model). Access model and scope
rationale: [`docs/ROSTER.md`](https://github.com/timothyfraser/research-mcp/blob/main/docs/ROSTER.md).
