# Taken from Living Eindhoven (github.com/jdungen/living-eindhoven, MIT License, (c) 2026 Living Boston contributors).
"""Neighbourhood figures for the data layer: the CBS's Kerncijfers wijken en buurten (CC BY 4.0), one table a year,
joined to the neighbourhood boundaries of the newest year (PDOK, CBS wijken en buurten).

Writes into cities/<CITY>/static/stats, which ships with the app (not with the tiles, so figures can be refreshed
without baking the city again):
  buurten.png    a 20 m raster of the frame; red + 256 * green is the neighbourhood's index + 1, 0 is none
  buurten.json   {box, w, h, cell, years, zones: [[code, name, municipality, x, n, district]], ind: [{id, label, unit, group, digits}],
                  v: {id: [[value per zone] per year]}}  with null where the CBS gives none (too few people, or not yet out)

A neighbourhood is followed through the years by its code, or by its name within the municipality where the code was
changed. One that was split or merged has no figures for the years before.

  python cbs.py          (needs CITY, and tools/bake on PYTHONPATH; runs gezondheid.py at its end for the RIVM's health figures)"""
import concurrent.futures, os, sys, json, re, time, zlib, struct, urllib.request, urllib.parse
import numpy as np, shapely
from shapely.geometry import shape
from rasterio.features import rasterize
from rasterio.transform import Affine
from geo import fwd, to_local, X0, X1, N0, N1, CITY, CITY_DIR
OUT = os.path.join(CITY_DIR, 'static', 'stats'); os.makedirs(OUT, exist_ok=True)
B = CITY['bounds']; GEO_YEAR = 2024; CELL = 20
TABLES = {2026: '86358NED', 2025: '86165NED', 2024: '85984NED', 2023: '85618NED', 2022: '85318NED', 2021: '85039NED', 2020: '84799NED', 2019: '84583NED', 2018: '84286NED', 2017: '83765NED', 2016: '83487NED'}
# (Living Eindhoven also reads 2014 and 2015; Amsterdam renumbered its neighbourhoods in 2015, so here those years match too few.)

def get(url, tries=5):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'user-agent': 'open-data-client/1.0', 'accept': 'application/json, application/geo+json'}), timeout=60) as r: return json.load(r)
        except Exception:
            if k == tries - 1: raise
            time.sleep(2 + 3 * k)

# ---------------------------------------------------------------- boundaries
url = f'https://api.pdok.nl/cbs/wijken-en-buurten-{GEO_YEAR}/ogc/v1/collections/buurten/items?' + urllib.parse.urlencode(dict(f='json', limit=1000, bbox=f"{B['west']},{B['south']},{B['east']},{B['north']}"))
Z = {}
while url:
    d = get(url)
    for f in d['features']:
        p = f['properties']
        if p.get('water') == 'JA' or not f.get('geometry'): continue
        Z[p['buurtcode']] = (p['buurtnaam'], p['gemeentenaam'], p['gemeentecode'], to_local(shapely.make_valid(shape(f['geometry']))))
    url = next((l['href'] for l in d.get('links', []) if l.get('rel') == 'next'), None)
codes = sorted(Z); idx = {c: i for i, c in enumerate(codes)}
# the districts (wijken) the neighbourhoods belong to: the first six digits of a neighbourhood's code
WK = {}
url = f'https://api.pdok.nl/cbs/wijken-en-buurten-{GEO_YEAR}/ogc/v1/collections/wijken/items?' + urllib.parse.urlencode(dict(f='json', limit=1000, bbox=f"{B['west']},{B['south']},{B['east']},{B['north']}"))
while url:
    d = get(url)
    for f in d['features']: WK[f['properties']['wijkcode']] = f['properties']['wijknaam']
    url = next((l['href'] for l in d.get('links', []) if l.get('rel') == 'next'), None)
W, H = int((X1 - X0) // CELL), int((N1 - N0) // CELL)
T = Affine(CELL, 0, X0, 0, -CELL, N0 + H * CELL)          # row 0 is the north edge
ras = rasterize([(Z[c][3], i + 1) for i, c in enumerate(codes)], out_shape=(H, W), transform=T, dtype='uint16')
print(len(codes), 'neighbourhoods in', len({Z[c][2] for c in codes}), 'municipalities; raster', W, 'x', H, flush=True)

def png(path, a):
    rgb = np.zeros(a.shape + (3,), 'u1'); rgb[..., 0] = a & 255; rgb[..., 1] = a >> 8
    raw = b''.join(b'\0' + rgb[r].tobytes() for r in range(a.shape[0]))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', a.shape[1], a.shape[0], 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))
png(f'{OUT}/buurten.png', ras)

# ---------------------------------------------------------------- figures
# id, label, unit, group, digits, how: column names (any year's spelling), then what to do with them
def col(row, *names):
    for k, v in row.items():
        if re.sub(r'_\d+$', '', k) in names: return v if isinstance(v, (int, float)) and v > -99990 else None
    return None
def over65(r):
    # from 2026 the CBS splits 65 and older into 65 to 80 and 80 and older
    a = col(r, 'k_65JaarOfOuder')
    if a is not None: return a
    b, c = col(r, 'k_65JaarTot80Jaar'), col(r, 'k_80JaarOfOuder')
    return None if b is None or c is None else b + c
def share(a, b): return None if a is None or not b else round(100 * a / b, 1)
IND = [
    ('inwoners', 'Inwoners', '', 'Bevolking', 0, lambda r: col(r, 'AantalInwoners')),
    ('dichtheid', 'Bevolkingsdichtheid', 'per km²', 'Bevolking', 0, lambda r: col(r, 'Bevolkingsdichtheid')),
    ('p0_15', '0 tot 15 jaar', '%', 'Leeftijd', 0, lambda r: share(col(r, 'k_0Tot15Jaar'), col(r, 'AantalInwoners'))),
    ('p15_25', '15 tot 25 jaar', '%', 'Leeftijd', 0, lambda r: share(col(r, 'k_15Tot25Jaar'), col(r, 'AantalInwoners'))),
    ('p25_45', '25 tot 45 jaar', '%', 'Leeftijd', 0, lambda r: share(col(r, 'k_25Tot45Jaar'), col(r, 'AantalInwoners'))),
    ('p45_65', '45 tot 65 jaar', '%', 'Leeftijd', 0, lambda r: share(col(r, 'k_45Tot65Jaar'), col(r, 'AantalInwoners'))),
    ('p65', '65 jaar en ouder', '%', 'Leeftijd', 0, lambda r: share(over65(r), col(r, 'AantalInwoners'))),
    ('hh_grootte', 'Huishoudensgrootte', 'personen', 'Huishoudens', 1, lambda r: col(r, 'GemiddeldeHuishoudensgrootte')),
    ('hh_alleen', 'Eenpersoonshuishoudens', '%', 'Huishoudens', 0, lambda r: share(col(r, 'Eenpersoonshuishoudens'), col(r, 'HuishoudensTotaal'))),
    ('hh_kinderen', 'Huishoudens met kinderen', '%', 'Huishoudens', 0, lambda r: share(col(r, 'HuishoudensMetKinderen'), col(r, 'HuishoudensTotaal'))),
    ('inkomen', 'Inkomen per inwoner', '× € 1.000', 'Inkomen', 1, lambda r: col(r, 'GemiddeldInkomenPerInwoner')),
    ('laag_inkomen', 'Personen met laag inkomen (laagste 40%)', '%', 'Inkomen', 0, lambda r: col(r, 'k_40PersonenMetLaagsteInkomen')),
    ('hoog_inkomen', 'Personen met hoog inkomen (hoogste 20%)', '%', 'Inkomen', 0, lambda r: col(r, 'k_20PersonenMetHoogsteInkomen')),
    ('bijstand', 'Bijstand', 'per 1.000 inwoners', 'Inkomen', 0, lambda r: None if col(r, 'PersonenPerSoortUitkeringBijstand') is None or not col(r, 'AantalInwoners') else round(1000 * col(r, 'PersonenPerSoortUitkeringBijstand') / col(r, 'AantalInwoners'))),
    ('arbeid', 'Arbeidsparticipatie', '%', 'Inkomen', 0, lambda r: col(r, 'Nettoarbeidsparticipatie')),
    ('woz', 'WOZ-waarde woningen', '× € 1.000', 'Wonen', 0, lambda r: col(r, 'GemiddeldeWOZWaardeVanWoningen', 'GemiddeldeWoningwaarde')),
    ('koop', 'Koopwoningen', '%', 'Wonen', 0, lambda r: col(r, 'Koopwoningen')),
    ('corporatie', 'Huur van woningcorporatie', '%', 'Wonen', 0, lambda r: col(r, 'InBezitWoningcorporatie')),
    ('meergezins', 'Appartementen (meergezins)', '%', 'Wonen', 0, lambda r: col(r, 'PercentageMeergezinswoning')),
    ('gas', 'Aardgasverbruik per woning', 'm³', 'Energie', 0, lambda r: col(r, 'GemiddeldAardgasverbruik', 'GemiddeldAardgasverbruikTotaal')),
    ('stroom', 'Stroomlevering per woning', 'kWh', 'Energie', 0, lambda r: col(r, 'GemiddeldeElektriciteitslevering', 'GemiddeldeElektriciteitsleveringTotaal', 'GemiddeldElektriciteitsverbruikTotaal')),
    ('zon', 'Woningen met zonnestroom', '%', 'Energie', 0, lambda r: col(r, 'WoningenMetZonnestroom')),
    ('bedrijven', 'Bedrijfsvestigingen', '', 'Economie', 0, lambda r: col(r, 'BedrijfsvestigingenTotaal')),
    ('autos', "Auto's per huishouden", '', 'Economie', 1, lambda r: col(r, 'PersonenautoSParticulierenPerHh', 'PersonenautoSPerHuishouden')),
]
# a note under a figure, shown in the panel
NOTE = {
    'woz': 'Gemiddelde WOZ-waarde van de woningen in de buurt, zoals de gemeente die voor de belasting vaststelt. '
           'Het cijfer van een jaar gaat over de waarde op 1 januari van het jaar ervoor (2025: 1 januari 2024). '
           'Geen cijfer bij minder dan 20 woningen of als van minder dan 85% van de woningen de waarde bekend is. '
           'De waarde van één adres staat op wozwaardeloket.nl.',
}
munis = sorted({Z[c][2] for c in codes}); V = {i[0]: [] for i in IND}; years = []
byname = {(Z[c][2], Z[c][0].strip().lower()): c for c in codes}
for y in sorted(TABLES):
    rows = {}
    def muni(gm):
        out, u = [], f'https://opendata.cbs.nl/ODataApi/odata/{TABLES[y]}/TypedDataSet?$format=json&$filter=' + urllib.parse.quote(f"startswith(WijkenEnBuurten,'BU{gm[2:]}')")
        while u:
            d = get(u); out += d['value']; u = d.get('odata.nextLink')
        return out
    try:
        # the municipalities side by side: the CBS's server can take ten seconds or more for one
        with concurrent.futures.ThreadPoolExecutor(6) as ex:
            for part in ex.map(muni, munis):
                for r in part: rows[r['WijkenEnBuurten'].strip()] = r
    except Exception as e: print(y, 'not read:', e, flush=True); continue
    # the regions' names, for the years in which a code was different
    names = {}
    try:
        u = f'https://opendata.cbs.nl/ODataApi/odata/{TABLES[y]}/WijkenEnBuurten?$format=json&$select=Key,Title'
        while u:
            d = get(u)
            for r in d['value']: names[r['Key'].strip()] = r['Title'].strip().lower()
            u = d.get('odata.nextLink')
    except Exception: pass
    hit = {}
    for code, r in rows.items():
        if code in idx: hit[code] = r
    for code, r in rows.items():
        c = byname.get(('GM' + code[2:6], names.get(code, '')))
        if c and c not in hit: hit[c] = r
    if len(hit) < len(codes) * 0.3: print(y, 'only', len(hit), 'of', len(codes), 'matched; left out', flush=True); continue
    years.append(y)
    for id_, *_, fn in IND: V[id_].append([fn(hit[c]) if c in hit else None for c in codes])
    print(y, 'matched', len(hit), 'of', len(codes), flush=True)
ind = []
for id_, label, unit, group, digits, _ in IND:
    have = sum(1 for yr in V[id_] for v in yr if v is not None)
    if not have: V.pop(id_); print('no figures for', id_); continue
    ind.append(dict(id=id_, label=label, unit=unit, group=group, digits=digits, **({'note': NOTE[id_]} if id_ in NOTE else {})))
zones = []
for c in codes:
    p = Z[c][3].representative_point(); zones.append([c, Z[c][0], Z[c][1], round(p.x), round(p.y), WK.get('WK' + c[2:8], '')])
json.dump(dict(source='CBS, Kerncijfers wijken en buurten (CC BY 4.0)', box=[X0, N0 + H * CELL - H * CELL, X0 + W * CELL, N0 + H * CELL], w=W, h=H, cell=CELL, years=years, zones=zones, ind=ind, v=V),
          open(f'{OUT}/buurten.json', 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print('wrote', OUT, os.path.getsize(f'{OUT}/buurten.json') >> 10, 'kB json,', os.path.getsize(f'{OUT}/buurten.png') >> 10, 'kB png')
# the health figures of the RIVM beside the CBS's (gezondheid.py adds them to the same file)
import runpy; sys.argv = [os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gezondheid.py'), f'{OUT}/buurten.json']; runpy.run_path(sys.argv[0], run_name='__main__')
