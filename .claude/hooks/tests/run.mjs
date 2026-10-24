// node .claude/hooks/tests/run.mjs  -> prints ALL PASS or the failing case. Pipes JSON into each hook.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const hooks = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const fx = fs.mkdtempSync(path.join(os.tmpdir(), 'safecast-hooks-'));
const w = (f, s) => { fs.mkdirSync(path.dirname(path.join(fx, f)), { recursive: true }); fs.writeFileSync(path.join(fx, f), s); };
w('supabase/migrations/20260101_existing.sql', 'create table public.map_observations (id int);\n');
w('docs/data-registry.md', 'text\n\n```yaml\nregistry:\n  tables:\n    - name: public.map_observations\n      owner: Kelan\n      task: T-013\n    - name: public.devices\n      owner: Tim\n    - public.ingest_runs\n  bucket_prefixes:\n    - name: safecast/archive/v1/\n  routes: []\n  connect_items: []\n```\n');
w('CONTRACT.yaml', [
  'tasks:',
  '  - id: T-001', '    title: done one', '    status: done', '    owns: [public.old_thing]',
  '  - id: T-025', '    title: devices', '    status: in_progress',
  '    owns: ["supabase/migrations/20261023000000_devices.sql", "docs/x.md   # c"]',
  '  - id: T-026', '    title: block list', '    status: in_progress', '    owns:', '      - public.ingest_runs',
  '    definition_of_done: >', '      status: done', ''].join('\n'));
w('supabase/migrations/20261023000000_devices.sql', 'create table public.devices (id int);\n');
w('app/package.json', '{}\n');

const env = (o = {}) => ({ ...process.env, CLAUDE_PROJECT_DIR: fx, HOOK_BRANCH: 'feature/x', REGISTRY_PATH: path.join(fx, 'docs/data-registry.md'), ...o });
const node = (hook, input, e) => spawnSync('node', [path.join(hooks, hook)], { input, env: env(e), encoding: 'utf8' });
const run = (hook, payload, e) => {
  const r = node(hook, typeof payload === 'string' ? payload : JSON.stringify(payload), e);
  let d = ''; try { d = JSON.parse(r.stdout).hookSpecificOutput?.permissionDecision || ''; } catch { /* no JSON = allow */ }
  return { deny: d === 'deny', out: r.stdout, err: r.stderr, code: r.status };
};
const wr = (file_path, content) => ({ tool_name: 'Write', tool_input: { file_path, content } });
const sql = (tool, q) => ({ tool_name: `mcp__research-mcp__${tool}`, tool_input: { sql: q } });
const bash = (command) => ({ tool_name: 'Bash', tool_input: { command } });
const S = 'guard-storage.mjs'; const Q = 'guard-sql.mjs'; const G = 'guard-git.mjs';

// [name, hook, payload, expectDeny, extraEnv, reasonMustMatch]
const cases = [
  ['existing migration edit denied', S, { tool_name: 'Edit', tool_input: { file_path: path.join(fx, 'supabase/migrations/20260101_existing.sql'), old_string: 'a', new_string: 'b' } }, true, null, /immutable/],
  ['new migration: unregistered public.foo_unregistered denied, names registry', S, wr('supabase/migrations/20270101_foo.sql', 'create table public.foo_unregistered (id int);'), true, null, /foo_unregistered[\s\S]*data-registry\.md/],
  ['new migration: registry table allowed', S, wr('supabase/migrations/20270101_dev.sql', 'create table if not exists public.devices (id int);'), false],
  ['new migration: create inside a comment ignored', S, wr('supabase/migrations/20270101_c.sql', '-- create table public.zzz (x int)\nalter table public.devices add column y int;'), false],
  ['missing registry denies any create and says so', S, wr('supabase/migrations/20270101_e.sql', 'create table public.devices (id int);'), true, { REGISTRY_PATH: path.join(fx, 'nope.md') }, /missing/],
  ['fastapi in app/package.json denied (Plumber rule)', S, wr('app/package.json', '{"dependencies":{"fastapi":"1"}}'), true, null, /R Plumber/],
  ['flask in api/requirements.txt denied', S, wr('api/requirements.txt', 'pandas\nFlask==3\n'), true],
  ['fastapi in aggregator/requirements.txt allowed', S, wr('aggregator/requirements.txt', 'fastapi\n'), false],
  ['plain Write to app/src allowed', S, wr('app/src/x.jsx', 'export default 1'), false],
  ['DROP TABLE public.map_observations via safecast_ddl denied, names owner', Q, sql('safecast_ddl', 'DROP TABLE public.map_observations;'), true, null, /Kelan/],
  ['DELETE FROM unowned table via execute denied', Q, sql('safecast_execute', 'delete from public.map_observations where id = 1'), true],
  ['multi-table TRUNCATE with one unowned denied', Q, sql('safecast_execute', 'truncate public.devices, public.map_observations'), true],
  ['UPDATE unowned table denied', Q, sql('safecast_execute', 'update public.map_observations set id = 2'), true],
  ['ALTER table named in owned migration allowed', Q, sql('safecast_ddl', 'alter table public.devices enable row level security;'), false],
  ['DROP of table owned via block-list owns allowed', Q, sql('safecast_ddl', 'drop table public.ingest_runs;'), false],
  ['CREATE TABLE unregistered via ddl denied', Q, sql('safecast_ddl', 'create table public.foo_unregistered (id int)'), true, null, /foo_unregistered/],
  ['builder-server tool name matched by suffix', Q, { tool_name: 'mcp__research-mcp-builder__safecast_ddl', tool_input: { sql: 'drop table public.map_observations' } }, true],
  ['INSERT into registered table allowed', Q, sql('safecast_execute', 'insert into public.devices values (1)'), false],
  ['storage_put outside registry prefixes denied', Q, { tool_name: 'mcp__research-mcp__safecast_storage_put', tool_input: { path: 'random/x.bin' } }, true],
  ['storage_put under registry prefix allowed', Q, { tool_name: 'mcp__research-mcp__safecast_storage_put', tool_input: { path: 'safecast/archive/v1/a.parquet' } }, false],
  ['git add -A denied', G, bash('git add -A'), true],
  ['git add . denied (after cd &&)', G, bash('cd x && git add .'), true],
  ['git add --all denied', G, bash('git add --all'), true],
  ['git add explicit path allowed', G, bash('git add .claude/hooks/lib.mjs'), false],
  ['git commit on feature branch allowed', G, bash('git commit -m "T-021: hooks, not git add -A"'), false],
  ['git commit on main denied', G, bash('git commit -m x'), true, { HOOK_BRANCH: 'main' }],
  ['git push on main denied', G, bash('git push'), true, { HOOK_BRANCH: 'main' }],
  ['--no-verify denied', G, bash('git commit --no-verify -m x'), true],
  ['git push origin HEAD:main denied', G, bash('git push origin HEAD:main'), true],
  ['git push origin main denied', G, bash('git push origin main'), true],
  ['git push feature branch allowed', G, bash('git push -u origin feature/x'), false],
  ['heredoc commit message mentioning git add -A allowed', G, bash("git commit -m \"$(cat <<'EOF'\nnever git add -A\nEOF\n)\""), false],
  ['non-git command allowed', G, bash('ls -la'), false],
  ['malformed payload fails open', G, '{{{', false],
];

let fail = 0;
for (const [name, hook, payload, wantDeny, e, re] of cases) {
  const got = run(hook, payload, e || {});
  const okReason = !re || re.test(got.out);
  if (got.deny !== wantDeny || got.code !== 0 || !okReason) {
    fail++;
    console.log(`FAIL: ${name} (wanted ${wantDeny ? 'deny' : 'allow'}, got ${got.deny ? 'deny' : 'allow'}, exit ${got.code}${okReason ? '' : ', reason did not match ' + re})\n  ${got.out.trim().slice(0, 300)}${got.err ? '\n  stderr: ' + got.err.slice(0, 200) : ''}`);
  }
}
// No in_progress task at all: ddl/execute must be denied.
w('CONTRACT.yaml', 'tasks:\n  - id: T-001\n    title: x\n    status: todo\n    owns: []\n');
const none = run(Q, sql('safecast_execute', 'insert into public.devices values (1)'), {});
if (!none.deny) { fail++; console.log('FAIL: execute with no in_progress task should be denied'); }
// SessionStart and Stop: exit 0 and print the expected sections.
w('CONTRACT.yaml', 'tasks:\n  - id: T-025\n    title: devices\n    status: in_progress\n    owns: []\n  - id: T-026\n    title: other\n    status: pending_review\n    owns: []\n');
const ss = node('session-start.mjs', '{}', { HOOK_BRANCH: 'main' });
if (ss.status !== 0 || !/ON BRANCH main/.test(ss.stdout) || !/in_progress: T-025/.test(ss.stdout) || !/pending_review: T-026/.test(ss.stdout) || !/3 tables/.test(ss.stdout)) { fail++; console.log('FAIL: session-start output\n' + ss.stdout + ss.stderr); }
const sp = node('stop-checklist.mjs', '{}', {});
if (sp.status !== 0 || !/12\. Did I finish/.test(sp.stdout) || !/CONTRACT\.yaml/.test(sp.stdout)) { fail++; console.log('FAIL: stop-checklist output\n' + sp.stdout + sp.stderr); }

fs.rmSync(fx, { recursive: true, force: true });
const total = cases.length + 3;
console.log(fail ? `${fail} FAILED of ${total}` : `ALL PASS (${total} cases)`);
process.exit(fail ? 1 : 0);
