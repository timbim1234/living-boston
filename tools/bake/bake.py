"""Bake a city into quantized binary tiles for the renderer, from worldwide data: OpenStreetMap, Overture Maps and
open elevation tiles. Adapted from the bake in github.com/seanhorgan/living-kerry and living-dublin (MIT).
The place comes from cities/<CITY>/city.json; what only a local knows comes from the optional bake.json and
areas.geojson beside it (see docs/NEW_CITY.md).

  web/public/city/
    meta.json                     frame constants, tile list, labels, areas
    height.bin                    int16 (1/16 m) terrain grid
    g/{x}_{y}.bin                 ground, 1 km
    f/{x}_{y}.bin                 ground, 4 km far LOD
    b/{x}_{y}.bin  m/  l/         buildings: full, mid, far (4 km)
    t/{x}_{y}.bin                 trees + street lights
"""
import sys, os, json, struct, pickle, gzip, math, time, collections, traceback, re
import numpy as np, shapely, mapbox_earcut as earcut
from shapely.geometry import box, Polygon
from shapely import STRtree
from scipy import ndimage
from rasterio.features import rasterize
from rasterio.transform import Affine
from multiprocessing import Pool
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from geo import *

GEO, OUT = sys.argv[1], sys.argv[2]
# what only someone local knows, all optional: {"fresh": [names of dammed or fresh water], "dense": [area names], "landmarks": [[regex, style, tint]]}
BAKE = json.load(open(os.path.join(CITY_DIR, 'bake.json'), encoding='utf8')) if os.path.exists(os.path.join(CITY_DIR, 'bake.json')) else {}
ONLY = sys.argv[3] if len(sys.argv) > 3 else ''
Q = 16.0
for d in 'gfbmlt': os.makedirs(f'{OUT}/{d}', exist_ok=True)
MAT = {k: i for i, k in enumerate(['land', 'park', 'wood', 'grass', 'pitch', 'cemetery', 'golf', 'beach', 'wetland', 'rock', 'residential', 'commercial', 'industrial', 'campus', 'railyard', 'construction', 'parking', 'plaza', 'aerodrome', 'apron', 'pier', 'seawall', 'track', 'playground', 'scrub', 'reserve', 'pool', 'sidewalk', 'footpath', 'service', 'street', 'avenue', 'highway', 'runway', 'taxiway', 'rail', 'breakwater', 'water', 'deckside', 'busway', 'concourse', 'asphalt', 'clinker', 'paving', 'square', 'cyclepath', 'yard', 'turf', 'hockeyfield', 'sportfield', 'court', 'hardcourt'])}
t0 = time.time()
def log(*a): print(f'[{time.time() - t0:6.1f}]', *a, flush=True)

# ------------------------------------------------------------------ inputs
L = pickle.load(open(GEO + '/osm/layers.pkl', 'rb'))
import duckdb
con = duckdb.connect()
ov = con.execute(f"select subtype, class, name, is_salt, wkb from '{GEO}/overture/water.parquet' where subtype not in ('physical','human_made')").fetchall()
ocean = [to_local(shapely.from_wkb(bytes(r[4]))) for r in ov if r[0] == 'ocean']
ocean = [g if g.is_valid else g.buffer(0) for g in ocean]
inland = [(g, n) for g, w, n, s, td in L['water'] if g.area > 200 and w not in ('wastewater',)]
big_ocean = shapely.union_all(ocean) if ocean else Polygon()
shapely.prepare(big_ocean)
piers = [g for g, k, fl in L['pier'] if fl != 'yes' and g.area > 20]
log('water', len(ocean), len(inland), 'piers', len(piers))

# height grid: smooth DTM from Terrarium, water filled from nearest shore
dtm = np.load(GEO + '/ras/dtm10f.npy'); H10, W10 = dtm.shape; N_END = (TY1 + 1) * TILE
# the measured ground, where a city's recipe put it in <G>/ras/grond.npy (cities/_nl/bake/grond.py: the Dutch AHN at 2.5 m, in
# centimetres NAP), in place of the worldwide one: Terrarium is a surface model in places, with the city's blocks and trees
# in it, metres off. The median of each 10 m cell; a gap (a large building) takes the nearest ground. Kept in grond10.npy.
if os.path.exists(GEO + '/ras/grond.npy') and os.path.exists(GEO + '/ras/grond.json'):
    _g10 = GEO + '/ras/grond10.npy'
    if os.path.exists(_g10) and os.path.getmtime(_g10) >= os.path.getmtime(GEO + '/ras/grond.npy') and np.load(_g10, mmap_mode='r').shape == dtm.shape:
        dtm = np.load(_g10).astype(dtm.dtype)
    else:
        _F = np.load(GEO + '/ras/grond.npy', mmap_mode='r'); _m = json.load(open(GEO + '/ras/grond.json')); FH, FW = _F.shape
        _cx = GX0 + (np.arange(W10) + .5) * 10; _cn = N_END - (np.arange(H10) + .5) * 10; _o = (-3.75, -1.25, 1.25, 3.75)
        _S = np.empty((16, H10, W10), 'f4')
        for q, (dy, dx) in enumerate((dy, dx) for dy in _o for dx in _o):
            jj = np.floor((_m['n1'] - (_cn + dy)) / _m['res']).astype(int); ii = np.floor((_cx + dx - _m['x0']) / _m['res']).astype(int)
            okj, oki = (jj >= 0) & (jj < FH), (ii >= 0) & (ii < FW)
            v = np.asarray(_F[np.clip(jj, 0, FH - 1)[:, None], np.clip(ii, 0, FW - 1)[None, :]], 'f4')
            v[(v <= -32768) | ~(okj[:, None] & oki[None, :])] = np.nan; _S[q] = v / 100
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', RuntimeWarning); g10 = np.nanmedian(_S, axis=0)
        del _S
        hole = ~np.isfinite(g10)
        if hole.all(): g10 = dtm.astype('f4')
        elif hole.any():
            _i = ndimage.distance_transform_edt(hole, return_distances=False, return_indices=True); g10 = g10[_i[0], _i[1]]
        np.save(_g10 + '.part.npy', g10.astype('f4')); os.replace(_g10 + '.part.npy', _g10)
        log('measured ground in place of the worldwide one:', f'{(~hole).mean():.0%} of the cells,', 'median', round(float(np.median(g10)), 2), 'm')
        dtm = g10.astype(dtm.dtype)
    G10 = dtm.astype('f4')
else: G10 = None
T10 = Affine(10, 0, GX0, 0, -10, N_END)
wet_geoms = [g for g in ocean + [g for g, _ in inland] if not g.is_empty]
wet = rasterize([(g, 1) for g in wet_geoms], out_shape=dtm.shape, transform=T10, dtype='u1', all_touched=True).astype(bool) if wet_geoms else np.zeros(dtm.shape, bool)
pier_r = rasterize([(g, 1) for g in piers], out_shape=dtm.shape, transform=T10, dtype='u1').astype(bool) if piers else np.zeros_like(wet)
wet &= ~pier_r
dtm[pier_r & (dtm < 2.2)] = 2.6
if wet.any() and (~wet).any():
    idx = ndimage.distance_transform_edt(wet, return_distances=False, return_indices=True)
    land10 = dtm[idx[0], idx[1]]
else:
    land10 = dtm.copy()
land10 = ndimage.gaussian_filter(land10, 0.9)
land10 = np.maximum(land10, 1.15)
# the measured ground's relief on this ground's level: what lifts the polders to the floor above, smoothed over some 80 m,
# added to the measured ground (rel() below), so a dike stands its own height above the polder beside it
OFF10 = ndimage.gaussian_filter(land10 - G10, 8) if G10 is not None else None
def bil10(A, x, n):
    return ndimage.map_coordinates(A, [(N_END - np.asarray(n, 'f8')) / 10 - .5, (np.asarray(x, 'f8') - GX0) / 10 - .5], order=1, mode='nearest')
gx = GX0 + np.arange(GW) * CELL; gn = GN0 + np.arange(GH) * CELL
HG = ndimage.map_coordinates(land10, np.meshgrid((N_END - gn) / 10 - .5, (gx - GX0) / 10 - .5, indexing='ij'), order=1, mode='nearest').astype('f4')
HG = np.round(HG * Q) / Q
LOWG = ndimage.minimum_filter(ndimage.gaussian_filter(HG, 1), 13); LOWG = ndimage.gaussian_filter(LOWG, 4)
log('height grid', HG.shape, float(HG.min()), float(HG.max()))
def bil(G, x, n):
    fx = np.clip((np.asarray(x) - GX0) / CELL, 0, GW - 1.001); fn = np.clip((np.asarray(n) - GN0) / CELL, 0, GH - 1.001)
    i, j = fx.astype(int), fn.astype(int); a, b = fx - i, fn - j
    return (G[j, i] * (1 - a) + G[j, i + 1] * a) * (1 - b) + (G[j + 1, i] * (1 - a) + G[j + 1, i + 1] * a) * b
def height(x, n): return bil(HG, x, n)
# bridge decks as measured, where a city's recipe put them in <G>/bruggen.pkl (cities/_nl/bake/bruggen.py: the Dutch AHN
# over the BGT's decks, in NAP, with a ring of ground around each bridge). Each bridge is shifted by the difference between
# this ground and its ring, so it lands on its quays. A road, rail or lamp on a deck stands on it; elsewhere a bridge keeps
# the gentle arch below.
DECK = None
if os.path.exists(GEO + '/bruggen.pkl'):
    from scipy.spatial import cKDTree
    _br = pickle.load(open(GEO + '/bruggen.pkl', 'rb'))['bridges']
    def _shift(b, d=None):
        r = b['ring']; return float(np.median(height(r[:, 0], r[:, 1]) - r[:, 2])) if len(r) >= 8 else d
    _c = [c for c in (_shift(b) for b in _br) if c is not None]; C0 = float(np.median(_c)) if _c else 0.0
    _d = [np.column_stack([b['deck'][:, :2], b['deck'][:, 2] + _shift(b, C0), b['deck'][:, 3], np.full(len(b['deck']), _shift(b, C0))]) for b in _br if len(b['deck'])]
    if _d: DECK = np.concatenate(_d); DECK_T = cKDTree(DECK[:, :2]); log('bridge decks', len(_d), 'samples', len(DECK), 'shift', round(C0, 2))
    del _br, _d
# the ground as measured, where a city's recipe put it in <G>/ras/grond.npy (cities/_nl/bake/grond.py: the Dutch AHN at 2.5 m,
# in centimetres NAP): the smooth ground above has no room for the embankment that carries a road up to a bridge
FINE = None
if os.path.exists(GEO + '/ras/grond.npy') and os.path.exists(GEO + '/ras/grond.json'):
    FINE = np.load(GEO + '/ras/grond.npy', mmap_mode='r'); _fm = json.load(open(GEO + '/ras/grond.json'))
    FX0, FN1, FRES = _fm['x0'], _fm['n1'], _fm['res']; log('measured ground', FINE.shape)
def fine_raw(x, n):
    """The measured ground at each point, in metres NAP (NaN where there is none)."""
    x = np.atleast_1d(np.asarray(x, 'f8')); n = np.atleast_1d(np.asarray(n, 'f8'))
    if FINE is None or not len(x): return np.full(len(x), np.nan)
    fx = (x - FX0) / FRES - .5; fy = (FN1 - n) / FRES - .5; H_, W_ = FINE.shape
    i = np.clip(np.floor(fx).astype(int), 0, W_ - 2); j = np.clip(np.floor(fy).astype(int), 0, H_ - 2); a = np.clip(fx - i, 0, 1); b = np.clip(fy - j, 0, 1)
    q = [np.asarray(FINE[j + dj, i + di], 'f8') for dj, di in ((0, 0), (0, 1), (1, 0), (1, 1))]
    v = (q[0] * (1 - a) + q[1] * a) * (1 - b) + (q[2] * (1 - a) + q[3] * a) * b
    return np.where(np.minimum.reduce(q) <= -32768, np.nan, v / 100)
def fine(x, n):
    """The measured ground at each point, on this ground's level by the nearest bridge's shift (NaN where there is none)."""
    v = fine_raw(x, n)
    if DECK is None or not len(v): return v
    _, k = DECK_T.query(np.column_stack([np.atleast_1d(x), np.atleast_1d(n)])); return v + DECK[k, 4]
def rel(x, n):
    """The measured ground at each point with its relief kept, on this ground's level (NaN where there is none)."""
    v = fine_raw(x, n)
    return v + bil10(OFF10, np.atleast_1d(x), np.atleast_1d(n)) if OFF10 is not None and len(v) else v
def deck_at(x, n, lyr=None):
    """The measured deck at each point (NaN where none lies within 2.5 m): of the level nearest lyr, else the highest."""
    x = np.atleast_1d(np.asarray(x, 'f8')); n = np.atleast_1d(np.asarray(n, 'f8')); out = np.full(len(x), np.nan)
    if DECK is None or not len(x): return out
    d, k = DECK_T.query(np.column_stack([x, n]), k=8, distance_upper_bound=2.5)
    for i in range(len(x)):
        ok = np.isfinite(d[i])
        if not ok.any(): continue
        kk = k[i][ok]; lv = DECK[kk, 3]
        kk = kk[lv == (lv[np.argmin(np.abs(lv - lyr))] if lyr is not None else lv.max())]
        out[i] = float(np.median(DECK[kk, 2]))
    return out

# water levels: lakes, ponds and anything the city lists as fresh stay level; water open to the sea follows the tide
def water_level(g):
    b = shapely.get_coordinates(g.exterior if g.geom_type == 'Polygon' else g.geoms[0].exterior); h = height(b[:, 0], b[:, 1]) if len(b) else np.array([2.])
    p10, p60 = np.percentile(h, [8, 60]); return float(p10), float(p60)
FRESH = ('Lake', 'Pond', 'Reservoir', 'Lough', 'Loch', 'Lac ', 'Lago') + tuple(BAKE.get('fresh', []))
def fresh(n): return any(k in (n or '') for k in FRESH)
W_ITEMS = []
for g, n in inland:
    for p in shapely.get_parts(g):
        lo, hi = water_level(p); tidal = False
        if not big_ocean.is_empty and lo < 2.2 and p.area > 3000 and p.distance(big_ocean) < 15:
            tidal = p.buffer(10).intersection(big_ocean).area > 20
        lvl = None if (hi - lo > 5 and p.area > 60000) else max(0.6, lo - 0.5)
        W_ITEMS.append((p, lvl, tidal and not fresh(n), n))
names = [w[3] for w in W_ITEMS if w[2]]; log('tidal inland polys', len(names), [x for x in names if x][:20])
wt_geo = [w[0] for w in W_ITEMS]
ocean_parts = [p for g in ocean for p in shapely.get_parts(g)]
wt_tree, oc_tree, pier_tree = STRtree(wt_geo), STRtree(ocean_parts), STRtree(piers)
area_order = ['residential', 'commercial', 'industrial', 'campus', 'aerodrome', 'railyard', 'cemetery', 'reserve', 'park', 'golf', 'wetland', 'wood', 'scrub', 'grass', 'beach', 'rock', 'construction', 'parking', 'apron', 'plaza', 'track', 'pitch', 'playground', 'pool']
_A = sorted([(p, c, s) for g, c, n, s in L['area'] for p in shapely.get_parts(g) if p.geom_type == 'Polygon' and p.area > 20], key=lambda a: (area_order.index(a[1]), -a[0].area))
AREAS = [(p, c) for p, c, _ in _A]; SPORT = [sp for _, _, sp in _A]; del _A
# a sports ground by its sport (OpenStreetMap's sport=): its surface and the lines the ground shader draws on it in the
# field's own frame (FIELD: centre, long axis, across, length, width; web/src/engine/ground.ts), laid over the surveyed
# surfaces, which often have an artificial pitch as paving
SPORT_MAT = {**{k: 'turf' for k in ('soccer', 'football', 'american_football', 'rugby', 'rugby_union', 'rugby_league', 'gaelic_games')},
             **{k: 'hockeyfield' for k in ('field_hockey', 'hockey')},
             **{k: 'sportfield' for k in ('korfball', 'multi', 'handball', 'lacrosse', 'baseball', 'softball', 'cricket', 'athletics', 'ultimate')},
             **{k: 'court' for k in ('tennis', 'padel', 'squash')},
             **{k: 'hardcourt' for k in ('basketball', 'netball', 'volleyball', 'futsal', 'streetball')},
             **{k: 'beach' for k in ('equestrian', 'beachvolleyball', 'beach_volleyball', 'horse_riding')},
             **{k: 'footpath' for k in ('boules', 'petanque', 'jeu_de_boules')},
             **{k: 'square' for k in ('skateboard', 'roller_skating')}}
def field(poly):
    """The frame of a sports ground: centre, long axis, across, length, width (None if too small or too large to mark)."""
    r = np.asarray(poly.minimum_rotated_rectangle.exterior.coords)[:4, :2]; e1, e2 = r[1] - r[0], r[2] - r[1]; l1, l2 = np.hypot(*e1), np.hypot(*e2)
    if min(l1, l2) < 6 or max(l1, l2) > 127: return None
    u, ln, wd = (e1 / l1, l1, l2) if l1 >= l2 else (e2 / l2, l2, l1)
    return r.mean(0), u, np.array([-u[1], u[0]]), ln, wd
ar_tree = STRtree([a[0] for a in AREAS])
log('areas', len(AREAS))

# ------------------------------------------------------------------ roads
WIDTH = {0: 3.7, 1: 3.6, 2: 3.5, 3: 3.4, 4: 3.2, 5: 3.0, 6: 2.8, 7: 3.0, 8: 2.0, 9: 2.4}
DEFL = {0: 2, 1: 2, 2: 2, 3: 2, 4: 2, 5: 2, 6: 1, 7: 2, 8: 1, 9: 1}
def lanes(s, d):
    try: return max(1, min(6, int(float(s.split(';')[0]))))
    except Exception: return d
# a short tunnel (a cycle path or a street under a road, a railway or a dike: at most 250 m of tunnel in a row, and not under
# water) is kept, to lie in a cutting below the ground (SINK below); a longer one is left out, as before
TUN_OK = set()
_tn = [i for i, r in enumerate(L['road']) if r[4]]
if _tn:
    _par = {i: i for i in _tn}
    def _root(i):
        while _par[i] != i: _par[i] = _par[_par[i]]; i = _par[i]
        return i
    _at = collections.defaultdict(list)
    for i in _tn:
        c = shapely.get_coordinates(L['road'][i][0])
        for e in (c[0], c[-1]): _at[(round(e[0], 1), round(e[1], 1))].append(i)
    for v in _at.values():
        for i in v[1:]: _par[_root(i)] = _root(v[0])
    _ch = collections.defaultdict(list)
    for i in _tn: _ch[_root(i)].append(i)
    _wt = STRtree(wet_geoms) if wet_geoms else None
    for v in _ch.values():
        gs = [L['road'][i][0] for i in v]
        if sum(g.length for g in gs) > 250: continue
        if _wt is not None and any(len(_wt.query(g, predicate='intersects')) for g in gs): continue
        TUN_OK.update(v)
TUN = set()
ROADS = []
for _i, (g, c, link, br, tn, ly, name, ln, ow, svc, ref, sw, hw, ms, lit) in enumerate(L['road']):
    if tn and _i not in TUN_OK: continue
    one = ow in ('yes', '1', '-1')
    d = 1 if link else (DEFL[c] if (not one or c in (0,)) else max(1, DEFL[c] - (1 if c > 3 else 0)))
    n = lanes(ln, d); w = n * WIDTH[c]
    if c == 5: w = max(w, 4.8 if one else 6.4); w += 1.4 if not one else 1.8
    if c in (2, 3, 4) and not link: w += 1.4
    if c == 0 or c == 1: w += 2.0
    if c == 6: w = 3.0 if svc in ('driveway', 'parking_aisle', 'alley', 'drive-through') else 4.2
    if c == 8: w = 2.4 if hw in ('cycleway',) else 1.8
    if c == 7: w = 5.0
    mat = {0: 'highway', 1: 'highway', 2: 'avenue', 3: 'avenue', 4: 'street', 5: 'street', 6: 'service', 7: 'plaza', 8: 'footpath', 9: 'footpath'}[c]
    if hw == 'busway': mat = 'busway'
    try: lyr = int(float(ly))
    except Exception: lyr = 0
    if hw == 'footway' and g.length < 4: continue
    if tn: TUN.add(len(ROADS))
    ROADS.append((g, c, MAT[mat], w, br, lyr, one, n, name, link, lit))
rd_tree = STRtree([r[0] for r in ROADS])
log('short tunnels', len(TUN), 'of', len(_tn))
# surveyed surfaces, where a city's recipe has put them in the layers (L['surface']: polygon, material; the Dutch BGT, for
# one): laid over the ground in this order, the last on top. A street that lies on paved ones is not drawn at its guessed
# width with a pavement beside it, as the surfaces are the street; it keeps a ribbon narrowed to its lanes, for its
# markings, lamps and traffic. After Living Eindhoven's bake (MIT).
SURF_ORDER = ['water', 'land', 'beach', 'wetland', 'scrub', 'grass', 'park', 'wood', 'yard', 'footpath', 'paving', 'square', 'parking', 'clinker', 'cyclepath', 'asphalt']
SURF = [(p, c) for p, c in L.get('surface', []) if c in SURF_ORDER]
sf_tree = STRtree([q[0] for q in SURF]) if SURF else None
ON_SURF = np.zeros(len(ROADS), bool)
if SURF:
    PAVED = np.array([c in ('paving', 'square', 'parking', 'clinker', 'cyclepath', 'asphalt') for _, c in SURF])
    for i, r in enumerate(ROADS):
        g = r[0]; pts = shapely.line_interpolate_point(g, np.linspace(0, g.length, max(3, min(40, int(g.length / 12) + 2))))
        a, b = sf_tree.query(pts, predicate='within'); hit = np.zeros(len(pts), bool); hit[a[PAVED[b]]] = True
        ON_SURF[i] = hit.mean() >= 0.6
    log('surfaces', len(SURF), 'roads on them', int(ON_SURF.sum()), 'of', len(ROADS))
RAILS = [(g, k, br, tn, n, s) for g, k, br, tn, ly, n, s, u in L['rail'] if not tn]
rl_tree = STRtree([r[0] for r in RAILS])
RUN = [(g, k, (float(w) if w.replace('.', '').isdigit() else (45 if k == 'runway' else 22))) for g, k, r, w in L['runway']]
rn_tree = STRtree([r[0] for r in RUN])
log('roads', len(ROADS), 'rails', len(RAILS), 'runways', len(RUN))

# bridge deck profiles: smooth gentle arch above terrain/water (no LiDAR HAG needed)
def profile(g, br, cl=3, lyr=None):
    ll = g.length; m = max(2, int(math.ceil(ll / 8)) + 1); s = np.linspace(0, ll, m)
    p = shapely.get_coordinates(shapely.line_interpolate_point(g, s)); z = height(p[:, 0], p[:, 1])
    if not br: return s, p, z
    zd = deck_at(p[:, 0], p[:, 1], lyr); ok = np.isfinite(zd)
    if ok.sum() >= 2:
        # on the measured deck; an end that runs past it comes down to the ground it starts from
        # neighbouring parts of one deck lie a little apart: a median along the road keeps it from jumping between them
        if ok.sum() >= 5: zd[ok] = ndimage.median_filter(zd[ok], 5, mode='nearest')
        fe = fine(p[[0, -1], 0], p[[0, -1], 1])
        zd[0] = zd[0] if ok[0] else (max(fe[0], z[0] + .3) if np.isfinite(fe[0]) else z[0] + .3)
        zd[-1] = zd[-1] if ok[-1] else (max(fe[1], z[-1] + .3) if np.isfinite(fe[1]) else z[-1] + .3); f = np.isfinite(zd)
        return s, p, np.maximum(np.interp(s, s[f], zd[f]), z + .3)
    u = s / max(ll, 1e-6)
    arch = np.sin(u * math.pi) * min(3.8 if cl <= 2 else 2.2, max(0.8, ll * 0.04))
    return s, p, np.maximum(z + 0.6, z + arch)
PROF = {}
for i, r in enumerate(ROADS):
    if r[4]: PROF[('r', i)] = list(profile(r[0], True, r[1], max(r[5], 1)))
for i, r in enumerate(RAILS):
    if r[2]: PROF[('t', i)] = list(profile(r[0], True, 2))
log('bridges', sum(1 for k in PROF if k[0] == 'r'), sum(1 for k in PROF if k[0] == 't'))
# approaches: a road or railway that goes on from the end of a bridge lies on the measured ground (an embankment, a ramp)
# where that is higher than the smooth ground, and on to the next while it is; drawn as a structure with its sides down to
# the ground. Only from a bridge's end, so a quay beside one is left on the ground with the paving around it.
RAMP = {}
def ramps(tag, arr, geom, bridge, tunnel, ground=None, seeds=()):
    """Lay ways on the measured ground (ground(x, n), fine() by default) where it is higher than the smooth one: on from the
    ends of the bridges, and from each of seeds (ways that lie raised along most of their length, a dike or an embankment)."""
    ground = ground or fine
    ends = collections.defaultdict(list)
    for k, r in enumerate(arr):
        if tunnel(r): continue
        c = shapely.get_coordinates(geom(r))
        for e in (c[0], c[-1]): ends[(round(e[0], 1), round(e[1], 1))].append(k)
    key = lambda q: (round(q[0], 1), round(q[1], 1))
    todo = [(e, 0.0) for k, r in enumerate(arr) if bridge(r) for e in (key(q) for q in shapely.get_coordinates(geom(r))[[0, -1]])]
    seen = set(); made = 0
    def lay(k, e):
        """Lay way k from its end e (None: a seed, raised along most of it); the far end and how high it is there."""
        nonlocal made
        g = geom(arr[k]); ll = g.length
        m = max(2, int(math.ceil(ll / 6)) + 1); s = np.linspace(0, ll, m); p = shapely.get_coordinates(shapely.line_interpolate_point(g, s))
        z = height(p[:, 0], p[:, 1]); lift = ground(p[:, 0], p[:, 1]) - z
        lift = ndimage.median_filter(np.nan_to_num(lift, nan=0.0), 5, mode='nearest')
        c = shapely.get_coordinates(g); near = e is None or key(c[0]) == e
        if e is not None and (lift[0] if near else lift[-1]) < 0.6: return None          # not raised where it leaves the bridge
        up = np.where(lift > 0.3, lift, 0.0); up = ndimage.gaussian_filter1d(up, 1.0, mode='nearest')
        PROF[(tag, k)] = [s, p, z + up]; RAMP[(tag, k)] = z; made += 1
        return [(key(c[-1]), lift[-1], ll)] + ([(key(c[0]), lift[0], ll)] if e is None else []) if near else [(key(c[0]), lift[0], ll)]
    for k in seeds:
        if k in seen or (tag, k) in PROF: continue
        seen.add(k)
        for fe, far, ll in lay(k, None) or []:
            if far >= 0.6: todo.append((fe, 0.0))
    while todo:
        e, run = todo.pop()
        for k in ends.get(e, []):
            if k in seen or bridge(arr[k]) or (tag, k) in PROF: continue
            seen.add(k); out = lay(k, e)
            for fe, far, ll in out or []:
                if far >= 0.6 and run + ll < 600: todo.append((fe, run + ll))
    return made
def raised(arr, geom, skip, built=None):
    """The ways that lie at least 0.8 m above the smooth ground along 60% of their length, on the measured ground with its
    relief kept (rel()): a dike, an embankment. Not one with houses along it (built: an STRtree of them; two or more to
    100 m within 15 m), as they stand on the smooth ground: a dike street stays among its houses."""
    ks = [k for k, r in enumerate(arr) if not skip(k, r) and geom(r).length >= 25]
    if not ks: return []
    gs = np.array([geom(arr[k]) for k in ks], dtype=object); ll = shapely.length(gs); m = np.maximum(2, np.ceil(ll / 6).astype(int) + 1)
    gi = np.repeat(np.arange(len(ks)), m); t = np.concatenate([np.linspace(0, a, b) for a, b in zip(ll, m)])
    P = shapely.get_coordinates(shapely.line_interpolate_point(gs[gi], t)); lift = np.nan_to_num(rel(P[:, 0], P[:, 1]) - height(P[:, 0], P[:, 1]), nan=0.0)
    out = []
    for i, v in enumerate(np.split(lift, np.cumsum(m)[:-1])):
        if (ndimage.median_filter(v, 5, mode='nearest') >= 0.8).mean() < 0.6: continue
        if built is not None and len(built.query(gs[i], predicate='dwithin', distance=15)) >= 2 * max(1.0, ll[i] / 100): continue
        out.append(ks[i])
    return out
_TID = {id(ROADS[k]) for k in TUN}
if FINE is not None:
    nr = ramps('r', ROADS, lambda r: r[0], lambda r: r[4], lambda r: id(r) in _TID)
    nt = ramps('t', RAILS, lambda r: r[0], lambda r: r[2], lambda r: r[3])
    log('approaches on the measured ground', nr, 'roads', nt, 'railways')
if OFF10 is not None:
    _bt = STRtree([b[0] for b in L.get('osm_building', [])]) if L.get('osm_building') else None
    # a road or a service road starts one, not a path: a path up a hill in a park is no dike (it may follow one, from its end)
    _sr = raised(ROADS, lambda r: r[0], lambda k, r: r[1] > 6 or r[4] or k in TUN or ('r', k) in PROF, _bt)
    _st = raised(RAILS, lambda r: r[0], lambda k, r: r[2] or ('t', k) in PROF)
    nr = ramps('r', ROADS, lambda r: r[0], lambda r: r[4], lambda r: id(r) in _TID, rel, _sr)
    nt = ramps('t', RAILS, lambda r: r[0], lambda r: r[2], lambda r: r[3], rel, _st)
    log('dikes and embankments on the measured ground', len(_sr), 'roads', len(_st), 'railways; with the ways on from them', nr, nt)
    del _bt
# a short tunnel lies in a cutting: deep enough under each way that crosses it (4.3 m below a road or railway for traffic, 2.6 m
# for a cycle path or footway, and 0.7 m of deck), and down to it at 1 in 16, on into the ways beyond its ends. The ground
# above is cut open along it but for a roof where a way crosses (CUT, ROOF: drawn in ground_tile, the cutting's walls by
# skirt_edges); the tunnel and the ways down to it are drawn in the cutting (SINK: s, points, z, the ground's z).
SINK = {}; CUT = []; ROOF = []
if TUN:
    SLOPE = 1 / 16
    _ends = collections.defaultdict(list)
    for k, r in enumerate(ROADS):
        if r[4] or k in TUN: continue
        c = shapely.get_coordinates(r[0])
        for e in (c[0], c[-1]): _ends[(round(e[0], 1), round(e[1], 1))].append(k)
    _key = lambda q: (round(q[0], 1), round(q[1], 1))
    def _sample(g, step=4):
        ll = g.length; m = max(2, int(math.ceil(ll / step)) + 1); s = np.linspace(0, ll, m)
        p = shapely.get_coordinates(shapely.line_interpolate_point(g, s)); return s, p, height(p[:, 0], p[:, 1])
    todo = []; _roof = collections.defaultdict(list)
    for k in TUN:
        g = ROADS[k][0]; s, p, zg = _sample(g); zl = np.interp(s, [0, s[-1]], [zg[0], zg[-1]]); req = np.full(len(s), np.inf)
        clr = (2.6 if ROADS[k][1] >= 8 else 4.3) + 0.7
        over = [('r', j, ROADS[j][0], ROADS[j][3] / 2 + 1.5) for j in rd_tree.query(g, predicate='intersects') if j != k and j not in TUN]
        over += [('t', j, RAILS[j][0], 2.5) for j in rl_tree.query(g, predicate='intersects')]
        for tag, j, h, half in over:
            X = shapely.intersection(g, h)
            if X.geom_type not in ('Point', 'MultiPoint'): continue
            for q in shapely.get_coordinates(X):
                sc = g.project(shapely.points(q)); zo = float(height(q[:1], q[1:])[0])
                if (tag, j) in PROF: zo = max(zo, float(np.interp(h.project(shapely.points(q)), PROF[(tag, j)][0], PROF[(tag, j)][2])))
                req = np.minimum(req, zo - clr + SLOPE * np.maximum(0, np.abs(s - sc) - half))
            _roof[k].append(h.intersection(g.buffer(60)).buffer(half, cap_style='flat'))
        if not np.isfinite(req).any(): continue
        z = np.minimum(zl, req); SINK[k] = [s, p, z, zg]
        c = shapely.get_coordinates(g)
        for i_, e in ((0, c[0]), (-1, c[-1])):
            if zg[i_] - z[i_] > 0.05: todo.append((_key(e), float(z[i_]), 0.0))
    while todo:
        e, zE, run = todo.pop()
        for j in _ends.get(e, []):
            if ('r', j) in PROF: continue
            g = ROADS[j][0]; s, p, zg = _sample(g); near = _key(shapely.get_coordinates(g)[0]) == e
            t = s if near else s[-1] - s; zj = np.minimum(zg, zE + SLOPE * t)
            if j in SINK: zj = np.minimum(zj, SINK[j][2])
            if (zg - zj).max() < 0.05 or (j in SINK and np.allclose(zj, SINK[j][2])): continue
            SINK[j] = [s, p, zj, zg]; fi = -1 if near else 0
            if zg[fi] - zj[fi] > 0.05 and run + s[-1] < 200: todo.append((_key(p[fi]), float(zj[fi]), run + s[-1]))
    for k in list(SINK):
        s, p, z, zg = SINK[k]; deep = (zg - z) > 0.25
        if not deep.any(): del SINK[k]; continue
        runs = []; i = 0
        while i < len(deep):
            if deep[i]:
                j = i
                while j + 1 < len(deep) and deep[j + 1]: j += 1
                a, b = max(0, i - 1), min(len(p) - 1, j + 1); runs.append(shapely.LineString(p[a:b + 1]))
                i = j + 1
            else: i += 1
        cut = shapely.union_all([r.buffer(ROADS[k][3] / 2 + 0.4, cap_style='flat') for r in runs])
        roof = shapely.union_all(_roof.get(k, [])) if _roof.get(k) else None
        if roof is not None: cut = cut.difference(roof); ROOF.append(roof)
        if not cut.is_empty: CUT.append(cut)
    log('tunnels and the ways down to them in a cutting', len(SINK), 'cuts', len(CUT))
CUT_T = STRtree(CUT) if CUT else None; ROOF_T = STRtree(ROOF) if ROOF else None
def road_at(x, n):
    """The height of an approach within reach of each point (a lamp beside it), NaN where there is none. A bridge's own lamps
    stand on its deck (deck_at); one in the street under it stays there."""
    x = np.atleast_1d(np.asarray(x, 'f8')); n = np.atleast_1d(np.asarray(n, 'f8')); out = np.full(len(x), np.nan)
    if PROF_T is None or not len(x): return out
    d, k = PROF_T.query(np.column_stack([x, n]), distance_upper_bound=12)
    ok = np.isfinite(d); ok[ok] = d[ok] <= PROF_P[k[ok], 3] + 3; out[ok] = PROF_P[k[ok], 2]; return out   # on its edge, not beside it
PROF_T = None
if RAMP:
    from scipy.spatial import cKDTree
    _hw = lambda k: (ROADS[k[1]][3] if k[0] == 'r' else 3.6) / 2
    PROF_P = np.concatenate([np.column_stack([PROF[k][1], PROF[k][2], np.full(len(PROF[k][2]), _hw(k))]) for k in RAMP]); PROF_T = cKDTree(PROF_P[:, :2])

# ------------------------------------------------------------------ mesh helpers
class Mesh:
    def __init__(s): s.v = []; s.a = []; s.i = []; s.n = 0
    def add(s, xyz, attr, idx):
        s.v.append(xyz); s.a.append(attr); s.i.append(np.asarray(idx, 'i8').reshape(-1) + s.n); s.n += len(xyz)
    def arrays(s, ox, on):
        if not s.n: return None
        v = np.concatenate(s.v); a = np.concatenate(s.a); i = np.concatenate(s.i).astype('u4')
        p = np.empty((len(v), 4), 'i2'); p[:, 0] = np.clip(np.round((v[:, 0] - ox) * Q), -32767, 32767); p[:, 1] = np.clip(np.round(v[:, 2] * Q), -32767, 32767)
        p[:, 2] = np.clip(np.round(-(v[:, 1] - on) * Q), -32767, 32767); p[:, 3] = np.clip(v[:, 3], -32767, 32767)
        return p, a.astype('u1'), i
def write(path, head, secs):
    body = b''; tab = {}
    for k, a in secs.items():
        if a is None: continue
        b = np.ascontiguousarray(a).tobytes(); tab[k] = [len(body), a.size, a.dtype.str[1:], int(a.shape[-1]) if a.ndim > 1 else 1]; body += b + b'\0' * (-len(b) % 4)
    h = json.dumps({**head, 's': tab}, separators=(',', ':'), ensure_ascii=True).encode(); h += b' ' * (-len(h) % 4)
    d = struct.pack('<4sI', b'LBT1', len(h)) + h + body
    with open(path + '.gz', 'wb') as f: f.write(gzip.compress(d, 6))
def secs(prefix, mesh, ox, on):
    r = mesh.arrays(ox, on)
    if r is None: return {}
    p, a, i = r
    if len(p) < 65536: i = i.astype('u2')
    return {prefix + 'p': p, prefix + 'a': a, prefix + 'i': i}
def tri_poly(p):
    ext = np.asarray(p.exterior.coords)[:-1, :2]; rings = [ext] + [np.asarray(r.coords)[:-1, :2] for r in p.interiors]
    v = np.concatenate(rings); e = np.cumsum([len(r) for r in rings]).astype('u4')
    return v, earcut.triangulate_float64(v, e).reshape(-1, 3)
def polys(g):
    if g is None or g.is_empty: return
    for p in shapely.get_parts(g):
        if p.geom_type == 'Polygon' and p.area > 0.05: yield p
        elif p.geom_type == 'GeometryCollection': yield from polys(p)
def grid_cells(x0, n0, size, k):
    s = size / k; i, j = np.meshgrid(np.arange(k), np.arange(k)); i, j = i.ravel(), j.ravel()
    return shapely.box(x0 + i * s, n0 + j * s, x0 + (i + 1) * s, n0 + (j + 1) * s)
def _fatt(v, mat, rnd, fr):
    A = np.tile([mat, 128, 0, rnd], (len(v), 1))
    if fr is None: return A, np.zeros(len(v))
    c, u, nr, ln, wd = fr; d = v[:, :2] - c; a = d @ u; b = d @ nr
    A[:, 1] = np.clip(np.round((b / (wd / 2) + 1) * 127.5), 0, 255); A[:, 2] = min(255, round(wd * 2)); A[:, 3] = min(255, round(ln * 2))
    return A, a * 4
def drape(mesh, g, cells, ctree, mat, hf, rnd=0, fr=None):
    for p in polys(g):
        hit = ctree.query(p, predicate='intersects')
        if not len(hit): continue
        shapely.prepare(p)
        full = shapely.contains_properly(p, cells[hit])
        for c in hit[full]:
            v = shapely.get_coordinates(cells[c])[:4]; z = hf(v[:, 0], v[:, 1]); A, al = _fatt(v, mat, rnd, fr)
            mesh.add(np.column_stack([v, z, al]), A, [0, 1, 2, 0, 2, 3])
        for q in shapely.intersection(p, cells[hit[~full]]):
            for r in polys(q):
                try: v, t = tri_poly(r)
                except Exception: continue
                if not len(t): continue
                A = v[t]; cr = (A[:, 1, 0] - A[:, 0, 0]) * (A[:, 2, 1] - A[:, 0, 1]) - (A[:, 1, 1] - A[:, 0, 1]) * (A[:, 2, 0] - A[:, 0, 0])
                t = np.where((cr < 0)[:, None], t[:, ::-1], t)
                A, al = _fatt(v, mat, rnd, fr); mesh.add(np.column_stack([v, hf(v[:, 0], v[:, 1]), al]), A, t)
def densify(c, step):
    d = np.hypot(*np.diff(c, axis=0).T); n = np.maximum(1, np.ceil(d / step).astype(int)); out = [c[0]]
    for k in range(len(d)):
        for j in range(1, n[k] + 1): out.append(c[k] + (c[k + 1] - c[k]) * (j / n[k]))
    return np.asarray(out)
def ribbon(mesh, c, w, mat, z, info=0, cap=True, along0=0.0, skirt=0.0, skmat=None):
    if len(c) < 2: return
    d = np.diff(c, axis=0); ln = np.hypot(d[:, 0], d[:, 1]); ok = ln > 0.02
    if not ok.all():
        keep = np.concatenate([[True], ok]); c, z = c[keep], z[keep]
        if np.ndim(skirt): skirt = np.asarray(skirt)[keep]
        if len(c) < 2: return
        d = np.diff(c, axis=0); ln = np.hypot(d[:, 0], d[:, 1])
    u = d / ln[:, None]; nrm = np.column_stack([-u[:, 1], u[:, 0]]); a = np.vstack([nrm[:1], nrm]); b = np.vstack([nrm, nrm[-1:]])
    m = a + b; ml = np.hypot(m[:, 0], m[:, 1]); m = np.where(ml[:, None] < 0.3, b, m / np.maximum(ml, 1e-6)[:, None])
    k = np.clip(1 / np.maximum((m * b).sum(1), 0.5), 1, 1.8)[:, None]; hw = w / 2
    l, r = c + m * hw * k, c - m * hw * k; s = along0 + np.concatenate([[0], np.cumsum(ln)]); sv = np.mod(s, 8000) * 4
    if s[-1] - s[0] < 8000 and sv[-1] < sv[0]: sv = s * 4 - (s[0] // 8000) * 32000
    N = len(c); w8 = min(255, int(round(w * 4)))
    v = np.empty((2 * N, 4)); v[0::2, :2] = l; v[1::2, :2] = r; v[0::2, 2] = v[1::2, 2] = z; v[0::2, 3] = v[1::2, 3] = sv
    at = np.empty((2 * N, 4)); at[:] = [mat, 0, w8, info]; at[0::2, 1] = 0; at[1::2, 1] = 255
    i = np.arange(N - 1) * 2; idx = np.column_stack([i + 1, i + 3, i, i, i + 3, i + 2])
    mesh.add(v, at, idx)
    if cap:
        for e, sg in ((0, -1), (N - 1, 1)):
            dirv = u[0 if e == 0 else -1] * sg; nv = np.array([-dirv[1], dirv[0]]); th = np.linspace(0, math.pi, 5)
            pts = c[e] + hw * (np.outer(np.cos(th), nv) * -1 + np.outer(np.sin(th), dirv)); V = np.column_stack([pts, np.full(5, z[e]), np.full(5, sv[e])])
            ac = np.tile([mat, 128, w8, info], (5, 1)); ac[:, 1] = np.clip(127.5 - 127.5 * np.cos(th) * 1, 0, 255)
            mesh.add(V, ac, [0, 1, 2, 0, 2, 3, 0, 3, 4])
    if np.any(skirt):
        for side, sg in ((l, 1), (r, -1)):
            V = np.empty((2 * N, 4)); V[0::2, :2] = V[1::2, :2] = side; V[0::2, 2] = z + (0.75 if skmat is not None else 0); V[1::2, 2] = z - skirt; V[:, 3] = 0
            A = np.tile([skmat if skmat is not None else MAT['deckside'], 128, 0, 0], (2 * N, 1)); j = np.arange(N - 1) * 2
            I = np.column_stack([j, j + 1, j + 2, j + 1, j + 3, j + 2]) if sg > 0 else np.column_stack([j, j + 2, j + 1, j + 1, j + 2, j + 3]); mesh.add(V, A, I)
        V = np.empty((2 * N, 4)); V[0::2, :2] = l; V[1::2, :2] = r; V[0::2, 2] = V[1::2, 2] = z - skirt; V[:, 3] = 0
        mesh.add(V, np.tile([MAT['deckside'], 128, 0, 0], (2 * N, 1)), np.column_stack([i, i + 3, i + 1, i, i + 2, i + 3]))
def clip_lines(g, bx):
    r = shapely.intersection(g, bx)
    for p in shapely.get_parts(r):
        if p.geom_type == 'LineString' and p.length > 0.1: yield p
        elif p.geom_type in ('MultiLineString', 'GeometryCollection'): yield from clip_lines(p, bx)
def land_water(bx, simp=0):
    oc = shapely.union_all([shapely.intersection(ocean_parts[k], bx) for k in oc_tree.query(bx, predicate='intersects')] or [Polygon()])
    wt, tid = [], []
    for k in wt_tree.query(bx, predicate='intersects'):
        q = shapely.intersection(wt_geo[k], bx)
        if q.is_empty: continue
        (tid if W_ITEMS[k][2] else wt).append((q, k))
    oc = shapely.union_all([oc] + [q for q, _ in tid]); inl = shapely.union_all([q for q, _ in wt] or [Polygon()])
    pr = shapely.union_all([shapely.intersection(piers[k], bx) for k in pier_tree.query(bx, predicate='intersects')] or [Polygon()])
    if simp: oc, inl = oc.simplify(simp), inl.simplify(simp); oc = oc if oc.is_valid else oc.buffer(0); inl = inl if inl.is_valid else inl.buffer(0)
    land = bx.difference(oc).difference(inl)
    return land, oc, inl, wt, pr
def skirt_edges(mesh, g, bx, hf, depth, mat, shallow=None):
    x0, n0, x1, n1 = bx.bounds
    for p in polys(g):
        for r in [p.exterior] + list(p.interiors):
            c = np.asarray(shapely.geometry.polygon.orient(Polygon(r)).exterior.coords)[:, :2]
            if r is not p.exterior: c = c[::-1]
            m = (c[1:] + c[:-1]) / 2; e = 0.02
            on = (abs(m[:, 0] - x0) < e) | (abs(m[:, 0] - x1) < e) | (abs(m[:, 1] - n0) < e) | (abs(m[:, 1] - n1) < e)
            k = np.where(~on)[0]
            if not len(k): continue
            a, b = c[k], c[k + 1]; za, zb = hf(a[:, 0], a[:, 1]), hf(b[:, 0], b[:, 1]); n = len(k); V = np.empty((4 * n, 4)); V[:, 3] = 0
            dp = np.full(n, float(depth))
            if shallow is not None: dp[shapely.intersects(shallow, shapely.points(m[k]))] = 0.7     # a tunnel's roof: its edge, not a wall
            V[0::4] = np.column_stack([a, za, 0 * za]); V[1::4] = np.column_stack([b, zb, 0 * zb]); V[2::4] = np.column_stack([a, za - dp, 0 * za]); V[3::4] = np.column_stack([b, zb - dp, 0 * zb])
            o = np.arange(n) * 4; mesh.add(V, np.tile([mat, 128, 0, 0], (4 * n, 1)), np.column_stack([o, o + 2, o + 1, o + 1, o + 2, o + 3]))

def ground_tile(tx, ty):
    x0, n0 = tx * TILE, ty * TILE; bx = box(x0, n0, x0 + TILE, n0 + TILE)
    if not bx.intersects(LIMIT): return None
    land, oc, inl, wt, pr = land_water(bx)
    roof = None
    if CUT_T is not None:
        hit = CUT_T.query(bx, predicate='intersects')
        if len(hit): land = land.difference(shapely.union_all([CUT[h] for h in hit])); land = land if land.is_valid else land.buffer(0)
        hit = ROOF_T.query(bx, predicate='intersects') if ROOF_T is not None else []
        if len(hit): roof = shapely.union_all([ROOF[h] for h in hit]).buffer(0.3); shapely.prepare(roof)
    hasland = not land.is_empty and land.area > 1 or pr.area > 1
    if not hasland and inl.area < 1: return None
    cells = grid_cells(x0, n0, TILE, 32); ct = STRtree(cells)
    base, ov_, st, wa = Mesh(), Mesh(), Mesh(), Mesh()
    drape(base, land, cells, ct, MAT['land'], height)
    skirt_edges(base, land, bx, height, 7, MAT['seawall'], roof)
    po = pr.difference(land).buffer(0)
    pz = lambda x, n: np.maximum(height(x, n), 2.5)
    if not po.is_empty: drape(base, po, cells, ct, MAT['pier'], pz); skirt_edges(base, po, bx, pz, 1.6, MAT['pier'])
    for q, k in wt:
        lvl = W_ITEMS[k][1]; hf = (lambda x, n, l=lvl: np.full(np.shape(x), l)) if lvl is not None else (lambda x, n: np.maximum(bil(LOWG, x, n) - 0.4, 0.75))
        drape(wa, q.buffer(0), cells, ct, MAT['water'], hf)
    seen_land = land if land.area < TILE * TILE - 1 else None
    byc = collections.defaultdict(list)
    for k in ar_tree.query(bx, predicate='intersects'): byc[AREAS[k][1]].append(k)
    ON_TOP = ('track', 'pitch', 'playground', 'pool')
    for c in area_order:
        if c in ON_TOP: continue
        for k in sorted(byc.get(c, [])):
            q = shapely.intersection(AREAS[k][0], bx)
            if seen_land is not None and not q.is_empty: q = shapely.intersection(q, seen_land)
            drape(ov_, q, cells, ct, MAT[c], height, rnd=k % 256)
    if SURF:
        bys = collections.defaultdict(list)
        for k in sf_tree.query(bx, predicate='intersects'): bys[SURF[k][1]].append(SURF[k][0])
        over = None
        for c in reversed(SURF_ORDER):
            if c not in bys: continue
            q = shapely.intersection(shapely.union_all(bys[c]), bx)
            if seen_land is not None and not q.is_empty: q = shapely.intersection(q, seen_land)
            if over is not None and not q.is_empty: q = q.difference(over)
            bys[c] = q; over = q if over is None else shapely.union(over, q)
        for c in SURF_ORDER:
            if c in bys and not bys[c].is_empty: drape(ov_, bys[c], cells, ct, MAT[c], height)
    for c in ON_TOP:                        # sports grounds over the surveyed surfaces, with their lines
        for k in sorted(byc.get(c, [])):
            q = shapely.intersection(AREAS[k][0], bx)
            if seen_land is not None and not q.is_empty: q = shapely.intersection(q, seen_land)
            mt = SPORT_MAT.get(SPORT[k].split(';')[0].strip(), c) if c == 'pitch' else c
            fr = field(AREAS[k][0]) if mt in ('turf', 'hockeyfield', 'sportfield', 'court', 'hardcourt') else None
            if fr is None and mt in ('turf', 'hockeyfield', 'sportfield'): mt = 'pitch'
            drape(ov_, q, cells, ct, MAT[mt], height, rnd=k % 256, fr=fr)
    rk = [k for k in rd_tree.query(bx.buffer(20), predicate='intersects')]
    surf = sorted([k for k in rk if not ROADS[k][4] and ('r', k) not in RAMP and k not in SINK and k not in TUN], key=lambda k: (-ROADS[k][1], k))
    def pieces(k):
        g = ROADS[k][0]
        for p in clip_lines(g, bx.buffer(0.01)):
            c = densify(shapely.get_coordinates(p)[:, :2], 24); s0 = float(shapely.line_locate_point(g, shapely.points(c[0]))); yield c, s0
    P = {k: list(pieces(k)) for k in surf}
    for k in surf:
        _, cl, mat, w, _, _, one, nl, _, link, _ = ROADS[k]
        if cl in (2, 3, 4, 5) and not link and not ON_SURF[k]:
            for c, s0 in P[k]: ribbon(ov_, c, w + (3.6 if cl < 5 else 2.6), MAT['sidewalk'], height(c[:, 0], c[:, 1]))
    for k in surf:
        _, cl, mat, w, _, _, one, nl, _, link, _ = ROADS[k]; info = min(nl, 15) | (16 if one else 0) | (32 if link else 0)
        if ON_SURF[k]:
            if cl > 5: continue
            w = max(2.8, nl * WIDTH[cl] - 0.3)
        for c, s0 in P[k]: ribbon(ov_, c, w, mat, height(c[:, 0], c[:, 1]), info, along0=s0)
    for k in rn_tree.query(bx.buffer(40), predicate='intersects'):
        g, kd, w = RUN[k]
        if kd == 'taxiway':
            for p in clip_lines(g, bx): c = densify(shapely.get_coordinates(p)[:, :2], 24); ribbon(ov_, c, w, MAT['taxiway'], height(c[:, 0], c[:, 1]))
    for k in rn_tree.query(bx.buffer(40), predicate='intersects'):
        g, kd, w = RUN[k]
        if kd == 'runway':
            for p in clip_lines(g, bx): c = densify(shapely.get_coordinates(p)[:, :2], 24); ribbon(ov_, c, max(w, 30), MAT['runway'], height(c[:, 0], c[:, 1]), 0, cap=False, along0=float(shapely.line_locate_point(g, shapely.points(c[0]))))
    for k in rl_tree.query(bx, predicate='intersects'):
        g, kd, br, tn, nm, sv = RAILS[k]
        if br or ('t', k) in RAMP: continue
        for p in clip_lines(g, bx): c = densify(shapely.get_coordinates(p)[:, :2], 24); ribbon(ov_, c, 3.0, MAT['rail'], height(c[:, 0], c[:, 1]), 1 if kd in ('light_rail', 'tram') else 0, cap=False, along0=float(shapely.line_locate_point(g, shapely.points(c[0]))))
    for tag, arr, tree in (('r', ROADS, rd_tree), ('t', RAILS, rl_tree)):
        for k in tree.query(bx, predicate='intersects'):
            if (tag, k) not in PROF: continue
            s, p, z = PROF[(tag, k)]; m = p[len(p) // 2]
            if not (x0 <= m[0] < x0 + TILE and n0 <= m[1] < n0 + TILE): continue
            if tag == 'r': w, mat, info = ROADS[k][3], ROADS[k][2], min(ROADS[k][7], 15) | (16 if ROADS[k][6] else 0); cl = ROADS[k][1]
            else: w, mat, info, cl = 3.6, MAT['rail'], 0, 2
            sw_ = cl in (2, 3, 4, 5) and tag == 'r'
            sk = 1.2 if cl < 6 else 0.5
            if (tag, k) in RAMP: sk = np.maximum(sk, z - RAMP[(tag, k)] + 0.3)    # an embankment's side, down to the ground
            ribbon(st, p, w + (2.4 if sw_ else 0.8), MAT['sidewalk'] if sw_ else MAT['deckside'], z - 0.12, cap=False, skirt=sk, skmat=MAT['deckside'] if cl < 6 else None)
            ribbon(st, p, w, mat, z + 0.05, info, cap=False)
    for k in rd_tree.query(bx, predicate='intersects'):
        if k not in SINK: continue
        s, p, z, zg = SINK[k]; m = p[len(p) // 2]
        if not (x0 <= m[0] < x0 + TILE and n0 <= m[1] < n0 + TILE): continue
        _, cl, mat, w, _, _, one, nl, _, link, _ = ROADS[k]
        ribbon(st, p, w + 1.0, MAT['sidewalk'], z - 0.06, cap=False)          # the cutting's floor, from wall to wall
        ribbon(st, p, w, mat, z + 0.02, min(nl, 15) | (16 if one else 0), cap=False)
    S_ = {**secs('b', base, x0 + 500, n0 + 500), **secs('o', ov_, x0 + 500, n0 + 500), **secs('s', st, x0 + 500, n0 + 500), **secs('w', wa, x0 + 500, n0 + 500)}
    if not S_: return None
    write(f'{OUT}/g/{tx}_{ty}.bin', {}, S_)
    return (tx, ty, base.n, ov_.n, st.n)

def far_tile(tx, ty):
    SZ = 4000; x0, n0 = tx * SZ, ty * SZ; bx = box(x0, n0, x0 + SZ, n0 + SZ)
    if not bx.intersects(LIMIT): return None
    bx = bx.intersection(LIMIT)
    land, oc, inl, wt, pr = land_water(bx, 6)
    if land.is_empty and inl.is_empty: return None
    cells = grid_cells(x0, n0, SZ, 32); ct = STRtree(cells); base, ov_, wa = Mesh(), Mesh(), Mesh()
    drape(base, land, cells, ct, MAT['land'], height); skirt_edges(base, land, bx, height, 7, MAT['seawall'])
    for q, k in wt:
        if q.area < 3000: continue
        lvl = W_ITEMS[k][1]; hf = (lambda x, n, l=lvl: np.full(np.shape(x), l)) if lvl is not None else (lambda x, n: np.maximum(bil(LOWG, x, n) - 0.4, 0.75))
        drape(wa, q.simplify(5).buffer(0), cells, ct, MAT['water'], hf)
    byc = collections.defaultdict(list)
    for k in ar_tree.query(bx, predicate='intersects'):
        if AREAS[k][0].area > 4000 and AREAS[k][1] not in ('parking', 'pitch', 'track', 'playground', 'pool') or AREAS[k][0].area > 15000: byc[AREAS[k][1]].append(k)
    for c in area_order:
        for k in byc.get(c, []):
            g = AREAS[k][0].simplify(8); q = shapely.intersection(g if g.is_valid else g.buffer(0), bx); q = shapely.intersection(q, land); drape(ov_, q, cells, ct, MAT[c], height, rnd=k % 256)
    for k in sorted(rd_tree.query(bx, predicate='intersects'), key=lambda k: -ROADS[k][1]):
        g, cl, mat, w, br, ly, one, nl, _, link, _ = ROADS[k]
        if cl > 4 or k in TUN: continue
        for p in clip_lines(g.simplify(4), bx):
            c = densify(shapely.get_coordinates(p)[:, :2], 125); z = height(c[:, 0], c[:, 1])
            if ('r', k) in PROF: s, pp, zz = PROF[('r', k)]; z = np.maximum(z, np.interp([shapely.line_locate_point(g, shapely.points(q)) for q in c], s, zz))
            ribbon(ov_, c, w + (2.5 if cl < 4 else 1.0), mat, z, min(nl, 15) | (16 if one else 0), cap=False)
    for k in rl_tree.query(bx, predicate='intersects'):
        if RAILS[k][0].length < 40 or RAILS[k][5]: continue
        for p in clip_lines(RAILS[k][0].simplify(4), bx): c = densify(shapely.get_coordinates(p)[:, :2], 125); ribbon(ov_, c, 4, MAT['rail'], height(c[:, 0], c[:, 1]), 0, cap=False)
    for k in rn_tree.query(bx, predicate='intersects'):
        g, kd, w = RUN[k]
        for p in clip_lines(g, bx): c = densify(shapely.get_coordinates(p)[:, :2], 125); ribbon(ov_, c, w, MAT[kd], height(c[:, 0], c[:, 1]), 0, cap=False)
    S_ = {**secs('b', base, x0 + 2000, n0 + 2000), **secs('o', ov_, x0 + 2000, n0 + 2000), **secs('w', wa, x0 + 2000, n0 + 2000)}
    if not S_: return None
    write(f'{OUT}/f/{tx}_{ty}.bin', {}, S_)
    return (tx, ty, base.n, ov_.n)

# ------------------------------------------------------------------ buildings, areas, trees & lights
LIMIT = box(X0, N0, X1, N1)
STY = {k: i for i, k in enumerate(['wood', 'brick', 'brownstone', 'stone', 'concrete', 'glass', 'industrial', 'civic', 'structure', 'modern', 'greenhouse'])}
# named areas, drawn by someone local in cities/<id>/areas.geojson (polygons with a "name"). Without the file the
# 2.5 km about the centre is one area named after the city, so a first bake still has a lit, built-up middle.
areas_path = os.path.join(CITY_DIR, 'areas.geojson')
HOODS = []
if os.path.exists(areas_path):
  for f in json.load(open(areas_path, encoding='utf8'))['features']:
      g = to_local(shapely.geometry.shape(f['geometry'])); g = g if g.is_valid else g.buffer(0)
      HOODS.append((f['properties'].get('name') or '?', g))
else:
    HOODS.append((CITY['name'], shapely.Point(0, 0).buffer(2500)))
HTREE = STRtree([g for _, g in HOODS])
# areas built up enough for town streets and lamps: the city's list, or every named area
TOWNS = set(BAKE.get('dense') or [n for n, _ in HOODS])

def parse_num(s):
    m = re.search(r'[\d.]+', str(s or ''))
    return float(m.group(0)) if m else None

# OSM buildings lookup for heights, levels, names, and building type
OB = []
for g, btype, nm, ht, lv, rs in L.get('osm_building', []):
    h = parse_num(ht)
    fl = parse_num(lv)
    if h is None and fl: h = fl * 3.2 + 1.2
    OB.append((g, g.representative_point(), btype or '', nm or '', h, fl, rs or ''))
OTREE = STRtree([x[1] for x in OB]) if OB else None

# A city may give its buildings a 'year' column (when built): the tiles then carry years/ for the city-in-a-year view
# and a 'label' column (energy label, 1 A++++ to 11 G): the tiles then carry label/ for colouring the buildings by it
_cols = [c[0] for c in con.execute(f"describe select * from '{GEO}/overture/building.parquet'").fetchall()]; HAS_YEAR = 'year' in _cols; HAS_LABEL = 'label' in _cols
rows = con.execute(f"select height, num_floors, min_height, roof_shape, subtype, class, has_parts, name, wkb, {'year' if HAS_YEAR else 'null'}, {'label' if HAS_LABEL else 'null'} from '{GEO}/overture/building.parquet'").fetchall()
bg = shapely.from_wkb([bytes(r[8]) for r in rows]) if rows else np.array([], dtype=object)
if len(bg):
    bg = shapely.transform(bg, lambda c: np.column_stack(fwd(c[:, 0], c[:, 1])))
cent = shapely.get_coordinates(shapely.centroid(bg)) if len(bg) else np.zeros((0, 2))
bt = np.floor(cent / TILE).astype(int) if len(bg) else np.zeros((0, 2), int)
BYT = collections.defaultdict(list)
for k, (a, b) in enumerate(bt): BYT[(int(a), int(b))].append(k)
BAREA = shapely.area(bg) if len(bg) else np.zeros(0)
log('overture buildings', len(rows), 'osm buildings', len(OB), 'areas', len(HOODS))

def hood_at(x, n):
    r = HTREE.query(shapely.points(x, n), predicate='within'); return HOODS[r[0]][0] if len(r) else ''

def style(hood, h, area, cls, sub, rnd):
    if cls in ('greenhouse', 'glasshouse') and h < 14: return 'greenhouse'
    if cls in ('industrial', 'warehouse', 'factory', 'hangar', 'farm_auxiliary', 'barn', 'cowshed', 'shed') or sub == 'industrial' or sub == 'agricultural': return 'industrial'
    if cls in ('church', 'cathedral', 'chapel', 'abbey', 'castle', 'civic', 'government', 'library', 'museum', 'courthouse', 'university', 'college', 'school', 'hospital', 'public', 'train_station') or sub in ('civic', 'religious', 'education', 'medical'):
        return 'stone' if cls in ('church', 'cathedral', 'chapel', 'abbey', 'castle', 'courthouse', 'museum') else ('modern' if h > 16 and rnd < .4 else 'civic')
    if h > 22: return 'modern' if rnd < .5 else ('glass' if rnd < .8 else 'stone')
    if hood in TOWNS:
        if area > 1200 and h < 13: return 'industrial' if rnd < .4 else 'modern'
        if h > 11: return 'stone' if rnd < .45 else ('brick' if rnd < .75 else 'modern')
        return 'wood' if rnd < .55 else ('stone' if rnd < .82 else 'brick')
    if area > 900 and h < 11: return 'industrial' if rnd < .7 else 'concrete'
    if h < 12 and area < 450: return 'wood' if rnd < .88 else 'stone'
    return 'stone' if rnd < .5 else ('modern' if rnd < .8 else 'brick')

# Named landmarks get their own materials (tints: 3 white steeple or tower, 9 white structure): bake.json "landmarks"
LANDMARKS = [(re.compile(p, re.I), sty, tint) for p, sty, tint in BAKE.get('landmarks', [])]
def landmark(nm):
    for rx, sty, tint in LANDMARKS:
        if rx.search(nm or ''): return sty, tint
    return None

def rnd01(x, n): return (math.sin(x * 12.9898 + n * 78.233) * 43758.5453) % 1.0
class BMesh:
    def __init__(s): s.p = []; s.a = []; s.i = []; s.n = 0; s.y = []
    def add(s, v, base, sty, rnd, idx, top, ox, on, tint=0, yr=0, lb=0):
        q = np.empty((len(v), 4), 'i2'); q[:, 0] = np.clip(np.round((v[:, 0] - ox) * Q), -32767, 32767); q[:, 1] = np.clip(np.round(v[:, 2] * Q), -32767, 32767)
        q[:, 2] = np.clip(np.round(-(v[:, 1] - on) * Q), -32767, 32767); q[:, 3] = np.clip(np.round((v[:, 2] - base) * 8), -32767, 32767)
        a = np.tile(np.array([sty, int(rnd * 255), min(255, int(round(top - base))), tint], 'u1'), (len(v), 1))
        s.p.append(q); s.a.append(a); s.i.append(np.asarray(idx, 'i8').reshape(-1) + s.n); s.n += len(v); s.y.append((len(v), int(yr or 0), int(lb or 0)))
    def years(s, path, k=1):
        """Write runs of [vertex count, year] (or, k=2, [count, label]) as uint16 pairs, the layout the client reads; False when none is known."""
        if not any(t[k] for t in s.y): return False
        out = []
        for t in s.y:
            c, y = t[0], t[k]
            if out and out[-1][1] == y and out[-1][0] + c < 65536: out[-1][0] += c; continue
            while c >= 65536: out.append([65535, y]); c -= 65535
            out.append([c, y])
        os.makedirs(os.path.dirname(path), exist_ok=True); np.array(out, '<u2').tofile(path); return True
    def secs(s, pre=''):
        if not s.n: return {}
        i = np.concatenate(s.i).astype('u4'); i = i.astype('u2') if s.n < 65536 else i
        return {pre + 'p': np.concatenate(s.p), pre + 'a': np.concatenate(s.a), pre + 'i': i}
def extrude(p, z0, z1, below=4.0):
    ext = [np.asarray(shapely.geometry.polygon.orient(p).exterior.coords)[:-1, :2]] + [np.asarray(r.coords)[:-1, :2] for r in shapely.geometry.polygon.orient(p).interiors]
    V, I, n = [], [], 0
    for r in ext:
        k = len(r); V.append(np.column_stack([r, np.full(k, z0 - below)])); V.append(np.column_stack([r, np.full(k, z1)])); j = (np.arange(k) + 1) % k; a = np.arange(k)
        I.append(np.column_stack([n + a, n + j, n + k + a, n + j, n + k + j, n + k + a])); n += 2 * k
    v = np.concatenate(ext); t = earcut.triangulate_float64(v, np.cumsum([len(r) for r in ext]).astype('u4')).reshape(-1, 3)
    if len(t):
        A = v[t]; cr = (A[:, 1, 0] - A[:, 0, 0]) * (A[:, 2, 1] - A[:, 0, 1]) - (A[:, 1, 1] - A[:, 0, 1]) * (A[:, 2, 0] - A[:, 0, 0]); t = np.where((cr < 0)[:, None], t[:, ::-1], t)
        V.append(np.column_stack([v, np.full(len(v), z1)])); I.append(t + n)
    return np.concatenate(V), np.concatenate([x.reshape(-1) for x in I])
def obb(p):
    r = shapely.minimum_rotated_rectangle(p)
    if r.geom_type != 'Polygon': return None
    c = np.asarray(shapely.geometry.polygon.orient(r).exterior.coords)[:4, :2]; a, b = np.hypot(*(c[1] - c[0])), np.hypot(*(c[2] - c[1]))
    if a < b: c = np.roll(c, -1, axis=0); a, b = b, a
    return c, a, b, r.area
def gable(c, z0, eave, ridge, hip, below=4.0):
    m1, m2 = (c[1] + c[2]) / 2, (c[3] + c[0]) / 2; d = m2 - m1; m1, m2 = m1 + d * hip, m2 - d * hip
    V = np.array([[*q, z0 - below] for q in c] + [[*q, eave] for q in c] + [[*m1, ridge], [*m2, ridge]])
    I = []
    for k in range(4): j = (k + 1) % 4; I += [k, j, 4 + k, j, 4 + j, 4 + k]
    I += [4, 5, 8, 4, 8, 9, 6, 7, 9, 6, 9, 8, 5, 6, 8, 7, 4, 9]
    return V, np.array(I)

# Index OSM tree nodes & lamps by tile
OSM_TREES = collections.defaultdict(list)
for x, y, lt, ht in L.get('tree', []):
    h = parse_num(ht) or (7.5 + rnd01(x, y) * 6.5)
    OSM_TREES[(int(x // TILE), int(y // TILE))].append((x, y, float(np.clip(h, 3.0, 26.0))))

LIGHTS = collections.defaultdict(list)
for x, y in L.get('lamp', []):
    LIGHTS[(int(x // TILE), int(y // TILE))].append((x, y))
# Supplement lamps along lit or town-centre streets so built-up areas glow at night
for _k, (g, cl, mat, w, br, lyr, one, nl, name, link, lit) in enumerate(ROADS):
    if cl > 5 or link or g.length < 15 or _k in TUN: continue
    is_lit = (lit == 'yes')
    if not is_lit:
        mp = g.interpolate(0.5, normalized=True)
        h_name = hood_at(mp.x, mp.y)
        is_lit = (cl <= 5 and h_name in TOWNS)
    if not is_lit: continue
    step = 44.0 if cl <= 3 else 56.0
    for s in np.arange(step * 0.5, g.length, step):
        pt = g.interpolate(float(s))
        LIGHTS[(int(pt.x // TILE), int(pt.y // TILE))].append((float(pt.x), float(pt.y)))
LIGHTS = {k: np.array(v[:1200]) for k, v in LIGHTS.items()}

# Canopy areas for organic tree synthesis in woods, parks & nature reserves 
CANOPY_DENSITY = {'wood': 18.0, 'park': 28.0, 'reserve': 34.0, 'golf': 48.0, 'scrub': 42.0, 'cemetery': 38.0}

def building_tile(tx, ty):
    x0, n0 = tx * TILE, ty * TILE; ox, on = x0 + 500, n0 + 500; bx = box(x0, n0, x0 + TILE, n0 + TILE)
    B, M = BMesh(), BMesh(); names = {}; info = []; tall = []
    bld_geoms = []
    def emit_mid(foot, z0, top, sty, r, tint=0, yr=0, lb=0):
        o = obb(foot)
        if o is None: return
        c, a, b, ar = o
        if foot.area / max(ar, 1) > 0.72 or foot.area < 350: v, i = extrude(Polygon(c), z0, top, 3)
        else:
            s = foot.simplify(2.5)
            if not s.is_valid or s.geom_type != 'Polygon': s = Polygon(c)
            v, i = extrude(Polygon(s.exterior), z0, top, 3)
        M.add(v, z0, sty, r, i, top, ox, on, tint, yr, lb); tall.append((v, z0, sty, r, i, top, foot.area, tint, yr, lb))
    def rec(x_0, n_0, x_1, n_1, z0, top, name):
        k = 0
        if name: k = names.setdefault(name, len(names) + 1)
        info.append([round((x_0 - ox) * 4), round((n_0 - on) * 4), round((x_1 - ox) * 4), round((n_1 - on) * 4), round(z0 * 4), round(top * 4), k])

    ks = BYT.get((tx, ty), [])
    for k in ks:
        hgt, fl, minh, rs, sub, cls, parts, name, _, yr, lb = rows[k]; g = bg[k]; x, n = cent[k]; yr = int(yr) if yr and 1000 < yr < 2100 else 0; lb = int(lb) if lb and 0 < lb < 12 else 0
        if BAREA[k] < 12: continue
        bld_geoms.append(g)
        osm_h, osm_fl, osm_nm, osm_ty = None, None, '', ''
        if OTREE is not None:
            hits = OTREE.query(g, predicate='intersects')
            for j in hits:
                _, _, bt_, nm_, h_, fl_, _ = OB[j]
                if nm_ and not osm_nm: osm_nm = nm_
                if bt_ and bt_ != 'yes' and not osm_ty: osm_ty = bt_
                if h_ and (osm_h is None or h_ > osm_h): osm_h = h_
                if fl_ and (osm_fl is None or fl_ > osm_fl): osm_fl = fl_
        nm = name or osm_nm or ''
        bcls = cls or osm_ty or ''
        h = float(hgt) if (hgt and hgt > 2) else osm_h
        floors = fl or osm_fl
        if h is None and floors: h = float(floors) * 3.2 + 1.2
        hood = hood_at(x, n)
        if h is None:
            if re.search(r'windmill|lighthouse', nm, re.I): h = 21.0
            elif re.search(r'cathedral|church|abbey', nm + ' ' + bcls, re.I): h = 19.0
            elif re.search(r'castle', nm + ' ' + bcls, re.I): h = 16.0
            elif bcls in ('hospital', 'university', 'college', 'hotel'): h = 14.0
            elif bcls in ('industrial', 'warehouse', 'retail', 'supermarket', 'commercial'): h = 7.5 if BAREA[k] < 1200 else 9.5
            elif hood in TOWNS and BAREA[k] > 260: h = 9.8
            elif BAREA[k] < 45: h = 3.4
            elif BAREA[k] < 240: h = 6.8 + rnd01(x, n) * 2.2
            else: h = 8.0
        h = float(np.clip(h, 2.6, 120)); r = rnd01(x, n)
        lm = landmark(nm)
        for p in polys(g):
            c = shapely.get_coordinates(p); z0 = float(height(c[:, 0], c[:, 1]).min()); area = p.area
            sty_name, tint = lm if lm else (style(hood, h, area, bcls, sub or '', r), 0)
            sty = STY[sty_name]; o = obb(p)
            if o is None: continue
            rec(*p.bounds, z0, z0 + h, nm)
            pitched = (rs != 'flat' and sty in (0, 1, 3) and area < 500 and o[3] and area / o[3] > 0.58 and 4.0 < h < 14.5 and o[2] > 3.8 and tint == 0)
            if pitched:
                rise = min(o[2] * .38, h * .38, 3.6) * (0.65 + r * .35); rise = min(rise, max(1.0, h - 2.6)); hip = 0.0 if r < .65 else min(.28, o[2] / o[1] * .38)
                ps = p.simplify(0.6)
                if area / o[3] > 0.82: v, t = gable(o[0], z0, z0 + h - rise, z0 + h, hip)
                else:
                    v, t = extrude(ps if ps.geom_type == 'Polygon' and ps.is_valid else p, z0, z0 + h - rise); v1, t1 = gable(o[0] * .86 + o[0].mean(0) * .14, z0, z0 + h - rise - .1, z0 + h, hip, 0); t = np.concatenate([t, t1 + len(v)]); v = np.concatenate([v, v1])
                B.add(v, z0, sty, r, t, z0 + h, ox, on, tint, yr, lb)
            else:
                ps = p.simplify(0.35)
                if ps.geom_type != 'Polygon' or not ps.is_valid: ps = p
                v, t = extrude(ps, z0, z0 + h); B.add(v, z0, sty, r, t, z0 + h, ox, on, tint, yr, lb)
            emit_mid(p, z0, z0 + (h if sty else h * .9), sty, r, tint, yr, lb)

    out = None
    if B.n:
        nl = [''] * (len(names) + 1)
        for k, v in names.items(): nl[v] = k
        write(f'{OUT}/b/{tx}_{ty}.bin', {'names': nl}, {**B.secs(), 'info': np.clip(np.array(info), -32767, 32767).astype('i2')})
        if M.n: write(f'{OUT}/m/{tx}_{ty}.bin', {}, M.secs())
        out = (tx, ty, B.n, M.n)
        if HAS_YEAR: yb = B.years(f'{OUT}/years/b/{tx}_{ty}.bin'); ym = M.n and M.years(f'{OUT}/years/m/{tx}_{ty}.bin')
        if HAS_LABEL: lbb = B.years(f'{OUT}/label/b/{tx}_{ty}.bin', 2); lbm = M.n and M.years(f'{OUT}/label/m/{tx}_{ty}.bin', 2)

    # ---- trees: OSM tree nodes + organic woodland/park canopy scatter
    pts_list = []
    for px, py, ph in OSM_TREES.get((tx, ty), []):
        pts_list.append((px - x0, py - n0, ph))
    canopy_hits = [k for k in ar_tree.query(bx, predicate='intersects') if AREAS[k][1] in CANOPY_DENSITY]
    if canopy_hits:
        kill = list(bld_geoms)
        kill += [shapely.intersection(ocean_parts[k], bx) for k in oc_tree.query(bx, predicate='intersects')]
        kill += [wt_geo[k] for k in wt_tree.query(bx, predicate='intersects')]
        kill += [ROADS[k][0].buffer(ROADS[k][3] / 2 + 2.5) for k in rd_tree.query(bx, predicate='intersects') if ROADS[k][1] <= 5]
        kill += [RUN[k][0].buffer(RUN[k][2] / 2 + 30) for k in rn_tree.query(bx, predicate='intersects')]
        kill += [RAILS[k][0].buffer(5) for k in rl_tree.query(bx, predicate='intersects')]
        kill += [AREAS[k][0] for k in ar_tree.query(bx, predicate='intersects') if AREAS[k][1] in ('aerodrome', 'pitch', 'apron', 'beach', 'parking')]
        T4 = Affine(4, 0, x0, 0, -4, n0 + TILE)
        bm = rasterize([(g, 1) for g in kill if not g.is_empty], out_shape=(250, 250), transform=T4, dtype='u1').astype(bool) if kill else np.zeros((250, 250), bool)
        rng = np.random.default_rng((tx + 500) * 1009 + ty + 500)
        for k in canopy_hits:
            poly, cls = AREAS[k]; step = CANOPY_DENSITY[cls]
            q = shapely.intersection(poly, bx)
            if q.is_empty or q.area < step * step * 0.4: continue
            shapely.prepare(q)
            bx0, bn0, bx1, bn1 = q.bounds
            xs = np.arange(bx0 + step * 0.5, bx1, step); ys = np.arange(bn0 + step * 0.5, bn1, step)
            if not len(xs) or not len(ys): continue
            gx_, gy_ = np.meshgrid(xs, ys); gx_, gy_ = gx_.ravel(), gy_.ravel()
            gx_ += rng.uniform(-step * 0.38, step * 0.38, len(gx_))
            gy_ += rng.uniform(-step * 0.38, step * 0.38, len(gy_))
            inside = shapely.contains_xy(q, gx_, gy_)
            gx_, gy_ = gx_[inside], gy_[inside]
            if not len(gx_): continue
            cc = np.clip(((gx_ - x0) / 4).astype(int), 0, 249)
            rr = np.clip(((n0 + TILE - gy_) / 4).astype(int), 0, 249)
            ok = ~bm[rr, cc]
            gx_, gy_ = gx_[ok], gy_[ok]
            for px, py in zip(gx_, gy_):
                th = (8.5 if cls == 'wood' else 6.5 if cls != 'scrub' else 4.2) + rng.uniform(0, 6.5 if cls == 'wood' else 4.0)
                pts_list.append((float(px - x0), float(py - n0), float(th)))
                if len(pts_list) >= 3200: break
            if len(pts_list) >= 3200: break

    pts = np.array(pts_list, 'f4') if pts_list else np.zeros((0, 3), 'f4')
    tr = np.zeros((len(pts), 4), 'i2')
    if len(pts):
        z = height(pts[:, 0] + x0, pts[:, 1] + n0)
        tr[:, 0] = np.clip(np.round((pts[:, 0] - 500) * Q), -32767, 32767)
        tr[:, 1] = np.clip(np.round(z * Q), -32767, 32767)
        tr[:, 2] = np.clip(np.round(-(pts[:, 1] - 500) * Q), -32767, 32767)
        tr[:, 3] = np.clip(np.round(pts[:, 2] * 10), 20, 350)
        tr = tr[np.random.default_rng((tx + 100) * 1000 + ty + 100).permutation(len(tr))]
    li = LIGHTS.get((tx, ty)); la = np.zeros((0, 4), 'i2')
    if li is not None and len(li):
        z = height(li[:, 0], li[:, 1]); zd = np.fmax(deck_at(li[:, 0], li[:, 1]), road_at(li[:, 0], li[:, 1])); z = np.where(np.isfinite(zd), np.maximum(z, zd), z); la = np.zeros((len(li), 4), 'i2')
        la[:, 0] = np.clip(np.round((li[:, 0] - ox) * Q), -32767, 32767)
        la[:, 1] = np.clip(np.round(z * Q), -32767, 32767)
        la[:, 2] = np.clip(np.round(-(li[:, 1] - on) * Q), -32767, 32767)
    if len(tr) or len(la): write(f'{OUT}/t/{tx}_{ty}.bin', {}, {'t': tr if len(tr) else None, 'l': la if len(la) else None})
    keep = [t for t in tall if t[5] - t[1] > 10 or t[6] > 320]
    return (tx, ty, B.n, M.n, len(tr), len(la), keep, (HAS_YEAR and B.n and yb, HAS_YEAR and M.n and ym), (HAS_LABEL and B.n and lbb, HAS_LABEL and M.n and lbm))

def run(job):
    k, tx, ty = job
    try: return k, {'g': ground_tile, 'f': far_tile, 'b': building_tile}[k](tx, ty)
    except Exception: print('ERR', job, traceback.format_exc()[-900:], flush=True); return k, None

def spoor():
    """The railway as it is drawn (on its decks, embankments and the ground), for trains that report only where they are
    (shapes.py makes it one rail route, NS, that a train's position is snapped to): each line x, -n, height + 0.3, 0"""
    _sp = []
    for k, r in enumerate(RAILS):
        if r[1] != 'rail' or r[0].length < 5: continue
        if ('t', k) in PROF:
            s_, p_, z_ = PROF[('t', k)]
        else:
            s_ = np.linspace(0, r[0].length, max(2, int(r[0].length / 20) + 1)); p_ = shapely.get_coordinates(shapely.line_interpolate_point(r[0], s_)); z_ = height(p_[:, 0], p_[:, 1])
        _sp.append(shapely.LineString(np.column_stack([p_, z_ + 0.3])))
    _sp = list(shapely.get_parts(shapely.line_merge(shapely.MultiLineString(_sp)))) if _sp else []
    json.dump([[round(float(v), 1) for q in shapely.get_coordinates(g, include_z=True) for v in (q[0], -q[1], q[2], 0)] for g in _sp if g.length >= 40],
              open(GEO + '/spoor.json', 'w'), separators=(',', ':'))
    log('railway for the trains', len(_sp), 'lines')

if __name__ == '__main__':
    if ONLY == 'spoor': spoor(); sys.exit(0)            # only the railway for the trains (then shapes.py)
    jobs = []
    rng = [(tx, ty) for tx in range(TX0, TX1 + 1) for ty in range(TY0, TY1 + 1)]
    if ONLY == 'core': rng = [(x, y) for x, y in rng if -14 <= x <= 14 and -12 <= y <= 12]
    jobs += ([] if ONLY == 'ground' else [('b', *t) for t in rng]) + [('g', *t) for t in rng]   # ground: only the ground tiles again
    fr = sorted({(math.floor(x / 4), math.floor(y / 4)) for x, y in rng}); jobs += [('f', *t) for t in fr]
    jobs.sort(key=lambda j: (abs(j[1]) + abs(j[2])) * (4 if j[0] == 'f' else 1))
    man = {'g': [], 'f': [], 'b': [], 'm': [], 'l': [], 't': []}; far = collections.defaultdict(list); tot = collections.Counter(); yrs = {'b': [], 'm': [], 'l': []}; lbs = {'b': [], 'm': [], 'l': []}
    ncpu = min(16, max(4, (os.cpu_count() or 8) - 1))
    with Pool(ncpu) as p:
        for c, (k, r) in enumerate(p.imap_unordered(run, jobs, chunksize=2)):
            if c % 500 == 0: log(c, '/', len(jobs), dict(tot))
            if r is None: continue
            if k == 'g': man['g'].append(r[:2]); tot['gbase'] += r[2]; tot['gover'] += r[3]
            elif k == 'f': man['f'].append(r[:2]); tot['fover'] += r[3]
            else:
                tx, ty, bn, mn, tn, ln, keep, (yb, ym), (lbb, lbm) = r; tot['bv'] += bn; tot['mv'] += mn; tot['trees'] += tn; tot['lamps'] += ln
                if yb: yrs['b'].append(f'{tx}_{ty}')
                if lbb: lbs['b'].append(f'{tx}_{ty}')
                if lbm: lbs['m'].append(f'{tx}_{ty}')
                if ym: yrs['m'].append(f'{tx}_{ty}')
                if bn: man['b'].append((tx, ty))
                if mn: man['m'].append((tx, ty))
                if tn or ln: man['t'].append((tx, ty))
                far[(math.floor(tx / 4), math.floor(ty / 4))] += keep
    spoor()
    if PROF_T is not None: np.save(GEO + '/wegprofiel.npy', PROF_P.astype('f4'))   # x, n, z, half width of every approach, for lampen.py
    elif os.path.exists(GEO + '/wegprofiel.npy'): os.remove(GEO + '/wegprofiel.npy')
    if ONLY == 'ground': log('ground tiles only:', len(man['g']), 'near,', len(man['f']), 'far'); sys.exit(0)
    for (tx, ty), items in far.items():
        B = BMesh(); ox, on = tx * 4000 + 2000, ty * 4000 + 2000
        for v, z0, sty, r, i, top, a, tint, yr, lb in items: B.add(v, z0, sty, r, i, top, ox, on, tint, yr, lb)
        if B.n: write(f'{OUT}/l/{tx}_{ty}.bin', {}, B.secs()); man['l'].append((tx, ty)); tot['lv'] += B.n
        if B.n and HAS_YEAR and B.years(f'{OUT}/years/l/{tx}_{ty}.bin'): yrs['l'].append(f'{tx}_{ty}')
        if B.n and HAS_LABEL and B.years(f'{OUT}/label/l/{tx}_{ty}.bin', 2): lbs['l'].append(f'{tx}_{ty}')
    if HAS_LABEL and lbs['b']:
        json.dump({'v': time.strftime('%Y%m%d%H%M'), 'classes': ['A++++', 'A+++', 'A++', 'A+', 'A', 'B', 'C', 'D', 'E', 'F', 'G'], 'tiles': lbs}, open(f'{OUT}/label/meta.json', 'w'), separators=(',', ':'))
    if HAS_YEAR and yrs['b']:
        ys = sorted(int(r[9]) for r in rows if r[9] and 1000 < r[9] < 2100)
        json.dump({'v': time.strftime('%Y%m%d%H%M'), 'from': ys[len(ys) // 200], 'to': int(time.strftime('%Y')), 'tiles': yrs}, open(f'{OUT}/years/meta.json', 'w'), separators=(',', ':'))
    # A place always has buildings. Zero vertices means the Overture clip or the frame transform is
    # wrong, and an empty city ships silently otherwise.
    if not tot['bv']:
        raise SystemExit('bake produced no building vertices: check the Overture clip against geo.py')
    HG16 = np.round(HG * Q).astype('<i2')
    open(f'{OUT}/height.bin.gz', 'wb').write(gzip.compress(HG16.tobytes(), 6))
    places = [dict(n=n, k=k, x=round(x), y=round(y)) for x, y, k, n, pop in L['place'] if k in ('city', 'town', 'suburb', 'neighbourhood', 'village', 'hamlet', 'quarter', 'island', 'islet', 'locality', 'square')]
    poi = [dict(n=n, k=f'{k}={v}', x=round(x), y=round(y), a=round(a), w=1 if wd else 0) for x, y, k, v, n, wd, a, oid in L['poi'] if X0 < x < X1 and N0 < y < N1]
    hd = [dict(n=n, x=round(g.representative_point().x), y=round(g.representative_point().y), a=round(g.area), r=[[round(a), round(b)] for a, b in max(polys(g), key=lambda p: p.area).simplify(12).exterior.coords]) for n, g in HOODS]
    st = {}
    for g, c, m, w, br, ly, one, nl, name, link, _lit in ROADS:
        if name and c <= 5:
            p = g.interpolate(.5, normalized=True); k = (name, round(p.x / 2500), round(p.y / 2500))
            if k not in st or g.length > st[k][2]: st[k] = (round(p.x), round(p.y), g.length)
    json.dump(dict(lat0=LAT0, lon0=LON0, mLat=M_LAT, mLon=M_LON, tile=TILE, cell=CELL, gx0=GX0, gn0=GN0, gw=GW, gh=GH, mats=list(MAT), styles=list(STY), tiles=man, hoods=hd, built=time.strftime('%Y-%m-%d'), city=CITY_ID), open(f'{OUT}/meta.json', 'w'), separators=(',', ':'))
    json.dump(dict(places=places, poi=poi, streets=[[k[0], v[0], v[1]] for k, v in st.items()]), open(f'{OUT}/places.json', 'w'), separators=(',', ':'))
    log('done', dict(tot), {k: len(v) for k, v in man.items()})
