"""The buildings as they are: the 3DBAG's LoD2.2 models (3dbag.nl, TU Delft / 3DGI, CC BY 4.0), with their roofs, ridges,
dormers and towers, put into the building tiles in place of the extruded footprints the worldwide bake made.
After Living Eindhoven's meshes.py (MIT; see the README), changed for this city:
  - RD to the local frame with bake/rd.py (no PROJ), and worker processes that also start on Windows (no fork): each
    1 km tile's buildings are handed over in a pickle;
  - the material comes from the year built, the height, the footprint and OpenStreetMap's building type (the BAG units
    Living Eindhoven reads are not fetched here); greenhouses keep their own look;
  - the years and energy labels go along, so "De stad in een jaar" and "Energielabel per gebouw" keep working.

  meshes.py <G> <OUT>   reads <G>/3dbag-lod22/*.city.json.gz (fetch_lod22.py), <G>/overture/building_overture.parquet
                        (Overture, kept where the 3DBAG has nothing), <G>/osm/layers.pkl (names, building types),
                        <G>/ep-online/labels.json (labels), <G>/bruggen.pkl (bridges, bruggen.py), <OUT>/height.bin.gz
                        and meta.json (the ground the bake laid);
                        rewrites <OUT>/b, m, l and their years/ and label/ runs. Run codec.py <OUT> afterwards.

Three levels, as the engine draws them:
  b  (near)   every building's full LoD2.2 model, its ground surface dropped and its walls sunk 4 m so none floats
  m  (mid)    a building that shapes the skyline keeps its form, vertex-clustered to 1.5 m; any other becomes one block at
              the height its roof has on average (the 70th percentile), so a street of gables reads as houses, not towers
  l  (far)    the mid models of buildings over 10 m or 320 m², in 4 km tiles"""
import collections, glob, gzip, json, math, os, pickle, re, shutil, sys, time
import numpy as np, shapely, mapbox_earcut as earcut
from shapely.geometry import Polygon
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rd import rd_to_wgs
from geo import fwd, TILE, CITY_DIR
import codec

G, OUT = sys.argv[1], sys.argv[2]
JOBS = os.path.join(G, 'lod22-jobs')
Q = 16.0
t0 = time.time()
def log(*a): print(f'[{time.time() - t0:6.1f}]', *a, flush=True)
META = json.load(open(f'{OUT}/meta.json')); GX0, GN0, GW, GH, CELL = META['gx0'], META['gn0'], META['gw'], META['gh'], META['cell']
STY = {k: i for i, k in enumerate(META['styles'])}
BAKE = json.load(open(os.path.join(CITY_DIR, 'bake.json')))
GONE = ('Pand gesloopt', 'Niet gerealiseerd', 'Pand ten onrechte')

# ---- the ground, exactly as the worldwide bake laid it (LBH2: byte planes of zigzag deltas of row deltas)
raw = gzip.open(f'{OUT}/height.bin.gz').read()
if raw[:4] == b'LBH2':
    n_ = GW * GH; z_ = np.frombuffer(raw, 'u1', n_, 4).astype('i4') | (np.frombuffer(raw, 'u1', n_, 4 + n_).astype('i4') << 8)
    d_ = np.cumsum((z_ >> 1) ^ -(z_ & 1)).astype('i2'); HG = np.cumsum(d_.reshape(GH, GW).astype('i4'), axis=1).astype('i2').astype('f4') / Q
else: HG = np.frombuffer(raw, '<i2').reshape(GH, GW).astype('f4') / Q
def height(x, n):
    fx = np.clip((np.asarray(x) - GX0) / CELL, 0, GW - 1.001); fn = np.clip((np.asarray(n) - GN0) / CELL, 0, GH - 1.001)
    i, j = fx.astype(int), fn.astype(int); a, b = fx - i, fn - j
    return (HG[j, i] * (1 - a) + HG[j, i + 1] * a) * (1 - b) + (HG[j + 1, i] * (1 - a) + HG[j + 1, i + 1] * a) * b

# ---- phase 1: one 3DBAG tile -> its buildings as meshes in the local frame
def tri3(P, ends):
    """Triangulate one planar 3D polygon (outer ring then holes, ends = cumulative ring ends) by projecting on its main plane."""
    k = len(P)
    if len(ends) == 1 and k == 3: return np.array([[0, 1, 2]])
    if len(ends) == 1 and k == 4: return np.array([[0, 1, 2], [0, 2, 3]])
    o = P[:ends[0]]; nx = np.sum((o[:, 1] - np.roll(o[:, 1], -1)) * (o[:, 2] + np.roll(o[:, 2], -1))); ny = np.sum((o[:, 2] - np.roll(o[:, 2], -1)) * (o[:, 0] + np.roll(o[:, 0], -1))); nz = np.sum((o[:, 0] - np.roll(o[:, 0], -1)) * (o[:, 1] + np.roll(o[:, 1], -1)))
    ax = int(np.argmax(np.abs([nx, ny, nz]))); uv = np.delete(P, ax, axis=1)
    try: return earcut.triangulate_float64(np.ascontiguousarray(uv, 'f8'), np.asarray(ends, 'u4')).reshape(-1, 3)
    except Exception: return np.zeros((0, 3), int)

def parse(path):
    d = json.load(gzip.open(path)); sc, tr = np.array(d['transform']['scale']), np.array(d['transform']['translate'])
    V = np.array(d['vertices'], 'f8') * sc + tr
    lon, lat = rd_to_wgs(V[:, 0], V[:, 1]); x, n = fwd(lon, lat); L = np.column_stack([x, n, V[:, 2]])
    co = d['CityObjects']; out = []
    for bid, b in co.items():
        if b['type'] != 'Building': continue
        a = b.get('attributes', {})
        if str(a.get('status') or '').startswith(GONE): continue
        mv = a.get('b3_h_maaiveld'); faces = []; ground = []; lod = None
        for cid in b.get('children', []):
            geo = {g['lod']: g for g in co[cid].get('geometry', [])}
            g = geo.get('2.2') or geo.get('1.3') or geo.get('1.2')
            if g is None or g['type'] != 'Solid': continue
            lod = lod or g['lod']; sem = g.get('semantics'); vals = sem['values'][0] if sem else None
            for si, surf in enumerate(g['boundaries'][0]):
                st = sem['surfaces'][vals[si]]['type'] if vals is not None and vals[si] is not None else ''
                if st == 'GroundSurface': ground.append(L[surf[0], :2]); continue
                idx = np.concatenate(surf); P = V[idx]; ends = np.cumsum([len(r) for r in surf])
                t = tri3(P, ends)
                if len(t): faces.append(idx[t])
        if not faces: continue
        F = np.concatenate(faces); used, inv = np.unique(F, return_inverse=True); v = L[used]; f = inv.reshape(-1, 3).astype('i4')
        if mv is None: mv = float(v[:, 2].min())
        ps = [Polygon(r) for r in ground if len(r) >= 3]; ps = [p if p.is_valid else p.buffer(0) for p in ps]
        fp = shapely.union_all(ps) if ps else None
        if fp is None or fp.is_empty: fp = shapely.convex_hull(shapely.multipoints(v[:, :2]))
        top = a.get('b3_h_dak_max') or float(v[:, 2].max()); h70 = a.get('b3_h_dak_70p') or top
        out.append(dict(id=str(a.get('identificatie') or bid).rsplit('.', 1)[-1], y=a.get('oorspronkelijkbouwjaar'), roof=a.get('b3_dak_type'), mv=float(mv), top=float(top), h70=float(h70),
                        v=v.astype('f4'), f=f, fp=fp, lod=lod, kas=bool(a.get('b3_kas_warenhuis') or a.get('b3_is_glas_dak'))))
    return out

# ---- the material of each building, as web/src/engine/buildings.ts draws the styles: brick = red-brown walls and grey
# roof tiles; brownstone = darker brick and near-black roofs; concrete = grey-beige panels; modern = render and glass;
# glass = curtain wall; industrial = sheet cladding; civic = stone or brick public building; greenhouse = glass and ridges.
# What a building is for comes from OpenStreetMap's building type (in the Netherlands mostly imported from the BAG).
RES = {'house', 'detached', 'semidetached_house', 'terrace', 'apartments', 'residential', 'bungalow', 'dormitory', 'houseboat', 'farm'}
WORK = {'office', 'commercial', 'retail', 'supermarket', 'hotel', 'kiosk', 'shop'}
PUBLIC = {'school', 'university', 'college', 'kindergarten', 'hospital', 'civic', 'public', 'government', 'sports_hall', 'sports_centre',
          'stadium', 'fire_station', 'police', 'townhall', 'library', 'museum', 'train_station', 'transportation'}
SHED = {'industrial', 'warehouse', 'factory', 'hangar', 'barn', 'farm_auxiliary', 'shed', 'cowshed', 'storage_tank', 'service', 'garage', 'garages'}
CHURCH = {'church', 'chapel', 'cathedral', 'religious', 'mosque', 'synagogue', 'temple', 'monastery'}
LANDMARKS = [(re.compile(p, re.I), s, t) for p, s, t in BAKE.get('landmarks', [])]
def style(y, bt, h, area, roof, name, kas, r):
    for rx, s, t in LANDMARKS:
        if rx.search(name or ''): return s, t
    if kas and h < 14 or bt in ('greenhouse', 'glasshouse'): return 'greenhouse', 0
    y = y if y and 1000 < y < 2100 else None
    if bt in CHURCH or re.search(r'\bkerk\b|kapel|basiliek|moskee|synagoge', name or '', re.I): return ('brick' if (y or 1900) < 1960 or r < .5 else 'civic'), 0
    if bt in SHED: return ('industrial' if area > 250 or r < .5 else 'brick'), 0
    if h > 45: return ('glass' if r < .55 else 'modern'), 0
    if bt in WORK:
        if y and y < 1940: return ('brick' if r < .7 else 'civic'), 0
        if h > 24: return ('glass' if r < .4 else 'modern'), 0
        if area > 1500 and h < 12: return ('industrial' if r < .5 else 'modern'), 0
        return ('modern' if r < .5 else 'brick' if r < .8 else 'concrete'), 0
    if bt in PUBLIC:
        if y and y < 1945: return ('civic' if r < .5 else 'brick'), 0
        if bt in ('sports_hall', 'sports_centre', 'stadium') and area > 800: return 'industrial', 0
        return ('brick' if r < .45 else 'modern' if r < .8 else 'concrete'), 0
    if bt in RES or (not bt or bt == 'yes') and h < 16 and area < 600:
        # houses under a pitched roof: half get the brownstone palette for its near-black roof tiles, the other half brick's greys
        dark = .5 if roof == 'slanted' else .15
        if y and y < 1945: return ('brownstone' if r < dark + .1 else 'brick'), 0
        if y and y < 1975: return (('concrete' if r < .55 else 'brick') if h > 11 else ('brownstone' if r < dark else 'brick')), 0
        if y and y < 2000: return (('brick' if r < .6 else 'concrete') if h > 15 else ('brownstone' if r < dark else 'brick')), 0
        return (('modern' if r < .55 else 'brick' if r < .85 else 'glass') if h > 18 else ('brick' if r < .7 else 'modern')), 0
    if area > 1200 and h < 14: return 'industrial', 0
    if area < 80: return 'brick', 0                                    # garages and sheds: brick in the Netherlands
    return ('brick' if r < .7 else 'modern'), 0

THIS_YEAR = int(time.strftime('%Y'))
def year(y): return int(y) if y and 1200 <= y <= THIS_YEAR else 0
def rnd01(x, n): return (math.sin(x * 12.9898 + n * 78.233) * 43758.5453) % 1.0
class BMesh:
    """As tools/bake/bake.py's: positions, attributes and indices, and per added piece its year and energy label."""
    def __init__(s): s.p = []; s.a = []; s.i = []; s.n = 0; s.y = []
    def add(s, v, base, sty, rnd, idx, top, ox, on, tint=0, yr=0, lb=0):
        q = np.empty((len(v), 4), 'i2'); q[:, 0] = np.clip(np.round((v[:, 0] - ox) * Q), -32767, 32767); q[:, 1] = np.clip(np.round(v[:, 2] * Q), -32767, 32767)
        q[:, 2] = np.clip(np.round(-(v[:, 1] - on) * Q), -32767, 32767); q[:, 3] = np.clip(np.round((v[:, 2] - base) * 8), -32767, 32767)
        a = np.tile(np.array([sty, int(rnd * 255), min(255, int(round(top - base))), tint], 'u1'), (len(v), 1))
        s.p.append(q); s.a.append(a); s.i.append(np.asarray(idx, 'i8').reshape(-1) + s.n); s.n += len(v); s.y.append((len(v), int(yr or 0), int(lb or 0)))
    def years(s, path, k=1):
        """Runs of [vertex count, year] (or, k=2, [count, label]) as uint16 pairs, the layout web/src/engine/tiles.ts reads."""
        if not any(t[k] for t in s.y): return False
        out = []
        for t in s.y:
            c, y = t[0], t[k]
            if out and out[-1][1] == y and out[-1][0] + c < 65536: out[-1][0] += c; continue
            while c >= 65536: out.append([65535, y]); c -= 65535
            out.append([c, y])
        os.makedirs(os.path.dirname(path), exist_ok=True); np.array(out, '<u2').tofile(path); return True
    def secs(s):
        if not s.n: return {}
        i = np.concatenate(s.i).astype('u4'); i = i.astype('u2') if s.n < 65536 else i
        return {'p': np.concatenate(s.p), 'a': np.concatenate(s.a), 'i': i}
def extrude(p, z0, z1, below=4.0):
    p = shapely.geometry.polygon.orient(p); ext = [np.asarray(p.exterior.coords)[:-1, :2]] + [np.asarray(r.coords)[:-1, :2] for r in p.interiors]
    V, I, n = [], [], 0
    for r in ext:
        k = len(r); V.append(np.column_stack([r, np.full(k, z0 - below)])); V.append(np.column_stack([r, np.full(k, z1)])); j = (np.arange(k) + 1) % k; a = np.arange(k)
        I.append(np.column_stack([n + a, n + j, n + k + a, n + j, n + k + j, n + k + a])); n += 2 * k
    v = np.concatenate(ext); t = earcut.triangulate_float64(v, np.cumsum([len(r) for r in ext]).astype('u4')).reshape(-1, 3)
    if len(t): V.append(np.column_stack([v, np.full(len(v), z1)])); I.append(t + n)
    return np.concatenate(V), np.concatenate([x.reshape(-1) for x in I])
def beam(a, b, w, taper=1.0):
    """A square beam from a to b (x, y, z), w wide, narrowing to taper x w at b: 8 corners, 12 triangles."""
    a, b = np.asarray(a, 'f8'), np.asarray(b, 'f8'); d = b - a; L = float(np.linalg.norm(d))
    if L < .05: return None
    d /= L; s = np.cross(d, [0., 0., 1.]); s = s / np.linalg.norm(s) if np.linalg.norm(s) > 1e-3 else np.array([1., 0., 0.]); u = np.cross(s, d)
    V = np.array([c + s * i * h + u * j * h for c, h in ((a, w / 2), (b, w / 2 * taper)) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    F = np.array([0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7, 0, 3, 2, 0, 2, 1, 4, 5, 6, 4, 6, 7])
    return V, F
def obb(p):
    r = shapely.minimum_rotated_rectangle(p)
    if r.geom_type != 'Polygon': return None
    c = np.asarray(shapely.geometry.polygon.orient(r).exterior.coords)[:4, :2]; return c, r.area
def cluster(v, f, g):
    """Vertex-cluster simplification: keeps silhouettes at a fraction of the triangles."""
    key = np.round(v / g).astype('i8'); u, inv_ = np.unique(key, axis=0, return_inverse=True); inv_ = inv_.reshape(-1); cnt = np.bincount(inv_, minlength=len(u)).astype('f8')
    nv = np.column_stack([np.bincount(inv_, weights=v[:, k], minlength=len(u)) / cnt for k in range(3)]); nv[:, 2] = np.where(np.bincount(inv_, weights=(v[:, 2] <= v[:, 2].min() + .01), minlength=len(u)) > 0, v[:, 2].min(), nv[:, 2])
    f2 = inv_[f]; ok = (f2[:, 0] != f2[:, 1]) & (f2[:, 1] != f2[:, 2]) & (f2[:, 0] != f2[:, 2]); f2 = f2[ok]
    if len(f2) < 4 or len(f2) > .9 * len(f): return v, f
    _, ui = np.unique(np.sort(f2, axis=1), axis=0, return_index=True); return nv, f2[np.sort(ui)].astype('i4')
def polys(g):
    for p in shapely.get_parts(g):
        if p.geom_type == 'Polygon' and p.area > 0.05: yield p
        elif p.geom_type in ('MultiPolygon', 'GeometryCollection'): yield from polys(p)

# ---- phase 2: one 1 km tile, from the pickle the main process left for it
def building_tile(key):
    tx, ty = key; ox, on = tx * TILE + 500, ty * TILE + 500
    bs, ov, br = pickle.load(open(os.path.join(JOBS, f'{tx}_{ty}.pkl'), 'rb'))
    B, M = BMesh(), BMesh(); names = {}; info = []; tall = []; cnt = collections.Counter()
    def rec(bounds, z0, top, name):
        k = names.setdefault(name, len(names) + 1) if name else 0
        info.append([round((bounds[0] - ox) * 4), round((bounds[1] - on) * 4), round((bounds[2] - ox) * 4), round((bounds[3] - on) * 4), round(z0 * 4), round(top * 4), k])
    def block(foot, z0, top, sty, r, tint=0, yr=0, lb=0):
        o = obb(foot)
        if o is None: return
        c, ar = o
        if foot.area / max(ar, 1) > 0.72 or foot.area < 350: v, i = extrude(Polygon(c), z0, top, 3)
        else:
            s = foot.simplify(2.5); s = s if (s.is_valid and s.geom_type == 'Polygon') else Polygon(c); v, i = extrude(Polygon(s.exterior), z0, top, 3)
        M.add(v, z0, sty, r, i, top, ox, on, tint, yr, lb); tall.append((v, z0, sty, r, i, top, foot.area, tint, yr, lb))
    for b in bs:
        v = b['v'].astype('f8'); f = b['f']; fp = b['fp']; c = shapely.get_coordinates(fp)
        if not len(c): continue
        z0 = float(height(c[:, 0], c[:, 1]).min()); mv = b['mv']; v[:, 2] = z0 + (v[:, 2] - mv); low = v[:, 2] < z0 + 0.35; v[low, 2] -= 4.0
        h = max(2.0, b['top'] - mv); top = z0 + h; r = rnd01(*c.mean(0)); area = fp.area
        sty_n, tint = style(b['y'], b['bt'], h, area, b['roof'], b['nm'], b['kas'], r); sty = STY[sty_n]
        if np.abs(v[:, :2] - [ox, on]).max() > 2040: continue
        yr, lb = year(b['y']), b['lb']
        B.add(v, z0, sty, r, f, top, ox, on, tint, yr, lb); rec(fp.bounds, z0, top, b['nm']); cnt['lod' + (b['lod'] or '?')] += 1
        if h > 26 or area > 2200 or tint or (len(f) > 300 and h > 14):
            vs, fs = cluster(v, f, 1.1 if h > 60 else 1.5) if len(f) > 120 else (v, f)
            M.add(vs, z0, sty, r, fs, top, ox, on, tint, yr, lb); tall.append((vs, z0, sty, r, fs, top, area, tint, yr, lb))
        else:
            mid = (b['h70'] - mv) if b['roof'] == 'slanted' else h
            for p in polys(fp):
                if p.area > 5: block(p, z0, z0 + max(2.0, mid), sty, r, tint, yr, lb)
    for hgt, cls, name, g in ov:
        h = float(hgt) if hgt and hgt > 2 else (3.0 if g.area < 40 else 6.5 if g.area < 400 else 8.0); r = rnd01(*shapely.get_coordinates(g.centroid)[0])
        for p in polys(g):
            c = shapely.get_coordinates(p); z0 = float(height(c[:, 0], c[:, 1]).min())
            sty_n, tint = style(None, cls or '', h, p.area, '', name or '', False, r); sty = STY[sty_n]
            ps = p.simplify(0.35); ps = ps if (ps.geom_type == 'Polygon' and ps.is_valid) else p
            try: v, t = extrude(ps, z0, z0 + h)
            except Exception: continue
            B.add(v, z0, sty, r, t, z0 + h, ox, on, tint); rec(p.bounds, z0, z0 + h, name or ''); cnt['overture'] += 1
            block(p, z0, z0 + h, sty, r, tint)
    # bridges (bruggen.py): piers up to the deck, pylons, stays, arches and hangers, light grey steel and concrete
    sty, picks = STY['structure'], collections.defaultdict(list)
    for it in br:
        if it[0] == 'pier':
            _, p, top, name = it
            for q in polys(p):
                c = shapely.get_coordinates(q); z0 = float(height(c[:, 0], c[:, 1]).min()) - 1.5
                if top - z0 < 1: continue
                qs = q.simplify(.2); qs = qs if (qs.geom_type == 'Polygon' and qs.is_valid) else q
                try: v, t = extrude(qs, z0, top, 0)
                except Exception: continue
                B.add(v, z0, sty, .5, t, top, ox, on, 9); cnt['pier'] += 1
                if q.area > 25: M.add(v, z0, sty, .5, t, top, ox, on, 9)
        else:
            _, a, b, w, kind, name = it
            r = beam(a, b, w, .75 if kind == 0 else 1.0)
            if r is None: continue
            v, f = r; z0, top = float(v[:, 2].min()), float(v[:, 2].max())
            B.add(v, z0, sty, .5, f, top, ox, on, 9); cnt['beam'] += 1
            if kind in (0, 2, 4):                                      # the stays and hangers are too thin to see from afar
                M.add(v, z0, sty, .5, f, top, ox, on, 9); tall.append((v, z0, sty, .5, f, top, 999, 9, 0, 0))
            if kind in (0, 4): picks[name].append(v)
    for name, vs in picks.items():                                     # a pylon answers a click with its bridge's name
        v = np.concatenate(vs); rec((v[:, 0].min(), v[:, 1].min(), v[:, 0].max(), v[:, 1].max()), float(v[:, 2].min()), float(v[:, 2].max()), name or 'Brug')
    if not B.n: return key, None, [], cnt, (False,) * 4
    nl = [''] * (len(names) + 1)
    for k, v in names.items(): nl[v] = k
    codec.write(f'{OUT}/b/{tx}_{ty}.bin', {'names': nl}, {**B.secs(), 'info': np.clip(np.array(info), -32767, 32767).astype('i2')})
    if M.n: codec.write(f'{OUT}/m/{tx}_{ty}.bin', {}, M.secs())
    flags = (B.years(f'{OUT}/years/b/{tx}_{ty}.bin'), bool(M.n) and M.years(f'{OUT}/years/m/{tx}_{ty}.bin'),
             B.years(f'{OUT}/label/b/{tx}_{ty}.bin', 2), bool(M.n) and M.years(f'{OUT}/label/m/{tx}_{ty}.bin', 2))
    keep = [t for t in tall if t[5] - t[1] > 10 or t[6] > 320]
    return key, (B.n, M.n), keep, cnt, flags

if __name__ == '__main__':
    from multiprocessing import Pool
    import duckdb
    NP = max(2, min(16, (os.cpu_count() or 4) - 4))
    files = sorted(glob.glob(f'{G}/3dbag-lod22/*.city.json.gz'))
    if not files: raise SystemExit('meshes: no LoD2.2 tiles; run fetch_lod22.py first')
    from geo import X0, X1, N0, N1
    BY = collections.defaultdict(list); seen = set(); nb = 0
    with Pool(NP) as p:
        for k, out in enumerate(p.imap_unordered(parse, files)):
            for b in out:
                if b['id'] in seen: continue
                c = b['fp'].centroid
                if not (X0 < c.x < X1 and N0 < c.y < N1): continue   # the 3DBAG's tiles reach past the frame, where there is no ground
                seen.add(b['id']); BY[(math.floor(c.x / TILE), math.floor(c.y / TILE))].append(b); nb += 1
            if k % 20 == 0: log('3DBAG tiles read', k + 1, '/', len(files), 'buildings', nb)
    log('3DBAG buildings', nb)
    allb = [b for bs in BY.values() for b in bs]; allfp = [b['fp'] for b in allb]

    # names and building types from OpenStreetMap, by the building's inner point
    L = pickle.load(open(f'{G}/osm/layers.pkl', 'rb')); ob = [(g, nm or '', bt or '') for g, bt, nm, *_ in L.get('osm_building', []) if nm or (bt and bt != 'yes')]; del L
    for b in allb: b['nm'] = ''; b['bt'] = ''
    if ob:
        tree = shapely.STRtree([g for g, _, _ in ob]); pts = shapely.point_on_surface(np.array(allfp, dtype=object))
        for i, j in zip(*tree.query(pts, predicate='within')):
            b, (_, nm, bt) = allb[i], ob[j]
            if nm and not b['nm']: b['nm'] = nm
            if bt and not b['bt']: b['bt'] = bt
    log('OSM types on', sum(1 for b in allb if b['bt']), 'names on', sum(1 for b in allb if b['nm']))
    # energy labels per pand (energielabels.py): class 1 (A++++) to 11 (G)
    LB = {}
    lf = os.path.join(G, 'ep-online', 'labels.json')
    if os.path.exists(lf): LB = {k: v[0] for k, v in json.load(open(lf))['labels'].items()}
    for b in allb: b['lb'] = LB.get(b['id'], 0)
    log('labels on', sum(1 for b in allb if b['lb']))

    # Overture where no 3DBAG model stands (new builds, sheds the BAG does not hold)
    ovf = f'{G}/overture/building_overture.parquet'
    if not os.path.exists(ovf): ovf = f'{G}/overture/building.parquet'
    rows = duckdb.connect().execute(f"select height, class, name, wkb from read_parquet('{ovf}')").fetchall()
    og = shapely.transform(shapely.from_wkb([bytes(r[3]) for r in rows]), lambda c: np.column_stack(fwd(c[:, 0], c[:, 1])))
    tree = shapely.STRtree(allfp); hit = np.zeros(len(og), bool); hit[tree.query(shapely.point_on_surface(og), predicate='within')[0]] = True
    OV = collections.defaultdict(list)
    for (h, cls, nm, _), g, ht in zip(rows, og, hit):
        if ht or g.area < 12: continue
        c = g.centroid
        if not (X0 < c.x < X1 and N0 < c.y < N1): continue
        OV[(math.floor(c.x / TILE), math.floor(c.y / TILE))].append((h, cls, nm, g))
    log('Overture kept', sum(len(v) for v in OV.values()), 'of', len(rows))

    # bridges (bruggen.py), each shifted by the difference between this ground and the AHN's around it, as bake.py does
    BR = collections.defaultdict(list); bp = os.path.join(G, 'bruggen.pkl')
    if os.path.exists(bp):
        brs = pickle.load(open(bp, 'rb'))['bridges']
        def shift(b, d=None):
            r = b['ring']; return float(np.median(height(r[:, 0], r[:, 1]) - r[:, 2])) if len(r) >= 8 else d
        c0 = [c for c in (shift(b) for b in brs) if c is not None]; c0 = float(np.median(c0)) if c0 else 0.0
        def tkey(x, y): return (math.floor(x / TILE), math.floor(y / TILE))
        for b in brs:
            c = shift(b, c0)
            for p, top in b['piers']:
                q = p.representative_point(); BR[tkey(q.x, q.y)].append(('pier', p, top + c, b['name']))
            for x0, y0, z0, x1, y1, z1, w, k in b['beams']:
                BR[tkey((x0 + x1) / 2, (y0 + y1) / 2)].append(('beam', (x0, y0, z0 + c), (x1, y1, z1 + c), w, int(k), b['name']))
        log('bridges', len(brs), 'pieces', sum(len(v) for v in BR.values()))
    # one pickle a tile for the workers
    shutil.rmtree(JOBS, ignore_errors=True); os.makedirs(JOBS)
    keys = sorted(set(BY) | set(OV) | set(BR))
    for key in keys: pickle.dump((BY.get(key, []), OV.get(key, []), BR.get(key, [])), open(os.path.join(JOBS, f'{key[0]}_{key[1]}.pkl'), 'wb'), protocol=5)
    del BY, OV, allb, allfp
    for d in ['b', 'm', 'l']:
        for fn in glob.glob(f'{OUT}/{d}/*.bin*'): os.remove(fn)
    for d in ['years', 'label']:
        for k in 'bml':
            for fn in glob.glob(f'{OUT}/{d}/{k}/*.bin'): os.remove(fn)
    man = {'b': [], 'm': [], 'l': []}; yrs = {'b': [], 'm': [], 'l': []}; lbs = {'b': [], 'm': [], 'l': []}
    far = collections.defaultdict(list); tot = collections.Counter()
    with Pool(NP) as p:
        for k, (key, r, keep, cnt, (yb, ym, lbb, lbm)) in enumerate(p.imap_unordered(building_tile, keys, chunksize=2)):
            tot.update(cnt); s = f'{key[0]}_{key[1]}'
            if r: man['b'].append(list(key)); tot['bv'] += r[0]; tot['mv'] += r[1]
            if r and r[1]: man['m'].append(list(key))
            if yb: yrs['b'].append(s)
            if ym: yrs['m'].append(s)
            if lbb: lbs['b'].append(s)
            if lbm: lbs['m'].append(s)
            far[(math.floor(key[0] / 4), math.floor(key[1] / 4))] += keep
            if k % 100 == 0: log('tiles', k, '/', len(keys), dict(tot))
    for (tx, ty), items in far.items():
        B = BMesh(); ox, on = tx * 4000 + 2000, ty * 4000 + 2000
        for v, z0, sty, r, i, top, a, tint, yr, lb in items: B.add(v, z0, sty, r, i, top, ox, on, tint, yr, lb)
        if B.n:
            codec.write(f'{OUT}/l/{tx}_{ty}.bin', {}, B.secs()); man['l'].append([tx, ty]); tot['lv'] += B.n
            if B.years(f'{OUT}/years/l/{tx}_{ty}.bin'): yrs['l'].append(f'{tx}_{ty}')
            if B.years(f'{OUT}/label/l/{tx}_{ty}.bin', 2): lbs['l'].append(f'{tx}_{ty}')
    shutil.rmtree(JOBS, ignore_errors=True)
    v = time.strftime('%Y%m%d%H%M')
    if os.path.exists(f'{OUT}/years/meta.json'):
        ym_ = json.load(open(f'{OUT}/years/meta.json')); ym_.update(v=v, tiles=yrs); json.dump(ym_, open(f'{OUT}/years/meta.json', 'w'), separators=(',', ':'))
    if lbs['b']:
        json.dump({'v': v, 'classes': ['A++++', 'A+++', 'A++', 'A+', 'A', 'B', 'C', 'D', 'E', 'F', 'G'], 'tiles': lbs}, open(f'{OUT}/label/meta.json', 'w'), separators=(',', ':'))
    META['tiles'].update(man); json.dump(META, open(f'{OUT}/meta.json', 'w'), separators=(',', ':'))
    log('done', dict(tot), {k: len(v) for k, v in man.items()})
