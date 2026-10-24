// PreToolUse (Write|Edit|MultiEdit): migration immutability, registry allowlist, one API framework.
import fs from 'node:fs';
import path from 'node:path';
import { projectDir, readPayload, deny, failOpen, loadRegistry, registryTableSet, bareTable } from './lib.mjs';

failOpen('guard-storage', () => {
  const p = readPayload(); const ti = p.tool_input || {};
  if (!ti.file_path) return;
  const abs = path.resolve(projectDir(), ti.file_path);
  const rel = path.relative(projectDir(), abs).split(path.sep).join('/');
  if (rel.startsWith('..')) return;
  const texts = [ti.content, ti.new_string, ...(Array.isArray(ti.edits) ? ti.edits.map((e) => e.new_string) : [])]
    .filter((s) => typeof s === 'string');
  const added = texts.join('\n');

  if (rel.startsWith('supabase/migrations/')) {
    if (fs.existsSync(abs)) deny(`${rel} already exists. Applied migrations are immutable; add a new migration file instead of editing this one.`);
    const reg = loadRegistry(); const allowed = registryTableSet(reg);
    const clean = added.replace(/--[^\n]*/g, '').replace(/\/\*[\s\S]*?\*\//g, '');
    const re = /\bcreate\s+(?:unlogged\s+)?table\s+(?:if\s+not\s+exists\s+)?((?:"[^"]+"|\w+)(?:\s*\.\s*(?:"[^"]+"|\w+))?)(\s*(?:\([^)]*\))?\s*partition\s+of\s+((?:"[^"]+"|\w+)(?:\s*\.\s*(?:"[^"]+"|\w+))?))?/gi;
    for (const m of clean.matchAll(re)) {
      const name = bareTable(m[1].replace(/\s+/g, ''));
      if (allowed.has(name)) continue;
      if (m[3] && allowed.has(bareTable(m[3].replace(/\s+/g, '')))) continue; // partition of a registered table
      const why = reg.found ? `table "${name}" is not in registry.tables of docs/data-registry.md`
        : `${reg.reason}, so the allowlist is empty and no table may be created`;
      deny(`${rel} would create ${why}. Add the table to docs/data-registry.md first (CONTRACT rule 11: create only what the registry lists).`);
    }
    return;
  }

  const base = path.posix.basename(rel);
  if ((base === 'requirements.txt' || base === 'package.json') && !rel.startsWith('aggregator/') && !rel.includes('/aggregator/')) {
    const bad = base === 'package.json' ? added.match(/"(fastapi|flask|express)"\s*:/i) : added.match(/^\s*(fastapi|flask|express)\b/im);
    if (bad) deny(`${rel} adds "${bad[1].toLowerCase()}". Glossary rule: API = R Plumber (use not: FastAPI, Express, a serverless function). Only aggregator/ may carry its own Python dependencies.`);
  }
});
