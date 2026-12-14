# Taken from Living Eindhoven (github.com/jdungen/living-eindhoven, MIT License, (c) 2026 Living Boston contributors).
"""Health figures for the data layer: the RIVM's Gezondheid per wijk en buurt (table 50150NED, CC BY 4.0), estimates
for every neighbourhood from the Gezondheidsmonitor Volwassenen en Ouderen of the GGD'en, CBS and RIVM.

Adds a group 'Gezondheid' to cities/<CITY>/static/stats/buurten.json, which cbs.py writes first. The table uses the
neighbourhood codes of 2024, as the boundaries in buurten.json do, so a neighbourhood is matched by its code alone.
The monitor is held every four years (2012, 2016, 2020, 2022, 2024; the next figures come mid-2029). Its years are
added to the file's list of years where they are missing; the other figures get no value for them, and the panel
leaves out a year in which a figure has none.

The figures are model estimates for adults (18 and over), not counts: the panel says so beside them.

  python gezondheid.py [path to buurten.json]     (cbs.py runs it at its end; needs only the standard library)"""
import os, sys, json, re, time, urllib.request, urllib.parse

TABLE = '50150NED'
BASE = f'https://dataderden.cbs.nl/ODataApi/odata/{TABLE}'
AGE = '20300'          # 18 years and older
MARGIN = 'MW00000'     # the estimate itself, not the bounds of its interval
SRC = "Gezondheidsmonitor Volwassenen en Ouderen, GGD'en/CBS/RIVM (bewerking o.b.v. SMAP-methodiek, RIVM; CC BY 4.0)"
NOTE = 'Schatting van het RIVM voor volwassenen (18+) uit de Gezondheidsmonitor, geen telling; gebruik met voorzichtigheid.'
# id, label, column (without its number), digits
IND = [
    ('gz_goed', 'Ervaren gezondheid goed of zeer goed', 'GoedErvarenGezondheid', 0),
    ('gz_angst', 'Hoog risico op angststoornis of depressie', 'HoogRisicoAngststoornisOfDepressie', 0),
    ('gz_eenzaam', 'Eenzaam', 'Eenzaam', 0),
    ('gz_rondkomen', 'Moeite met rondkomen', 'MoeiteMetRondkomen', 0),
    ('gz_overgewicht', 'Overgewicht', 'Overgewicht', 0),
    ('gz_roken', 'Rookt', 'RooktTabak', 0),
    ('gz_bewegen', 'Voldoet aan de beweegrichtlijn', 'VoldoetAanDeBeweegrichtlijn', 0),
    ('gz_vliegtuig', 'Ernstige geluidhinder door vliegverkeer', 'ErnstigeGeluidhinderVliegverkeer', 1),
]


def get(url, tries=5):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'user-agent': 'open-data-client/1.0', 'accept': 'application/json'}), timeout=120) as r: return json.load(r)
        except Exception:
            if k == tries - 1: raise
            time.sleep(2 + 3 * k)


def col(row, name):
    for k, v in row.items():
        if re.sub(r'_\d+$', '', k) == name: return v if isinstance(v, (int, float)) and v > -99990 else None
    return None


def fetch(municipalities):
    """{(code, year): row} for the neighbourhoods of these municipalities ('GM0772', ...)."""
    rows = {}
    for gm in municipalities:
        f = f"startswith(WijkenEnBuurten,'BU{gm[2:]}') and Leeftijd eq '{AGE}' and Marges eq '{MARGIN}'"
        u = f'{BASE}/TypedDataSet?$format=json&$filter=' + urllib.parse.quote(f)
        while u:
            d = get(u)
            for r in d['value']: rows[(r['WijkenEnBuurten'].strip(), int(r['Perioden'][:4]))] = r
            u = d.get('odata.nextLink')
    return rows


def merge(d, rows):
    """Puts the health figures into the data layer's file d (as cbs.py wrote it), in place."""
    codes = [z[0] for z in d['zones']]
    got = sorted({y for (_, y) in rows})
    years = sorted(set(d['years']) | set(got))
    # widen the figures already there to the new list of years
    for id_ in list(d['v']):
        old = dict(zip(d['years'], d['v'][id_]))
        d['v'][id_] = [old.get(y, [None] * len(codes)) for y in years]
    d['years'] = years
    d['ind'] = [i for i in d['ind'] if i.get('group') != 'Gezondheid']
    for id_, label, name, digits in IND:
        v = [[None if (c, y) not in rows else col(rows[(c, y)], name) for c in codes] for y in years]
        n = sum(1 for yr in v for x in yr if x is not None)
        if not n: d['v'].pop(id_, None); print('no figures for', id_); continue
        d['v'][id_] = v
        d['ind'].append(dict(id=id_, label=label, unit='%', group='Gezondheid', digits=digits, src=SRC, note=NOTE))
    return d


if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'static', 'stats', 'buurten.json')
    d = json.load(open(path, encoding='utf8'))
    # the municipalities' codes from the neighbourhoods' codes: BU + gemeentecode (4) + wijk (2) + buurt (2)
    munis = sorted({'GM' + z[0][2:6] for z in d['zones']})
    rows = fetch(munis)
    hit = {c for (c, _) in rows}
    print(len(rows), 'rows;', sum(1 for z in d['zones'] if z[0] in hit), 'of', len(d['zones']), 'neighbourhoods matched', flush=True)
    merge(d, rows)
    json.dump(d, open(path, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    print('wrote', path, os.path.getsize(path) >> 10, 'kB')
