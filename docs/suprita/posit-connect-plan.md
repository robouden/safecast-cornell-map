# PROPOSAL, not ratified — deploying the aggregator to Posit Connect as an hourly job

> **Status: PROPOSAL, not ratified. Nothing has been deployed.** This is a plan for Tim,
> Kelan and Cici to react to. It changes no existing file and creates nothing on Connect.
>
> Author: Suprita (with a coding agent). Date: 2026-10-16. Branch: `feature/tokyo-api-suprita`.
>
> **Evidence labels used below:** **[repo]** = quoted from a file in this repo (file:line).
> **[general]** = my general knowledge of Posit Connect, *not* confirmed anywhere in this repo.
> **[unknown]** = nobody has checked; Tim has to answer.

Data from Safecast (CC0 1.0), https://safecast.org

---

## 1. How deployment works in this lab, in plain language

**Posit Connect** is the lab's own web server (https://connect.systems-apps.com) that hosts
the finished apps. Each thing it hosts is a **content item** with a permanent id called a
**GUID** (a long code like `1d8eabe1-...`). To "deploy" is to send a new **bundle** (a zip of
the code) to one content item's GUID, and Connect then installs the packages and starts it.

The rules the lab follows, in order:

1. **A human creates each content item once.** Automation never creates content and never
   invents a GUID. [repo] `posit-dlc/core/01-connect-target.md:55-57`: "A human creates the
   content item on the server. Automation never invents a GUID."
2. **The target is written down in `connect-target.yaml`** (server address, the four GUIDs,
   names, who may view). [repo] `connect-target.yaml:7-12`: four content items, "two tiers x
   (web, api)". The dev API and dev app are real and live now (checked: both `/health` and the
   app answered HTTP 200 on 2026-10-16).
3. **The manifest is made on a person's computer, committed, and never made by the robot.**
   A manifest is a fingerprint of the machine that wrote it (R version, files, checksums).
   [repo] `posit-dlc/core/03-manifest-hygiene.md:47`: "CI verifies the manifest. CI does not
   write the manifest."
4. **Pushing code to a branch triggers the deploy.** GitHub Actions (the automatic checker on
   GitHub) runs on a push. Push to `dev` deploys the **dev** tier; push to `main` deploys
   **prod**, and `dev` to `main` is a Tim-only PR. [repo] `.github/workflows/deploy-api-plumber.yml:70-98`.
   Each workflow only fires when files in its `paths:` list change: for the API that is
   `api/**` only (`deploy-api-plumber.yml:49-52`), so **nothing watches `aggregator/`**.
5. **The upload does not wait for the build.** The robot uploads the bundle, starts the deploy,
   watches about 2 minutes for an immediate failure, then walks away ("fire-and-forget").
   [repo] `posit-dlc/core/04-deploy-verify.md:16`: "The build belongs on Connect. The waiting
   does not." So **a green check means only "Connect accepted the bundle."**
6. **"Live" means a health address answers.** [repo] `04-deploy-verify.md:79`: "Your definition
   of done is 'the health route answers', not 'the workflow is green.'"
7. **Three human gates.** GATE 1: a person reads the code before it is published. GATE 2: a
   person confirms the GUID points at the thing they mean to overwrite, using
   `posit-dlc/scripts/preflight.sh` (a wrong GUID "overwrites whatever content it does point
   at", `02-publisher-credentials.md:63-67`). GATE 3: a person decides whether to keep or
   delete a demo. "The user asked me to deploy" is consent for one deploy to one confirmed
   target, not for the session. [repo] `00-workflow.md:32-70`, `06-generation-discipline.md:70-71`.
8. **Secrets the running app needs (database addresses, keys) live on the Connect content
   item** (Content, Settings, Vars), never in the code or the workflow. **Anyone who can edit
   that item can read them.** [repo] `02-publisher-credentials.md:44-57`.
9. **The deploying key is a "publisher" key held as a GitHub repo secret** (`CONNECT_SERVER`,
   `CONNECT_API_KEY`), deliberately unable to administer the server. [repo] `CLAUDE.md`
   "Deployment model"; `deploy-api-plumber.yml:105-112`.

## 1b. Rules from Tim's orientation deck (as relayed to me; I have not seen the deck)

These four came from Suprita, who attended. Where the repo already says the same thing, the
reference is given.

1. **Secrets go in Connect Vars, never in the bundle.** Same as the repo:
   `02-publisher-credentials.md:44-57`. The aggregator already reads its settings from
   environment variables first (`AGG_*`), so Vars would work without code changes. Nothing
   secret exists in `aggregator/` today, and v1 needs no key.
2. **My Connect account already has the Publisher role** (Suprita confirmed this on the Connect
   web page), so I can create my own API key (Connect, avatar, API Keys) and keep it only in my
   gitignored `.env` as `CONNECT_API_KEY`. The coding agent never reads, prints or commits that
   file or key (`02-publisher-credentials.md:105-114`). This settles, for me, the earlier
   mismatch between `CLAUDE.md` (a student holds a **viewer** key) and the `connect-publish`
   skill ("Publisher credentials are handed out by the instructor"). A Publisher key can
   publish by hand, and GATE 2 still applies to every deploy.
3. **Deploy from the app folder, not the repo root.** For us the "app folder" is `aggregator/`.
   [repo] `03-manifest-hygiene.md:115-119`: pointed at the root, the bundle takes your notes,
   data and `.env`. Even inside `aggregator/`, "everything in the folder goes up" (rule 7), so the
   manifest's file list must be checked to contain only the script, its document wrapper and
   `requirements.txt`, and never `output/`, `.venv/` or `.env`.
4. **A green merge is not a deploy. Verify with the job's run log.** Same principle as the
   repo's "green is not live" (`04-deploy-verify.md:41-53`). For a job there is no `/health`, so
   the check is the latest scheduled run's log on Connect: it succeeded, and its row counts
   are sensible.

## 2. What is different about our aggregator

| The lab's existing deploys | The aggregator |
|---|---|
| A **web service** (the Plumber API, the React app) that stays running and answers requests. | A **job** that wakes up, does a fixed task for about 20 seconds, and stops. |
| Written in **R** (API) and JavaScript (app). [repo] `connect-target.yaml:89-92` declares only `r_version: "4.5"`. | Written in **Python** (`aggregator/tokyo_aggregator.py`). |
| "Live" = `/health` answers. | There is no web address to ask. "Working" = the latest scheduled run finished and its log shows sensible row counts. |
| Has no files to keep between requests. | Currently keeps a small `state_<region>.json` and writes Parquet/CSV files **to local disk**. |

Three consequences:

- **A job needs a scheduler and a place to put its results.** [general] Connect schedules
  *documents* (R Markdown, Quarto, Jupyter notebooks) to re-run on a timer, not bare scripts, and
  a run's local files are not kept for the next run. So the job probably has to be a small
  **document wrapper** around the aggregator code, and its output has to go somewhere else.
  **[unknown]** whether this server has Quarto or Jupyter and which Python versions.
- **The stack question.** The repo prefers R and Plumber and warns against adding a second
  language. [repo] `.github/workflows-disabled/deploy-api-fastapi.yml:21-22`: "Do NOT switch
  just to 'use Python somewhere'. Two languages in one deploy path is two manifests, two
  dependency caches, and two failure modes." The glossary's "use this, not that" table says
  the same for the API. **Resolved: Tim confirmed that Python or R are both fine (his
  orientation deck also says SAFECAST's languages are "your call"), and Suprita chose Python.**
  The repo's R preference stays a default, not a rule for this job. What is still open is
  which Python versions and document types the server offers (§5 item 1).
- **The SPEC already allows this shape.** [repo] `SPEC.md:136`: "Incremental pulls from the REST
  API for recent readings, on a schedule." and `SPEC.md:141-142`: "Ingest runs through the
  broker's write tools or as a Connect job — never from a laptop holding a database password."

Tim has deployed jobs of this kind before: the comment in
`.github/scripts/connect-publish-async.sh:17-18` credits "cpportal's ... deploy-airnow.yml /
deploy-model-fect-train.yml pattern". **I have not read those two files** (they are in another
repository), but they are the natural templates to ask Tim about.

## 3. Proposed design: the hourly job

```
every hour (Connect schedule)
   └─ aggregator document runs (about 20 s)
        1. ask Safecast for the last ~75 minutes of cpm readings, worldwide
           (a bounded window, captured_after plus captured_before = the run start;
           a backup guard skips any future-dated row and stops there)
        2. dedupe by Safecast id, keep raw rows
        3. clip to the demo box (Tokyo, or Japan) 
        4. save the box's CSV (and raw) to the Supabase Storage bucket "safecast"
           under tokyo/realtime/YYYY-MM-DD/  (or japan/realtime/...)
        5. print the run log, which Connect keeps with that run
```

Changes the aggregator would need before it can run this way (all inside `aggregator/`, so
within my own folder):

- **Stateless window.** Replace the local `state_<region>.json` with "always fetch the last 75
  minutes" (an hour plus 15 minutes of overlap). Repeats are removed by Safecast `id` when the
  files are read. Connect gives a run no memory, so a local state file would be lost.
- **Upload step instead of local files.** Needs the credential decision in §5.
- **A document wrapper** (Quarto or Jupyter, or an R Markdown version if Tim wants R). **[unknown]**
- **Pinned dependencies** (`requirements.txt` with exact `==` versions) and a **`.python-version`**
  file. [repo] `03-manifest-hygiene.md:58-78`: Connect 2025.03 or newer "always respects" the
  detected Python version, so a version the server does not offer fails *after* a green upload.
- **A manifest** generated on my computer with rsconnect-python (the right sub-command for a
  notebook or Quarto document needs checking; the repo only shows `fastapi` and R). [general]
- **Safe behavior:** a 30-page / 10-minute cap and a politeness pause are already in the
  script. One run is about 7 requests (measured: 16 s), which is light for Safecast's server.

## 4. Step by step, who does what

| # | Step | Who | Gate |
|---|---|---|---|
| 0 | Answer the questions in §5 | **Tim** | |
| 1 | Make the aggregator job-ready (§3), run it locally, add tests | Suprita + agent, in `aggregator/` | |
| 2 | Generate the manifest on my computer and commit it | Suprita | |
| 3 | PR into `dev`; a teammate reads the code | Kelan / Cici / Tim | **GATE 1** |
| 4 | Create **one new dev content item** (suggested name `safecast-aggregator-dev`; a fifth item, since `scripts/provision_connect_content.sh` prints calls for four) and set its **Vars** and **hourly schedule** | **Tim**, or Suprita as a Publisher if Tim confirms (§5 item 8) | |
| 5 | Paste the new GUID into the new workflow and `connect-target.yaml` | whoever edits those files (I may not) | |
| 6 | `bash posit-dlc/scripts/preflight.sh` on the new GUID; a human confirms the title | Suprita + Tim | **GATE 2** |
| 7 | A **new** workflow `deploy-aggregator.yml`, copied from `deploy-api-plumber.yml`, with `paths: aggregator/**`, the new GUID, bundle dir `aggregator`, **dev tier only** at first | whoever has edit rights to `.github/` | |
| 8 | Merge to `dev`; the bundle uploads and deploys | CI | |
| 9 | Check the first scheduled run: it succeeded, and the log shows sensible counts. Then check the uploaded file in the bucket. | Suprita | |
| 10 | Keep it (give it an owner) or delete it | Tim | **GATE 3** |

How the new workflow differs from the API's [repo `deploy-api-plumber.yml`]:

- `paths:` watches `aggregator/**` and the workflow file itself. If it does not, a change
  deploys nothing and Connect "quietly keeps running the old code" (`03-manifest-hygiene.md:83-92`).
- Its "verify" job cannot poll `/health`. It should ask Connect whether the latest run
  succeeded (or just report DETACHED honestly). **[unknown]** exact check.
- Skip the "access_type must be `all`" step: nobody needs to browse a job, so `acl` is right
  (`01-connect-target.md:84-86`: "Default to the most restrictive one that lets your audience in").
- Prod: only through the Tim-only `dev` to `main` PR, later.

## 5. What Tim needs to decide or set up

Most important first.

1. **Python versions and Quarto or Jupyter.** The language question is settled: Tim confirmed
   Python or R are both fine, and Suprita chose Python. Which Python versions does
   `connect.systems-apps.com` offer, and is **Quarto or Jupyter** installed (needed to schedule a
   Python job)? (I cannot check. The repo declares only R 4.5.)
2. **How does the job write to Storage without a student credential?** This is the same
   unresolved question as "how does the API reach the database". The repo's options conflict:
   - `CLAUDE.md` Hard rule 3: "never ship a service-role key anywhere."
   - `.claude/skills/supabase-connect/SKILL.md:19` allows a server-side job's key in "the
     Connect content settings panel of that one content item."
   - `SPEC.md:141` says ingest runs "through the broker's write tools or as a Connect job".

   Which does he want? (a) a narrowly scoped storage-only key stored as a Var on this one
   item, (b) the job calls the broker with a dedicated job token, or (c) a different path.
   Whatever it is, Vars are "readable by anyone who can edit the content"
   (`02-publisher-credentials.md:54-57`), so the editor list must be short. **I will not hold
   or handle that credential.**
3. **Provision the content item** (§4 step 4), the **hourly schedule**, and its Vars. A human
   must do this; automation may not (`01-connect-target.md:55-57`). That human can be Tim, or
   me as a Publisher (item 8).
4. **Who adds the new workflow and the GUID** to `.github/workflows/` and `connect-target.yaml`
   (existing files I am not allowed to touch)? I will hand over a ready draft.
5. **Broker Connect tools.** Earlier today `safecast_connect_content` answered "safecast Connect
   tools are not configured", so I cannot check job status or logs. Can Tim configure them and
   add the new GUID to the view list (and the render list, so `safecast_connect_render` can run
   it on demand)? [repo] `CLAUDE.md:91` lists that tool as builder-only.
6. **Bucket and path.** Confirm the bucket is `safecast`, the prefix is `tokyo/realtime/`
   (and `japan/realtime/`), and what to do about growth (about 24 small files a day).
7. **Safecast's server.** The aggregator would send about 7 read-only requests an hour. Is
   that fine, and is there a lighter source for one city? (Already asked in
   `docs/suprita/proposed-contract-task.md`, ask 7.)

8. **The job's Connect item.** Tim: create the job's Connect item, or confirm I may create it
   myself as a Publisher. (My account already has the Publisher role. If I create it, I do it
   by hand, not through automation, and GATE 2 still applies.)
9. **Connect license timing.** The banner in Connect (read by Suprita on the Connect web page)
   says the server license expires in 15 days (around Oct 31), right after the Oct 29 MVP demo.
   Will it be renewed? If it lapses, I do not know whether deployed content and
   scheduled jobs stop serving. Files already uploaded to the Supabase bucket live on Supabase,
   not Connect, but that is also unconfirmed. The demo should not depend on Connect being up
   after Oct 29: the bucket files and the local files are the fallback (§6).

## 6. What works without Tim (the fallback for Deliverable 2)

Everything up to the bucket already runs from my laptop: fetch, clean, clip, Parquet and CSV
(`aggregator/`). Uploading the CSV is possible today through the broker's `safecast_storage_put`
with the builder token (text only), but only with my OK for each upload. That gives a real, honest
demo ("the pipeline works; scheduling on Connect is designed and waiting on provisioning")
without any of §5. It is also the fallback if the Connect license lapses after about Oct 31
(§5 item 9).

## 7. What I did not check

- I did **not** read cpportal's `deploy-airnow.yml` or `deploy-model-fect-train.yml`.
- I did **not** call Connect's server-settings endpoints, so I do not know which interpreters
  or document types are installed. The only Connect calls made today were two plain `GET`s of
  `/safecast-dev-api/health` and `/safecast-dev/`.
- The [general] statements (documents are what Connect schedules; run files are not kept;
  schedules can be hourly; the manifest sub-command for notebooks and Quarto) come from my
  general knowledge, not from this repo. Treat them as questions for Tim.
- The orientation-deck rules (§1b) are as relayed by Suprita. The license banner was read by
  Suprita on the Connect web page.
- Nothing has been deployed, created or changed on Connect or GitHub. On Supabase, only earlier
  tests exist (a test table and a test storage object) plus the Japan CSV uploaded on
  2026-10-16 to `japan/realtime/2026-10-16/`. This plan itself changed nothing.
