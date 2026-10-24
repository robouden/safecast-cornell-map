# Architecture

The authoritative description of what the system *is* lives in
[`../SPEC.md`](../SPEC.md). This file is the picture and the reasoning behind
it — read the SPEC when the two disagree.

## The shape

```
                    ┌──────────────────────────────────────────┐
  Browser ────────▶ │  React SPA  (static files on Connect)    │
                    └───────────────┬──────────────────────────┘
                                    │ path-relative fetch
                                    ▼
                    ┌──────────────────────────────────────────┐
                    │  R Plumber API  (R process on Connect)   │
                    └───────────────┬──────────────────────────┘
                                    │ read-only role
                                    ▼
                    ┌──────────────────────────────────────────┐
                    │  Supabase Postgres 17  —  RLS everywhere │
                    │  tier 1 raw → tier 2 canonical → tier 3  │
                    └───────────────▲──────────────────────────┘
                                    │ write / ddl roles
                    ┌───────────────┴──────────────────────────┐
                    │  research-mcp broker  (Connect)          │
                    │  the ONLY path an agent has to the DB    │
                    └───────────────▲──────────────────────────┘
                                    │ personal reader / builder token
                              Student + coding agent
```

Upstream, one-way: **Safecast** (`api.safecast.org` and the bulk CSV) → our
tier-1 raw table. We never write back to Safecast.

The AWS Open Data bucket `safecast-opendata-public-us-east-1` is **abandoned —
do not build on it**: it holds only 2019-01-01 to 2019-01-21 (checked
2026-10-22) and is a different schema from the measurement archive. See
[`data-architecture.md`](data-architecture.md).

## Why it is shaped this way

**No server-side application tier.** The SPA is static files. Everything
dynamic is either the Plumber API or the database. There is no Node server, no
serverless layer, no place for a secret to accumulate. Adding one is a SPEC
change.

**The SPA calls the API path-relatively.** Both tiers serve the same kind of
bundle from a different mount point; a hard-coded sibling URL would make the
dev bundle point at prod the first time somebody copied a config.

**Aggregates exist because the archive is large.** The map queries
pre-computed bins (tier 3), not raw points. Any design that streams the whole
archive to a browser or loads it into one R process is wrong by construction.

**The broker exists so that no student holds a database credential.** Three
Postgres roles — read, write, ddl — live on the broker, not on laptops. Each
student has two personal broker tokens (`reader`, `builder`) so every write is
attributable to a person and revocable for one person.

**Four Connect content items, two tiers.**

| Tier | SPA | API | Deployed by |
|---|---|---|---|
| dev | `/safecast-dev/` | `/safecast-dev-api/` | push to `dev` (students merge) |
| prod | `/safecast/` | `/safecast-api/` | push to `main` (Tim-only PR from `dev`) |

All under `https://connect.systems-apps.com`. GUIDs are pinned in
`../connect-target.yaml`; an unprovisioned one holds the posit-dlc sentinel
value until a human creates the content item. Nothing in automation may create
Connect content or invent a GUID.

**One Supabase project, both tiers.** Dev and prod read the same data.
Isolation is at the Connect content level, not the data level — a deliberate
simplification for a one-semester project. Changing it is a SPEC change.

## The three tiers, in one paragraph

Raw is what upstream gave us, append-only, deduplicated by upstream's
`MD5Sum`. Canonical is the typed, validated, unit-carrying version the
application reads. Aggregates are spatial and temporal bins that make the map
fast and that can always be thrown away and rebuilt from canonical. The exact
tables are [`../SPEC.md`](../SPEC.md) §4 — a proposal until the team ratifies
it (task `T-003`).

## Where the boundaries are

| Boundary | Rule |
|---|---|
| `api/R/*.R` ↔ `api/plumber.R` | Logic in `R/` as plain functions with no plumber imports; routes stay thin |
| SPA ↔ API | JSON over HTTP, path-relative, validated and bounded on the API side |
| App ↔ raw tier | The app never reads tier 1 |
| Schema ↔ everything | Changes only through `supabase/migrations/`, RLS in the same file |
| Agent ↔ database | Only through the broker, never a direct connection |
| `dev` ↔ `main` | A Tim-only PR |

## Further reading

- [`local-dev.md`](local-dev.md) — run it all on your laptop
- [`onboarding.md`](onboarding.md) — tokens, agent setup, week 1
- [`../posit-dlc/core/00-workflow.md`](../posit-dlc/core/00-workflow.md) — the
  five deploy stages and three human gates
