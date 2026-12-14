"""Energy labels per neighbourhood, added to the data layer's figures (static/stats/buurten.json, made by cbs.py).

Each home's label (EP-Online, from energielabels.py) is placed in the neighbourhood its building stands in, by the
building's footprint from the 3DBAG and the neighbourhood raster beside the figures. Three figures, for the newest year:
the homes with a label, the share of those with A or better, and the share with E, F or G. A share is of the homes
WITH a label, which are not all homes: a label is made at a sale, a let or a new build, so a neighbourhood where homes
change hands often is better covered. Fewer than ten labelled homes give no figure.

  python labels_buurt.py $G      (needs CITY, and tools/bake on PYTHONPATH)"""
import glob, json, os, sys
import numpy as np, shapely
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rd import rd_to_wgs
from geo import fwd, CITY_DIR

G = sys.argv[1]; OUT = os.path.join(CITY_DIR, 'static', 'stats'); LBF = os.path.join(G, 'ep-online', 'labels.json')
if not os.path.exists(LBF) or not os.path.exists(os.path.join(OUT, 'buurten.json')): print('labels_buurt: no labels or no figures, skipped'); sys.exit(0)
d = json.load(open(os.path.join(OUT, 'buurten.json'), encoding='utf8')); lb = json.load(open(LBF))
a = np.asarray(Image.open(os.path.join(OUT, 'buurten.png')).convert('RGB')).astype(np.int64); ids = a[..., 0] | (a[..., 1] << 8)
x0, top, cell = d['box'][0], d['box'][3], d['cell']

# where each pand stands: the middle of its footprint, from the 3DBAG pages
need = {c[0] for c in lb['certs']}; where = {}
for fn in glob.glob(os.path.join(G, '3dbag', '*_*.json')):
    for f in json.load(open(fn)):
        i = (f['properties'].get('identificatie') or '').rsplit('.', 1)[-1]
        if i in need and i not in where: where[i] = shapely.geometry.shape(f['geometry']).representative_point().coords[0]
pid = list(where); rd = np.array([where[p] for p in pid]) if pid else np.zeros((0, 2))
lon, lat = rd_to_wgs(rd[:, 0], rd[:, 1]); x, n = fwd(lon, lat)
col, row = np.floor((x - x0) / cell).astype(int), np.floor((top - n) / cell).astype(int)
ok = (col >= 0) & (row >= 0) & (col < d['w']) & (row < d['h'])
zone = {p: int(ids[row[k], col[k]]) - 1 for k, p in enumerate(pid) if ok[k] and ids[row[k], col[k]] > 0}

N = len(d['zones']); cnt = np.zeros(N); good = np.zeros(N); bad = np.zeros(N)
for p, cl, home in lb['certs']:
    z = zone.get(p)
    if z is None or not home: continue
    cnt[z] += 1; good[z] += cl <= 5; bad[z] += cl >= 9
fig = {
    'label_n': ('Woningen met een energielabel', '', 0, [int(c) if c >= 10 else None for c in cnt]),
    'label_a': ('Woningen met label A of beter', '%', 0, [round(100 * g / c, 1) if c >= 10 else None for g, c in zip(good, cnt)]),
    'label_efg': ('Woningen met label E, F of G', '%', 0, [round(100 * b / c, 1) if c >= 10 else None for b, c in zip(bad, cnt)]),
}
src = 'EP-Online (RVO), geregistreerde energielabels van woningen, ' + lb.get('built', '')
note = 'Een aandeel van de woningen MET een label; niet elke woning heeft er een (het label ontstaat bij verkoop, verhuur of nieuwbouw).'
d['ind'] = [i for i in d['ind'] if not i['id'].startswith('label_')]
last = len(d['years']) - 1
for id_, (label, unit, digits, vals) in fig.items():
    d['ind'].append(dict(id=id_, label=label, unit=unit, group='Energielabels', digits=digits, src=src, note=note))
    d['v'][id_] = [vals if k == last else [None] * N for k in range(len(d['years']))]
json.dump(d, open(os.path.join(OUT, 'buurten.json'), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print(f"labels_buurt: {int(cnt.sum())} labelled homes in {int((cnt >= 10).sum())} of {N} neighbourhoods")
