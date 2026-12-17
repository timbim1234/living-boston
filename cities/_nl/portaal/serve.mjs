// Het stedenmenu: één adres voor alle Nederlandse steden. `npm run steden` start per stad uit steden.json een eigen
// server en Vite (op poorten die je niet ziet) en zet er een poort voor met het menu op /steden. Kies je een stad, dan
// onthoudt een cookie die keuze en gaat al het verkeer van dat tabblad naar die stad; de knop "Alle steden" in de
// bovenbalk brengt je terug. De engine blijft zo één stad per server, en hoeft niet te weten dat er meer zijn.
//
//   npm run steden                  # http://localhost:5170
//   STEDEN_PORT=8080 npm run steden
import { createServer, request } from 'node:http';
import { connect } from 'node:net';
import { spawn } from 'node:child_process';
import { readFileSync, existsSync } from 'node:fs';
import { join, resolve, extname } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url)), repo = resolve(here, '../../..'), nl = resolve(here, '..');
const PORT = +(process.env.STEDEN_PORT ?? 5170), COOKIE = 'lb_stad';
const list = JSON.parse(readFileSync(join(here, 'steden.json'), 'utf8')).steden;
const steden = list.map((s, i) => {
  const c = JSON.parse(readFileSync(join(repo, 'cities', s.id, 'city.json'), 'utf8'));
  const boot = join(repo, 'cities', s.id, 'boot.svg');
  return { ...s, city: c, web: 5180 + i, api: 8800 + i, boot: existsSync(boot) ? readFileSync(boot, 'utf8') : '' };
});
const byId = new Map(steden.map((s) => [s.id, s]));

// ---- per stad een server en een Vite, met hun eigen poorten, tegels en geschiedenis
const kids = [];
const run = (name, args, env) => {
  const p = spawn(process.execPath, args, { cwd: repo, env: { ...process.env, ...env }, stdio: ['ignore', 'pipe', 'pipe'] });
  const tag = (d) => String(d).split(/\r?\n/).filter(Boolean).forEach((l) => console.log(`[${name}] ${l}`));
  p.stdout.on('data', tag); p.stderr.on('data', tag); p.on('exit', (code) => console.log(`[${name}] gestopt (${code})`));
  kids.push(p);
};
// pas als het menu zijn poort heeft (zie onderaan): draait het al, dan start er niets dubbel
const begin = () => { for (const s of steden) {
  const env = { CITY: s.id, PORT: String(s.api), WEB_PORT: String(s.web), ...(s.tiles ? { TILES_DIR: s.tiles } : {}), ...(s.data ? { DATA_DIR: s.data } : {}) };
  run(`${s.id}:server`, [join(repo, 'node_modules/tsx/dist/cli.mjs'), 'watch', '--clear-screen=false', 'server/src/main.ts'], env);
  run(`${s.id}:web`, [join(repo, 'node_modules/vite/bin/vite.js'), '--config', 'web/vite.config.ts'], env);
} };
const stop = () => { for (const k of kids) k.kill(); process.exit(0); };
process.on('SIGINT', stop); process.on('SIGTERM', stop);

// ---- het menu
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const ASSETS = {
  'portaal.css': join(here, 'portaal.css'), 'logo.svg': join(nl, 'theme/citymaker-logo.svg'), 'citylabs.svg': join(nl, 'theme/icons/citylabs.svg'),
  'pijl-rechts.svg': join(nl, 'theme/icons/pijl-rechts.svg'), 'roboto.woff2': join(nl, 'theme/roboto-latin-wght.woff2'),
};
const MIME = { '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };
const menu = (chosen) => `<!DOCTYPE html>
<html lang="nl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Living · CityMaker Citylabs</title><link rel="stylesheet" href="/steden/portaal.css"></head>
<body>
<header class="topbar">
  <a class="logo" href="/steden" aria-label="CityMaker"><img src="/steden/logo.svg" alt="CITYMAKER" width="124" height="20"></a>
  <nav class="tabs"><a class="tab on" href="/steden"><img src="/steden/citylabs.svg" alt="" width="32" height="32">Living</a></nav>
</header>
<main class="canvas">
  <p class="hint"><span><img src="/steden/pijl-rechts.svg" alt=""></span>Kies een stad of regio. Elke kaart is een levend 3D-model op de echte gegevens van nu.</p>
  <section class="grid">
${steden.map((s) => `    <a class="card-link" href="/steden/${encodeURIComponent(s.id)}"${s.id === chosen ? ' aria-current="true"' : ''}>
      <div class="card">
        <span class="badge">${esc(s.status ?? 'beta')}</span>
        <div class="art" aria-hidden="true">${s.boot}</div>
        <h2>${esc(s.city.name)}</h2>
        <p>${esc(s.city.region)}</p>
      </div>
    </a>`).join('\n')}
  </section>
</main>
</body></html>`;
const waiting = (s) => `<!DOCTYPE html><html lang="nl"><head><meta charset="utf-8"><meta http-equiv="refresh" content="2">
<title>${esc(s.city.title)}</title><link rel="stylesheet" href="/steden/portaal.css"></head>
<body><main class="canvas"><p class="hint">${esc(s.city.title)} wordt gestart…</p></main></body></html>`;

// ---- de poort
const chosen = (req) => { const m = (req.headers.cookie ?? '').match(/(?:^|;\s*)lb_stad=([^;]+)/); const id = m && decodeURIComponent(m[1]); return id && byId.has(id) ? byId.get(id) : null; };
const gate = createServer((req, res) => {
  const url = new URL(req.url ?? '/', 'http://x'), path = url.pathname;
  if (path === '/steden' || path === '/steden/') {
    res.writeHead(200, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' }).end(menu(chosen(req)?.id)); return;
  }
  if (path.startsWith('/steden/')) {
    const name = decodeURIComponent(path.slice(8));
    if (ASSETS[name]) { res.writeHead(200, { 'content-type': MIME[extname(name)], 'cache-control': 'no-cache' }).end(readFileSync(ASSETS[name])); return; }
    if (byId.has(name)) { res.writeHead(302, { 'set-cookie': `${COOKIE}=${encodeURIComponent(name)}; Path=/; SameSite=Lax`, location: '/', 'cache-control': 'no-store' }).end(); return; }
    res.writeHead(404, { 'content-type': 'text/plain' }).end('niet gevonden'); return;
  }
  const s = chosen(req);
  if (!s) { res.writeHead(302, { location: '/steden', 'cache-control': 'no-store' }).end(); return; }
  // naar de Vite van de gekozen stad; die stuurt /api zelf door naar de server van die stad. Alles hangt aan de cookie,
  // dus de browser mag niets bewaren dat bij een andere stad hoort.
  // wie er echt vraagt gaat mee: wat alleen deze computer mag (de gevelborden opslaan) blijft zo ook achter de poort van hem
  const up = request({ host: '127.0.0.1', port: s.web, method: req.method, path: req.url, headers: { ...req.headers, 'x-forwarded-for': req.socket.remoteAddress ?? '' } }, (r) => {
    const h = { ...r.headers, 'cache-control': 'no-cache', vary: 'Cookie' }; delete h.expires;
    res.writeHead(r.statusCode ?? 502, h); r.pipe(res);
  });
  up.on('error', () => { if (!res.headersSent) res.writeHead(503, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' }); res.end(req.headers.accept?.includes('text/html') ? waiting(s) : ''); });
  req.pipe(up);
});
// websockets (Vite's herladen, live gegevens) gaan dezelfde weg
gate.on('upgrade', (req, sock, head) => {
  const s = chosen(req); if (!s) { sock.destroy(); return; }
  const up = connect(s.web, '127.0.0.1', () => {
    up.write(`${req.method} ${req.url} HTTP/1.1\r\n` + Object.entries(req.headers).map(([k, v]) => `${k}: ${v}`).join('\r\n') + '\r\n\r\n');
    if (head?.length) up.write(head); up.pipe(sock); sock.pipe(up);
  });
  up.on('error', () => sock.destroy()); sock.on('error', () => up.destroy());
});
gate.on('error', (e) => {
  if (e.code !== 'EADDRINUSE') throw e;
  console.log(`Poort ${PORT} is al in gebruik: de steden draaien waarschijnlijk al, open http://localhost:${PORT}/steden. Of stop wat daar draait en start opnieuw.`);
  process.exit(1);
});
gate.listen(PORT, () => { console.log(`Stedenmenu op http://localhost:${PORT}/steden (${steden.map((s) => s.id).join(', ')})`); begin(); });
