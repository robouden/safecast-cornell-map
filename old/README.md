# `old/` — retired material

**Nothing in this repository is deleted. It moves here.**

When a file, script, component, query, or document stops being the way we do
things, it comes to `old/` with a note — it does not get `rm`'d. A semester
project accumulates dead ends that turn out to be the answer to a question
somebody asks in November, and a deleted file cannot be read.

## How to retire something

1. Move it here, keeping enough of its path to be recognisable
   (`old/app/LegacyMap.jsx`, `old/sql/first-tile-experiment.sql`).
2. Add a row to the table below: what it was, when it was retired, and **why**
   — one sentence, the reason, not "unused".
3. If something replaced it, name the replacement.
4. Do it in the same commit as the change that retired it.

## What is NOT allowed here

- **Anything secret.** A retired `.env`, a key, a token, a password, a NetID or
  an email address does not belong in `old/` any more than it belongs anywhere
  else in this repo. Retiring a credential means revoking it, not archiving it.
- **Live code.** Nothing in `app/`, `api/`, or `supabase/migrations/` imports
  from `old/`. If something here is still needed, it is not retired.
- **Applied migrations.** A migration that has run against the database stays in
  `supabase/migrations/` forever; the correction is a new migration.

## Retired material

| Path | Retired | Why | Replaced by |
|---|---|---|---|
| _(nothing yet — this repo is new)_ | | | |
