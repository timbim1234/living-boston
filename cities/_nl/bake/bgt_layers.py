"""Put the BGT's surfaces (fetch_bgt.py) into the OpenStreetMap layers the bake reads (<G>/osm/layers.pkl), as
L['surface']: [(polygon in the local frame, material), ...]. tools/bake/bake.py lays them over the ground in its order
(SURF_ORDER: the street on top, the fields below) and leaves out the guessed width of a street that lies on them.
The layers as OpenStreetMap gave them are kept as layers.osm.pkl, so this can run again.
After Living Eindhoven's bgt_layers.py (MIT; see the README), with the planted, unplanted and water surfaces added.

What a surface is drawn as follows what it is for and what it is made of, in a few quiet colours (web/src/engine/ground.ts):
asphalt, clinker (open paving of a street), paving (pavement, yards that are paved), square (a pedestrian area),
cyclepath, parking, yard (an erf), and the engine's own grass, park, wood, scrub, wetland, land, beach and water.

  python bgt_layers.py <G>        (needs CITY and tools/bake on PYTHONPATH)"""
import gzip, os, pickle, shutil, sys, collections
import numpy as np, shapely
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rd import rd_to_wgs
from geo import fwd, X0, X1, N0, N1

G = sys.argv[1]; P = f'{G}/osm/layers.pkl'; ORIG = f'{G}/osm/layers.osm.pkl'; F = f'{G}/bgt/surfaces.pkl.gz'
if not os.path.exists(F): print('no', F, '- the bake keeps OpenStreetMap\'s ground'); sys.exit(0)
if not os.path.exists(ORIG): shutil.copyfile(P, ORIG)
L = pickle.load(open(ORIG, 'rb'))

def material(ft, fn, fy):
    if ft in ('wegdeel', 'ondersteunendwegdeel'):
        if fn in ('spoorbaan', 'baan voor vliegverkeer'): return None          # the rails and runways draw these
        if fy == 'groenvoorziening': return 'grass'
        if fy == 'onverhard': return 'land'
        if fy == 'half verhard': return 'footpath'
        if ft == 'ondersteunendwegdeel': return 'paving'                         # a paved verge or traffic island
        if fn == 'fietspad': return 'cyclepath'
        if fn in ('voetpad', 'voetpad op trap', 'ruiterpad'): return 'paving'
        if fn == 'voetgangersgebied': return 'square'
        if fn == 'parkeervlak': return 'parking'
        return 'asphalt' if fy == 'gesloten verharding' else 'clinker'          # carriageways, woonerf, inrit, OV-baan
    if ft == 'begroeidterreindeel':
        if fy in ('loofbos', 'naaldbos', 'gemengd bos', 'houtwal'): return 'wood'
        if fy in ('struiken', 'heide'): return 'scrub'
        if fy in ('rietland', 'moeras', 'kwelder', 'slik'): return 'wetland'
        if fy in ('bouwland', 'boomteelt', 'fruitteelt', 'akkerbouw'): return 'land'
        if fy == 'duin': return 'beach'
        if fy == 'groenvoorziening': return 'park'
        return 'grass'                                                          # grasland agrarisch / overig
    if ft == 'onbegroeidterreindeel':
        if fy == 'erf': return 'yard'
        if fy in ('gesloten verharding', 'open verharding'): return 'paving'
        if fy == 'half verhard': return 'footpath'
        if fy == 'zand': return 'beach'
        return 'land'
    if ft == 'waterdeel': return None if fn == 'greppel, droge sloot' else 'water'
    if ft == 'ondersteunendwaterdeel': return 'wetland' if fn == 'slik' else 'grass'   # banks
    return None

S = pickle.load(gzip.open(F, 'rb'))
mats = [material(*k) for k in S['keys']]
geoms = shapely.from_wkb(S['wkb'])
geoms = shapely.transform(geoms, lambda c: np.column_stack(fwd(*rd_to_wgs(c[:, 0], c[:, 1]))))
c = shapely.centroid(geoms); cx, cy = shapely.get_x(c), shapely.get_y(c)
inside = (cx > X0 - 50) & (cx < X1 + 50) & (cy > N0 - 50) & (cy < N1 + 50)
out = [(g, mats[k]) for g, k, ok in zip(geoms, S['k'], inside) if ok and mats[k] is not None]
L['surface'] = out
print('surfaces:', len(out), dict(collections.Counter(m for _, m in out).most_common()), flush=True)
pickle.dump(L, open(P + '.part', 'wb')); os.replace(P + '.part', P)
