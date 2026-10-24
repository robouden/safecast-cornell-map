// build-insights-preview.mjs — T-010: assemble the HTML prototype with the
// real Measurement Insights tab, as part of the SPA's static bundle.
//
//   node scripts/build-insights-preview.mjs --tier dev|prod
//       -> dist/prototype/ : index.html (the prototype) + safecast-insights.js,
//          with the tier's API base (/safecast-dev-api or /safecast-api, as in
//          connect-target.yaml build:). Run AFTER `npm run build` (which
//          empties dist/); the SPA workflow then publishes dist/ as one static
//          bundle, so the page is served at /safecast-dev/prototype/ (dev) or
//          /safecast/prototype/ (prod), same origin as that tier's API.
//          Also serves the complete interface at dist/index.html (no redirect),
//          preserving the standalone React page and assets in dist/insights/.
//   node scripts/build-insights-preview.mjs --local
//       -> dist-preview-local/ : the same two files with API base
//          /safecast-api, for `vite preview --outDir dist-preview-local`,
//          whose proxy forwards to the local Plumber API. Never deployed.
//
// Run from app/. The API base is baked into the bundle and is never taken
// from the command line or the environment: it comes from the tier. The
// built bundle is scanned for localhost, Supabase hosts and keys, JWTs and
// signed-URL parameters before anything is written.
//
// Data: Safecast, CC0 1.0 — https://safecast.org
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { cpSync, copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { join, resolve } from 'node:path';

const PROTOTYPE = resolve('..', 'docs', 'suprita', '_demo', 'prototype-aizuwakamatsu-oct16.html');
const BUNDLE = 'safecast-insights.js';
const TIERS = { dev: '/safecast-dev-api', prod: '/safecast-api' };
const fail = (msg) => { console.error(`❌ ${msg}`); process.exit(1); };

const args = process.argv.slice(2);
const at = args.indexOf('--tier');
const tier = at >= 0 ? args[at + 1] : undefined;
const local = args.includes('--local');
if (!existsSync('vite.embed.config.js')) fail('run from app/ (vite.embed.config.js not found)');
if (local === Boolean(tier)) fail('usage: node scripts/build-insights-preview.mjs --tier dev|prod  |  --local');
if (tier && !TIERS[tier]) fail(`unknown tier "${tier}" (dev or prod)`);
const apiBase = local ? '/safecast-api' : TIERS[tier];
const outDir = resolve(local ? 'dist-preview-local' : join('dist', 'prototype'));
if (tier && !existsSync(join('dist', 'index.html'))) fail('dist/index.html not found: run `npm run build` first (it empties dist/)');

// Require a fresh SPA build so a repeated assembly never saves the full page
// as the standalone Insights page. Nothing has been overwritten at this point.
if (tier && !readFileSync(join('dist', 'index.html'), 'utf8').includes('id="root"')) {
  fail('dist/index.html is not the standalone SPA: run npm run build before assembling again');
}

// 1. The prototype must carry the T-010 hook.
const html = readFileSync(PROTOTYPE, 'utf8');
if (!html.includes(`<script src="./${BUNDLE}"></script>`) || !html.includes('window.SafecastInsights.mount(')) {
  fail(`${PROTOTYPE} does not load ./${BUNDLE} or mount it; the T-010 edits are missing`);
}

// 2. Build the embed with the tier's base. A set environment variable wins
// over app/.env* files in Vite.
console.log(`🔧 building ${BUNDLE} with VITE_API_BASE=${apiBase}`);
execFileSync(process.execPath, [resolve('node_modules', 'vite', 'bin', 'vite.js'), 'build', '-c', 'vite.embed.config.js', '--logLevel', 'warn'],
  { stdio: 'inherit', env: { ...process.env, VITE_API_BASE: apiBase } });
const js = readFileSync(join('dist-embed', BUNDLE), 'utf8');
// T-045: the MapLibre worker chunk(s) the bundle loads relative to itself (assets/).
const workerFiles = existsSync(join('dist-embed', 'assets')) ? readdirSync(join('dist-embed', 'assets')).filter((f) => f.endsWith('.js')) : [];
if (!workerFiles.length || !js.includes(`assets/${workerFiles[0]}`)) fail('the MapLibre worker (dist-embed/assets/*.js) was not emitted or the bundle does not reference it');

// 3. Scan the bundle.
const banned = [
  [/localhost|127\.0\.0\.1|0\.0\.0\.0/, 'a localhost address'],
  [/supabase\.co/, 'a Supabase host (the page must reach data only through the API)'],
  [/sb_(publishable|secret)_/, 'a Supabase key'],
  [/eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/, 'a JWT'],
  [/X-Amz-|[?&](token|sig|signature|apikey|api_key)=/i, 'a signed or tokened URL'],
];
// T-045: the historical map reads the PUBLIC, anonymous, CC0 tile bucket directly (modules/lib/tiles.js
// TILES_BASE). That one URL prefix is allowed through the Supabase-host scan; any other Supabase host,
// key, JWT or signed URL still fails.
const PUBLIC_TILES = 'https://xnbyvefosvgdnvuxmhir.supabase.co/storage/v1/object/public/safecast-tiles/tiles/h3/v1/';
const scanned = js.replaceAll(PUBLIC_TILES, '');
for (const [re, what] of banned) {
  if (re.test(scanned)) fail(`${BUNDLE} contains ${what}; nothing written`);
  for (const f of workerFiles) if (re.test(readFileSync(join('dist-embed', 'assets', f), 'utf8'))) fail(`assets/${f} contains ${what}; nothing written`);
}
if (!js.includes(`"${apiBase}"`)) fail(`${BUNDLE} does not contain the API base ${apiBase}`);

// 4. Assemble.
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });
copyFileSync(PROTOTYPE, join(outDir, 'index.html'));
copyFileSync(join('dist-embed', BUNDLE), join(outDir, BUNDLE));
cpSync(join('dist-embed', 'assets'), join(outDir, 'assets'), { recursive: true });
if (tier) {
  const standalone = resolve('dist', 'insights');
  rmSync(standalone, { recursive: true, force: true });
  mkdirSync(standalone, { recursive: true });
  copyFileSync(join('dist', 'index.html'), join(standalone, 'index.html'));
  // Vite emits ./assets/ URLs: keep those relative paths valid in insights/.
  cpSync(join('dist', 'assets'), join(standalone, 'assets'), { recursive: true });
  copyFileSync(join(outDir, 'index.html'), join('dist', 'index.html'));
  copyFileSync(join(outDir, BUNDLE), join('dist', BUNDLE));
  // dist/assets/ is the SPA's own folder; the worker file names carry a content hash, so they cannot collide.
  cpSync(join(outDir, 'assets'), join('dist', 'assets'), { recursive: true });
  console.log('✅ Complete interface at /; standalone Insights at insights/; prototype/ retained');
}
const md5 = (f) => createHash('md5').update(readFileSync(join(outDir, f))).digest('hex');
console.log(`✅ ${outDir}`);
for (const f of ['index.html', BUNDLE]) console.log(`   ${f}  ${readFileSync(join(outDir, f)).length.toLocaleString()} bytes  md5 ${md5(f)}`);
console.log(`   API base baked in: ${apiBase}${tier ? ` (tier ${tier})` : ' (local vite preview only)'}`);

// The prototype's own Stations tab (not part of T-010) falls back to a local
// API address; report it so a reviewer sees it, but it is not this bundle's.
const protoLocal = [...new Set(html.match(/http:\/\/127\.0\.0\.1:\d+/g) ?? [])];
if (protoLocal.length) console.log(`⚠️  index.html (the prototype's Stations tab, not this bundle) still names ${protoLocal.join(', ')} as its local-API fallback`);
