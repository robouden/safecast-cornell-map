// Shared helpers for the Safecast hooks. node:fs / node:child_process / node:path only.
// Rule: fail OPEN on our own errors (warn, allow); fail CLOSED on a rule violation.
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

export const projectDir = () => path.resolve(process.env.CLAUDE_PROJECT_DIR || process.cwd());

export function readPayload() {
  try { return JSON.parse(fs.readFileSync(0, 'utf8') || '{}'); } catch { return {}; }
}

export function deny(reason) {
  process.stdout.write(JSON.stringify({ hookSpecificOutput: {
    hookEventName: 'PreToolUse', permissionDecision: 'deny',
    permissionDecisionReason: `[safecast hook] ${reason} (A hook denial is a finding: report it, do not route around it.)` } }) + '\n');
  process.exit(0);
}

// Wrap a hook body: any thrown error becomes a warning on stderr and the call is allowed.
export function failOpen(name, fn) {
  try { fn(); } catch (e) { process.stderr.write(`[safecast hook ${name}] internal error, allowing: ${e.message}\n`); }
  process.exit(0);
}

export function branch() {
  if (process.env.HOOK_BRANCH) return process.env.HOOK_BRANCH; // test override
  return execFileSync('git', ['branch', '--show-current'], { cwd: projectDir(), encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
}

const unq = (s) => s.trim().replace(/^["']|["']$/g, '').trim();
export const bareTable = (n) => unq(n).replace(/"/g, '').split('.').pop().toLowerCase();

// Split "a, 'b, c', d" (optionally wrapped in [ ]) into items, honoring quotes.
export function splitInline(s) {
  const out = []; const re = /"([^"]*)"|'([^']*)'|([^,\s][^,]*)/g; let m;
  while ((m = re.exec(s))) out.push((m[1] ?? m[2] ?? m[3]).trim());
  return out;
}

// ---- docs/data-registry.md --------------------------------------------------
// Reads the LAST ```yaml fence containing a top-level `registry:` key. Under it, lists
// tables / bucket_prefixes / routes / connect_items, each item either `- name` or a map
// (`- name: x` then `key: value` lines, kept in .attrs). Returns {found, reason, tables:[{name,attrs}], ...}.
export function loadRegistry() {
  const file = process.env.REGISTRY_PATH || path.join(projectDir(), 'docs', 'data-registry.md');
  const empty = { found: false, file, tables: [], bucket_prefixes: [], routes: [], connect_items: [] };
  let text;
  try { text = fs.readFileSync(file, 'utf8'); } catch { return { ...empty, reason: 'docs/data-registry.md is missing' }; }
  const fences = [...text.matchAll(/```ya?ml\r?\n([\s\S]*?)```/g)].map((m) => m[1]).filter((b) => /^registry:/m.test(b));
  if (!fences.length) return { ...empty, reason: 'docs/data-registry.md has no ```yaml block with a top-level `registry:` key' };
  const reg = { ...empty, found: true };
  let list = null; let item = null;
  for (const raw of fences[fences.length - 1].split(/\r?\n/)) {
    const line = raw.replace(/\s+#.*$/, '');
    if (!line.trim()) continue;
    const key = line.match(/^\s{1,4}(tables|bucket_prefixes|routes|connect_items):\s*(.*)$/);
    if (key) { list = key[1]; item = null; if (key[2].trim().startsWith('[')) splitInline(key[2].replace(/^\s*\[|\]\s*$/g, '')).forEach((n) => reg[list].push({ name: n, attrs: {} })); continue; }
    if (!list) continue;
    const dash = line.match(/^\s*-\s+(.*)$/);
    if (dash) {
      const kv = dash[1].match(/^([A-Za-z_]+):\s*(.*)$/);
      item = { name: unq(kv ? kv[2] : dash[1]), attrs: {} };
      if (kv) item.attrs[kv[1]] = unq(kv[2]);
      reg[list].push(item); continue;
    }
    const kv = line.match(/^\s+([A-Za-z_]+):\s*(.*)$/);
    if (kv && item) { if (kv[1] === 'name' && !item.name) item.name = unq(kv[2]); item.attrs[kv[1]] = unq(kv[2]); }
  }
  return reg;
}
export const registryTableSet = (reg) => new Set(reg.tables.map((t) => bareTable(t.name)));

// ---- CONTRACT.yaml ----------------------------------------------------------
// Line parser, no YAML library. Reads task blocks that start `  - id: T-nnn` and, at EXACTLY
// 4-space indent, the keys title / status / owner and `owns:` (inline `[a, "b # c"]` or a
// block list of `      - x`). Limits: no multi-line flow lists, no anchors, a `]` inside an
// inline-list comment would confuse it, 4-space indent is assumed (as the file uses).
export function parseContract() {
  const text = fs.readFileSync(path.join(projectDir(), 'CONTRACT.yaml'), 'utf8');
  const tasks = []; let t = null; let inOwns = false;
  for (const line of text.split(/\r?\n/)) {
    const id = line.match(/^\s{2}-\s+id:\s*"?([^"\s#]+)/);
    if (id) { t = { id: id[1], title: '', status: '', owner: '', owns: [] }; tasks.push(t); inOwns = false; continue; }
    if (!t) continue;
    const k = line.match(/^ {4}(title|status|owner|owns):\s*(.*)$/);
    if (k) {
      inOwns = false; const v = k[2];
      if (k[1] === 'owns') {
        const a = v.indexOf('['); const b = v.lastIndexOf(']');
        if (a >= 0 && b > a) t.owns = splitInline(v.slice(a + 1, b)).map((s) => s.replace(/\s+#.*$/, '').trim());
        else if (!v.trim() || v.trim().startsWith('#')) inOwns = true;
      } else t[k[1]] = unq(v.replace(/\s+#.*$/, ''));
      continue;
    }
    if (inOwns) { const li = line.match(/^\s{5,}-\s+(.*)$/); if (li) t.owns.push(unq(li[1]).replace(/\s+#.*$/, '').trim()); else if (/^ {4}\S/.test(line)) inOwns = false; }
  }
  return tasks;
}

// First markdown-table row of the registry file that names this table (for the denial message), or ''.
export function registryRowText(reg, name) {
  try {
    const esc = name.replace(/[.*+?^${}()|[\]\\]/g, (c) => '\\' + c);
    const rx = new RegExp(String.raw`(^|[^\w])` + esc + String.raw`([^\w]|$)`, 'i');
    const row = fs.readFileSync(reg.file, 'utf8').split(/\r?\n/).find((l) => l.trim().startsWith('|') && rx.test(l));
    return row ? row.replace(/\s+/g, ' ').slice(0, 220) : '';
  } catch { return ''; }
}
