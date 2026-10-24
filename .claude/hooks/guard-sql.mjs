// PreToolUse for safecast_ddl / safecast_execute / safecast_storage_put (any MCP server name; matched on suffix).
import fs from 'node:fs';
import path from 'node:path';
import { projectDir, readPayload, deny, failOpen, loadRegistry, registryTableSet, parseContract, bareTable, registryRowText } from './lib.mjs';

const ID = String.raw`((?:"[^"]+"|\w+)(?:\s*\.\s*(?:"[^"]+"|\w+))?)`;
const re = (src) => new RegExp(src, 'g');
// Destructive statement shapes: [verb, regex, group 1 is a comma list?]. Checked on lower-cased, comment-free SQL.
const DESTRUCTIVE = [
  ['DROP', re(String.raw`\bdrop\s+(?:table|materialized\s+view|view)\s+(?:if\s+exists\s+)?([^;]*)`), true],
  ['TRUNCATE', re(String.raw`\btruncate\s+(?:table\s+)?(?:only\s+)?([^;]*)`), true],
  ['ALTER', re(String.raw`\balter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?` + ID), false],
  ['DROP POLICY/TRIGGER', re(String.raw`\bdrop\s+(?:policy|trigger)\s+(?:if\s+exists\s+)?\S+\s+on\s+` + ID), false],
  ['DELETE', re(String.raw`\bdelete\s+from\s+(?:only\s+)?` + ID), false],
  ['UPDATE', re(String.raw`(?:^|;)\s*(?:with\s[^;]*?\)\s*)?update\s+(?:only\s+)?` + ID + String.raw`\s+(?:as\s+\w+\s+)?set\b`), false],
];
const CREATE = re(String.raw`\bcreate\s+(?:unlogged\s+)?table\s+(?:if\s+not\s+exists\s+)?` + ID + String.raw`(\s*(?:\([^)]*\))?\s*partition\s+of\s+` + ID + ')?');
const tableList = (s) => s.replace(/\b(cascade|restrict|restart|continue)\b.*$/, '').split(',').map((x) => x.trim().split(/\s+/)[0]).filter(Boolean);
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, (c) => '\\' + c);

failOpen('guard-sql', () => {
  const p = readPayload(); const ti = p.tool_input || {};
  const tool = String(p.tool_name || '');
  const reg = loadRegistry(); const allowed = registryTableSet(reg);
  const active = parseContract().filter((t) => t.status === 'in_progress');
  const regWhy = reg.found ? '' : ` (${reg.reason}; the allowlist is empty)`;

  if (/safecast_storage_put$/.test(tool)) {
    const target = ti.path ?? ti.key ?? ti.object_path ?? ti.name;
    if (!active.length) deny('safecast_storage_put with no in_progress task in CONTRACT.yaml. Check a task out first (rule 2).');
    if (typeof target !== 'string') return; // unknown field name: fail open
    if (!reg.bucket_prefixes.some((b) => target.startsWith(b.name.replace(/\*+$/, '')))) {
      deny(`Storage path "${target}" is not under any registry.bucket_prefixes of docs/data-registry.md${regWhy}.`);
    }
    return;
  }
  const sql = String(ti.sql ?? ti.query ?? ti.statement ?? '');
  if (!sql.trim()) return;
  if (!active.length) deny(`${tool.split('__').pop()} with no in_progress task in CONTRACT.yaml. Check a task out first (rule 2), then retry.`);
  const clean = sql.replace(/--[^\n]*/g, ' ').replace(/\/\*[\s\S]*?\*\//g, ' ').replace(/\s+/g, ' ').toLowerCase();

  for (const m of clean.matchAll(CREATE)) {
    const n = bareTable(m[1].replace(/\s+/g, ''));
    if (allowed.has(n) || (m[3] && allowed.has(bareTable(m[3].replace(/\s+/g, ''))))) continue;
    deny(`CREATE TABLE "${n}" is not in registry.tables of docs/data-registry.md${regWhy}. Register it first (CONTRACT rule 11).`);
  }
  // A table is owned if an in_progress task's owns list names it, or a migration file listed there names it.
  const ownedText = active.map((t) => {
    let s = t.owns.join('\n');
    for (const o of t.owns) if (/supabase\/migrations\/.+\.sql$/.test(o)) { try { s += '\n' + fs.readFileSync(path.join(projectDir(), o), 'utf8'); } catch { /* file absent */ } }
    return s.toLowerCase();
  });
  const isOwned = (n) => { const r = new RegExp(String.raw`(^|[^\w])(\w+\.)?` + esc(n) + String.raw`($|[^\w])`); return ownedText.some((s) => r.test(s)); };
  for (const [verb, rx, list] of DESTRUCTIVE) {
    for (const m of clean.matchAll(rx)) {
      for (const raw of (list ? tableList(m[1]) : [m[1]])) {
        const n = bareTable(raw.replace(/\s+/g, ''));
        if (!n || isOwned(n)) continue;
        const row = reg.tables.find((t) => bareTable(t.name) === n);
        const text = row ? (row.attrs.owner ? `owner: ${row.attrs.owner}${row.attrs.task ? ', task ' + row.attrs.task : ''}` : registryRowText(reg, n)) : '';
        const who = row ? `registry row: ${text || 'listed, owner not recorded'}` : 'not in the registry';
        deny(`${verb} on "${n}": the table is not owned by any in_progress CONTRACT task (${active.map((t) => t.id).join(', ')}); ${who}. Rule 11: never alter, drop, truncate, delete from or update a table outside your owns.`);
      }
    }
  }
});
