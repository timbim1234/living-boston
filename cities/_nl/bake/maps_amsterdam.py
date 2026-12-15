"""Maps Data of the Gemeente Amsterdam (maps.amsterdam.nl/open_geodata), for a frame that holds Amsterdam.

The municipality publishes some 160 map layers as GeoJSON in WGS84, free for any lawful use, commercial use included
(terms: maps.amsterdam.nl/open_geodata/terms.php; attribution welcome, not required; no suggestion that the municipality
endorses the result). Four steps take from them what fits the engine; each does nothing for a frame without Amsterdam:

  lamps  <G> <OUT>  the 131,000 street lights of Openbare verlichting, in the tree tiles (t/) in place of the lamps the bake
                    guessed from OSM and lit streets, wherever the register has lights (cells of 250 m). Run codec.py after.
  layer  <G>        figures per neighbourhood in static/stats/buurten.json (made by cbs.py): the function mix (Ruimte), the
                    route to natural-gas-free (Energie) and the homes in the building plans (Wonen); and
                    static/stats/amsterdam.json for the adapter (cities/_nl/adapters/civic/maps-amsterdam.ts): the building
                    plans, the works of the Uitvoeringsprogramma Stadsregie, the markets with their hours, the art and
                    culture spaces, the neighbourhood facilities and the art on buildings.
  future <G> <OUT>  the towers of Hoogbouw that are planned or rising, for the engine's "city to come" (OUT/future/): their
                    real footprints, extruded to their stated heights on the ground the bake laid. A tower the 3DBAG already
                    has standing (a fifth of its footprint under buildings at least 75% as tall) is left out.

The downloads are kept in <G>/maps-amsterdam and fetched again after a week.
  python maps_amsterdam.py lamps|layer|future <G> [<OUT>]     (needs CITY, and tools/bake on PYTHONPATH)"""
import collections, datetime, glob, gzip, hashlib, json, os, struct, sys, time, urllib.request
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geo import CITY, CITY_DIR, TILE, fwd

STEP, G = sys.argv[1], sys.argv[2]; OUT = sys.argv[3] if len(sys.argv) > 3 else None
B = CITY['bounds']
if not (B['south'] < 52.432 and B['north'] > 52.278 and B['west'] < 5.080 and B['east'] > 4.728):
    print('maps_amsterdam: Amsterdam is not in the frame, skipped'); sys.exit(0)
SRC = os.path.join(G, 'maps-amsterdam'); os.makedirs(SRC, exist_ok=True)
STATS = os.path.join(CITY_DIR, 'static', 'stats')
CREDIT = 'Gemeente Amsterdam, Maps Data (maps.amsterdam.nl/open_geodata)'
Q = 16.0

def layer(name, theme):
    """One map layer as GeoJSON features, from the cache when it is less than a week old."""
    p = os.path.join(SRC, name + '.geojson')
    if not os.path.exists(p) or time.time() - os.path.getmtime(p) > 7 * 86400:
        u = f'https://maps.amsterdam.nl/open_geodata/geojson_lnglat.php?KAARTLAAG={name}&THEMA={theme}'
        for k in range(4):
            try:
                b = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'open-data-client/1.0'}), timeout=300).read()
                json.loads(b); open(p + '.part', 'wb').write(b); os.replace(p + '.part', p); break
            except Exception as e:
                if k == 3: raise RuntimeError(f'{name}: {e}')
                time.sleep(3 + 5 * k)
    return json.load(open(p, encoding='utf8'))['features']

def inframe(lon, lat): return B['west'] <= lon <= B['east'] and B['south'] <= lat <= B['north']
def point(f):
    """A point on the feature: the point itself, or a point inside its polygon or on its line."""
    from shapely.geometry import shape
    g = f.get('geometry')
    if not g: return None
    if g['type'] == 'Point': return g['coordinates'][0], g['coordinates'][1]
    try: p = shape(g).representative_point(); return p.x, p.y
    except Exception: return None
def num(v):
    try: return float(str(v).replace(',', '.'))
    except (TypeError, ValueError): return None

def ground(OUT):
    """The ground exactly as the worldwide bake laid it (OUT/height.bin.gz), as in meshes.py."""
    META = json.load(open(f'{OUT}/meta.json')); GX0, GN0, GW, GH, CELL = META['gx0'], META['gn0'], META['gw'], META['gh'], META['cell']
    raw = gzip.open(f'{OUT}/height.bin.gz').read()
    if raw[:4] == b'LBH2':
        n_ = GW * GH; z_ = np.frombuffer(raw, 'u1', n_, 4).astype('i4') | (np.frombuffer(raw, 'u1', n_, 4 + n_).astype('i4') << 8)
        d_ = np.cumsum((z_ >> 1) ^ -(z_ & 1)).astype('i2'); HG = np.cumsum(d_.reshape(GH, GW).astype('i4'), axis=1).astype('i2').astype('f4') / Q
    else: HG = np.frombuffer(raw, '<i2').reshape(GH, GW).astype('f4') / Q
    def height(x, n):
        fx = np.clip((np.asarray(x) - GX0) / CELL, 0, GW - 1.001); fn = np.clip((np.asarray(n) - GN0) / CELL, 0, GH - 1.001)
        i, j = fx.astype(int), fn.astype(int); a, b = fx - i, fn - j
        return (HG[j, i] * (1 - a) + HG[j, i + 1] * a) * (1 - b) + (HG[j + 1, i] * (1 - a) + HG[j + 1, i + 1] * a) * b
    return META, height

# ---------------------------------------------------------------------------------------------------------------- lamps
if STEP == 'lamps':
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'tools', 'bake'))
    import codec
    F = layer('LICHTPUNTEN', 'lichtpunten')
    ll = np.array([f['geometry']['coordinates'][:2] for f in F if f.get('geometry') and f['geometry']['type'] == 'Point'], 'f8')
    ll = ll[(ll[:, 0] >= B['west']) & (ll[:, 0] <= B['east']) & (ll[:, 1] >= B['south']) & (ll[:, 1] <= B['north'])]
    X, N = fwd(ll[:, 0], ll[:, 1]); X, N = np.asarray(X), np.asarray(N)
    C = 250.0; covered = set(zip(np.floor(X / C).astype(int).tolist(), np.floor(N / C).astype(int).tolist()))
    META, height = ground(OUT)
    byt = collections.defaultdict(list)
    for k, key in enumerate(zip(np.floor(X / TILE).astype(int).tolist(), np.floor(N / TILE).astype(int).tolist())): byt[key].append(k)
    have = {tuple(map(int, os.path.basename(f)[:-7].split('_'))) for f in glob.glob(f'{OUT}/t/*.bin.gz')}
    made, kept, put, most = [], 0, 0, 0
    for key in sorted(set(byt) | have):
        a, b = key; ox, on = a * TILE + 500, b * TILE + 500; trees, old = None, np.zeros((0, 4), 'i2')
        if key in have:
            _, s = codec.read(f'{OUT}/t/{a}_{b}.bin.gz'); trees = s.get('t'); old = s.get('l') if s.get('l') is not None else old
        if len(old):   # the guessed lamps stay only where the register has none
            wx, wn = old[:, 0] / Q + ox, -old[:, 2] / Q + on
            old = old[[(int(x // C), int(n // C)) not in covered for x, n in zip(wx, wn)]]; kept += len(old)
        ks = np.array(byt.get(key, []), int)
        if len(ks) > 1200: ks = ks[np.linspace(0, len(ks) - 1, 1200).astype(int)]     # the bake's own limit per tile, spread evenly
        la = np.zeros((len(ks), 4), 'i2')
        if len(ks):
            la[:, 0] = np.clip(np.round((X[ks] - ox) * Q), -32767, 32767)
            la[:, 1] = np.clip(np.round(height(X[ks], N[ks]) * Q), -32767, 32767)
            la[:, 2] = np.clip(np.round(-(N[ks] - on) * Q), -32767, 32767)
        la = np.concatenate([la, old.astype('i2')])[:1200]; put += len(ks)
        if key in have: os.remove(f'{OUT}/t/{a}_{b}.bin.gz')
        if (trees is not None and len(trees)) or len(la):
            codec.write(f'{OUT}/t/{a}_{b}.bin', {}, {'t': trees if trees is not None and len(trees) else None, 'l': la if len(la) else None})
            made.append([a, b]); most = max(most, len(la))
    META['tiles']['t'] = made; json.dump(META, open(f'{OUT}/meta.json', 'w'), separators=(',', ':'))
    print(f'maps_amsterdam lamps: {len(X)} street lights in the frame, {put} placed, {kept} guessed lamps kept outside the register; '
          f'{len(made)} tiles, at most {most} lamps in one')

# ---------------------------------------------------------------------------------------------------------------- layer
elif STEP == 'layer':
    from PIL import Image
    OUTJ = os.path.join(STATS, 'buurten.json')
    if not os.path.exists(OUTJ): print('maps_amsterdam: no buurten.json (run cbs.py first), skipped'); sys.exit(0)
    d = json.load(open(OUTJ, encoding='utf8')); codes = [z[0] for z in d['zones']]; N_ = len(codes); at = {c: i for i, c in enumerate(codes)}
    year = datetime.date.today().year

    # the zone under a point, from the 20 m raster cbs.py drew (red + 256 * green = index + 1)
    im = np.asarray(Image.open(os.path.join(STATS, 'buurten.png')).convert('RGB')).astype('i4'); ZR = im[..., 0] + 256 * im[..., 1] - 1
    X0, _, _, N1 = d['box']; CELLB = d['cell']
    def zone(lon, lat):
        x, n = fwd(lon, lat); c, r = int((float(x) - X0) // CELLB), int((N1 - float(n)) // CELLB)
        return int(ZR[r, c]) if 0 <= r < ZR.shape[0] and 0 <= c < ZR.shape[1] and ZR[r, c] >= 0 else None

    FIG = []   # (id, label, unit, group, digits, values, note, classes)
    # Functiemix: the floor space of homes, facilities and work per neighbourhood (Amsterdam's own codes sit in the CBS codes)
    fm = {('BU0363' + f['properties']['Buurtcode']): f['properties'] for f in layer('FUNCTIEMIX_BUURTEN', 'functiemix')}
    CAT = [('WON', 'Vooral wonen', '#F2D245'), ('WON_VZN', 'Wonen en voorzieningen', '#EFA35A'), ('WON_WRK', 'Wonen en werken', '#F07D68'),
           ('GEMENGD', 'Gemengd', '#DF7AF6'), ('VZN', 'Vooral voorzieningen', '#51D686'), ('VZN_WRK', 'Voorzieningen en werken', '#58D4C9'),
           ('WRK', 'Vooral werken', '#9898F2')]
    ci = {c[0]: k for k, c in enumerate(CAT)}
    vals = [ci.get((fm.get(c) or {}).get('CAT')) for c in codes]; used = sorted({v for v in vals if v is not None})
    FIG.append(('fm_type', 'Functiemix (Amsterdam)', '', 'Ruimte', 0, [None if v is None else used.index(v) for v in vals],
                'Wat de vloer van de buurt het meest is: wonen, voorzieningen of werk, of een menging. Alleen de gemeente Amsterdam.',
                [[CAT[k][1], CAT[k][2], 'Functiemix'] for k in used]))
    for col, id_, label in (('WON_PERC', 'fm_won', 'Vloer voor wonen'), ('VZN_PERC', 'fm_vzn', 'Vloer voor voorzieningen'), ('WRK_PERC', 'fm_wrk', 'Vloer voor werken')):
        FIG.append((id_, label + ' (Amsterdam)', '%', 'Ruimte', 0, [num((fm.get(c) or {}).get(col)) for c in codes],
                    'Het deel van het vloeroppervlak in de buurt, naar de Functiekaart van de gemeente. Alleen de gemeente Amsterdam.', None))
    hit_fm = sum(1 for c in codes if c in fm)

    # Aardgasvrij: the route each neighbourhood takes off natural gas. Its neighbourhoods carry older codes than the CBS's,
    # so each CBS neighbourhood takes the route of the plan's polygon its middle lies in.
    from shapely.geometry import shape, Point
    from shapely.strtree import STRtree
    from geo import inv
    AG = [(shape(f['geometry']), f['properties']) for f in layer('AARDGASVRIJ', 'aardgasvrij') if f.get('geometry')]
    AG = [(g if g.is_valid else g.buffer(0), p) for g, p in AG]; tree = STRtree([g for g, _ in AG]); ag = {}
    for z in d['zones']:
        lon, lat = inv(z[3], z[4]); pt = Point(float(lon), float(lat))
        for k in tree.query(pt):
            if AG[k][0].contains(pt): ag[z[0]] = AG[k][1]; break
    ROUTE = [('volledig op het warmtenet', 'Al op het warmtenet', '#B8412C'), ('tussen 2020 en 2030', 'Warmtenet, 2020 tot 2030', '#E0644D'),
             ('tussen 2022 en 2032', 'Warmtenet, 2022 tot 2032', '#F07D68'), ('vanaf 2030', 'Warmtenet, vanaf 2030', '#F5A797'),
             ('Lokale bronnetten en warmtenet', 'Bronnetten en warmtenet', '#58D4C9'), ('Lokale bronnetten', 'Lokale bronnetten', '#A9D6D2'),
             ('All electric', 'All electric', '#9898F2'), ('gasnet', 'Gasnet, 70% minder gas in 2040', '#F2D245'),
             ('Nieuwbouw', 'Volgt de gebiedsontwikkeling', '#CFCFEF'), ('onbebouwd', 'Grotendeels onbebouwd', '#D3DAE4')]
    def route(t):
        for k, (key, _, _) in enumerate(ROUTE):
            if key.lower() in (t or '').lower(): return k
        return None
    vals = [route((ag.get(c) or {}).get('toelichting')) for c in codes]; used = sorted({v for v in vals if v is not None})
    FIG.append(('aardgasvrij', 'Route naar aardgasvrij (Amsterdam)', '', 'Energie', 0, [None if v is None else used.index(v) for v in vals],
                'Hoe en wanneer de buurt van het aardgas af gaat, naar het plan van de gemeente: warmtenet, bronnetten, all electric of een zuiniger gasnet.',
                [[ROUTE[k][1], ROUTE[k][2], 'Aardgasvrij'] for k in used]))
    hit_ag = sum(1 for c in codes if c in ag)

    # Woningbouwplannen: homes in the plans per neighbourhood (each plan counted in the neighbourhood its middle lies in)
    P = layer('WONINGBOUWPLANNEN', 'woningbouwplannen'); plan_n, plan_soc, bouw_n = [0] * N_, [0] * N_, [0] * N_; plans = []
    for f in P:
        p, pt = f['properties'], point(f)
        if not pt or not inframe(*pt): continue
        tot, fase, start = int(num(p.get('Totaal')) or 0), p.get('Fase') or '', int(num(p.get('Start_bouw')) or 0)
        z = zone(*pt); rising = fase == 'In aanbouw genomen'
        if z is not None:
            if not rising: plan_n[z] += tot; plan_soc[z] += int(num(p.get('Sociale_huur')) or 0)
            elif start >= year - 2: bouw_n[z] += tot
        if not rising or start >= year - 2:
            plans.append([p.get('Projectnaam') or 'Woningbouwplan', fase, start or None, tot, int(num(p.get('Sociale_huur')) or 0), int(num(p.get('Middeldure_huur')) or 0),
                          int(sum(num(p.get(k)) or 0 for k in ('Dure_huur', 'Dure_huur_of_Koop', 'Koop'))), round(pt[1], 6), round(pt[0], 6)])
    FIG.append(('wbp_plan', 'Woningen in de plannen (Amsterdam)', '', 'Wonen', 0, [v or None for v in plan_n],
                'Woningen in bouwplannen die nog niet in aanbouw zijn (verkenning, principebesluit of investeringsbesluit), naar de Monitor Woningbouwplannen.', None))
    FIG.append(('wbp_sociaal', 'Sociale huur in de plannen (Amsterdam)', '%', 'Wonen', 0, [round(100 * s / n) if n else None for s, n in zip(plan_soc, plan_n)],
                'Het deel sociale huur in de woningen die gepland zijn en nog niet in aanbouw.', None))
    FIG.append(('wbp_bouw', f'Woningen in aanbouw sinds {year - 2} (Amsterdam)', '', 'Wonen', 0, [v or None for v in bouw_n],
                'Woningen in plannen die sinds twee jaar in aanbouw zijn genomen.', None))

    last = len(d['years']) - 1; ids = {f[0] for f in FIG}
    d['ind'] = [i for i in d['ind'] if i['id'] not in ids]
    for id_, label, unit, group, digits, vals, note, cls in FIG:
        e = dict(id=id_, label=label, unit=unit, group=group, digits=digits, src=CREDIT, note=note)
        if cls: e['classes'] = cls
        d['ind'].append(e); d['v'][id_] = [vals if k == last else [None] * N_ for k in range(len(d['years']))]
    json.dump(d, open(OUTJ, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))

    # ---- the live layers' file
    works = []
    for f in layer('STEDELIJKE_PROGRAMMERING', 'uitvoeringsprogramma'):
        p, pt = f['properties'], point(f)
        if not pt or not inframe(*pt): continue
        works.append([p.get('Projectnaam') or 'Project', p.get('Opdracht_organisatie') or '', (p.get('Projectbeschrijving') or '').strip()[:240],
                      int(num(p.get('GSU_jaar')) or 0), int(num(p.get('GSU_kwartaal')) or 1), int(num(p.get('GEU_jaar')) or 0), int(num(p.get('GEU_kwartaal')) or 4),
                      p.get('Hindergradatie') or '', round(pt[1], 6), round(pt[0], 6)])
    DAYS = ['Maandag', 'Dinsdag', 'Woensdag', 'Donderdag', 'Vrijdag', 'Zaterdag', 'Zondag']
    markets = [[p.get('Locatie') or 'Markt', p.get('Artikelen') or '', [p.get(k) or '' for k in DAYS], round(pt[1], 6), round(pt[0], 6)]
               for f in layer('MARKTEN', 'markten') for p, pt in [(f['properties'], point(f))] if pt and inframe(*pt)]
    DISC = {'BeeldendeKunst_Fotografie': 'beeldende kunst en fotografie', 'Debat_Letteren': 'debat en letteren', 'CreatieveIndustrie_Ontwerp': 'ontwerp',
            'TV_Radio': 'tv en radio', 'Multidisciplinair': 'multidisciplinair'}
    culture = [[p.get('Naamorganisatie') or 'Culturele ruimte', DISC.get(p.get('Kunstdiscipline'), (p.get('Kunstdiscipline') or '').lower()),
                '' if p.get('Type_ruimte_1') in (None, 'Onbekend', 'geen') else p.get('Type_ruimte_1'), (p.get('Beschrijving') or '')[:200], round(pt[1], 6), round(pt[0], 6)]
               for f in layer('KUNST_CULTUUR', 'kunstencultuur') for p, pt in [(f['properties'], point(f))] if pt and inframe(*pt)]
    KEEP = {'Basisvoorzieningen', 'Kunst en Cultuur'}
    facilities = [[p.get('Naam') or p.get('Categorie') or 'Voorziening', p.get('Categorie') or '', ' '.join(x for x in (p.get('Adres'), p.get('Huisnummer')) if x), round(pt[1], 6), round(pt[0], 6)]
                  for f in layer('MAATSCHAPPELIJKE_VZN', 'maatschappelijke_voorzieningen') for p, pt in [(f['properties'], point(f))]
                  if pt and inframe(*pt) and p.get('Domein') in KEEP]
    wallart = [[p.get('Titel_kunstwerk') or 'Wandkunst', p.get('Kunstenaar') or '', int(num(p.get('Jaartal')) or 0) or None, (p.get('Techniek') or '').lower(),
                p.get('Adres_gebouw') or '', round(pt[1], 6), round(pt[0], 6)]
               for f in layer('WANDKUNST', 'wandkunst') for p, pt in [(f['properties'], point(f))] if pt and inframe(*pt)]
    out = dict(source=CREDIT, built=time.strftime('%Y-%m-%d'), plans=plans, works=works, markets=markets, culture=culture, facilities=facilities, wallart=wallart)
    json.dump(out, open(os.path.join(STATS, 'amsterdam.json'), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    print(f'maps_amsterdam layer: functiemix {hit_fm}, aardgasvrij {hit_ag} of {N_} neighbourhoods; {sum(plan_n)} planned homes; '
          f'amsterdam.json: {len(plans)} plans, {len(works)} works, {len(markets)} markets, {len(culture)} culture, {len(facilities)} facilities, {len(wallart)} wall art')

# ---------------------------------------------------------------------------------------------------------------- future
elif STEP == 'future':
    import duckdb, mapbox_earcut as earcut
    from shapely.geometry import shape, Polygon, MultiPolygon
    from shapely import wkb as WKB
    META, height = ground(OUT)
    F = [f for f in layer('HOOGBOUW_VLAK', 'hoogbouw') if (f['properties'].get('Status') in ('Gepland', 'In aanbouw')) and f.get('geometry')]
    bp = os.path.join(G, 'overture', 'building.parquet')
    con = duckdb.connect(); con.execute('load spatial')
    def local(poly):
        def ring(r): x, n = fwd(np.array(r.coords)[:, 0], np.array(r.coords)[:, 1]); return np.column_stack([x, n])
        return Polygon(ring(poly.exterior), [ring(i) for i in poly.interiors])
    P, I, ST, models, nv, skipped = [], [], [], [], 0, []
    for f in F:
        p = f['properties']; top_h = num(p.get('Hoogte'))
        if not top_h or top_h < 10: continue
        g = shape(f['geometry']); g = g if g.is_valid else g.buffer(0)
        c = g.representative_point()
        if not inframe(c.x, c.y): continue
        # already standing in the 3DBAG? buildings at least 3/4 as tall covering a fifth of the footprint together (a tower
        # is often several BAG buildings, and its tall part may stand on a wide low plinth)
        if os.path.exists(bp):
            r = con.execute(f"select coalesce(sum(ST_Area(ST_Intersection(ST_GeomFromWKB(wkb), ST_GeomFromText(?)))), 0) from '{bp}' "
                            f"where height >= ? and ST_Intersects(ST_GeomFromWKB(wkb), ST_GeomFromText(?))", [g.wkt, 0.75 * top_h, g.wkt]).fetchone()[0]
            if r > 0.2 * g.area: skipped.append(p.get('Naam')); continue
        polys = [g] if isinstance(g, Polygon) else list(g.geoms) if isinstance(g, MultiPolygon) else []
        rising = p.get('Status') == 'In aanbouw'; lo3, hi3 = None, None; i0 = sum(len(t) for t in I); first = nv
        for pg in polys:
            L = local(pg).simplify(0.3)
            if L.is_empty or L.area < 20: continue
            rings = [np.array(L.exterior.coords)[:-1]] + [np.array(r.coords)[:-1] for r in L.interiors]
            base = float(height(np.concatenate(rings)[:, 0], np.concatenate(rings)[:, 1]).min()); top = base + top_h
            V, T = [], []
            flat = np.concatenate(rings); ends = np.cumsum([len(r) for r in rings]).astype('u4')
            tri = earcut.triangulate_float64(np.ascontiguousarray(flat, 'f8'), ends).reshape(-1, 3)
            V.append(np.column_stack([flat[:, 0], np.full(len(flat), top), -flat[:, 1]])); T.append(tri)          # the roof
            o = len(flat)
            for r in rings:                                                                                       # the walls
                k = len(r); j = (np.arange(k) + 1) % k
                V.append(np.column_stack([r[:, 0], np.full(k, base - 3.0), -r[:, 1]])); V.append(np.column_stack([r[:, 0], np.full(k, top), -r[:, 1]]))
                a = np.arange(k) + o; b_ = j + o; c_ = np.arange(k) + o + k; d_ = j + o + k
                T.append(np.column_stack([a, b_, d_])); T.append(np.column_stack([a, d_, c_])); o += 2 * k
            V = np.concatenate(V).astype('<f4'); T = np.concatenate(T).astype('<u4')
            P.append(V); I.append(T.ravel() + nv); ST.append(np.full(len(V), 1 if rising else 0, '<f4')); nv += len(V)
            lo, hi = V.min(0), V.max(0); lo3 = lo if lo3 is None else np.minimum(lo3, lo); hi3 = hi if hi3 is None else np.maximum(hi3, hi)
        if lo3 is None: continue
        homes = int(sum(num(p.get(k)) or 0 for k in ('Huur_Vrije_sector', 'Koop', 'Huur_koop', 'Sociaal'))) or None
        bvo = num(p.get('BVO')); yr = int(num(p.get('Jaar')) or 0) or None
        models.append({'n': (p.get('Naam') or 'Toren').strip(), 's': 1 if rising else 0,
                       'b': [round(float(lo3[0]), 1), round(float(lo3[2]), 1), round(float(hi3[0]), 1), round(float(hi3[2]), 1), round(float(lo3[1]) + 3.0, 1), round(float(hi3[1]), 1)],
                       'i': [i0, sum(len(t) for t in I) - i0],
                       'p': [(p.get('Naam') or '').strip(), p.get('Status') or '', None, homes, round(bvo * 10.7639) if bvo else None, yr]})
    os.makedirs(f'{OUT}/future', exist_ok=True)
    if not models:
        for n in ('meta.json', 'mesh.bin.gz'):
            if os.path.exists(f'{OUT}/future/{n}'): os.remove(f'{OUT}/future/{n}')
        print('maps_amsterdam future: no towers to come'); sys.exit(0)
    Pa, Ia, Sa = np.concatenate(P), np.concatenate(I), np.concatenate(ST)
    body = gzip.compress(struct.pack('<4sII', b'LBF2', len(Pa), len(Ia)) + Pa.tobytes() + Ia.tobytes() + Sa.tobytes(), 9, mtime=0)
    open(f'{OUT}/future/mesh.bin.gz', 'wb').write(body)
    meta = {'v': hashlib.sha256(body).hexdigest()[:10], 'built': time.strftime('%Y-%m-%d'), 'credit': 'Gemeente Amsterdam, Hoogbouw (Maps Data)', 'models': models}
    json.dump(meta, open(f'{OUT}/future/meta.json', 'w', encoding='utf8'), separators=(',', ':'), ensure_ascii=False)
    print(f'maps_amsterdam future: {len(models)} towers, {sum(m["s"] for m in models)} rising; {len(skipped)} already in the 3DBAG; '
          f'{len(Pa)} vertices, {len(body) >> 10} kB')
else:
    sys.exit('usage: maps_amsterdam.py lamps|layer|future <G> [<OUT>]')
