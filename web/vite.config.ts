import { defineConfig, type Plugin } from 'vite';
import { cpSync, createReadStream, existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import type { IncomingMessage, ServerResponse } from 'node:http';
import { join, normalize, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { CITY, ENGINE } from '../shared/city.ts';
const root = fileURLToPath(new URL('.', import.meta.url)), repo = join(root, '..');
const cityDir = join(repo, 'cities', CITY.id), cityStatic = join(cityDir, 'static'), theme = join(cityDir, 'theme.css'), words = join(cityDir, 'locale.ts'), out = join(root, '../dist');
const tiles = join(process.env.TILES_DIR ? resolve(repo, process.env.TILES_DIR) : join(root, 'public'), 'city');
const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!);
// a plain horizon for a city that has not drawn its own skyline for the loading screen
const BOOT = '<svg viewBox="0 0 560 150" aria-hidden="true"><path class="ghost" pathLength="1" d="M0 128H560"/><path class="ink" pathLength="1" d="M0 128H560"/><path class="sea" d="M40 138q14-5 28 0t28 0M150 141q14-5 28 0t28 0 28 0M300 138q14-5 28 0t28 0M420 141q14-5 28 0t28 0 28 0"/></svg>';
const MIME: Record<string, string> = { '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.mp4': 'video/mp4', '.json': 'application/json', '.ico': 'image/x-icon', '.txt': 'text/plain' };

/** The city in use (CITY, boston when unset): its facts inlined for the browser, its words in the page, its own static files served and shipped. */
const city: Plugin = {
  name: 'city',
  config: () => ({ define: { __CITY__: JSON.stringify(CITY) } }),
  // the city's own look: cities/<id>/theme.css, loaded after the engine's stylesheet, or nothing
  // and its own words: cities/<id>/locale.ts, a Locale (web/src/ui/i18n.ts) that puts the interface in another language, or English
  resolveId: (id) => (id === 'virtual:city-theme' ? (existsSync(theme) ? theme : '\0city-theme.css') : id === 'virtual:city-locale' ? (existsSync(words) ? words : '\0city-locale.ts') : null),
  load: (id) => (id === '\0city-theme.css' ? '' : id === '\0city-locale.ts' ? 'export default null;' : null),
  transformIndexHtml(html) {
    const boot = existsSync(join(cityDir, 'boot.svg')) ? readFileSync(join(cityDir, 'boot.svg'), 'utf8').trim() : BOOT;
    // what search engines and link previews read: the site and who made it, as schema.org data (%PUBLIC_URL% is filled in by the server)
    const ld = JSON.stringify({ '@context': 'https://schema.org', '@type': 'WebSite', name: CITY.title, description: CITY.description, url: '%PUBLIC_URL%/', ...(CITY.by ? { author: { '@type': 'Person', name: CITY.by.name, ...(CITY.by.url ? { url: CITY.by.url } : {}) } } : {}), ...(CITY.credit !== false ? { isPartOf: { '@type': 'WebSite', name: ENGINE.world[0], url: ENGINE.world[1] } } : {}) }).replace(/</g, '\\u003c');
    // the same credit About gives, for a reader without scripts
    const link = (t: string, u?: string) => (u ? `<a href="${esc(u)}">${esc(t)}</a>` : esc(t)), on = CITY.credit !== false;
    const by = [CITY.by ? `By ${link(CITY.by.name, CITY.by.url)}.` : '', on && CITY.repo !== ENGINE.repo ? `Built on ${link(ENGINE.title, ENGINE.repo)}.` : '', on ? `Part of ${link(...ENGINE.world)}.` : ''].filter(Boolean).join(' ');
    return html.replaceAll('%CITY_TITLE%', esc(CITY.title)).replaceAll('%CITY_NAME%', esc(CITY.name)).replaceAll('%CITY_REGION%', esc(CITY.region)).replaceAll('%CITY_DESC%', esc(CITY.description)).replaceAll('%CITY_PICTURE%', esc(CITY.text?.picture ?? CITY.title)).replaceAll('%CITY_LD%', () => ld).replaceAll('%CITY_BY%', () => (by ? `<p>${by}</p>` : '')).replaceAll('%CITY_BOOT%', boot);
  },
  configureServer(s) {
    // the city file is inlined above, so a change to it restarts this server (and not the data server, which reads it once)
    const file = join(cityDir, 'city.json'); s.watcher.add(file); s.watcher.on('change', (f) => { if (normalize(f) === normalize(file)) void s.restart(); });
    // the facade signs tool (web/src/live/signs.ts): the pictures there are, a new one, and the list saved into the city
    // file. Only from this computer, asked by the tool itself: through the gateway (cities/_nl/portaal) the visitor's
    // own address comes along, and a page elsewhere cannot send the x-lb-edit header without being let in.
    const gevels = join(cityStatic, 'gevels'), PIC = /\.(svg|png|jpe?g|webp)$/i;
    const mine = (req: IncomingMessage) => req.headers['x-lb-edit'] === '1' && [req.socket.remoteAddress, req.headers['x-forwarded-for']].filter(Boolean).every((a) => /^(::1|127\.|::ffff:127\.)/.test(String(a).split(',')[0].trim()));
    const no = (res: ServerResponse, code: number, msg: string) => { res.statusCode = code; res.setHeader('content-type', 'text/plain; charset=utf-8'); res.end(msg); };
    const body = (req: IncomingMessage, max: number) => new Promise<Buffer>((ok, bad) => { const c: Buffer[] = []; let n = 0; req.on('data', (b: Buffer) => { n += b.length; if (n > max) { bad(new Error('te groot')); req.destroy(); } else c.push(b); }); req.on('end', () => ok(Buffer.concat(c))); req.on('error', bad); });
    s.middlewares.use('/__gevels', (req, res) => {
      if (req.method === 'GET') { res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(existsSync(gevels) ? readdirSync(gevels).filter((f) => PIC.test(f)).map((f) => '/gevels/' + f) : [])); return; }
      if (req.method !== 'POST' || !mine(req)) return no(res, 403, 'alleen vanaf deze computer');
      const raw = (new URL(req.url ?? '', 'http://x').searchParams.get('naam') ?? '').normalize('NFKD').replace(/[^\w.-]+/g, '-').replace(/^[-.]+/, '').toLowerCase(), ext = PIC.exec(raw)?.[0];
      if (!ext || raw.length > 80) return no(res, 400, 'een .svg, .png, .jpg of .webp');
      body(req, 5e6).then((b) => {
        if (ext === '.svg' && /<script|\son\w+\s*=|javascript:/i.test(b.toString('utf8'))) return no(res, 400, 'een svg zonder scripts');
        mkdirSync(gevels, { recursive: true }); let name = raw, k = 1; while (existsSync(join(gevels, name))) name = raw.slice(0, -ext.length) + `-${++k}` + ext;
        writeFileSync(join(gevels, name), b); res.setHeader('content-type', 'application/json'); res.end(JSON.stringify({ path: '/gevels/' + name }));
      }, (e) => no(res, 400, String(e.message)));
    });
    s.middlewares.use('/__signs', (req, res) => {
      if (req.method !== 'POST' || !mine(req)) return no(res, 403, 'alleen vanaf deze computer');
      body(req, 1e6).then((b) => {
        let list: any;
        try { list = JSON.parse(b.toString('utf8')); } catch { return no(res, 400, 'geen lijst'); }
        const n = (v: any, lo: number, hi: number) => typeof v === 'number' && Number.isFinite(v) && v >= lo && v <= hi, bb = CITY.bounds;
        const r = (v: number, k: number) => Math.round(v * k) / k;
        if (!Array.isArray(list) || list.length > 200 || !list.every((g) => typeof g?.image === 'string' && /^\/(?!\/)[\w./-]+$/.test(g.image) && !g.image.includes('..') && n(g.lat, bb.south, bb.north) && n(g.lon, bb.west, bb.east) && n(g.facing, 0, 360) && n(g.width, 0.2, 200) && n(g.up, 0, 600)))
          return no(res, 400, 'een bord klopt niet: afbeelding, plaats binnen de stad, richting, breedte of hoogte');
        // written as the city files are: { "key": value, ... }, one sign a line
        const rows = list.map((g: any) => '{ ' + Object.entries({ image: g.image, lat: r(g.lat, 1e6), lon: r(g.lon, 1e6), facing: r(g.facing, 10), width: r(g.width, 10), up: r(g.up, 10), ...(g.glow === true ? { glow: true } : {}) }).map(([k, v]) => `"${k}": ${JSON.stringify(v)}`).join(', ') + ' }');
        const block = '"signs": ' + (rows.length > 1 ? '[\n    ' + rows.join(',\n    ') + '\n  ]' : '[' + rows.join('') + ']');
        // only the list is put in place; the rest of the file keeps its layout
        const text = readFileSync(file, 'utf8'), m = /"signs"\s*:\s*\[/.exec(text); let next: string;
        if (m) {
          let i = m.index + m[0].length, depth = 1, str = false;
          for (; i < text.length && depth; i++) { const c = text[i]; if (str) { if (c === '\\') i++; else if (c === '"') str = false; } else if (c === '"') str = true; else if (c === '[') depth++; else if (c === ']') depth--; }
          next = text.slice(0, m.index) + block + text.slice(i);
        } else { const j = text.lastIndexOf('}'); next = text.slice(0, j).replace(/\s*$/, '') + ',\n  ' + block + '\n' + text.slice(j); }
        try { JSON.parse(next); } catch { return no(res, 500, 'city.json zou ongeldig worden; niets veranderd'); }
        writeFileSync(file, next); res.setHeader('content-type', 'application/json'); res.end(JSON.stringify({ ok: true, n: list.length }));
      }, (e) => no(res, 400, String(e.message)));
    });
    // the baked tiles, kept gzipped on disk
    s.middlewares.use('/city', (req, res, next) => {
      const p = join(tiles, (req.url ?? '').split('?')[0]);
      const z = p + '.gz';
      if (existsSync(z)) { res.setHeader('content-encoding', 'gzip'); res.setHeader('content-type', 'application/octet-stream'); createReadStream(z).pipe(res); }
      else if (existsSync(p) && p.includes('.')) { res.setHeader('content-type', p.endsWith('.json') ? 'application/json' : 'application/octet-stream'); createReadStream(p).pipe(res); }
      else { res.statusCode = 404; res.end(); }
    });
    // the city's own pictures and film
    s.middlewares.use((req, res, next) => {
      const rel = normalize(decodeURIComponent((req.url ?? '').split('?')[0])).replace(/^([/\\])+/, ''), p = join(cityStatic, rel);
      if (!rel || rel.includes('..') || !p.startsWith(cityStatic) || !existsSync(p) || !statSync(p).isFile()) return next();
      const ext = /\.[a-z0-9]+$/i.exec(p)?.[0].toLowerCase() ?? ''; res.setHeader('content-type', MIME[ext] ?? 'application/octet-stream'); createReadStream(p).pipe(res);
    });
  },
  closeBundle() { if (existsSync(cityStatic)) cpSync(cityStatic, out, { recursive: true }); },
};

export default defineConfig({
  root,
  publicDir: join(root, 'static'),
  build: { outDir: out, emptyOutDir: true, target: 'es2022', chunkSizeWarningLimit: 1200 },
  // WEB_PORT and PORT let several cities run side by side (cities/_nl/portaal starts them so); each keeps its own dependency cache
  cacheDir: join(repo, 'node_modules', '.vite', CITY.id),
  server: { port: +(process.env.WEB_PORT ?? 5173), strictPort: !!process.env.WEB_PORT, host: true, proxy: { '/api': `http://localhost:${process.env.PORT ?? 8787}` } },
  plugins: [city],
});
