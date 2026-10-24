// Stop: print the end-of-turn checklist (plan section 12) and the CONTRACT.yaml diff. Never blocks.
import { execFileSync } from 'node:child_process';
import { projectDir, failOpen } from './lib.mjs';

const QUESTIONS = [
  'Is the CONTRACT task I worked on in_progress with my name and today\'s date?',
  'Did every table, bucket path or route I touched already exist in docs/data-registry.md?',
  'Did I create any file under aggregator/, a requirements.txt naming fastapi, or an *.html under docs/? (yes = stop and explain)',
  'Did I run the task\'s definition_of_done command and paste its real output?',
  'Did I run broker_whoami before any broker write, and is builder off now?',
  'Did I apply anything to the live database or Storage before its PR was reviewed? (yes = write it into progress as a deviation)',
  'Is every number I reported dated and sourced to a command?',
  'Did I mark every placeholder # FAKE DATA and every computed value "derived"?',
  'Is Safecast credited (CC0, link) wherever a measurement or aggregate is shown?',
  'Does my branch target dev, and did I stage explicit paths only?',
  'Did I update docs/HANDOFF-<date>.md?',
  'Did I finish inside the time box, or write a progress note at the limit?',
];

failOpen('stop-checklist', () => {
  const out = ['== End-of-turn checklist (answer each yes/no before you finish) =='];
  QUESTIONS.forEach((q, i) => out.push(`${i + 1}. ${q}`));
  let diff = '';
  try { diff = execFileSync('git', ['diff', '--stat', '--', 'CONTRACT.yaml'], { cwd: projectDir(), encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim(); } catch { diff = '(git diff unavailable)'; }
  out.push('', 'git diff --stat -- CONTRACT.yaml:', diff || '(no uncommitted change to CONTRACT.yaml)');
  out.push('Reminder: an agent sets status: pending_review, never done or reviewed_by (rule 10).');
  process.stdout.write(JSON.stringify({ systemMessage: out.join('\n') }) + '\n'); // shown to the user; never a block
});
