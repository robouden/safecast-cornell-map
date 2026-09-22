---
name: mobile-prompt
description: How to ask Tim (or any lab member) for a decision when they are on a phone - tappable multiple-choice questions, never a paragraph ending in "let me know". Use at superagent session start (step 3), at the end of every wave report, and whenever a choice changes what gets built. Also use when the person says "prompt me", "give me options", "ask me on my phone", or "checkboxes".
---

# mobile-prompt: ask with taps, not paragraphs

Tim reads and answers most of this work from his phone. A question buried in prose, or a list
that ends "let me know what you think", costs him a typed reply and usually goes unanswered.
A tappable question gets answered in seconds. Every superagent session start and every wave
report ends with one.

## How

Use the `AskUserQuestion` tool. It renders as buttons on the phone. Rules:

1. **One call, up to 4 questions.** More decisions than that: ask the 4 that change the most,
   state your defaults for the rest in the plan, and ask the next 4 after he answers.
2. **2 to 4 options per question.** Put the option you recommend FIRST and end its label with
   "(Recommended)". "Other" is added automatically; never write it yourself.
3. **Every option gets a one-line consequence** in its description: what happens, what it costs,
   what it blocks. That is what he is choosing between.
4. **Header under 12 characters** (it is the chip he sees first): "Broker", "PRs", "Release".
5. **Independent choices use `multiSelect: true`** (e.g. "which PRs to close"). Mutually
   exclusive ones do not.
6. **Ask only what is his to decide.** Facts you can check, conventional defaults, and anything
   the contract already rules on are not questions. If you would pick the same option either way,
   do not ask.
7. **Say what you will do with the answer.** The question text ends with the effect: "...so I can
   start wave 2 tonight."
8. **After he answers, act and record.** Put each answer into the task's `result` or the plan's
   decisions table in the same commit as the work it unblocks.

## Example

```
AskUserQuestion questions:
- header: "Old PRs"   multiSelect: true
  question: "Which stale PRs may I close as superseded? (Each has an equivalent change already on main.)"
  options:
    - label: "movesai#135 (Recommended)"   description: "Deck round 2; #145 replaced it. Closing loses nothing."
    - label: "scorecard#25 (Recommended)"  description: "Setup-script fix; the same fix is on main."
    - label: "scorecard-usage#8 (Recommended)" description: "Same fix as above, same repo family."
- header: "Release"   multiSelect: false
  question: "Release dev to main in safecast, movesai and catdashboard now? It closes their Dependabot alerts and ships yesterday's fixes."
  options:
    - label: "Yes, all three (Recommended)" description: "Three release PRs, Copilot reviews each once; production deploys."
    - label: "Only safecast"               description: "Smallest change; the others wait."
    - label: "Not yet"                     description: "Alerts stay open until you say."
```

## What not to do

- No "Thoughts?", "Let me know", "Should I...?" at the end of a report. Turn it into a question call.
- No questions about things a test or a file read would answer.
- No more than 4 per call; no walls of options.

---

## For agents

- Tool: `AskUserQuestion` (schema: `questions[]` of `{header, question, options[{label, description}], multiSelect}`).
- The superagent skill's session-start step 3 and §2 "review, integrate, record" are where this
  fires. A wave report that ends without a question call is incomplete unless there is truly
  nothing for the human to decide, and then it says so in one line.
- Sub-agents never ask Tim directly; they hand options to the architect in their report, and the
  architect asks.
