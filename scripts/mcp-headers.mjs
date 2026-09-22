#!/usr/bin/env node
// Claude Code `headersHelper` for the research-mcp broker.
//
// Usage (from .mcp.json):  node scripts/mcp-headers.mjs reader|builder|tim
//
//   reader   Authorization "Key " + CONNECT_API_KEY,      X-Broker-Key = RESEARCH_MCP_READER_TOKEN
//   builder  Authorization "Key " + CONNECT_API_KEY,      X-Broker-Key = RESEARCH_MCP_BUILDER_TOKEN
//   tim      Authorization "Key " + POSIT_CONNECT_API_KEY, X-Broker-Key = BROKER_TOKEN
//            (the variable names Tim's own tracked posit-connect entries use)
//
// Why this exists: Claude Code expands ${VAR} in .mcp.json ONLY from the process
// environment. It never reads .env, so "Key ${CONNECT_API_KEY}" reached Connect
// literally and came back 401 "Invalid API key". This helper reads .env at the
// repo root itself (real environment variables win) and prints the two headers
// as JSON on stdout. It never prints a value anywhere else.
//
// Zero dependencies; works on Windows, macOS and Linux.

import { readFileSync, existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const MODES = {
  reader: { key: "CONNECT_API_KEY", token: "RESEARCH_MCP_READER_TOKEN" },
  builder: { key: "CONNECT_API_KEY", token: "RESEARCH_MCP_BUILDER_TOKEN" },
  tim: { key: "POSIT_CONNECT_API_KEY", token: "BROKER_TOKEN" },
};

function fail(message) {
  process.stderr.write(`mcp-headers: ${message}\n`);
  process.exit(1);
}

function findRepoRoot(start) {
  let dir = resolve(start);
  for (;;) {
    if (existsSync(join(dir, ".mcp.json")) || existsSync(join(dir, ".git"))) return dir;
    const parent = dirname(dir);
    if (parent === dir) return null;
    dir = parent;
  }
}

function parseDotenv(text) {
  const out = {};
  const clean = text.replace(/^﻿/, "");
  for (const raw of clean.split(/\r?\n/)) {
    let line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    if (line.startsWith("export ")) line = line.slice(7).trim();
    const eq = line.indexOf("=");
    if (eq <= 0) continue;
    const key = line.slice(0, eq).trim();
    let value = line.slice(eq + 1).trim();
    if (
      value.length >= 2 &&
      ((value.startsWith('"') && value.endsWith('"')) ||
        (value.startsWith("'") && value.endsWith("'")))
    ) {
      value = value.slice(1, -1);
    }
    out[key] = value;
  }
  return out;
}

const role = (process.argv[2] || "").toLowerCase();
if (!Object.hasOwn(MODES, role)) fail("usage: node scripts/mcp-headers.mjs reader|builder|tim");

const scriptDir = dirname(fileURLToPath(import.meta.url));
const root = findRepoRoot(scriptDir) || findRepoRoot(process.cwd());

let fileVars = {};
if (root && existsSync(join(root, ".env"))) {
  try {
    fileVars = parseDotenv(readFileSync(join(root, ".env"), "utf8"));
  } catch {
    fail(`could not read .env at the repo root`);
  }
}

function lookup(name) {
  const fromEnv = process.env[name];
  if (fromEnv && fromEnv.trim()) return fromEnv.trim();
  const fromFile = fileVars[name];
  if (fromFile && fromFile.trim()) return fromFile.trim();
  fail(`${name} is not set in .env or the environment` +
    (root ? "" : " (no repo root found: no .mcp.json or .git above the script)"));
}

const connectKey = lookup(MODES[role].key);
const brokerToken = lookup(MODES[role].token);

process.stdout.write(
  JSON.stringify({ Authorization: `Key ${connectKey}`, "X-Broker-Key": brokerToken }) + "\n",
);
