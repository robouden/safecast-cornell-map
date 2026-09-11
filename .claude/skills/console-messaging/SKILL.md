---
name: console-messaging
description: >-
  Provides consistent, colorful, emoji-rich console logging patterns for
  React/Vite frontend debugging, Node API routes, PowerShell scripts, and
  Supabase integration flows. Use when implementing logs for auth/session
  debugging, API progress, build/deploy scripts, or when the user asks for
  high-signal terminal output with clear success/warn/error state.
---

# Console messaging (`/console-messaging`)

## Goals (default: pretty + diagnostic)

- **Look great**: color hierarchy, spacing, and emoji anchors should feel intentional.
- **Debug fast**: one line should reveal phase + status + what changed.
- **Machine-friendly**: keep grep-able prefixes and stable keys.
- **Safe**: never log secrets (tokens, passwords, service-role keys, auth headers).

## Recommended line format

Use:

`[2026-04-30 14:31:22.013] 🔐 AUTH signIn attempt email=user@example.com`

And for structured details:

`[... ] 🏷 userId=... treeId=... durationMs=...`

## Emoji vocabulary (stable)

Use the **same emoji for the same meaning** across scripts in a repo.

| Symbol | Use |
|--------|-----|
| 🚀 | Start app/server/script |
| 🔐 | Auth and session operations |
| 🌐 | HTTP/API request |
| 🧪 | Test step |
| 🧭 | Route/page transition |
| ⚙️ | Config/env checks |
| 📦 / 📂 | File or dataset load |
| 🏷 | Key/value field |
| 📊 | Table / `data.frame` / matrix summary |
| ✅ | Step OK / skip not needed |
| ⚠️ | Warning / degraded path |
| ❌ | Error/failure |
| ♻️ | Retry/reload |
| ℹ️ | Informational, no action |
| 💾 | Persist/write |

Avoid emoji spam: **one per line** (or title + one inline), not five per sentence.

## Vite + React patterns

- In `App` startup:
  - `🚀 APP boot`
  - `⚙️ ENV VITE_SUPABASE_URL=set VITE_SUPABASE_PUBLISHABLE_KEY=set`
- In auth handlers:
  - `🔐 AUTH signIn start email=...`
  - `✅ AUTH signIn success userId=...`
  - `❌ AUTH signIn failed code=... message=...`
- In route transitions:
  - `🧭 ROUTE landing -> auth -> app`

## Node API route patterns (`/api/*`)

- At request start:
  - `🌐 API /trees GET requestId=...`
- On auth parse:
  - `🔐 API authHeader present=true`
- On Supabase REST call:
  - `🌐 API supabase path=trees method=GET`
- On completion:
  - `✅ API /trees 200 durationMs=...`
- On failure:
  - `❌ API /trees 500 error=...`

## Supabase-specific logging

- Log auth errors with full message and relevant endpoint.
- For schema issues, include table/policy name in log line.
- Never print full JWT, service-role key, or password; print masked previews only.

## PowerShell + Windows notes

Set UTF-8 in scripts if needed:

```powershell
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
```

## Anti-patterns

- Walls of unstructured console output.
- Logging only in success path and not in failure path.
- Logging secrets.
- Logging huge objects by default (log summary first, full dump behind verbose flag).

## Minimal JS implementation pattern

Use a shared helper with levels:

```js
log.info("🔐 AUTH signIn start", { email });
log.success("✅ AUTH signIn success", { userId });
log.warn("⚠️ AUTH fallback in use");
log.error("❌ AUTH signIn failed", { code, message });
```

Add `LOG_LEVEL` and `NO_COLOR` support so noisy logs can be reduced in CI.

## Apply-this-skill checklist

- Add one logger helper per runtime (browser, node, powershell, R if needed).
- Use consistent emoji/status vocabulary.
- Add start/success/failure logs on auth and API boundaries.
- Add request IDs or tree/user IDs for correlation.
- Confirm secrets are redacted.