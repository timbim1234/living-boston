import * as THREE from 'three';
import { U } from '../engine/env.ts';
import { h, svg } from './dom.ts';

/**
 * The data layer: what a city bakes beside its tiles to colour the map by, in static/stats (made by the city's bake):
 *  - buurten.json + buurten.png  figures per neighbourhood (CBS, RIVM, energy labels ...), painted over ground and buildings;
 *  - kea/meta.json + kea/<id>.png maps of the whole frame (the Klimaateffectatlas), laid over the ground;
 *  - /city/label/ (with the tiles)  each building's energy label, colouring the buildings themselves.
 * One thing at a time is shown, chosen in a panel of chapters; a legend with the spread sits under it and a card for the
 * neighbourhood clicked on beside it. The neighbourhood layer follows Living Eindhoven's (github.com/jdungen/living-eindhoven,
 * MIT); a city without any of these files gets no button.
 */
interface Ind { id: string; label: string; unit: string; group: string; digits: number; src?: string; note?: string; /** a kind rather than a number: the values index these [name, colour, group] */ classes?: [string, string, string][] }
interface Data { source: string; box: number[]; w: number; h: number; cell: number; years: number[]; zones: [string, string, string, number, number, string][]; ind: Ind[]; v: Record<string, (number | null)[][]> }
interface Kea { source: string; box: [number, number, number, number]; maps: { id: string; label: string; group: string; note: string; legend: [string, string][] }[] }
type Host = { canvas: HTMLCanvasElement; pick: (x: number, y: number) => { x: number; z: number } | null; plain: (on: boolean) => void; fly: (x: number, z: number) => void; labels: (on: boolean) => Promise<string[] | null> };

/** Chapters and their colours, from the CityMaker data palette (pale, strong). A group not named here takes the next free one. */
const CHAPTERS: [RegExp, string, string, string][] = [
  [/^karakter$/i, 'Karakter', '#CFCFEF', '#9898F2'],
  [/^ruimte$/i, 'Ruimte', '#B9E1C9', '#51D686'],
  [/^(bevolking|leeftijd|huishoudens)$/i, 'Mensen', '#E9CFEF', '#DF7AF6'],
  [/^(inkomen|economie)$/i, 'Inkomen en werk', '#E8B7AE', '#F07D68'],
  [/^wonen$/i, 'Wonen', '#F2E4A7', '#F2D245'],
  [/^(energie|energielabels)$/i, 'Duurzaamheid', '#EBC9A8', '#EFA35A'],
  [/gezond|leefstijl|zorg/i, 'Gezondheid', '#A9D6D2', '#58D4C9'],
  [/^(hitte|water|bodem|klimaat)$/i, 'Klimaat', '#95D1F8', '#38A7F0'],
];
const SPARE: [string, string][] = [['#CBE8FB', '#38A7F0'], ['#F2F5F9', '#8F8F96']];
const LABEL_COL = ['#1a8045', '#24944f', '#30a95c', '#4abd6b', '#6bcc80', '#a8d661', '#f2d245', '#efa35a', '#f07d68', '#d84e42', '#b32e2e'];
const ICON = 'M4 20V10M10 20V4M16 20v-8M22 20H2', CHEV = 'M6 9l6 6 6-6';
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const mixHex = (a: string, b: string, t: number) => { const p = rgb(a), q = rgb(b); return '#' + p.map((v, i) => Math.round(v + (q[i] - v) * t).toString(16).padStart(2, '0')).join(''); };
function ramp(stops: string[], t: number) { const x = Math.min(0.9999, Math.max(0, t)) * (stops.length - 1), i = Math.floor(x), a = rgb(stops[i]), b = rgb(stops[i + 1]), f = x - i; return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]; }
const DIV = ['#F07D68', '#E8B7AE', '#F2F5F9', '#B9E1C9', '#51D686'];

export async function initStats(host: Host) {
  // ---------------------------------------------------------------- what this city has
  let d: Data | null = null, ids = new Uint16Array(0), kea: Kea | null = null, classes: string[] | null = null;
  try {
    const r = await fetch('/stats/buurten.json');
    if (r.ok) {
      const dd = (await r.json()) as Data, img = new Image(); img.src = '/stats/buurten.png'; await img.decode();
      const cv = document.createElement('canvas'); cv.width = dd.w; cv.height = dd.h; const cx = cv.getContext('2d', { willReadFrequently: true })!; cx.drawImage(img, 0, 0);
      const px = cx.getImageData(0, 0, dd.w, dd.h).data; ids = new Uint16Array(dd.w * dd.h); for (let i = 0; i < ids.length; i++) ids[i] = px[i * 4] | (px[i * 4 + 1] << 8); d = dd;
    }
  } catch { d = null; }
  try { const r = await fetch('/stats/kea/meta.json'); if (r.ok) kea = (await r.json()) as Kea; } catch { kea = null; }
  classes = await host.labels(false).catch(() => null);
  if (!d && !kea && !classes) return;
  const rail = document.querySelector('.rail'); if (!rail) return;

  // ---------------------------------------------------------------- chapters: what can be chosen
  type Item = { key: string; label: string; kind: 'zone' | 'kea' | 'label'; ind?: Ind; map?: Kea['maps'][number] };
  const chapters: { name: string; c: string; s: string; items: Item[] }[] = [];
  const chapterOf = (group: string) => {
    const hit = CHAPTERS.find(([rx]) => rx.test(group)); const name = hit ? hit[1] : group;
    let ch = chapters.find((c) => c.name === name);
    if (!ch) { const [c, s] = hit ? [hit[2], hit[3]] : SPARE[chapters.length % SPARE.length]; ch = { name, c, s, items: [] }; chapters.push(ch); }
    return ch;
  };
  if (classes) chapterOf('Energielabels').items.push({ key: 'label', label: 'Energielabel per gebouw', kind: 'label' });
  for (const i of d?.ind ?? []) chapterOf(i.group).items.push({ key: 'z:' + i.id, label: i.label, kind: 'zone', ind: i });
  for (const m of kea?.maps ?? []) chapterOf(m.group).items.push({ key: 'k:' + m.id, label: m.label, kind: 'kea', map: m });
  // the Kaartenbak's order: what a place is, its space, then its people, and last what it faces
  const ORDER = ['Karakter', 'Ruimte', 'Wonen', 'Mensen', 'Inkomen en werk', 'Gezondheid', 'Duurzaamheid', 'Klimaat'];
  chapters.sort((a, b) => (ORDER.indexOf(a.name) + 1 || 99) - (ORDER.indexOf(b.name) + 1 || 99));
  const items = chapters.flatMap((c) => c.items), chOf = (key: string) => chapters.find((c) => c.items.some((i) => i.key === key))!;

  // ---------------------------------------------------------------- the neighbourhood picture: one colour per neighbourhood, edges darker
  const N = d?.zones.length ?? 0, W = d?.w ?? 1, H = d?.h ?? 1;
  const ztex = new THREE.DataTexture(new Uint8Array(W * H * 4), W, H, THREE.RGBAFormat); ztex.colorSpace = THREE.SRGBColorSpace; ztex.magFilter = THREE.LinearFilter; ztex.minFilter = THREE.LinearFilter;
  const edge = new Uint8Array(W * H); if (d) for (let y = 0; y < H - 1; y++) for (let x = 0; x < W - 1; x++) { const i = y * W + x; if (ids[i] !== ids[i + 1] || ids[i] !== ids[i + W]) edge[i] = 1; }
  const keaTex = new Map<string, THREE.Texture>(), loader = new THREE.TextureLoader();

  const st = { on: false, key: '', year: d ? d.years[d.years.length - 1] : 0, mode: 'value' as 'value' | 'change', from: d ? d.years[0] : 0, lo: 0, hi: 1, sel: -1, open: new Set<string>() };
  const first = items.find((i) => i.key === 'z:wijktype') ?? items.find((i) => i.key === 'z:inkomen') ?? items.find((i) => i.kind === 'zone') ?? items[0]; st.key = first.key; st.open.add(chOf(first.key).name);
  const cur = () => items.find((i) => i.key === st.key)!;
  const SUM = new Set(['inwoners', 'bedrijven']);
  let val: (number | null)[] = [], lo = 0, hi = 1, dom: [number, number] = [0, 1], oneWay = false;
  const digits = () => cur().ind?.digits ?? 0;
  const kinds = () => cur().ind?.classes;
  /** a value as the panel says it: a kind by its name, a number with its unit */
  const say = (v: number | null, ind = cur().ind) => v == null ? 'geen cijfer' : ind?.classes ? cap(ind.classes[v]?.[0] ?? '') : `${fmt(v, st.mode === 'change', ind?.digits, ind?.id)} ${st.mode === 'change' ? '%' : ind?.unit ?? ''}`.trim();
  /** a year (bouwjaar) is written without the thousands dot */
  const fmt = (v: number | null, signed = false, dg = digits(), id = cur()?.ind?.id ?? '') => v == null ? 'geen cijfer' : (signed && v > 0 ? '+' : '') + v.toLocaleString('nl-NL', { minimumFractionDigits: 0, maximumFractionDigits: st.mode === 'change' ? 1 : dg, useGrouping: !(st.mode !== 'change' && /jaar/i.test(id)) });
  const stops = () => { const ch = chOf(st.key); return st.mode === 'change' && !oneWay ? DIV : ['#F7F8FB', ch.c, ch.s, mixHex(ch.s, '#484450', 0.45)]; };
  const haveYears = (id: string) => { if (!d) return []; const cover = d.years.map((_, k) => d!.v[id][k].filter((v) => v != null).length), best = Math.max(...cover); return d.years.filter((_, k) => cover[k] > 0 && cover[k] >= best * 0.6); };
  const latest = (id: string) => { const hy = haveYears(id); return hy.length ? d!.v[id][d!.years.indexOf(hy[hy.length - 1])] : []; };

  function compute() {
    const i = cur(); if (i.kind !== 'zone' || !d) return;
    const yi = d.years.indexOf(st.year), a = d.v[i.ind!.id][yi];
    if (i.ind!.classes) { val = a.slice(); lo = 0; hi = Math.max(1, i.ind!.classes.length - 1); dom = [lo, hi]; return; }
    if (st.mode === 'value') val = a.slice();
    else { const b = d.v[i.ind!.id][d.years.indexOf(st.from)]; val = a.map((v, k) => v == null || b[k] == null || !b[k] ? null : Math.round(1000 * (v - b[k]!) / Math.abs(b[k]!)) / 10); }
    const s = (val.filter((v) => v != null) as number[]).sort((p, q) => p - q);
    if (!s.length) { lo = 0; hi = 1; dom = [0, 1]; return; }
    const q = (p: number) => s[Math.min(s.length - 1, Math.floor(p * s.length))];
    oneWay = st.mode === 'change' && (q(0.05) >= 0 || q(0.95) <= 0); if (st.mode === 'change' && !oneWay) { const m = Math.max(Math.abs(q(0.05)), Math.abs(q(0.95)), 1); lo = -m; hi = m; } else { lo = q(0.04); hi = q(0.96); if (hi <= lo) hi = lo + 1; }
    dom = [s[0], s[s.length - 1]];
  }
  function paintZones() {
    if (!d) return;
    const fl = dom[0] + (dom[1] - dom[0]) * st.lo, fh = dom[0] + (dom[1] - dom[0]) * st.hi, col = new Uint8Array((N + 1) * 4), sp = stops();
    for (let z = 0; z < N; z++) {
      const v = val[z], o = (z + 1) * 4;
      if (v == null) { col.set([200, 204, 212, 120], o); continue; }
      const kc = kinds(); if (kc) { const c = rgb(kc[v]?.[1] ?? '#D3DAE4'); col.set([c[0], c[1], c[2], 235], o); continue; }
      if (v < fl - 1e-9 || v > fh + 1e-9) { col.set([214, 218, 226, 150], o); continue; }
      const c = ramp(sp, (v - lo) / (hi - lo)); col.set([c[0], c[1], c[2], 235], o);
    }
    const out = ztex.image.data as Uint8Array, s = st.sel;
    for (let i = 0; i < ids.length; i++) {
      const o = ids[i] * 4, p = i * 4, e = edge[i], hit = s >= 0 && e && (ids[i] - 1 === s || ids[i + 1] - 1 === s || ids[i + W] - 1 === s);
      // edges white like the Kaartenbak's, the chosen neighbourhood outlined in lavender
      if (hit) out.set([91, 86, 170, 255], p); else if (e && ids[i]) out.set([255, 255, 255, 200], p); else out.set([col[o], col[o + 1], col[o + 2], col[o + 3]], p);
    }
    ztex.needsUpdate = true;
  }
  function apply() {
    const i = cur(); U.uZoneOn.value = 0; void host.labels(false);
    if (!st.on) return;
    if (i.kind === 'label') { void host.labels(true); return; }
    if (i.kind === 'zone' && d) { compute(); paintZones(); U.uZoneTex.value = ztex; U.uZoneBox.value.set(d.box[0], -d.box[3], d.w * d.cell, d.h * d.cell); U.uZoneBld.value = 1; U.uZoneOn.value = 1; return; }
    if (i.kind === 'kea' && kea) {
      const b = kea.box; U.uZoneBox.value.set(b[0], -b[3], b[2] - b[0], b[3] - b[1]); U.uZoneBld.value = 0;
      let t = keaTex.get(i.map!.id);
      const show = (tt: THREE.Texture) => { if (st.key !== i.key || !st.on) return; U.uZoneTex.value = tt; U.uZoneOn.value = 0.9; };
      if (t) show(t); else loader.load(`/stats/kea/${i.map!.id}.png`, (tt) => { tt.flipY = false; tt.colorSpace = THREE.SRGBColorSpace; tt.anisotropy = 4; tt.needsUpdate = true; keaTex.set(i.map!.id, tt); show(tt); });
    }
  }

  // ---------------------------------------------------------------- the panel, the legend, the card
  const box = h('section', { class: 'statsbox', 'aria-label': 'Kleur de kaart op', hidden: true });
  const legend = h('section', { class: 'statslegend', 'aria-label': 'Legenda', hidden: true });
  const card = h('aside', { class: 'statscard', 'aria-label': 'Buurt', hidden: true });
  const tip = h('div', { class: 'statstip', hidden: true });
  const btn = h('button', { class: 'ib', id: 'b-stats', title: 'Kleur de kaart op  K', 'aria-label': 'Kleur de kaart op', onclick: () => toggle(!st.on) }, svg(ICON));
  const set = document.getElementById('b-settings'); if (set) set.before(btn); else rail.append(btn);
  rail.parentElement!.append(box, legend, card, tip);

  function renderBox() {
    const i = cur();
    const list = chapters.map((ch) => {
      const open = st.open.has(ch.name), on = ch.items.some((x) => x.key === st.key);
      return h('div', { class: 'ch' + (open ? ' open' : '') + (on ? ' has' : ''), 'data-ch': ch.name, style: `--c:${ch.c};--s:${ch.s}` },
        h('button', { class: 'chh', 'aria-expanded': String(open), onclick: () => { if (open) st.open.delete(ch.name); else st.open.add(ch.name); renderBox(); } }, h('span', {}, ch.name), h('i', { class: 'dot' }), svg(CHEV, 16, 'chev')),
        open ? h('div', { class: 'chi' }, ch.items.map((x) => h('button', { class: x.key === st.key ? 'on' : '', onclick: () => choose(x.key) }, x.label))) : null);
    });
    const ctl: (Node | null)[] = [];
    if (i.kind === 'zone' && d) {
      const hy = haveYears(i.ind!.id);
      if (!hy.includes(st.year)) st.year = hy[hy.length - 1]; if (!hy.includes(st.from) || st.from >= st.year) st.from = hy[0];
      if (hy.length > 1) {
        ctl.push(h('div', { class: 'seg' }, h('button', { class: st.mode === 'value' ? 'on' : '', onclick: () => { st.mode = 'value'; st.lo = 0; st.hi = 1; update(); } }, 'Stand'), h('button', { class: st.mode === 'change' ? 'on' : '', onclick: () => { st.mode = 'change'; st.lo = 0; st.hi = 1; update(); } }, 'Verandering')),
          h('label', {}, h('span', {}, st.mode === 'change' ? `${st.from} → ${st.year}` : `Jaar ${st.year}`), h('input', { type: 'range', min: 0, max: hy.length - 1, step: 1, value: String(hy.indexOf(st.year)), 'aria-label': 'Jaar', oninput: (e: Event) => { st.year = hy[+(e.target as HTMLInputElement).value]; update(); } })),
          st.mode === 'change' ? h('label', {}, h('span', {}, `Sinds ${st.from}`), h('input', { type: 'range', min: 0, max: hy.length - 1, step: 1, value: String(hy.indexOf(st.from)), 'aria-label': 'Vergelijken met', oninput: (e: Event) => { const y = hy[+(e.target as HTMLInputElement).value]; if (y < st.year) { st.from = y; update(); } } })) : null);
      } else ctl.push(h('p', { class: 'yr' }, `Stand ${st.year}`));
    }
    box.replaceChildren(h('div', { class: 'sh' }, h('h2', {}, 'Kleur de kaart op'), h('button', { class: 'x', 'aria-label': 'Sluiten', onclick: () => toggle(false) }, '×')), h('div', { class: 'chs' }, list), ...(ctl.length ? [h('div', { class: 'ctl' }, ctl.filter(Boolean) as Node[])] : []));
  }

  function renderLegend() {
    const i = cur(), ch = chOf(st.key); const parts: (Node | null)[] = [];
    if (i.kind === 'zone' && d && i.ind!.classes) {
      // a kind: the kinds in the frame with how many neighbourhoods each, the chosen one marked
      const n = new Array(i.ind!.classes.length).fill(0); for (const v of val) if (v != null) n[v]++;
      const sv = st.sel >= 0 ? val[st.sel] : null;
      parts.push(h('div', { class: 'lh' }, h('b', {}, i.label), h('span', {}, 'per buurt')),
        h('ul', { class: 'keys' }, i.ind!.classes.map(([name, c], k) => h('li', { class: k === sv ? 'on' : '' }, h('i', { style: `background:${c}` }), cap(name), h('span', { class: 'n' }, String(n[k]))))),
        h('small', {}, (i.ind!.src ?? d.source) + (i.ind!.note ? '. ' + i.ind!.note : '')));
    } else if (i.kind === 'zone' && d) {
      const unit = st.mode === 'change' ? '%' : i.ind!.unit, sp = stops(), B = 18, bins = new Array(B).fill(0), sv = st.sel >= 0 ? val[st.sel] : null;
      for (const v of val) if (v != null) bins[Math.min(B - 1, Math.max(0, Math.floor(((v - lo) / (hi - lo)) * B)))]++;
      const mx = Math.max(1, ...bins), at = sv == null ? null : Math.min(1, Math.max(0, (sv - lo) / (hi - lo)));
      parts.push(h('div', { class: 'lh' }, h('b', {}, i.label), h('span', {}, st.mode === 'change' ? '% verandering' : unit)),
        h('div', { class: 'hist' }, bins.map((n, k) => { const c = ramp(sp, (k + 0.5) / B); return h('i', { style: `height:${Math.max(4, (n / mx) * 100)}%;background:rgb(${c.map(Math.round).join(',')})` }); }), at != null ? h('b', { class: 'mark', style: `left:${at * 100}%` }) : null),
        h('div', { class: 'ends' }, h('span', {}, fmt(lo, st.mode === 'change')), h('span', {}, fmt((lo + hi) / 2, st.mode === 'change')), h('span', {}, fmt(hi, st.mode === 'change'))),
        h('small', {}, (i.ind!.src ?? d.source) + (i.ind!.note ? '. ' + i.ind!.note : '')));
    } else if (i.kind === 'kea' && kea) {
      parts.push(h('div', { class: 'lh' }, h('b', {}, i.label)), h('ul', { class: 'keys' }, i.map!.legend.map(([c, l]) => h('li', {}, h('i', { style: `background:${c}` }), l))), h('small', {}, i.map!.note + ' Bron: ' + kea.source + '.'));
    } else if (i.kind === 'label' && classes) {
      parts.push(h('div', { class: 'lh' }, h('b', {}, i.label), h('span', {}, 'per pand')), h('div', { class: 'lbls' }, classes.map((c, k) => h('i', { style: `background:${LABEL_COL[k]}`, title: c }, c.replace('++++', '4+').replace('+++', '3+').replace('++', '2+'))), h('i', { class: 'none', title: 'Geen label' }, '–')),
        h('small', {}, 'Het mediane label van de adressen in een pand, uit EP-Online (RVO). Een label wordt vastgesteld bij verkoop, verhuur of nieuwbouw; een wit pand heeft er (nog) geen.'));
    }
    legend.style.setProperty('--s', ch.s); legend.replaceChildren(...(parts.filter(Boolean) as Node[]));
  }

  /** where a value stands among the neighbourhoods, 0 to 1 */
  const rank = (arr: (number | null)[], v: number | null) => { if (v == null) return null; const s = arr.filter((x) => x != null) as number[]; return s.length ? s.filter((x) => x < v).length / Math.max(1, s.length - 1) : null; };
  function spark(id: string, z: number) {
    if (!d) return null; const s = d.years.map((_, k) => d!.v[id][k][z]), ok = s.filter((v) => v != null) as number[]; if (ok.length < 2) return null;
    const mn = Math.min(...ok), mx = Math.max(...ok), Wd = 260, Hd = 44, x = (k: number) => 4 + k * (Wd - 8) / (s.length - 1), y = (v: number) => Hd - 5 - (mx > mn ? (v - mn) / (mx - mn) : 0.5) * (Hd - 10);
    const el = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); el.setAttribute('viewBox', `0 0 ${Wd} ${Hd}`); el.setAttribute('class', 'spark');
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); let dd = '', pen = false; s.forEach((v, k) => { if (v == null) return; dd += `${pen ? 'L' : 'M'}${x(k).toFixed(1)} ${y(v).toFixed(1)}`; pen = true; }); p.setAttribute('d', dd); el.append(p);
    const yi = d.years.indexOf(st.year); if (s[yi] != null) { const c = document.createElementNS('http://www.w3.org/2000/svg', 'circle'); c.setAttribute('cx', String(x(yi))); c.setAttribute('cy', String(y(s[yi]!))); c.setAttribute('r', '3'); el.append(c); }
    return el;
  }
  function renderCard() {
    if (!d || st.sel < 0 || cur().kind !== 'zone') { card.hidden = true; return; }
    const z = st.sel, zn = d.zones[z], last = (id: string) => (d!.v[id] ? latest(id)[z] ?? null : null);
    const big = ([['inwoners', 'inwoners', 0], ['woz', 'WOZ × € 1.000', 0], ['label_a', '% label A of beter', 0]] as [string, string, number][]).filter(([id]) => d!.v[id]);
    const rows = chapters.filter((c) => c.items.some((x) => x.kind === 'zone')).map((ch) => {
      const pref = ['wijktype', 'fsi', 'p65', 'hh_kinderen', 'inkomen', 'koop', 'label_a', 'zon'], it = ch.items.find((x) => x.kind === 'zone' && pref.includes(x.ind!.id)) ?? ch.items.find((x) => x.kind === 'zone')!;
      const id = it.ind!.id, v = last(id), r = it.ind!.classes ? null : rank(latest(id), v);
      return h('button', { class: 'row' + (st.key === it.key ? ' on' : ''), 'data-ch': ch.name, style: `--c:${ch.c};--s:${ch.s}`, title: it.label, onclick: () => choose(it.key) },
        h('span', { class: 'rn' }, ch.name), h('span', { class: 'trk' }, r != null ? h('i', { style: `left:${r * 100}%` }) : null), h('span', { class: 'rv' }, v == null ? '–' : it.ind!.classes ? cap(it.ind!.classes[v]?.[0] ?? '') : `${fmt(v, false, it.ind!.digits, it.ind!.id)} ${it.ind!.unit === '%' ? '%' : ''}`.trim()));
    });
    const i = cur(), sv = val[z];
    card.replaceChildren(
      h('div', { class: 'sh' }, h('div', {}, h('h2', {}, zn[1]), h('p', {}, [zn[5], zn[2], zn[0]].filter(Boolean).join(' · '))), h('button', { class: 'x', 'aria-label': 'Sluiten', onclick: () => { st.sel = -1; update(); } }, '×')),
      ...(big.length ? [h('div', { class: 'big' }, big.map(([id, l, dg]) => h('div', {}, h('b', {}, fmt(last(id), false, dg, id)), h('span', {}, l))))] : []),
      h('div', { class: 'rows' }, rows),
      h('div', { class: 'now', style: `--s:${chOf(st.key).s}` }, h('span', {}, i.label), h('b', {}, say(sv)), i.ind!.classes ? null : spark(i.ind!.id, z)),
      h('button', { class: 'go', onclick: () => host.fly(zn[3], -zn[4]) }, 'Vlieg naar de buurt'));
    card.hidden = false;
  }

  function update() { apply(); renderBox(); renderLegend(); renderCard(); fit(); }
  /** The list sits under the masthead and above the legend, and scrolls when the two leave it too little room. */
  function fit() {
    if (box.hidden) return;
    const mast = document.querySelector('header.mast')?.getBoundingClientRect(), top = mast && mast.bottom > 0 && innerWidth > 640 ? Math.round(mast.bottom + 12) : null;
    box.style.top = top != null ? top + 'px' : '';
    const legendH = legend.hidden ? 0 : legend.getBoundingClientRect().height + 12, t = box.getBoundingClientRect().top;
    box.style.maxHeight = Math.max(160, innerHeight - t - legendH - 24) + 'px';
    const on = box.querySelector<HTMLElement>('.chi button.on'); if (on) { const r = on.getBoundingClientRect(), b = box.getBoundingClientRect(); if (r.bottom > b.bottom || r.top < b.top) box.scrollTop += r.top - b.top - b.height / 2; }
  }
  addEventListener('resize', fit);
  function choose(key: string) { if (st.key !== key) { st.key = key; st.mode = 'value'; st.lo = 0; st.hi = 1; settle(); } st.open.add(chOf(key).name); update(); }
  /** A figure the CBS has not yet published for the chosen year (the newest WOZ, say) is shown for its own newest year. */
  function settle() {
    const i = items.find((x) => x.key === st.key); if (i?.kind !== 'zone') return;
    const hy = haveYears(i.ind!.id); if (!hy.length) return;
    if (!hy.includes(st.year)) st.year = hy[hy.length - 1];
    if (!hy.includes(st.from) || st.from >= st.year) st.from = hy[0];
  }
  function toggle(on: boolean) {
    if (on && matchMedia('(max-width: 640px)').matches) { const id = document.querySelector('.drawer:not([hidden])')?.className.match(/\bd-(\w+)/)?.[1]; if (id) document.getElementById('b-' + id)?.click(); }
    st.on = on; box.hidden = legend.hidden = !on; if (!on) { card.hidden = true; tip.hidden = true; } btn.classList.toggle('on', on); document.body.classList.toggle('stats-on', on); host.plain(on); update();
  }

  // ---------------------------------------------------------------- the map: click a neighbourhood, hover for its name and figure
  const zoneAt = (cx: number, cy: number) => { if (!d) return -1; const p = host.pick(cx, cy); if (!p) return -1; const x = Math.floor((p.x - d.box[0]) / d.cell), y = Math.floor((p.z + d.box[3]) / d.cell); return x < 0 || y < 0 || x >= d.w || y >= d.h ? -1 : ids[y * d.w + x] - 1; };
  host.canvas.addEventListener('click', (e) => { if (!st.on || cur().kind !== 'zone') return; const z = zoneAt(e.clientX, e.clientY); if (z < 0) return; st.sel = z === st.sel ? -1 : z; update(); });
  let pend = false, mx = 0, my = 0;
  host.canvas.addEventListener('pointermove', (e) => {
    mx = e.clientX; my = e.clientY; if (!st.on || cur().kind !== 'zone' || pend || e.buttons) { if (e.buttons) tip.hidden = true; return; } pend = true;
    requestAnimationFrame(() => { pend = false; const z = zoneAt(mx, my); if (z < 0) { tip.hidden = true; return; } const i = cur(); tip.replaceChildren(h('b', {}, d!.zones[z][1]), h('span', { style: `--s:${chOf(st.key).s}` }, `${i.label}: ${say(val[z])}`)); tip.style.left = mx + 14 + 'px'; tip.style.top = my + 14 + 'px'; tip.hidden = false; });
  });
  host.canvas.addEventListener('pointerleave', () => { tip.hidden = true; });
  addEventListener('keydown', (e) => { if ((e.target as HTMLElement).closest('input,textarea,select') || e.metaKey || e.ctrlKey || e.altKey) return; if (e.key.toLowerCase() === 'k') toggle(!st.on); });
  // ?kaart=<id> opens the layer on that figure (a neighbourhood figure's id, k:<map>, or label)
  const want = new URLSearchParams(location.search).get('kaart');
  if (want) { const k = items.find((x) => x.key === want || x.key === 'z:' + want || x.key === 'k:' + want); if (k) { st.key = k.key; settle(); st.open.add(chOf(k.key).name); toggle(true); } }
  return { toggle, state: st };
}
