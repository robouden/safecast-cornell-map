# Start here — Safecast

Everything you need for your first hour. Five steps, about ten minutes. You do not clone
the broker and you do not install a server — it is a web service that is already running.

If any step does not do what it says here, stop and post in
<https://github.com/FRASER-LABS/safecast/issues/4> rather than working around it. A step that
needs a workaround is a bug in this page.

## 1. Mint your Posit Connect API key (2 min)

You already have a Connect account and you are already in the **SAFECAST** group —
that is what gets you through the front door.

1. Sign in at <https://connect.systems-apps.com>
2. Avatar (top right) → **API Keys** → **New API Key**
3. Copy it now. It is shown exactly once.

## 2. Get your two broker tokens (ask Tim)

Tim sends you two `brk_…` tokens privately: a **reader** and a **builder**. Same person,
different power. Keep reader on always; turn builder on only while you are writing
something, then turn it off.

You cannot mint these yourself, and that is deliberate.

## 3. Connect your agent — two commands (2 min)

Paste your three values in place of the placeholders. Run both commands from any directory:
`--scope user` means they work in every repo you open from now on, not just this one.

```bash
claude mcp add --scope user --transport http research-mcp-reader \
  https://connect.systems-apps.com/research-mcp/mcp \
  --header "Authorization: Key PASTE_YOUR_CONNECT_KEY" \
  --header "X-Broker-Key: PASTE_YOUR_READER_TOKEN"
```

```bash
claude mcp add --scope user --transport http research-mcp-builder \
  https://connect.systems-apps.com/research-mcp/mcp \
  --header "Authorization: Key PASTE_YOUR_CONNECT_KEY" \
  --header "X-Broker-Key: PASTE_YOUR_BUILDER_TOKEN"
```

These write to `~/.claude.json`, which is outside every repo — your tokens cannot be
committed by accident. Do not put them in `.env` or `.mcp.json`: **Claude Code does not
read `.env`**, so `${VAR}` would be sent to the server literally and you would get a 401
with nothing explaining why. This is the single most common way this goes wrong.

Restart Claude Code.

## 4. Prove it works (1 min)

Ask your agent: **"run broker_whoami"**. You should see your name, your team and a list of
scopes.

| What you see | What it means | What to do |
|---|---|---|
| your name and scopes | working | go to step 5 |
| `401 Unauthorized` | the Connect key is wrong, expired, or has a stray space | re-mint it (step 1) and re-run step 3 |
| `unknown` user | the Connect key is fine, the `brk_…` token is not | ask Tim to re-issue it |
| no research-mcp tools at all | the commands did not land | run `claude mcp list` — if the two entries are missing, re-run step 3 |

`claude mcp list` prints entry names only, never your tokens, so it is safe to paste into
an issue.

## 5. Your first real thing (5 min)

Get the local stack running and see the API answer `/health` — the finish line of
[`CONTRACT.yaml`](../CONTRACT.yaml) task **T-002**. Nothing here needs a credential.

Clone and branch from `dev`:

```bash
git clone https://github.com/FRASER-LABS/safecast.git
cd safecast && git checkout dev && git checkout -b feature/<yourname>-first-run
```

The API, in one terminal:

```bash
Rscript api/testme.R     # tests first — 8/8 ALL PASS
Rscript api/runme.R      # starts Plumber; it prints the port
curl -i http://127.0.0.1:8000/health    # HTTP 200 and a JSON body
```

The SPA, in a second terminal:

```bash
cd app
cp .env.example .env.local   # VITE_API_BASE=/safecast-api; leave the Supabase key blank for now
npm ci
npm test                     # 9/9
npm run dev                  # Vite prints http://localhost:5173/
```

Open that URL. The page renders with no console errors and the **health tile shows the API
as reachable** — `app/vite.config.js` proxies `VITE_API_BASE` to the Plumber process on
`127.0.0.1:8000`, so the tile's fetch reaches the API you just started. If the tile says
NOT REACHABLE, the API terminal is not running, or it is on a port other than 8000.

The long version of all of this, including troubleshooting, is
[`local-dev.md`](local-dev.md).

---

## What now

- **The Design Hub** — <https://connect.systems-apps.com/design/> — is where designs get
  reviewed. You are already in the group that can open it; sign in with the same Connect
  account from step 1. Your agent publishes a design there with one broker call; the guide
  is [design/docs/FIRST-DESIGN.md](https://github.com/FRASER-LABS/design/blob/main/docs/FIRST-DESIGN.md).
- **Branches** — work on `feature/<yourname>-<thing>`, open PRs into `dev`, never `main`.
- **Everything else** — [`docs/overview.md`](overview.md), the repo map and table of contents.

There is no `CONNECT-SETUP.md` in this repo. The broker's full reference — other clients,
every failure mode — is
[research-mcp/docs/CONNECT-SETUP.md](https://github.com/timothyfraser/research-mcp/blob/main/docs/CONNECT-SETUP.md).
Do not read it first. This page is the path you actually want.
