---
name: design-generate
description: Generate a working design prototype the Fraser Labs way - Opus writes the plan, Cursor Composer builds it, the click-check gate proves it, and a human-width click-through happens before anyone gets a link. Use when someone says "design this", "make a prototype", "mock up", "redesign the page/board/dashboard", "new screen", "build a UI for", or asks for a design to review on their phone. For Tim Fraser (tmf77 / timothyfraser) this is ALWAYS the path, from the first step.
---

# design-generate: Opus plans, Composer builds, the gate proves it

Decided by the plan 8 bake-off on 2026-09-21 (`FRASER-LABS/team` `notes/design-cost.md`):

| Path | Dead controls at the end | Repairs | Minutes |
|---|---|---|---|
| **Opus plans, Cursor Composer builds** | **0 of 20** | 1 | 14 |
| Composer plans and builds | 10 of 20 | 3 | 26 |
| Claude Code + Open Design | 1 of 20 | 3 | ~23 |
| Claude Code alone | 1 of 20 | 1 | ~14 |

Composer builds fast and cheaply from a precise spec, but it does not work out the spec well
alone: planning for itself, it copied the existing app. Opus writes the spec; Composer
implements it. Open Design added nothing in the bake-off, so it is optional here.

## Tim Fraser's default

If the person asking is Tim Fraser (git user `timothyfraser`, broker identity `tmf77`,
email `tmf77@cornell.edu`), use this skill from the start for any design or prototype request.
Do not offer other generation paths, and do not use Cursor with any model except `composer-2.5`.

## The steps

Work in a clone of `FRASER-LABS/design` (the tools live there). `<dir>` is a new folder such as
`designs/<slug>/`.

1. **Charter.** Copy `templates/_charter/` to `<dir>` and rename `charter.md` to `CHARTER.md` (the loop reads that name). Fill it in: who, which screen,
   which data, the design system by registry id (e.g. `design-hub-production`), the rulings,
   and the source files by path. Fill `checklist.yaml` with every control and its effect.
   Take before-shots of the existing page:
   `python scripts/shoot.py --url <page> --out <dir>/before` (or `--folder`).
   Read `docs/PROTOTYPE-CHARTER.md` if unsure.
2. **Plan with Opus.** Launch one sub-agent with `model: opus` and the prompt in
   [`planner-prompt.md`](planner-prompt.md), filled in. It writes `<dir>/PLAN.md` and nothing
   else. Read the plan before building: every checklist control must appear in its control table.
3. **Build with Composer.**
   `python scripts/gen/loop.py --charter <dir> --path cursor --model composer-2.5 --out <dir>/build --plan-file <dir>/PLAN.md --source <source dir>`
   The loop builds, runs the gate, repairs up to three times, then critiques against the
   before-shots. It stops on its own if Cursor shows any billing or usage-limit text.
4. **Fallback.** If the loop ends with dead controls, launch one Opus sub-agent to repair
   `<dir>/build/candidate/` until `python app/www/tests/gate_artifact.py <candidate> --checklist <dir>/checklist.yaml`
   reports 0 dead and 0 page errors. Record that the fallback was used.
5. **Check what the gate cannot see**, before publishing:
   - At 390 px, the page must not scroll sideways (`document.documentElement.scrollWidth` equals the width).
   - Controls inside nested iframes: click them by hand (the gate only sees the top frame).
6. **Publish through the gate.** `scripts/publish_review.py <candidate> --entry index.html --slug <slug> --title <title> --repo <owner/repo> [--issue N] --live`
   with `CONNECT_API_KEY` and `BROKER_KEY_FILE` set in the environment (never printed).
   It refuses a design that fails the gate. Never use `--force-publish`.
7. **Click it through yourself in the live Hub at 390 px** (Playwright, with the Connect key in a
   header): open it, use every control, check for page errors and sideways scroll, take
   screenshots. Only then send the link, with the screenshots.

## Rules

- The design runs in the Hub inside `<iframe sandbox="allow-scripts">`: no fetching local files
  (load data as a script), storage only inside try/catch, no external network, no top navigation.
  Full rules: `skills/od-review-loop/SKILL.md`, "Sandbox rules for Hub designs".
- Cursor spend: included quota only. Composer only. A billing or usage-limit message ends the run.
- One sub-agent plans, one loop builds. Do not ask Composer to plan, and do not let Opus build
  unless step 4 needs it.
- Never tell someone a design works until step 7 is done.

---

## For agents

- Tools (all in `FRASER-LABS/design`): `templates/_charter/`, `scripts/shoot.py`,
  `scripts/gen/loop.py` (adapters `cursor`, `claude_plain`, `claude_od`, `dry`),
  `scripts/run_cursor_agent.sh`, `app/www/tests/gate_artifact.py`, `scripts/publish_review.py`,
  `scripts/publish_library.py`.
- Evidence and a worked example: `designs/bakeoff/e-hybrid/` (its `PLAN.md` is a good model).
- Known gaps: the gate does not check layout or nested frames yet (tasks T-171, and the nested
  frame rule above). The Hub viewer frame is short on phones (T-170); that is the Hub, not your design.
- Related skills: `od-review-loop` (feedback loop after publishing), `od-phone-tweaks`,
  `od-design-loop` (the older Open Design-first loop; use this skill instead for generation).
