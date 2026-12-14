"""The 3DBAG's CityJSON tiles for the frame (3dbag.nl, TU Delft / 3DGI, CC BY 4.0): the LoD2.2 models with their real roofs,
which meshes.py puts into the building tiles. After Living Eindhoven's fetch_lod22.py (MIT; see the README).

The tiles and their download links come from the 3DBAG's WFS (layer BAG3D:tiles), so no tile index file or spatial
extension is needed; each download is checked against the sha256 the index gives, and kept until that changes.

  python fetch_lod22.py $G      -> $G/3dbag-lod22/<tile>.city.json.gz
"""
import concurrent.futures, hashlib, json, os, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rd import wgs_to_rd
from geo import CITY

G = sys.argv[1]; D = os.path.join(G, '3dbag-lod22'); os.makedirs(D, exist_ok=True)
WFS = 'https://data.3dbag.nl/api/BAG3D/wfs'
b = CITY['bounds']
xs, ys = wgs_to_rd([b['west'], b['east'], b['west'], b['east']], [b['south'], b['south'], b['north'], b['north']])

def get(url, timeout=120):
    for t in range(5):
        try: return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'living-city-bake'}), timeout=timeout).read()
        except Exception:
            if t == 4: raise
            time.sleep(2 + 4 * t)

tiles, start = {}, 0
while True:
    q = (f'{WFS}?service=WFS&version=2.0.0&request=GetFeature&typeNames=BAG3D:tiles&outputFormat=application/json&srsName=EPSG:28992'
         f'&bbox={min(xs):.0f},{min(ys):.0f},{max(xs):.0f},{max(ys):.0f},EPSG:28992&count=1000&startIndex={start}&sortBy=tile_id&propertyName=tile_id,cj_download,cj_sha256')
    page = json.loads(get(q))['features']
    for f in page:
        p = f['properties']
        if p.get('cj_download'): tiles[p['tile_id']] = (p['cj_download'], p['cj_sha256'])
    start += 1000
    if len(page) < 1000: break
print(f'lod22: {len(tiles)} tiles in the frame', flush=True)

def fetch(item):
    tid, (url, sha) = item; out = os.path.join(D, tid.replace('/', '-') + '.city.json.gz')
    if os.path.exists(out) and hashlib.sha256(open(out, 'rb').read()).hexdigest() == sha: return 0
    for _ in range(3):
        data = get(url, 600)
        if hashlib.sha256(data).hexdigest() == sha:
            open(out + '.part', 'wb').write(data); os.replace(out + '.part', out); return len(data)
    print('lod22: failed', tid, flush=True); return -1

with concurrent.futures.ThreadPoolExecutor(8) as ex: res = list(ex.map(fetch, tiles.items()))
print(f"lod22: {sum(1 for r in res if r < 0)} failed, {round(sum(r for r in res if r > 0) / 1e6)} MB new, "
      f"{round(sum(os.path.getsize(os.path.join(D, f)) for f in os.listdir(D)) / 1e6)} MB in all", flush=True)
