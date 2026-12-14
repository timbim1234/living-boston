"""Climate maps from the Klimaateffectatlas (KEA, Stichting CAS) for the data layer, laid over the ground of the frame.

Each map is fetched once from the atlas's public WMS as one picture of the whole frame (about 5 m a pixel, coarser for a frame wider than 20 km) in
latitude and longitude, which the frame's projection maps linearly onto metres, so the picture needs no warping.
Its legend comes from the same service, as JSON, and is drawn by the app in its own style.

Writes into cities/<CITY>/static/stats/kea/: <id>.png per map and meta.json
  {source, box: [x0, n0, x1, n1] in metres, maps: [{id, label, group, note, legend: [[colour, label], ...]}]}

  python kea.py          (needs CITY, and tools/bake on PYTHONPATH)"""
import io, json, os, time, urllib.parse, urllib.request
from geo import CITY, CITY_DIR, X0, X1, N0, N1

WMS = 'https://cas.cloud.sogelink.com/public/data/org/gws/YWFMLMWERURF/kea_public/wms'
OUT = os.path.join(CITY_DIR, 'static', 'stats', 'kea'); os.makedirs(OUT, exist_ok=True)
B = CITY['bounds']; M_PX = max(5, max(X1 - X0, N1 - N0) / 4000)   # at most 4000 pixels a side, which every phone can hold as a texture
# id, the atlas's layer, label, group, note
MAPS = [
    ('hitte-eiland', 'hitteeiland', 'Stedelijk hitte-eiland', 'Hitte',
     'Hoeveel warmer het hier gemiddeld is dan op het platteland eromheen, door verharding, gebouwen en weinig groen.'),
    ('gevoelstemperatuur', 'gevoelstemperatuur_2022', 'Gevoelstemperatuur op een hete dag', 'Hitte',
     'De gevoelstemperatuur op een zomerdag van ongeveer 35 °C, met zon, schaduw en wind (2022).'),
    ('koelte', 'Afstand_tot_koelte', 'Afstand tot een koele plek', 'Hitte',
     'Hoe ver het vanaf een woning lopen is naar een koele plek buiten, zoals een park of schaduwrijk plein.'),
    ('overstroming', 'plaatsgebonden_overstromingskans_huidig_20_cm_20251120', 'Kans op overstroming (meer dan 20 cm)', 'Water',
     'De kans per jaar dat het water hier bij een dijkdoorbraak meer dan 20 cm hoog komt te staan, met de dijken van nu.'),
    ('bodemdaling', 'bodemdaling_2020_2050hoog', 'Bodemdaling 2020–2050', 'Bodem',
     'Hoeveel de bodem tussen 2020 en 2050 naar verwachting daalt, in het hoge klimaatscenario. Veengrond rond de plassen daalt het meest.'),
]

def get(url, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'living-city-bake'}), timeout=180) as r: return r.read()
        except Exception:
            if k == tries - 1: raise
            time.sleep(3 + 4 * k)

def legend(layer):
    d = json.loads(get(f'{WMS}?' + urllib.parse.urlencode(dict(service='WMS', version='1.3.0', request='GetLegendGraphic', layer=layer, format='application/json'))))
    out = []
    for lg in d.get('Legend', []):
        for rule in lg.get('rules', []):
            for s in rule.get('symbolizers', []):
                if 'Raster' in s:
                    for e in s['Raster'].get('colormap', {}).get('entries', []):
                        if e.get('label') and float(e.get('opacity', 1) or 1) > 0: out.append([e['color'].lower(), e['label']])
                else:
                    for kind in ('Polygon', 'Point', 'Line'):
                        if kind in s:
                            c = s[kind].get('fill') or s[kind].get('stroke') or (s[kind].get('graphics') or [{}])[0].get('fill')
                            if c and rule.get('title'): out.append([c.lower(), rule['title']])
    return out

W, H = round((X1 - X0) / M_PX), round((N1 - N0) / M_PX)
PIECE = 2000  # the most pixels a side asked of the server at once; a larger frame is fetched in pieces and put together

def picture(layer):
    """The whole frame as one PNG, from pieces of at most PIECE pixels a side (the frame is linear in degrees)."""
    from PIL import Image
    nx, ny = -(-W // PIECE), -(-H // PIECE); img = Image.new('RGBA', (W, H))
    for i in range(nx):
        for j in range(ny):
            px0, px1, py0, py1 = W * i // nx, W * (i + 1) // nx, H * j // ny, H * (j + 1) // ny
            w0 = B['west'] + (B['east'] - B['west']) * px0 / W; w1 = B['west'] + (B['east'] - B['west']) * px1 / W
            n0 = B['north'] - (B['north'] - B['south']) * py0 / H; s0 = B['north'] - (B['north'] - B['south']) * py1 / H
            png = get(f'{WMS}?' + urllib.parse.urlencode(dict(service='WMS', version='1.3.0', request='GetMap', layers=layer, styles='', crs='EPSG:4326',
                      bbox=f'{s0},{w0},{n0},{w1}', width=px1 - px0, height=py1 - py0, format='image/png', transparent='true')))
            if png[:4] != b'\x89PNG': print(layer, 'piece', i, j, 'gave no picture:', png[:200]); return None
            img.paste(Image.open(io.BytesIO(png)).convert('RGBA'), (px0, py0))
    out = io.BytesIO(); img.quantize(256, method=Image.Quantize.FASTOCTREE).save(out, "PNG", optimize=True); return out.getvalue()

maps = []
for id_, layer, label, group, note in MAPS:
    png = picture(layer)
    if png is None: print(id_, 'gave no picture'); continue
    open(os.path.join(OUT, id_ + '.png'), 'wb').write(png)
    maps.append(dict(id=id_, label=label, group=group, note=note, legend=legend(layer)))
    print(id_, W, 'x', H, len(png) >> 10, 'kB', len(maps[-1]['legend']), 'legend entries', flush=True)
json.dump(dict(source='Klimaateffectatlas (Stichting CAS), kaarten van de landelijke atlas', box=[X0, N0, X1, N1], maps=maps),
          open(os.path.join(OUT, 'meta.json'), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print('wrote', OUT)
