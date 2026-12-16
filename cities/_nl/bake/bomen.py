"""Every tree as the AHN measured it (Actueel Hoogtebestand Nederland, Rijkswaterstaat and the waterschappen, via PDOK's
WCS, CC0): where it stands, how tall it is and how wide its crown, in place of OpenStreetMap's few trees and the scatter
the worldwide bake puts in parks and woods.

Per square kilometre (RD), with a margin of 20 m so a crown on the edge is seen whole:
  1. the surface (dsm_05m) and the ground (dtm_05m), both read at 1 m; the ground's gaps under buildings and water are
     filled from the nearest measured ground, and their difference is the height of whatever stands there;
  2. what is not a tree goes: every 3DBAG building (with a metre around it), anything under 2.5 m, and anything smooth:
     a crown scatters the laser, a roof, a bridge deck or a houseboat does not (a bare crown's gaps are closed first);
  3. a tree is a top of that canopy, looked for in a window that grows with the height (a tall tree has a wide crown and
     only one top); its crown is the canopy nearest to it, its radius that of a disc of the same area, and at least a
     quarter of its height (the AHN is flown in winter, when a bare crown measures narrower than it is in leaf).
Like the Utrecht pipeline's tree step (robau.github.io/utrecht-open-data, A3), but without its point cloud: the 1 m
rasters are enough at the scale the city is drawn.

The tiles keep a tree as before (x, ground, z, w), with w = 2000 + 400 x (crown radius in half metres) + height in
decimetres, so web/src/engine/trees.ts draws its real crown; a tree under 2000 still gets the old guess from its height.

  bomen.py <G> <OUT>   fetches into <G>/ahn-bomen/ (only the trees, about 1 MB a square; delete it to measure again),
                       reads <G>/overture/building.parquet (the 3DBAG parts bag3d.py wrote) and <OUT>/meta.json,
                       height.bin.gz and t/; rewrites t/ (the street lights stay). Run codec.py <OUT> afterwards."""
import glob, gzip, json, math, os, sys, time, urllib.request, collections
from multiprocessing import Pool
import numpy as np, shapely
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rd import rd_to_wgs, wgs_to_rd
from geo import fwd, inv, X0, X1, N0, N1, TILE
import codec

G, OUT = sys.argv[1], sys.argv[2]
CACHE = os.path.join(G, 'ahn-bomen'); os.makedirs(CACHE, exist_ok=True)
Q, M, SQ = 16.0, 20, 1000                         # tile quantum; margin and square in metres (= pixels at 1 m)
URL = ('https://service.pdok.nl/rws/ahn/wcs/v1_0?service=WCS&version=2.0.1&request=GetCoverage&CoverageId={c}'
       '&format=image/tiff&subset=x({e0},{e1})&subset=y({n0},{n1})&scalesize=x({w}),y({w})')
MIN_H, MIN_A = 3.0, 3.0                           # a tree: at least 3 m tall, a crown of at least 3 m²
t0 = time.time()
def log(*a): print(f'[{time.time() - t0:6.1f}]', *a, flush=True)

def grid(cov, e, n):
    import rasterio
    from rasterio.io import MemoryFile
    url = URL.format(c=cov, e0=e - M, e1=e + SQ + M, n0=n - M, n1=n + SQ + M, w=SQ + 2 * M)
    for k in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'user-agent': 'open-data-client/1.0'}), timeout=180) as r: b = r.read()
            with MemoryFile(b) as f, f.open() as d: a = d.read(1).astype('f4')
            a[(a > 1e30) | (a < -100)] = np.nan; return a
        except Exception:
            if k == 5: raise
            time.sleep(3 + 6 * k)

def trees(job):
    """One square: its trees as [e, n, height, crown radius] rows (RD metres)."""
    e, n, blds = job; path = f'{CACHE}/{e}_{n}.npy'
    if os.path.exists(path): return np.load(path)
    from scipy import ndimage
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    W = SQ + 2 * M; out = np.zeros((0, 4), 'f4')
    dsm = grid('dsm_05m', e, n)
    if np.isfinite(dsm).mean() > .02:
        dtm = grid('dtm_05m', e, n); gap = ~np.isfinite(dtm)
        if gap.all(): dtm = np.full_like(dsm, np.nanmin(dsm))
        elif gap.any(): dtm = dtm[tuple(ndimage.distance_transform_edt(gap, return_distances=False, return_indices=True))]
        chm = np.nan_to_num(dsm - dtm, nan=0.0); chm[chm < 0] = 0
        if blds:
            bm = rasterize([(g, 1) for g in blds], out_shape=(W, W), transform=from_origin(e - M, n + SQ + M, 1, 1), all_touched=True, dtype='u1').astype(bool)
            chm[ndimage.binary_dilation(bm, iterations=1)] = 0
        mu = ndimage.uniform_filter(chm, 3); sd = np.sqrt(np.maximum(ndimage.uniform_filter(chm * chm, 3) - mu * mu, 0))
        # the AHN is flown in winter: a bare crown is a scatter of branches with ground between, so the gaps are
        # judged by the highest return within a metre
        chx = ndimage.maximum_filter(chm, 3)
        veg = (chm > 2.5) & (sd > .3)                                   # rough and tall: leaves and branches
        veg = ndimage.binary_closing(veg, iterations=2) & (chx > 2.5)   # the crown whole again
        veg = ndimage.binary_opening(veg, np.ones((3, 3), bool))        # no edges of roofs, wires or poles
        crown = ndimage.binary_closing(veg, iterations=2) & (chx > 2.0)  # the canopy the tops share, gaps in it closed
        cs = ndimage.gaussian_filter(np.where(crown, chx, 0), 1.5)
        # a top in a window that grows with the height: 3 m for a shrub, 15 m for a tree of 28 m or more
        size = np.clip(2 * np.round(.25 * cs) + 1, 3, 15).astype(int); top = np.zeros_like(veg)
        for s in range(3, 17, 2):
            sel = size == s
            if sel.any(): top |= sel & (cs >= ndimage.maximum_filter(cs, s)) & veg & (cs >= MIN_H * .8)
        lab, k = ndimage.label(top)
        if k:
            c = np.array(ndimage.center_of_mass(top, lab, range(1, k + 1))).reshape(-1, 2)
            r_, c_ = np.clip(np.round(c[:, 0]).astype(int), 0, W - 1), np.clip(np.round(c[:, 1]).astype(int), 0, W - 1)
            h = ndimage.maximum_filter(chm, 3)[r_, c_]
            # the crown: the canopy nearest to each top, within 0.6 x its height
            mk = np.zeros((W, W), 'i4'); mk[r_, c_] = np.arange(1, k + 1)
            d, (ir, ic) = ndimage.distance_transform_edt(mk == 0, return_indices=True)
            own = mk[ir, ic]; reach = np.concatenate([[0], np.clip(.6 * h, 2, 14)])
            area = np.bincount(own[crown & (d <= reach[own])], minlength=k + 1)[1:].astype('f4')
            ok = (h >= MIN_H) & (area >= MIN_A) & (r_ >= M) & (r_ < M + SQ) & (c_ >= M) & (c_ < M + SQ)
            # a bare crown measures narrower than it is in leaf: at least a quarter of the height, as a street tree has
            out = np.column_stack([e - M + c_ + .5, n + SQ + M - r_ - .5, h, np.maximum(np.sqrt(area / math.pi), .25 * h)])[ok].astype('f4')
    np.save(path + '.part.npy', out); os.replace(path + '.part.npy', path); return out

if __name__ == '__main__':
    # the frame in RD, in whole kilometres
    cx, cy = inv(np.array([X0, X1, X0, X1]), np.array([N0, N0, N1, N1])); ex, ny = wgs_to_rd(cx, cy)
    E0, E1 = int(math.floor(ex.min() / SQ) * SQ), int(math.ceil(ex.max() / SQ) * SQ)
    Y0, Y1 = int(math.floor(ny.min() / SQ) * SQ), int(math.ceil(ny.max() / SQ) * SQ)
    sq = [(e, n) for n in range(Y0, Y1, SQ) for e in range(E0, E1, SQ)]
    log(f'{len(sq)} squares of AHN, RD {E0}-{E1} x {Y0}-{Y1}')

    # the 3DBAG's buildings, in RD, by square (the kept Overture ones too: a tree does not grow through a roof)
    import duckdb
    rows = duckdb.connect().execute(f"select wkb from '{G}/overture/building.parquet'").fetchall()
    bg = shapely.from_wkb([bytes(r[0]) for r in rows])
    bg = shapely.transform(bg, lambda c: np.column_stack(wgs_to_rd(c[:, 0], c[:, 1])))
    tree = shapely.STRtree(bg)
    jobs = [(e, n, list(bg[tree.query(shapely.box(e - M, n - M, e + SQ + M, n + SQ + M))])) for e, n in sq]
    log(f'{len(bg)} buildings to keep trees out of')

    with Pool(min(12, max(2, (os.cpu_count() or 4) - 2))) as p:
        parts = []
        for i, a in enumerate(p.imap_unordered(trees, jobs, 1)):
            parts.append(a)
            if (i + 1) % 50 == 0: log(f'{i + 1}/{len(jobs)} squares, {sum(len(x) for x in parts)} trees')
    T = np.concatenate(parts) if parts else np.zeros((0, 4), 'f4')
    lon, lat = rd_to_wgs(T[:, 0], T[:, 1]); X, Nn = fwd(lon, lat)
    inside = (X > X0) & (X < X1) & (Nn > N0) & (Nn < N1); X, Nn, T = X[inside], Nn[inside], T[inside]
    # what stands on a bridge deck or rises over 45 m (no Dutch tree does) is a pylon, a crane or a mast, not a tree
    keep = T[:, 2] <= 45
    if os.path.exists(f'{G}/bruggen.pkl'):
        import pickle
        from scipy.spatial import cKDTree
        dk = [b['deck'][:, :2] for b in pickle.load(open(f'{G}/bruggen.pkl', 'rb'))['bridges'] if len(b['deck'])]
        if dk: keep &= ~np.isfinite(cKDTree(np.concatenate(dk)).query(np.column_stack([X, Nn]), distance_upper_bound=1.5)[0])
    log(f'{int((~keep).sum())} taken for no tree (on a bridge deck, or over 45 m)'); X, Nn, T = X[keep], Nn[keep], T[keep]
    log(f'{len(T)} trees in the frame; height median {np.median(T[:, 2]):.1f} m, crown radius median {np.median(T[:, 3]):.1f} m')

    # ---- into the tree tiles, in place of the guessed ones; the street lights stay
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

    W = (2000 + 400 * np.clip(np.round(T[:, 3] * 2), 2, 60) + np.clip(np.round(T[:, 2] * 10), 30, 399)).astype('i2')
    tx, ty = np.floor(X / TILE).astype(int), np.floor(Nn / TILE).astype(int)
    byt = collections.defaultdict(list)
    for k, key in enumerate(zip(tx.tolist(), ty.tolist())): byt[key].append(k)
    have = {tuple(map(int, os.path.basename(f)[:-7].split('_'))) for f in glob.glob(f'{OUT}/t/*.bin.gz')}
    keys = sorted(set(byt) | have); made = []; most = 0
    for key in keys:
        a, b = key; x0, n0 = a * TILE, b * TILE; ks = np.array(byt.get(key, []), int); lamps = None
        if key in have:
            _, s = codec.read(f'{OUT}/t/{a}_{b}.bin.gz'); lamps = s.get('l'); os.remove(f'{OUT}/t/{a}_{b}.bin.gz')
        t = np.zeros((len(ks), 4), 'i2')
        if len(ks):
            t[:, 0] = np.clip(np.round((X[ks] - x0 - 500) * Q), -32767, 32767)
            t[:, 1] = np.clip(np.round(height(X[ks], Nn[ks]) * Q), -32767, 32767)
            t[:, 2] = np.clip(np.round(-(Nn[ks] - n0 - 500) * Q), -32767, 32767)
            t[:, 3] = W[ks]; t = t[np.random.default_rng((a + 100) * 1000 + b + 100).permutation(len(t))]
        if len(t) or (lamps is not None and len(lamps)):
            codec.write(f'{OUT}/t/{a}_{b}.bin', {}, {'t': t if len(t) else None, 'l': lamps if lamps is not None and len(lamps) else None})
            made.append([a, b]); most = max(most, len(t))
    META['tiles']['t'] = made; json.dump(META, open(f'{OUT}/meta.json', 'w'), separators=(',', ':'))
    log(f'tree tiles: {len(made)}, at most {most} trees in one')
