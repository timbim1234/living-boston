"""The street lights where they really stand: every lichtmast in the BGT (paal, plus-type lichtmast, CC BY 4.0, PDOK's download
API), with Rijkswaterstaat's lights along the motorways (KernGIS, CC0) and OpenStreetMap's street lamps (ODbL), a light in two
of them (within 4 m) once, in the tree tiles (t/) in place of the lamps the bake guessed from lit streets, wherever these have
lights (cells of 250 m). A light on a bridge, a ramp or a dike stands on it (bruggen.py, bake.py). Most municipalities keep
their lights in the BGT's optional part (Rotterdam, Zwolle, Almere, Amsterdam: some 700 to the km2 in the centre); where one
does not (Amersfoort's own streets), the motorways' and OpenStreetMap's lights and the guessed lamps stay, cell by cell.
maps_amsterdam.py lamps puts the municipal register in after this, through place() below.

Kept: the current version of each pole (no end of registration), in use (bgt-status bestaand), inside the frame.

  python lampen.py <G> <OUT>      (needs CITY, and tools/bake on PYTHONPATH; run codec.py after. The extract is kept in
                                   <G>/bgt/palen.zip and <G>/rws/verlichting.csv: delete them to read again)"""
import collections, glob, gzip, json, os, pickle, re, sys, time, zipfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geo import TILE, fwd

Q = 16.0
t0 = time.time()
def log(*a): print(f'[{time.time() - t0:6.1f}]', *a, flush=True)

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

def decks(G, height):
    """deck_at(x, n): the highest measured deck within 2.5 m of each point, or the approach it stands on the edge of (bake.py's
    wegprofiel.npy), NaN where there is none; each bridge shifted onto this ground by its ring as bake.py does."""
    DK = None; bp = os.path.join(G, 'bruggen.pkl')
    if os.path.exists(bp):
        from scipy.spatial import cKDTree
        def shift(b):
            r = b['ring']; return float(np.median(height(r[:, 0], r[:, 1]) - r[:, 2])) if len(r) >= 8 else None
        brs = [b for b in pickle.load(open(bp, 'rb'))['bridges'] if len(b['deck'])]
        sh = [shift(b) for b in brs]; c0 = float(np.median([s for s in sh if s is not None] or [0.0]))
        if brs:
            DK = np.concatenate([np.column_stack([b['deck'][:, :2], b['deck'][:, 2] + (c0 if s is None else s)]) for b, s in zip(brs, sh)])
            DKT = cKDTree(DK[:, :2])
    # the approaches bake.py laid on the measured ground (an embankment up to a bridge): a light beside one stands on it
    RP = None; rp = os.path.join(G, 'wegprofiel.npy')
    if os.path.exists(rp):
        from scipy.spatial import cKDTree
        RP = np.load(rp).astype('f8'); RPT = cKDTree(RP[:, :2])
    def deck_at(x, n):
        out = np.full(len(x), np.nan)
        if not len(x): return out
        if DK is not None:
            d, k = DKT.query(np.column_stack([x, n]), k=8, distance_upper_bound=2.5)
            for i in range(len(x)):
                ok = np.isfinite(d[i])
                if ok.any(): out[i] = float(DK[k[i][ok], 2].max())
        if RP is not None:
            d, k = RPT.query(np.column_stack([x, n]), distance_upper_bound=12); ok = np.isfinite(d)
            if RP.shape[1] > 3: ok[ok] = d[ok] <= RP[k[ok], 3] + 3          # on the road's edge, not beside it
            out[ok] = np.fmax(out[ok], RP[k[ok], 2])
        return out
    return deck_at

def place(X, N, G, OUT, who, least=1):
    """The lights at local (X, N) into the tree tiles: they replace the lamps already there in each cell of 250 m that holds
    at least `least` of them, and keep the rest. A cell with fewer is left as it was (a register that holds a few poles here
    and there). At most 1,200 to a tile, as the bake itself, thinned evenly."""
    import codec
    X, N = np.asarray(X, 'f8'), np.asarray(N, 'f8'); C = 250.0
    cell = list(zip(np.floor(X / C).astype(int).tolist(), np.floor(N / C).astype(int).tolist())); cnt = collections.Counter(cell)
    ok = np.array([cnt[c] >= least for c in cell], bool); thin = len(X) - int(ok.sum()); X, N = X[ok], N[ok]
    covered = {c for c in cnt if cnt[c] >= least}
    if thin: print(f'{who}: {thin} lights left out, in cells of 250 m with fewer than {least}', flush=True)
    META, height = ground(OUT); deck_at = decks(G, height)
    byt = collections.defaultdict(list)
    for k, key in enumerate(zip(np.floor(X / TILE).astype(int).tolist(), np.floor(N / TILE).astype(int).tolist())): byt[key].append(k)
    have = {tuple(map(int, os.path.basename(f)[:-7].split('_'))) for f in glob.glob(f'{OUT}/t/*.bin.gz')}
    made, kept, put, most, ondeck = [], 0, 0, 0, 0
    for key in sorted(set(byt) | have):
        a, b = key; ox, on = a * TILE + 500, b * TILE + 500; trees, old = None, np.zeros((0, 4), 'i2')
        if key in have:
            _, s = codec.read(f'{OUT}/t/{a}_{b}.bin.gz'); trees = s.get('t'); old = s.get('l') if s.get('l') is not None else old
        if len(old):   # the lamps already there stay only where these lights have none
            wx, wn = old[:, 0] / Q + ox, -old[:, 2] / Q + on
            old = old[[(int(x // C), int(n // C)) not in covered for x, n in zip(wx, wn)]]; kept += len(old)
        ks = np.array(byt.get(key, []), int)
        if len(ks) > 1200: ks = ks[np.linspace(0, len(ks) - 1, 1200).astype(int)]
        la = np.zeros((len(ks), 4), 'i2')
        if len(ks):
            z = height(X[ks], N[ks]); zd = deck_at(X[ks], N[ks]); up = np.isfinite(zd) & (zd > z); ondeck += int(up.sum())
            la[:, 0] = np.clip(np.round((X[ks] - ox) * Q), -32767, 32767)
            la[:, 1] = np.clip(np.round(np.where(up, zd, z) * Q), -32767, 32767)
            la[:, 2] = np.clip(np.round(-(N[ks] - on) * Q), -32767, 32767)
        la = np.concatenate([la, old.astype('i2')])[:1200]; put += len(ks)
        if key in have: os.remove(f'{OUT}/t/{a}_{b}.bin.gz')
        if (trees is not None and len(trees)) or len(la):
            codec.write(f'{OUT}/t/{a}_{b}.bin', {}, {'t': trees if trees is not None and len(trees) else None, 'l': la if len(la) else None})
            made.append([a, b]); most = max(most, len(la))
    META['tiles']['t'] = made; json.dump(META, open(f'{OUT}/meta.json', 'w'), separators=(',', ':'))
    print(f'{who}: {len(X)} street lights in the frame, {put} placed ({ondeck} on a bridge deck), {kept} other lamps kept where '
          f'these have none; {len(made)} tiles, at most {most} lamps in one', flush=True)

def lichtmasten(path):
    """(e, n) in RD of every current lichtmast in the extract."""
    out = []
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if not name.endswith('.gml'): continue
            t = z.read(name).decode('utf8', 'replace')
            for r in t.split('<imgeo-s:Paal ')[1:]:
                if '>lichtmast<' not in r or 'eindRegistratie' in r or '>bestaand<' not in r: continue
                m = re.search(r'<gml:pos>([-\d.]+) ([-\d.]+)', r)
                if m: out.append((float(m.group(1)), float(m.group(2))))
    return np.array(out, 'f8').reshape(-1, 2)

def rws(G):
    """(e, n) in RD of every light Rijkswaterstaat keeps along its roads near the frame (KernGIS droog, openbare_verlichting_punten,
    CC0, its WFS as CSV): the motorways, which a municipality's BGT leaves out. Kept in <G>/rws/verlichting.csv."""
    import csv, urllib.request
    from geo import X0, X1, N0, N1, inv
    from rd import wgs_to_rd
    path = os.path.join(G, 'rws', 'verlichting.csv')
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        lon, lat = inv(np.array([X0, X1, X0, X1]), np.array([N0, N0, N1, N1])); e, n = wgs_to_rd(lon, lat); e, n = np.asarray(e), np.asarray(n)
        url = ('https://geo.rijkswaterstaat.nl/services/ogc/gdr/kerngis_droog/ows?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature'
               '&TYPENAMES=openbare_verlichting_punten&OUTPUTFORMAT=csv&BBOX=%d,%d,%d,%d,urn:ogc:def:crs:EPSG::28992'
               % (e.min() - 100, n.min() - 100, e.max() + 100, n.max() + 100))
        try:
            req = urllib.request.Request(url, headers={'User-Agent': os.environ.get('USER_AGENT', 'open-data-client/1.0')})
            data = urllib.request.urlopen(req, timeout=300).read()
        except Exception as ex: print('lampen: Rijkswaterstaat not reached, its lights left out:', ex, flush=True); return np.zeros((0, 2))
        open(path + '.part', 'wb').write(data); os.replace(path + '.part', path)
    out = []
    with open(path, encoding='utf8', newline='') as f:
        for r in csv.DictReader(f):
            v = (r.get('datum_vervallen') or '').strip()
            if v and not v.startswith('9999'): continue                                   # removed (9999: still standing)
            m = re.match(r'POINT \(([-\d.]+) ([-\d.]+)', r.get('shape') or '')
            if m: out.append((float(m.group(1)), float(m.group(2))))
    return np.array(out, 'f8').reshape(-1, 2)

def merge(parts, d=4.0):
    """The points of each part in turn, less those within d metres of one already in (a pole in two registers)."""
    from scipy.spatial import cKDTree
    have = np.zeros((0, 2))
    for P in parts:
        P = np.asarray(P, 'f8').reshape(-1, 2)
        if not len(P): continue
        if len(have): dd, _ = cKDTree(have).query(P, distance_upper_bound=d); P = P[~np.isfinite(dd)]
        have = np.concatenate([have, P])
    return have

if __name__ == '__main__':
    G, OUT = sys.argv[1], sys.argv[2]
    import fetch_bgt as fb
    from geo import X0, X1, N0, N1
    from rd import rd_to_wgs
    ZIP = os.path.join(G, 'bgt', 'palen.zip'); os.makedirs(os.path.dirname(ZIP), exist_ok=True)
    if not os.path.exists(ZIP): fb.fetch(['paal'], ZIP)
    def local(P):
        if not len(P): return np.zeros((0, 2))
        lon, lat = rd_to_wgs(P[:, 0], P[:, 1]); X, N = fwd(lon, lat); return np.column_stack([np.asarray(X), np.asarray(N)])
    B = local(lichtmasten(ZIP)); R = local(rws(G))
    # OpenStreetMap's street lamps (highway=street_lamp), where mappers put them: in a town whose BGT has no lights, the few there are
    O = np.asarray(pickle.load(open(os.path.join(G, 'osm', 'layers.pkl'), 'rb')).get('lamp', []), 'f8').reshape(-1, 2)
    log('lichtmasten in the BGT', len(B), 'Rijkswaterstaat', len(R), 'OpenStreetMap', len(O))
    P = merge([B, R, O])
    if not len(P): print('lampen: no street lights here, the guessed lamps stay'); sys.exit(0)
    X, N = P[:, 0], P[:, 1]
    inside = (X >= X0) & (X <= X1) & (N >= N0) & (N <= N1); X, N = X[inside], N[inside]
    place(X, N, G, OUT, 'lampen (BGT, RWS, OSM)', least=4)
