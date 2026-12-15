"""Plekken uit OpenStreetMap voor het stadsleven: podia en zalen, kunst in de openbare ruimte en markten.

    python plekken.py <osm.pbf> [uit.json]

Schrijft cities/<CITY>/static/stats/plekken.json (de adapter cities/_nl/adapters/culture/plekken.ts leest het):
  venues:  [naam, soort, lat, lon, capaciteit]     theater, bioscoop, concertzaal, poppodium, museum, stadion, ...
  art:     [naam, kunstenaar, soort, lat, lon]
  markets: [naam, opening_hours, lat, lon]
  stations: [naam, soort, lat, lon]       trein, metro of sneltram (railway=station/halt; een station als knoop en als vlak telt één keer)
Een vlak krijgt het gemiddelde van zijn hoeken. OSM-gegevens: © OpenStreetMap-bijdragers, ODbL.
"""
import json, os, sys
import osmium
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools', 'bake'))
from geo import CITY_DIR, S, W, N, E

pbf = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(CITY_DIR, 'static', 'stats', 'plekken.json')

VENUE = {('amenity', 'theatre'): 'theater', ('amenity', 'cinema'): 'bioscoop', ('amenity', 'arts_centre'): 'kunstcentrum', ('amenity', 'music_venue'): 'poppodium',
         ('amenity', 'concert_hall'): 'concertzaal', ('amenity', 'events_venue'): 'evenementenlocatie', ('amenity', 'conference_centre'): 'congrescentrum',
         ('amenity', 'nightclub'): 'club', ('tourism', 'museum'): 'museum', ('tourism', 'gallery'): 'galerie', ('leisure', 'stadium'): 'stadion',
         ('amenity', 'library'): 'bibliotheek', ('amenity', 'community_centre'): 'buurthuis'}
inb = lambda lat, lon: S < lat < N and W < lon < E
venues, art, markets, stations, seen = [], [], [], [], set()

def station_kind(t):
    if t.get('railway') not in ('station', 'halt') or t.get('usage') == 'tourism' or t.get('railway:historic'): return None
    st = t.get('station', '')
    return 'metro' if st == 'subway' else 'sneltram' if st == 'light_rail' else None if st in ('funicular', 'miniature', 'monorail') else 'trein'

def where(o):
    if o.is_node():
        return (o.location.lat, o.location.lon) if o.location.valid() else None
    pts = []
    try:
        for ring in o.outer_rings():
            pts += [(n.lat, n.lon) for n in ring if n.location.valid()]
            break
    except Exception:
        return None
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)) if pts else None

def take(o):
    t = o.tags
    kind = next((v for (k, val), v in VENUE.items() if t.get(k) == val), None)
    is_art = t.get('tourism') == 'artwork'
    is_market = t.get('amenity') == 'marketplace'
    st = station_kind(t)
    if not (kind or is_art or is_market or st): return
    p = where(o)
    if not p or not inb(*p): return
    key = (o.is_node(), o.id if o.is_node() else o.orig_id())
    if key in seen: return
    seen.add(key)
    lat, lon = round(p[0], 6), round(p[1], 6)
    name = t.get('name', '')
    if kind and name:
        cap = t.get('capacity', '')
        venues.append([name, kind, lat, lon, int(cap) if cap.isdigit() else None])
    elif is_art:
        art.append([name, t.get('artist_name', ''), t.get('artwork_type', ''), lat, lon])
    elif is_market:
        markets.append([name or 'Markt', t.get('opening_hours', ''), lat, lon])
    elif st and name and not any(n == name and k == st and abs(a - lat) < 0.004 and abs(b - lon) < 0.006 for n, k, a, b in stations):
        stations.append([name, st, lat, lon])

keys = osmium.filter.KeyFilter('amenity', 'tourism', 'leisure', 'railway')
for o in osmium.FileProcessor(pbf).with_locations().with_areas().with_filter(keys):
    if o.is_node() or o.is_area(): take(o)

os.makedirs(os.path.dirname(out), exist_ok=True)
json.dump({'source': 'OpenStreetMap', 'venues': venues, 'art': art, 'markets': markets, 'stations': stations}, open(out, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print(f'plekken: {len(venues)} zalen en podia, {len(art)} kunstwerken, {len(markets)} markten -> {out}')
