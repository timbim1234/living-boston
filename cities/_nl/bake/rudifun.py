"""Spatial density and character per neighbourhood, added to the data layer's figures (static/stats/buurten.json, made by cbs.py).

The source is the PBL's neighbourhood file of the Gebiedstegels (PBL, 2026), as the CityMaker Citylabs repository holds it
(data/gebiedstegels-pbl/gebiedstegels-buurten.csv): per neighbourhood the RUDIFUN densities of 2026 (FSI, GSI, OSR, L,
MXI), homes per hectare, the median building year, the degree of urbanity, and the neighbourhood type of the Gebiedstegels.
It is joined by neighbourhood code; a neighbourhood the PBL does not describe (a polder, a wood, a rail yard) has no figure.

Two chapters come of it:
  Karakter   the neighbourhood type (a kind, not a number: drawn in its own colour, as the Gebiedstegels tool does), the
             degree of urbanity and the median building year
  Ruimte     FSI, GSI, OSR, building layers, the share of homes in the floor space (MXI) and homes per hectare

  python rudifun.py [path to the csv]     (needs CITY, and tools/bake on PYTHONPATH; RUDIFUN_CSV may name the file too)"""
import csv, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geo import ROOT, CITY_DIR

OUT = os.path.join(CITY_DIR, 'static', 'stats', 'buurten.json')
CSV = (sys.argv[1] if len(sys.argv) > 1 else None) or os.environ.get('RUDIFUN_CSV') or \
      os.path.join(os.path.dirname(ROOT), 'data', 'gebiedstegels-pbl', 'gebiedstegels-buurten.csv')
if not os.path.exists(CSV) or not os.path.exists(OUT): print('rudifun: no PBL file or no figures, skipped'); sys.exit(0)

# The neighbourhood types of the Gebiedstegels, in the order and colours of the Citylabs tool (CityMaker data palette)
TYPES = [
    ('historisch', '#DF7AF6', 'Kernen en dorpen'), ('dorps', '#B9E1C9', 'Kernen en dorpen'),
    ('vooroorlogs hoogstedelijk', '#B8412C', 'Hoogstedelijk'), ('naoorlogs hoogstedelijk', '#E0644D', 'Hoogstedelijk'),
    ('70-90 hoogstedelijk', '#F07D68', 'Hoogstedelijk'), ('90-10 hoogstedelijk', '#F5A797', 'Hoogstedelijk'),
    ('+10 hoogstedelijk', '#F9CFC6', 'Hoogstedelijk'),
    ('vooroorlogs laagstedelijk', '#B07A1F', 'Laagstedelijk'), ('naoorlogs laagstedelijk', '#D9963A', 'Laagstedelijk'),
    ('70-90 laagstedelijk', '#EFA35A', 'Laagstedelijk'), ('90-10 laagstedelijk', '#F2D245', 'Laagstedelijk'),
    ('+10 laagstedelijk', '#F7E9A6', 'Laagstedelijk'),
    ('bedrijventerrein / industrie', '#8F8F96', 'Werken'), ('kantoorgebied', '#9898F2', 'Werken'), ('campus', '#CFCFEF', 'Werken'),
    ('winkelgebied', '#E9CFEF', 'Werken'), ('haven', '#38A7F0', 'Werken'), ('kassengebied', '#A9D6D2', 'Werken'),
    ('park', '#51D686', 'Groen'), ('sport-/recreatieterrein', '#58D4C9', 'Groen'), ('overig', '#D3DAE4', 'Overig'),
]
TI = {t[0]: k for k, t in enumerate(TYPES)}

rows = {r['BU_CODE']: r for r in csv.DictReader(open(CSV, encoding='utf-8-sig'))}
d = json.load(open(OUT, encoding='utf8'))
codes = [z[0] for z in d['zones']]; N = len(codes)
def num(c, col, scale=1.0, digits=2):
    r = rows.get(c); s = (r or {}).get(col, '').strip()
    try: v = float(s)
    except ValueError: return None
    return round(v * scale, digits) if v == v else None

SRC = 'PBL, Gebiedstegels en RUDIFUN 2026 (per buurt, aangeleverd aan CityMaker Citylabs)'
FIG = [  # id, label, unit, group, digits, column, scale, note
    ('wijktype', 'Wijktype (Gebiedstegels)', '', 'Karakter', 0, 'buurttypol', 1,
     'De indeling van de buurten in typen van het PBL: naar stedelijkheid en bouwperiode, of naar wat er het meest is (werken, groen).'),
    ('stedelijkheid', 'Stedelijkheid', '', 'Karakter', 0, 'stedelijkh', 1,
     '1 is zeer sterk stedelijk (2.500 adressen of meer per km²), 5 niet stedelijk (minder dan 500), zoals het CBS het meet.'),
    ('bouwjaar_med', 'Bouwjaar (mediaan)', '', 'Karakter', 0, 'mediaan_bo', 1, 'Het middelste bouwjaar van de panden in de buurt.'),
    ('fsi', 'Bebouwingsdichtheid (FSI)', '', 'Ruimte', 2, 'FSI_26', 1,
     'Floor Space Index: vloeroppervlak per m² netto buurtoppervlak (de bouwblokken samen). 1 betekent evenveel vloer als grond.'),
    ('gsi', 'Bebouwd grondoppervlak (GSI)', '%', 'Ruimte', 0, 'GSI_26', 100,
     'Ground Space Index: het deel van het netto buurtoppervlak waar gebouwen op staan.'),
    ('osr', 'Open ruimte per m² vloer (OSR)', '', 'Ruimte', 1, 'OSR_26', 1,
     'Open Space Ratio: onbebouwde ruimte per m² vloeroppervlak. Hoe lager, hoe drukker de buitenruimte wordt gebruikt.'),
    ('lagen', 'Bouwlagen (L)', '', 'Ruimte', 1, 'L_26', 1, 'Het gemiddelde aantal bouwlagen: FSI gedeeld door GSI.'),
    ('mxi', 'Aandeel wonen in de vloer (MXI)', '%', 'Ruimte', 0, 'MXI_26', 100,
     'Mixed-use Index: het deel van het vloeroppervlak dat woning is. 100% is alleen wonen, rond 50% een echte menging.'),
    ('won_ha', 'Woningen per hectare', '', 'Ruimte', 0, 'won_ha', 1, 'Woningen per hectare buurtoppervlak.'),
]
last = len(d['years']) - 1; ids = {f[0] for f in FIG}
d['ind'] = [i for i in d['ind'] if i['id'] not in ids]
for id_, label, unit, group, digits, col, scale, note in FIG:
    if id_ == 'wijktype':
        vals = [TI.get((rows.get(c) or {}).get(col, '').strip()) for c in codes]
        used = sorted({v for v in vals if v is not None})
        # only the types that occur in the frame, in the tool's order; the values are indexes into that list
        cls = [list(TYPES[k]) for k in used]; vals = [None if v is None else used.index(v) for v in vals]
        d['ind'].append(dict(id=id_, label=label, unit=unit, group=group, digits=0, src=SRC, note=note, classes=cls))
    else:
        vals = [num(c, col, scale, digits) for c in codes]
        if id_ == 'osr': vals = [None if v is None or v >= 999 else v for v in vals]   # 999: a neighbourhood without floor space
        d['ind'].append(dict(id=id_, label=label, unit=unit, group=group, digits=digits, src=SRC, note=note))
    d['v'][id_] = [vals if k == last else [None] * N for k in range(len(d['years']))]
json.dump(d, open(OUT, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
hit = sum(1 for c in codes if c in rows)
print(f'rudifun: {hit} of {N} neighbourhoods described by the PBL; {len(FIG)} figures from {os.path.basename(CSV)}')
