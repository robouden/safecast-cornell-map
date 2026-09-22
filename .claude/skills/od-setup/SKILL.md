---
name: od-setup
description: Install, update and connect Open Design (OD) to a coding agent. Use when someone says "set up Open Design", "install od", "od mcp install", "connect Claude/Codex/Cursor to Open Design", "the open-design MCP won't connect", "open-design tools missing", "failed to reach daemon", "OD_DAEMON_URL", or is setting up OD on Windows or WSL.
---

# od-setup: install Open Design and wire its MCP into your agent

Checked against: Open Design v0.22.2 (tag `open-design-v0.22.2`, nexu-io/open-design).
Upstream files to re-check on upgrade: `README.md` (Platform Compatibility),
`QUICKSTART.md` (agent dispatcher checks), `docs/wsl-setup.md`,
`docs/windows-troubleshooting.md`, `apps/daemon/src/mcp-install-info.ts`.

## 0. The `od` command on the lab PC (headless, no UI)

The desktop app ships the CLI but puts nothing on PATH. Use the wrappers in this repo:

- Windows (cmd/PowerShell): `C:\Users\tmf77\bin\od.cmd` (copy of `tools/od.cmd`, on PATH).
- Git Bash or WSL: `tools/od` (bash; calls the Windows exe through interop).

Both find the live daemon port the same way `tools/od-mcp.py` does, set `OD_DAEMON_URL` and
`ELECTRON_RUN_AS_NODE=1`, run `"Open Design.exe" resources\app\prebundled\daemon\daemon-cli.mjs`
with your arguments, and exit 1 with "the Open Design app is not running" if it is closed.

```bash
od plugin list --json
od plugin apply od-default --inputs '{"prompt":"a phone status page"}' --json   # preview, no model call
od project create --name demo --json                                             # -> project id
od plugin run od-default --project <id> --inputs '{"prompt":"..."}' --message "..." --json --follow
```
`plugin run` spawns the agent chosen in OD Settings (default claude / opus); that agent CLI must be
logged in for the daemon's environment or the run ends `AGENT_AUTH_REQUIRED`.
In WSL the name `od` collides with `/usr/bin/od`: call `tools/od` by path.
Cursor in WSL (root) reads `/root/.cursor/mcp.json`; its open-design entry runs the Windows python on
`C:/Users/tmf77/open-design/od-mcp.py` (forward slashes: WSL interop eats backslashes).
Docs: see skill `od-docs`.

## 1. Pick one environment and stay in it

The agent CLI, the `od` command, the daemon and the credentials must come from
the same environment (upstream `docs/wsl-setup.md`).

| Your agent runs in | Run Open Design in |
| --- | --- |
| Windows (Claude Code, Codex, Claude Desktop in PowerShell) | The Windows desktop app (it ships the daemon) |
| WSL2 (e.g. `cursor-agent` on the lab PC) | A WSL source install of OD, daemon started from WSL |

Do not point a WSL agent at the Windows desktop app's daemon; WSL2 networking and
separate credential stores make that ambiguous (upstream says so explicitly).

## 2. Windows (desktop app)

1. Install/update the desktop app from the GitHub release. SmartScreen may say
   "Windows protected your PC"; see `docs/windows-troubleshooting.md` to verify
   the download before running it.
2. Get the MCP config from the app: **Settings > MCP server** shows the exact
   snippet for this install. Prefer it over hand-writing one.
3. Or install the entry from a shell where `od` resolves to OD:
   ```powershell
   od mcp install claude --print   # dry run: shows what it will write
   od mcp install claude
   od mcp install codex
   ```
   `od mcp install --help` lists every agent; `--uninstall` removes an entry.
   Claude Desktop auto-config is macOS/Windows only (`od mcp install claude-desktop`).
4. Restart the agent session so it re-reads its MCP config.

## 3. WSL2 (cursor-agent on the lab PC)

From upstream `docs/wsl-setup.md`:

```bash
git clone https://github.com/nexu-io/open-design.git ~/tools/open-design
cd ~/tools/open-design && git checkout open-design-v0.22.2
node --version            # v24.x
corepack enable && corepack pnpm --version   # 10.33.2
pnpm install
```

- `od` collides with `/usr/bin/od` (octal dump). Symptom: `od mcp install cursor`
  complains about files named `mcp`, `install`, `cursor`. Fix: the wrapper in
  `~/.local/bin/od` from `docs/wsl-setup.md` section 2, with `~/.local/bin`
  first on `PATH`; check with `type -a od`. Do not use `od.exe` from WSL.
- Start the daemon from WSL and leave it running: `od --no-open`.
- Health check: `curl -sSf http://127.0.0.1:7456/api/health` (not the root URL;
  that 404s until the web package is built).
- Then, from the same WSL shell: `od mcp install cursor` (and `claude`, `codex`
  if those also run in WSL). Entries land in the WSL user's config files.
- Node 22 -> 24 switch: native modules break; reinstall under Node 24
  (`docs/wsl-setup.md`, "Native module mismatch").

## 4. The port pitfall (most common breakage)

`od mcp install` writes one of two shapes (`mcp-install-info.ts`):

- **Sidecar mode** (desktop app): args are just `<cli> mcp`; the MCP finds the
  live daemon on every spawn and survives port changes.
- **Direct mode** (`od --port X`): args include `--daemon-url http://127.0.0.1:X`,
  baked in.

A baked `--daemon-url` or an `OD_DAEMON_URL` env in the client config that
points at an old port breaks the MCP after the app restarts or upgrades on a
new port: tools vanish or calls fail with "failed to reach daemon". Also
`http://127.0.0.1:0` is never valid; it is an internal "pick a free port"
hint that leaked (`QUICKSTART.md`).

Fix: do not edit ports by hand. Re-copy the snippet from **Settings > MCP
server**, or rerun `od mcp install <agent>` (use `--print` first), then restart
the agent. After any OD upgrade, re-run this step.

**Lab PC finding (2026-09-19, Windows desktop 0.22.2):** "sidecar mode" did NOT
find the daemon from an external client. The old config pointed
`OD_SIDECAR_IPC_PATH` at a fixed pipe that no longer exists (0.22.2 uses
randomly named `open-design-sidecar-<hash>` pipes), and `od mcp install claude
--print` offered only the direct-mode default `http://127.0.0.1:7456`, which the
desktop app does not use. What works: [`tools/od-mcp.py`](../../tools/od-mcp.py)
in this repo. It finds the live daemon port (a 127.0.0.1 port owned by
`Open Design.exe` that answers `/api/health` ok) and runs the app's own MCP with
that URL. Client config: `"command": "<python.exe>", "args": ["<path>\\od-mcp.py"]`,
with only `OD_DATA_DIR` in `env`. It survives restarts and port changes.

## 5. Verify

- Agent side: the `open-design` tools list (`list_projects`,
  `get_active_context`, `get_artifact`...) appears; call `list_projects`.
- Daemon side: `curl -s http://127.0.0.1:<port>/api/health` returns `{"ok":true,...}`.

## Don't

- Don't commit `.mcp.json` or client configs containing local paths.
- Don't run installs while someone else is upgrading the app on the same PC.
