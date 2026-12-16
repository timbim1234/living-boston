"""The ground as it is laid out: the BGT (Basisregistratie Grootschalige Topografie, CC BY 4.0), from PDOK's download API in
one extract for the frame. Every surveyed surface: road parts (wegdeel: carriageway, cycle path, pavement, parking, and
what each is made of), their verges and islands (ondersteunend wegdeel), planted ground (begroeid terreindeel: grass,
wood, shrubs, reeds, fields), unplanted ground (onbegroeid terreindeel: yards, paved lots, sand) and water (waterdeel,
with the banks of ondersteunend waterdeel). PDOK's OGC API serves the same, but at about fourteen seconds a page of a
thousand it would take hours here; the extract takes a few minutes.

Kept: the current version of each object (an extract also holds the versions it replaced, which carry an end of
registration), in use (bgt-status bestaand), at ground level (relatieve hoogteligging 0: decks and tunnels stay with the
OpenStreetMap roads that carry them). Arcs are followed in short chords.

Writes <G>/bgt/surfaces.pkl.gz: {"keys": [(feature type, function or type, physical appearance), ...],
"k": uint16 per polygon, "wkb": [bytes, ...]} with the polygons in RD (EPSG:28992).

  python fetch_bgt.py <G>/bgt      (does nothing when the file is there; delete it, and extract.zip, to read the BGT again)"""
import gzip, json, math, os, pickle, sys, time, urllib.request, zipfile
import xml.etree.ElementTree as ET
from multiprocessing import Pool
import numpy as np, shapely
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

OUT = sys.argv[1]; PATH = f'{OUT}/surfaces.pkl.gz'; ZIP = f'{OUT}/extract.zip'
API = 'https://api.pdok.nl/lv/bgt/download/v1_0/full/custom'
TYPES = ['wegdeel', 'ondersteunendwegdeel', 'begroeidterreindeel', 'onbegroeidterreindeel', 'waterdeel', 'ondersteunendwaterdeel']
G = '{http://www.opengis.net/gml}'; I = '{http://www.geostandaarden.nl/imgeo/2.1/simple/gml31}'
t0 = time.time()
def log(*a): print(f'[{time.time() - t0:6.1f}]', *a, flush=True)

def http(url, data=None):
    for k in range(6):
        try:
            req = urllib.request.Request(url, data=data, headers={'user-agent': 'open-data-client/1.0', 'content-type': 'application/json'})
            with urllib.request.urlopen(req, timeout=600) as r: return r.read()
        except Exception:
            if k == 5: raise
            time.sleep(5 + 10 * k)

def fetch(types=None, path=None):
    """The frame in RD, whole kilometres around it, asked for once; the extract is ready after a few minutes.
    bruggen.py asks for other feature types (the bridge parts) into a file of its own."""
    types, path = types or TYPES, path or ZIP
    from geo import inv, X0, X1, N0, N1
    from rd import wgs_to_rd
    lon, lat = inv(np.array([X0, X1, X0, X1]), np.array([N0, N0, N1, N1])); ex, ny = wgs_to_rd(lon, lat)
    e0, e1 = math.floor(ex.min() / 1000) * 1000, math.ceil(ex.max() / 1000) * 1000
    n0, n1 = math.floor(ny.min() / 1000) * 1000, math.ceil(ny.max() / 1000) * 1000
    poly = f'POLYGON(({e0} {n0},{e1} {n0},{e1} {n1},{e0} {n1},{e0} {n0}))'
    r = json.loads(http(API, json.dumps({'featuretypes': types, 'format': 'gmllight', 'geofilter': poly}).encode()))
    status = 'https://api.pdok.nl' + r['_links']['status']['href']; log('BGT extract asked for', poly)
    while True:
        s = json.loads(http(status))
        if s.get('status') == 'COMPLETED': break
        if s.get('status') in ('FAILED', 'ERROR'): raise SystemExit(f'BGT extract failed: {s}')
        log('waiting for the extract,', s.get('progress'), '%'); time.sleep(20)
    url = 'https://api.pdok.nl' + s['_links']['download']['href']
    with urllib.request.urlopen(urllib.request.Request(url, headers={'user-agent': 'open-data-client/1.0'}), timeout=3600) as r, open(path + '.part', 'wb') as f:
        while True:
            b = r.read(1 << 22)
            if not b: break
            f.write(b)
    os.replace(path + '.part', path); log('extract', os.path.getsize(path) >> 20, 'MB')

def arc(p):
    """A circular arc through three points, as chords of at most 10 degrees (a straight piece when they are in line)."""
    (ax, ay), (bx, by), (cx, cy) = p
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-9: return p
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    if r > 5000: return p
    a0, a1, a2 = (math.atan2(y - uy, x - ux) for x, y in p)
    ccw = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) > 0          # which way round the arc runs
    sweep = (a2 - a0) % (2 * math.pi) if ccw else -((a0 - a2) % (2 * math.pi))
    n = max(2, int(abs(sweep) / math.radians(10)) + 1)
    t = a0 + sweep * np.linspace(0, 1, n + 1)
    return np.column_stack([ux + r * np.cos(t), uy + r * np.sin(t)])

def ring(el):
    """The points of a gml ring: a LinearRing's posList, or a Ring of curve segments (straight pieces and arcs)."""
    pts = []
    for seg in el.iter():
        if seg.tag not in (G + 'posList', G + 'coordinates'): continue
        v = np.array(seg.text.split(), float)
        if len(v) % 3 == 0 and seg.get('srsDimension') == '3': v = v.reshape(-1, 3)[:, :2]
        else: v = v.reshape(-1, 2)
        par = parent.get(seg)
        if par is not None and par.tag == G + 'Arc' and len(v) == 3: v = arc(v)
        pts.append(v if not pts else v[1:] if np.allclose(pts[-1][-1], v[0]) else v)
    return np.concatenate(pts) if pts else None

parent = {}
def polygons(geom):
    out = []
    for pg in geom.iter(G + 'Polygon'):
        parent.clear(); parent.update({c: p for p in pg.iter() for c in p})
        ext = pg.find(G + 'exterior')
        if ext is None: continue
        sh = ring(ext)
        if sh is None or len(sh) < 3: continue
        holes = [h for h in (ring(i) for i in pg.findall(G + 'interior')) if h is not None and len(h) >= 3]
        try:
            q = shapely.make_valid(shapely.Polygon(sh, holes))
            out += [x for x in shapely.get_parts(q) if x.geom_type == 'Polygon' and x.area > .3]
        except Exception: pass
    return out

def read(name):
    """One feature type out of the extract: [(key, wkb), ...] for its current, existing, ground-level surfaces."""
    ft = name[4:-4]; rows = []; n = 0
    with zipfile.ZipFile(ZIP) as z, z.open(name) as f:
        for ev, el in ET.iterparse(f, events=('end',)):
            if el.tag != G + 'featureMember': continue
            n += 1; o = el[0]
            def v(k):
                x = o.find(I + k); return x.text.strip() if x is not None and x.text else ''
            if not (v('eindRegistratie') or v('objectEindTijd')) and v('bgt-status') == 'bestaand' and v('relatieveHoogteligging') in ('', '0'):
                key = (ft, v('bgt-functie') or v('bgt-type'), v('bgt-fysiekVoorkomen'))
                g = o.find(I + 'geometrie2d')
                if g is not None:
                    for p in polygons(g): rows.append((key, shapely.to_wkb(shapely.set_precision(p, .01))))
            el.clear()
    return ft, n, rows

if __name__ == '__main__':
    if os.path.exists(PATH): print('BGT surfaces already read'); sys.exit(0)
    os.makedirs(OUT, exist_ok=True)
    if not os.path.exists(ZIP): fetch()
    with zipfile.ZipFile(ZIP) as z: names = [n for n in z.namelist() if n.endswith('.gml')]
    keys, K, W = {}, [], []
    with Pool(min(len(names), 6)) as p:
        for ft, n, rows in p.imap_unordered(read, names):
            for key, w in rows: K.append(keys.setdefault(key, len(keys))); W.append(w)
            log(f'{ft}: {n} objects in the extract, {len(rows)} current surfaces')
    with gzip.open(PATH + '.part', 'wb', compresslevel=4) as f: pickle.dump({'keys': list(keys), 'k': np.asarray(K, 'u2'), 'wkb': W}, f, protocol=4)
    os.replace(PATH + '.part', PATH)
    cnt = np.bincount(np.asarray(K), minlength=len(keys))
    log(f'BGT: {len(W)} surfaces')
    for key, c in sorted(zip(keys, cnt), key=lambda kv: -kv[1])[:40]: print(f'  {c:8d}  {" / ".join(key)}')
