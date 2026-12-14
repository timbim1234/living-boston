"""Measured buildings from the 3DBAG (3dbag.nl, TU Delft / 3DGI, CC BY 4.0) in place of Overture's estimates.

Fetches every LoD1.3 roof part in the frame from the 3DBAG WFS and writes them as $G/overture/building.parquet, in
the columns Overture uses, so the worldwide bake reads them unchanged. Each roof part becomes its own building, so a
house with a lower extension or a hall with a higher office block keeps its steps. Height is the 70th percentile of
the part's roof above the measured ground level (the 3DBAG's own choice for LoD1.2); a sloping roof gets its ridge and
roof_shape 'gabled', so the bake can put a pitched roof on it. Greenhouses are class 'greenhouse', and the year a
building was first built (oorspronkelijkbouwjaar) goes in 'year', for the city-in-a-year view.
Overture's buildings outside any 3DBAG footprint (a few sheds and structures the BAG does not hold) are kept.

  python bag3d.py $G        raw pages are cached in $G/3dbag/, delete that folder to fetch again
"""
import concurrent.futures, json, os, sys, time, urllib.request
import duckdb, numpy as np, shapely
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rd import rd_to_wgs, wgs_to_rd
from geo import CITY

G = sys.argv[1]; RAW = os.path.join(G, '3dbag'); os.makedirs(RAW, exist_ok=True)
OV = os.path.join(G, 'overture', 'building.parquet'); OV0 = os.path.join(G, 'overture', 'building_overture.parquet')
if not os.path.exists(OV0): os.replace(OV, OV0)
WFS = 'https://data.3dbag.nl/api/BAG3D/wfs'
PROPS = ['geom', 'identificatie', 'status', 'b3_h_maaiveld', 'b3_h_70p', 'b3_h_max', 'b3_dak_type', 'b3_bouwlagen',
         'b3_kas_warenhuis', 'b3_is_glas_dak', 'oorspronkelijkbouwjaar']
GONE = ('Pand gesloopt', 'Niet gerealiseerd pand', 'Bouwvergunning verleend', 'Pand ten onrechte opgevoerd')
STEP, PAGE = 1000, 10000

b = CITY['bounds']
xs, ys = wgs_to_rd([b['west'], b['east'], b['west'], b['east']], [b['south'], b['south'], b['north'], b['north']])
X0, X1 = int(min(xs) // STEP * STEP), int(max(xs) // STEP * STEP + STEP)
Y0, Y1 = int(min(ys) // STEP * STEP), int(max(ys) // STEP * STEP + STEP)

def get(url):
    for t in range(5):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'living-city-bake'})
            return urllib.request.urlopen(req, timeout=120).read()
        except Exception as e:
            if t == 4: raise
            time.sleep(2 + 4 * t)

def cell(xy):
    x, y = xy; out = os.path.join(RAW, f'{x}_{y}.json')
    if os.path.exists(out): return out
    feats, start = [], 0
    while True:
        q = (f'{WFS}?service=WFS&version=2.0.0&request=GetFeature&typeNames=BAG3D:lod13&outputFormat=application/json'
             f'&srsName=EPSG:28992&bbox={x},{y},{x + STEP},{y + STEP},EPSG:28992&count={PAGE}&startIndex={start}&sortBy=fid'
             f'&propertyName={",".join(PROPS)}')
        page = json.loads(get(q))['features']; feats += page; start += PAGE
        if len(page) < PAGE: break
    with open(out + '.part', 'w') as f: json.dump(feats, f)
    os.replace(out + '.part', out); return out

cells = [(x, y) for x in range(X0, X1, STEP) for y in range(Y0, Y1, STEP)]
print(f'3dbag: {len(cells)} cells of {STEP} m', flush=True)
with concurrent.futures.ThreadPoolExecutor(6) as ex:
    files = list(ex.map(cell, cells))

# energy labels per pand, when energielabels.py has run: class 1 (A++++) to 11 (G)
LBF = os.path.join(G, 'ep-online', 'labels.json'); LB = json.load(open(LBF))['labels'] if os.path.exists(LBF) else {}
seen, rows = set(), []
for fn in files:
    for f in json.load(open(fn)):
        p = f['properties']
        if f['id'] in seen or p.get('status') in GONE or not f.get('geometry'): continue
        seen.add(f['id']); g = shapely.geometry.shape(f['geometry'])
        if g.is_empty or g.area < 4: continue
        gl, h70, hmax = p.get('b3_h_maaiveld'), p.get('b3_h_70p'), p.get('b3_h_max')
        h, roof = None, 'flat'
        if gl is not None and h70 is not None:
            h = h70 - gl
            if p.get('b3_dak_type') == 'slanted' and hmax is not None and hmax - h70 > 0.8:
                h, roof = min(hmax, h70 + 3.5) - gl, 'gabled'
        glass = bool(p.get('b3_kas_warenhuis') or p.get('b3_is_glas_dak'))
        rows.append((f['id'], h if h and h > 1.5 else None, p.get('b3_bouwlagen'), roof, g,
                     'greenhouse' if glass else None, p.get('oorspronkelijkbouwjaar'),
                     LB.get((p.get('identificatie') or '').rsplit('.', 1)[-1], [None])[0]))
print(f'3dbag: {len(rows)} roof parts, {sum(1 for r in rows if r[7])} with an energy label', flush=True)

# RD to WGS84 for every vertex at once
geoms = np.array([r[4] for r in rows], dtype=object)
geoms = shapely.transform(geoms, lambda c: np.column_stack(rd_to_wgs(c[:, 0], c[:, 1])))
tree = shapely.STRtree(geoms)

con = duckdb.connect()
ov = con.execute(f"select * from '{OV0}'").fetchall(); cols = [d[0] for d in con.description]
ovg = shapely.from_wkb([bytes(r[cols.index('wkb')]) for r in ov])
hit = tree.query(shapely.point_on_surface(ovg), predicate='within')[0]
keep = np.ones(len(ov), bool); keep[hit] = False
print(f'3dbag: overture {len(ov)} buildings, {int(keep.sum())} outside the 3DBAG kept', flush=True)

COLS = ['id', 'height', 'num_floors', 'min_height', 'roof_shape', 'roof_height', 'wkb', 'name', 'subtype', 'class',
        'has_parts', 'ds', 'year', 'label']
nd = os.path.join(RAW, 'buildings.ndjson'); n = 0
with open(nd, 'w') as f:
    def put(v):
        global n; v[6] = bytes(v[6]).hex(); f.write(json.dumps(dict(zip(COLS, v))) + '\n'); n += 1
    for r, g in zip(rows, geoms): put([r[0], r[1], r[2], None, r[3], None, shapely.to_wkb(g), None, None, r[5], False, '3DBAG', r[6], r[7]])
    for k in np.flatnonzero(keep): put([ov[k][cols.index(c)] for c in COLS[:-2]] + [None, None])
con.execute(f"""copy (select id, height, num_floors, min_height, roof_shape, roof_height, from_hex(wkb) wkb, name, subtype,
  class, has_parts, ds, year, label from read_json('{nd}', columns={{id:'varchar', height:'double', num_floors:'integer',
  min_height:'double', roof_shape:'varchar', roof_height:'double', wkb:'varchar', name:'varchar', subtype:'varchar',
  class:'varchar', has_parts:'boolean', ds:'varchar', year:'integer', label:'integer'}})) to '{OV}.part' (format parquet)""")
con.close(); os.replace(OV + '.part', OV); os.remove(nd)
print(f'3dbag: wrote {n} buildings', flush=True)
