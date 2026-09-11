# Deployment

> **Moved from README on 2026-09-11.** The deployment facts and links that used
> to sit in the README's quick-links and code tables live here. The methodology
> itself — the five stages and the three human gates — is unchanged in
> [`../posit-dlc/`](../posit-dlc/README.md).

## The four content items, two tiers

Everything is served from the Posit Connect server
**https://connect.systems-apps.com** (the server UI is at
[`/connect/`](https://connect.systems-apps.com/connect/)).

| Tier | Branch | App | API health | Deployed by |
|---|---|---|---|---|
| dev | `dev` | https://connect.systems-apps.com/safecast-dev/ | https://connect.systems-apps.com/safecast-dev-api/health | push to `dev` (students merge their own PRs) |
| prod | `main` | `/safecast/` | `/safecast-api/health` | push to `main` (Tim-only PR from `dev`) |

Push to `dev` deploys the dev tier; push to `main` deploys production. That is
the whole reason `main` is protected — see [`onboarding.md`](onboarding.md).

## Where the wiring lives

| File | What |
|---|---|
| [`../connect-target.yaml`](../connect-target.yaml) | Non-secret Connect declaration — server URL, API prefix, vanity paths, and the four content GUIDs (sentinel values until a human provisions them) |
| [`../.github/workflows/deploy-app-react.yml`](../.github/workflows/deploy-app-react.yml) | Builds `app/dist/` and publishes the SPA content item for the branch's tier |
| [`../.github/workflows/deploy-api-plumber.yml`](../.github/workflows/deploy-api-plumber.yml) | Publishes the Plumber API content item for the branch's tier; verifies the committed `api/manifest.json` |
| [`../scripts/provision_connect_content.sh`](../scripts/provision_connect_content.sh) | Prints (does not run) the content-creation and vanity-path calls a human executes once |
| [`../posit-dlc/core/00-workflow.md`](../posit-dlc/core/00-workflow.md) | The five deploy stages |

A GUID appears in three places — `connect-target.yaml` and the `env:` block of
each workflow — and until all three agree the workflows fail fast on the
sentinel instead of deploying somewhere unintended. **Automation never creates
Connect content and never invents a GUID** (posit-dlc GATE 2).

Deploys are fire-and-forget: green CI means "bundle accepted", not "site is
live". Wait, then re-check the tier's `/health` URL above. Deploy failures and
hand publishing: [/connect-publish](../.claude/skills/connect-publish/SKILL.md)
and [/connect-actions-deploy](../.claude/skills/connect-actions-deploy/SKILL.md).

## One Supabase project, both tiers

Dev and prod read the same Supabase project — `SAFECAST`, ref
`xnbyvefosvgdnvuxmhir`, org FRASER. Isolation is at the Connect content level,
not the data level: a deliberate simplification for a one-semester project.
Changing it is a SPEC change. See [`architecture.md`](architecture.md).
