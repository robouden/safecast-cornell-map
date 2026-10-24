// PreToolUse (Bash): branch guard + staging rule. Parses `git` invocations out of the command line.
import { readPayload, deny, failOpen, branch } from './lib.mjs';

// Drop heredoc bodies; blank out quoted text that is not a plain word, so commit-message prose
// that merely mentions "git add -A" cannot trigger a denial. Plain quoted words are unquoted.
function flatten(cmd) {
  let s = cmd.replace(/<<-?\s*(['"]?)(\w+)\1[^\n]*\n[\s\S]*?\n\s*\2\b/g, ' ');
  s = s.replace(/"([^"]*)"|'([^']*)'/g, (_, a, b) => { const v = a ?? b; return /^[\w./:@=+-]*$/.test(v) ? v : '""'; });
  return s;
}

failOpen('guard-git', () => {
  const p = readPayload(); const cmd = p.tool_input && p.tool_input.command;
  if (typeof cmd !== 'string') return;
  let cur; const onMain = () => (cur ??= branch()) === 'main';
  for (const seg of flatten(cmd).split(/&&|\|\||[;|\n]/)) {
    const m = seg.trim().match(/^(?:\w+=\S*\s+)*git\s+(.*)$/);
    if (!m) continue;
    const toks = m[1].split(/\s+/).filter(Boolean);
    // skip global options: -C <path>, -c k=v, --no-pager, etc.
    let i = 0;
    while (i < toks.length && toks[i].startsWith('-')) i += (toks[i] === '-C' || toks[i] === '-c') ? 2 : 1;
    const sub = toks[i]; const args = toks.slice(i + 1);
    if (args.includes('--no-verify')) deny(`git ${sub} --no-verify is not allowed: hooks and checks are the rules' enforcement (CONTRACT rule 12). Fix what the check reports.`);
    if (sub === 'commit' || sub === 'push') {
      if (onMain()) deny(`git ${sub} while on branch main. Never commit or push main (CLAUDE.md "Branches"): cut a feature/* branch from dev and PR into dev; dev -> main is a Tim-only PR.`);
    }
    if (sub === 'push' && args.some((a) => !a.startsWith('-') && /(^|:|\/)main$/.test(a))) {
      deny('git push targeting main (refspec "main" or "HEAD:main"). An agent never pushes to main; push your feature branch and open a PR into dev.');
    }
    if (sub === 'add' && args.some((a) => a === '.' || a === './' || a === '*' || a === '--all' || /^-[a-zA-Z]*A[a-zA-Z]*$/.test(a))) {
      deny('git add -A / --all / . stages everything. Repo rule 5: stage explicit paths, e.g. git add path/to/file.');
    }
  }
});
