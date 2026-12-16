import * as THREE from 'three';
import { CITY } from '../../../shared/city.ts';
import { toLat, toLon, toX, toZ } from '../../../shared/geo.ts';
import { COMMON_FRAG, COMMON_VERT, U } from '../engine/env.ts';
import type { Engine } from '../engine/engine.ts';
import { h, svg } from '../ui/dom.ts';

type Sign = NonNullable<typeof CITY.signs>[number];
type Placed = { g: Sign; m: THREE.Mesh | null; v: number };
const placed: Placed[] = [];

/** The city file's `signs`: pictures on facades, lit by the sun like the walls they hang on and, when `glow`, after dark. */
export function signs(en: Engine) {
  for (const g of CITY.signs ?? []) add(en, { ...g });
}

function add(en: Engine, g: Sign): Placed { const p: Placed = { g, m: null, v: 0 }; placed.push(p); void draw(en, p); return p; }
function drop(en: Engine, p: Placed) { p.v++; clear(en, p); placed.splice(placed.indexOf(p), 1); }
function clear(en: Engine, p: Placed) { if (!p.m) return; en.scene.remove(p.m); p.m.geometry.dispose(); (p.m.material as THREE.Material).dispose(); p.m = null; }

// a picture is read once, drawn large on a canvas so a vector picture stays sharp up close
const pics = new Map<string, Promise<{ tex: THREE.Texture; aspect: number }>>();
function picture(src: string) {
  let p = pics.get(src);
  if (!p) {
    p = (async () => {
      const img = new Image(); img.src = src; await img.decode();
      const w = 2048, h = Math.max(8, Math.round((w * (img.naturalHeight || 1)) / (img.naturalWidth || 1))), cv = document.createElement('canvas'); cv.width = w; cv.height = h;
      cv.getContext('2d')!.drawImage(img, 0, 0, w, h);
      const tex = new THREE.CanvasTexture(cv); tex.anisotropy = 8; tex.colorSpace = THREE.NoColorSpace; tex.generateMipmaps = true; tex.minFilter = THREE.LinearMipmapLinearFilter;
      return { tex, aspect: h / w };
    })();
    pics.set(src, p); p.catch(() => pics.delete(src));
  }
  return p;
}

/** (Re)draws one sign where its entry says; a newer call wins over one still waiting for its picture. */
async function draw(en: Engine, p: Placed) {
  const v = ++p.v, g = p.g;
  let pic; try { pic = await picture(g.image); } catch (e) { console.warn('sign', g.image, e); return; }
  if (v !== p.v) return;
  const b = (g.facing * Math.PI) / 180, n = new THREE.Vector3(Math.sin(b), 0, -Math.cos(b)), x = toX(g.lon) + n.x * 0.3, z = toZ(g.lat) + n.z * 0.3;
  const mat = new THREE.ShaderMaterial({
    uniforms: { ...U, map: { value: pic.tex }, nrm: { value: n }, glow: { value: g.glow ? 1 : 0 } }, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
    vertexShader: COMMON_VERT + 'varying vec2 vUv; varying vec3 vW; void main(){ vUv=uv; vec4 w=modelMatrix*vec4(position,1.); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }',
    fragmentShader: COMMON_FRAG + `uniform sampler2D map; uniform vec3 nrm; uniform float glow; varying vec2 vUv; varying vec3 vW;
void main(){ REFLCLIP vec4 t=texture2D(map,vUv); if(t.a<.03) discard; vec3 alb=pow(t.rgb,vec3(2.2)); vec3 c=lit(alb,nrm,vW,1.)+alb*uLamps*glow*2.2; gl_FragColor=vec4(fog(c,vW,cameraPosition),t.a); }`,
  });
  const m = new THREE.Mesh(new THREE.PlaneGeometry(g.width, g.width * pic.aspect), mat);
  m.position.set(x, en.city.height(x, z) + g.up, z); m.rotation.y = Math.atan2(n.x, n.z); m.renderOrder = 9; m.matrixAutoUpdate = false; m.updateMatrix();
  clear(en, p); p.m = m; en.scene.add(m); m.updateMatrixWorld(true);
}

// ---------------------------------------------------------------- placing them on the map
const ICON = 'M4 5h16v9H4zM8 14v5M16 14v5M7.5 9.5h9';
const DEFAULT = '/gevels/citymaker-logo.svg';
const r1 = (v: number) => Math.round(v * 10) / 10, r6 = (v: number) => Math.round(v * 1e6) / 1e6;
const json = (list: Sign[]) => '[\n' + list.map((g) => '    ' + JSON.stringify({ image: g.image, lat: r6(g.lat), lon: r6(g.lon), facing: r1(g.facing), width: r1(g.width), up: r1(g.up), ...(g.glow ? { glow: true } : {}) })).join(',\n') + '\n  ]';

/** A tool to hang the signs: click a facade to put one there, facing out of the wall at the height clicked; its picture,
 *  width and glow are set in the panel. On this computer (the dev server) the list is saved into cities/<id>/city.json and
 *  a picture can be added to cities/<id>/static/gevels; anywhere else it is copied, to paste into the city file. Shown
 *  on the dev server, or with ?bewerk in the address. */
export function signEditor(en: Engine, rail: HTMLElement) {
  const dev = !!(import.meta as unknown as { env?: { DEV?: boolean } }).env?.DEV;
  if (!dev && !new URLSearchParams(location.search).has('bewerk')) return;
  const st = { open: false, cur: null as Placed | null, image: CITY.signs?.[0]?.image ?? DEFAULT, width: CITY.signs?.[0]?.width ?? 10, glow: true, images: [] as string[], msg: '', busy: false, changed: false };
  const card = h('aside', { class: 'statscard signcard', 'aria-label': 'Gevelborden', hidden: true });
  const btn = h('button', { class: 'ib', id: 'b-signs', title: 'Gevelborden', 'aria-label': 'Gevelborden', onclick: () => toggle(!st.open) }, svg(ICON));
  const set = document.getElementById('b-settings'); if (set) set.before(btn); else rail.append(btn);
  rail.parentElement!.append(card);
  const file = h('input', { type: 'file', accept: '.svg,.png,.jpg,.jpeg,.webp', hidden: true, onchange: () => void upload() }) as HTMLInputElement;
  card.after(file);

  async function images() {
    const have = new Set([DEFAULT, ...placed.map((p) => p.g.image)]);
    if (dev) try { const r = await fetch('/__gevels'); if (r.ok) for (const i of (await r.json()) as string[]) have.add(i); } catch { /* the list of what is placed will do */ }
    st.images = [...have].sort(); render();
  }
  function toggle(on: boolean) {
    st.open = on; card.hidden = !on; btn.classList.toggle('on', on); document.body.classList.toggle('placing', on);
    if (on) { st.msg = ''; void images(); } else { st.cur = null; en.city.facadeDone(); }
    render();
  }
  const say = (m: string) => { st.msg = m; render(); };
  function edit(f: (g: Sign) => void) { if (!st.cur) return; f(st.cur.g); st.changed = true; void draw(en, st.cur); render(); }

  // a click on a facade: the sign goes there, or the chosen one moves there
  window.addEventListener('click', (e) => {
    if (!st.open || e.target !== en.r.domElement || en.rig.wasDrag) return;
    e.stopPropagation();
    if (st.busy) return; st.busy = true; say('Gevel zoeken…');
    void en.city.facade(en.rig.ray(e.clientX, e.clientY)).then((hit) => {
      st.busy = false;
      if (!hit) return say('Daar staat geen gebouw. Zoom verder in en klik op een gevel.');
      const n = new THREE.Vector3(hit.normal.x, 0, hit.normal.z);
      if (n.length() < 0.35) return say('Dat is een dak. Klik op een gevel.');
      n.normalize();
      const x = hit.point.x, z = hit.point.z, up = Math.max(0, hit.point.y - en.city.height(x, z));
      const g: Sign = { image: st.image, lat: r6(toLat(z)), lon: r6(toLon(x)), facing: r1((((Math.atan2(n.x, -n.z) * 180) / Math.PI) % 360 + 360) % 360), width: st.width, up: r1(up), ...(st.glow ? { glow: true } : {}) };
      if (st.cur) { Object.assign(st.cur.g, { lat: g.lat, lon: g.lon, facing: g.facing, up: g.up }); void draw(en, st.cur); }
      else st.cur = add(en, g);
      st.changed = true; say('Bord geplaatst. Klik opnieuw om het te verplaatsen.');
    }, () => { st.busy = false; say('De gebouwen konden niet gelezen worden.'); });
  }, true);

  async function upload() {
    const f = file.files?.[0]; file.value = ''; if (!f) return;
    if (f.size > 5e6) return say('Die afbeelding is groter dan 5 MB.');
    say('Afbeelding toevoegen…');
    try {
      const r = await fetch('/__gevels?naam=' + encodeURIComponent(f.name), { method: 'POST', headers: { 'content-type': 'application/octet-stream', 'x-lb-edit': '1' }, body: f });
      if (!r.ok) throw new Error(await r.text());
      const { path } = await r.json(); st.image = path; if (st.cur) edit((g) => { g.image = path; }); await images(); say(`Toegevoegd als ${path}.`);
    } catch (e) { say('Toevoegen lukte niet: ' + ((e as Error).message || 'onbekende fout')); }
  }
  async function save() {
    const list = placed.map((p) => p.g);
    if (!dev) { try { await navigator.clipboard.writeText(`"signs": ${json(list)}`); say('Gekopieerd. Plak het in city.json, in plaats van de huidige "signs".'); } catch { say('Kopiëren lukte niet.'); } return; }
    say('Opslaan…');
    try {
      const r = await fetch('/__signs', { method: 'POST', headers: { 'content-type': 'application/json', 'x-lb-edit': '1' }, body: JSON.stringify(list) });
      if (!r.ok) throw new Error(await r.text());
      st.changed = false; say(`Opgeslagen in cities/${CITY.id}/city.json. De kaart laadt zo opnieuw.`);
    } catch (e) { say('Opslaan lukte niet: ' + ((e as Error).message || 'onbekende fout')); }
  }

  function render() {
    if (!st.open) return;
    const g = st.cur?.g, name = (p: string) => p.split('/').pop() ?? p;
    const range = (label: string, val: string, min: number, max: number, step: number, v: number, on: (v: number) => void) =>
      h('label', { class: 'sf' }, h('span', {}, label, h('b', {}, val)), h('input', { type: 'range', min, max, step, value: String(v), oninput: (e: Event) => on(+(e.target as HTMLInputElement).value) }));
    card.replaceChildren(
      h('div', { class: 'sh' }, h('div', {}, h('h2', {}, 'Gevelborden'), h('p', {}, g ? 'Klik op een gevel om dit bord te verplaatsen.' : 'Klik op een gevel om een bord te plaatsen.')), h('button', { class: 'x', 'aria-label': 'Sluiten', onclick: () => toggle(false) }, '×')),
      h('div', { class: 'now' },
        h('label', { class: 'sf' }, h('span', {}, 'Afbeelding'),
          h('select', { onchange: (e: Event) => { const v = (e.target as HTMLSelectElement).value; if (v === '+') { file.click(); (e.target as HTMLSelectElement).value = st.image; return; } st.image = v; edit((x) => { x.image = v; }); } },
            st.images.map((i) => h('option', { value: i, selected: i === (g?.image ?? st.image) }, name(i))), dev ? h('option', { value: '+' }, 'Eigen afbeelding toevoegen…') : null)),
        range('Breedte', `${(g?.width ?? st.width).toLocaleString('nl-NL')} m`, 1, 60, 0.5, g?.width ?? st.width, (v) => { st.width = v; edit((x) => { x.width = v; }); if (!g) render(); }),
        g ? range('Hoogte', `${g.up.toLocaleString('nl-NL')} m boven straat`, 0, Math.max(60, Math.ceil(g.up + 20)), 0.1, g.up, (v) => edit((x) => { x.up = r1(v); })) : null,
        g ? range('Richting', `${Math.round(g.facing)}°`, 0, 359, 1, g.facing, (v) => edit((x) => { x.facing = v; })) : null,
        h('label', { class: 'ly' }, h('input', { type: 'checkbox', checked: g ? !!g.glow : st.glow, onchange: (e: Event) => { const v = (e.target as HTMLInputElement).checked; st.glow = v; edit((x) => { if (v) x.glow = true; else delete x.glow; }); } }), h('span', {}, 'Licht op in het donker'))),
      h('h3', {}, `Op de kaart (${placed.length})`),
      h('div', { class: 'rows' }, placed.map((p, i) => h('div', { class: 'sr' + (p === st.cur ? ' on' : '') },
        h('button', { class: 'sn', onclick: () => { st.cur = p; st.image = p.g.image; st.width = p.g.width; en.rig.flyTo({ x: toX(p.g.lon), z: toZ(p.g.lat), dist: Math.max(80, p.g.width * 6) }); render(); } }, `${i + 1}. ${name(p.g.image)}`, h('em', {}, `${Math.round(p.g.up)} m · ${Math.round(p.g.facing)}°`)),
        h('button', { class: 'sd', 'aria-label': 'Verwijder', title: 'Verwijder', onclick: () => { if (st.cur === p) st.cur = null; drop(en, p); st.changed = true; render(); } }, '×')))),
      h('div', { class: 'sa' }, h('button', { onclick: () => { st.cur = null; say('Klik op een gevel voor het nieuwe bord.'); } }, 'Nieuw bord'), h('button', { class: 'go', onclick: () => void save() }, dev ? (st.changed ? 'Opslaan' : 'Opgeslagen') : 'Kopieer voor city.json')),
      ...(st.msg ? [h('p', { class: 'msg' }, st.msg)] : []),
    );
  }
}
