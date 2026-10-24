// SessionStart: orient the agent. Output on stdout is added to the session context. Never blocks.
import fs from 'node:fs';
import path from 'node:path';
import { projectDir, failOpen, branch, loadRegistry, parseContract } from './lib.mjs';

failOpen('session-start', () => {
  const out = ['== Safecast session start =='];
  let b = '(unknown)'; try { b = branch() || '(detached HEAD)'; } catch { /* not a git repo */ }
  out.push(b === 'main' ? '!!! ON BRANCH main !!! Do not commit or push here. Cut feature/* from dev (CLAUDE.md "Branches").' : `Branch: ${b}`);
  try {
    const tasks = parseContract();
    for (const st of ['in_progress', 'pending_review']) {
      const ts = tasks.filter((t) => t.status === st);
      out.push(`CONTRACT ${st}: ${ts.length ? ts.map((t) => `${t.id} (${t.title.slice(0, 70)})`).join('; ') : 'none'}`);
    }
  } catch (e) { out.push(`CONTRACT.yaml unreadable: ${e.message}`); }
  const r = loadRegistry();
  out.push(r.found ? `Registry (docs/data-registry.md): ${r.tables.length} tables, ${r.bucket_prefixes.length} bucket prefixes, ${r.routes.length} routes, ${r.connect_items.length} connect items. Create nothing that is not listed there.`
    : `Registry: ${r.reason}. Until it exists the table allowlist is EMPTY and creating any table is denied.`);
  try {
    const dir = path.join(projectDir(), 'docs');
    const hs = fs.readdirSync(dir).filter((f) => /^HANDOFF-.*\.md$/.test(f)).sort();
    out.push(hs.length ? `Newest handoff: docs/${hs[hs.length - 1]} (read it first)` : 'No docs/HANDOFF-*.md found.');
  } catch { out.push('No docs/HANDOFF-*.md found.'); }
  out.push('First call: broker_whoami. Hooks in .claude/hooks/ enforce CONTRACT rules 10-12; a denial is a finding, not an obstacle.');
  process.stdout.write(out.join('\n') + '\n');
});
