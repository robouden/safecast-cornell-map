# safecast/scripts

Operator scripts. Only `check_contract.py` runs in CI (from `.github/workflows/check-contract.yml`); the rest are run by hand.

## `check_contract.py`

Lints `CONTRACT.yaml`, the data registry, migrations, `docs/*.html` and the
manifest; run by `.github/workflows/check-contract.yml` on PRs into `dev`.
Locally: `python -I scripts/check_contract.py --base origin/dev` (needs PyYAML).
Reads only, no credentials.

## `provision_connect_content.sh`

**Prints** the Connect provisioning calls for the four Safecast content items.
It executes nothing, ever.

```bash
export CONNECT_SERVER=https://connect.systems-apps.com
export CONNECT_API_KEY=...          # from a gitignored .env — never committed
bash scripts/provision_connect_content.sh
```

It refuses to print at all if either variable is empty, so you never end up
holding commands aimed at a server you did not name.

What it prints:

1. four `POST /__api__/v1/content` calls — `safecast-web`, `safecast-api`,
   `safecast-web-dev`, `safecast-api-dev`, each with a title, a description,
   and `access_type: all`;
2. four `PATCH /__api__/v1/content/<guid>/vanity` calls setting `/safecast/`,
   `/safecast-api/`, `/safecast-dev/`, `/safecast-dev-api/`.

### Why it only prints

Creating content is the one step automation must not take (posit-dlc GATE 2).
A script that creates content can create it twice, or under the wrong name, or
create a fifth item nobody knows about — and a GUID automation invented is a
GUID no human ever chose to trust. A person reads the calls, runs them, and
owns the result.

### After you run them

Paste each returned GUID into **all three** of:

- `.github/workflows/deploy-app-react.yml` — `env:` block
- `.github/workflows/deploy-api-plumber.yml` — `env:` block
- `connect-target.yaml` — `tiers:` block

They must agree: each workflow re-asserts `access_type` on **both** contents of
its tier, so a GUID pasted into only one file silently skips half the
invariant. Until the `REPLACE-ME-*` sentinels are replaced, both workflows fail
fast with these instructions rather than deploying somewhere unintended.

Then confirm, with the posit-dlc scripts a level up:

```bash
bash posit-dlc/scripts/preflight.sh   # is this GUID the thing you mean to overwrite?
bash posit-dlc/scripts/verify.sh      # does /health actually answer?
```

## Tiers

| tier | branch | SPA | API |
| --- | --- | --- | --- |
| prod | `main` | `/safecast/` | `/safecast-api/` |
| dev | `dev` | `/safecast-dev/` | `/safecast-dev-api/` |

## No credentials here

No script in this directory stores, prints, or commits a key. `CONNECT_API_KEY`
is read from the environment only to check that it is present; the printed
commands reference `$CONNECT_API_KEY` so you run them in a shell that already
has it, which keeps the value out of any transcript of this output.
