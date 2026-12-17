"""Bridges as they stand: every deck at the height the AHN measured it, the piers under it, and over the big spans what
holds them up, the pylons with their stays, the arches with their hangers, the towers of a lift bridge. The 3DBAG holds
buildings only, so without this the Erasmusbrug is a road a few metres over the Maas and nothing more.

  1. the BGT's bridge parts (overbruggingsdeel, PDOK, CC BY 4.0) in one extract for the frame: the decks (dek) with their
     relative level, and the piers (pijler); decks that touch are one bridge;
  2. per bridge the AHN's surface (dsm_05m, PDOK WCS, CC0) at 0.5 m: the deck is what is left of it after the cars, the
     lamps and the stays are taken off (a minimum then a maximum over 7.5 m, per level, where no higher deck covers it);
     a pier reaches up to the deck over it;
  3. on a bridge of more than 1500 m2, whatever rises over its deck and is no building, made solid enough to see (a
     maximum over 1.5 m, then an opening over 2.5 m, which leaves the stays and the lamp posts out), read along the
     bridge: a narrow peak is a pylon or a tower, standing on one leg or two and leaning as the surface shows; a pylon
     over 30 m carries stays as far along the deck as the AHN saw them, on one plane or two; a long low rise is an
     arch or a truss, drawn as its rib with hangers to the deck. These are drawn as beams, not measured member by member:
     the surface model sees a pylon's top, not its sides.

Heights stay in NAP here. Every bridge keeps a ring of ground around it (the AHN's dtm_05m, at 2 m), and a reader shifts
the bridge by the difference between its own ground and that ring, so the bridge lands on its quays.

Writes <G>/bruggen.pkl: {'v': 1, 'bridges': [{'name', 'ring': (n, 3) x, y, z, 'deck': (n, 4) x, y, z, level every 2 m,
'piers': [(polygon, top)], 'beams': (n, 8) x0, y0, z0, x1, y1, z1, width, kind}]} in the local frame (kind: 0 pylon,
1 stay, 2 rib, 3 hanger, 4 crossbeam). Read by tools/bake/bake.py (the roads, rails and lamps on the decks) and
meshes.py (piers and superstructure as structures in the building tiles).

  bruggen.py <G>    fetches into <G>/bgt/bruggen.zip and <G>/ahn-bruggen/ (one small file a bridge; delete it to
                    measure again). BRUGGEN_BBOX=lon0,lat0,lon1,lat1 keeps only the bridges in it (for a try)."""
import collections, hashlib, math, os, pickle, sys, time, urllib.request, zipfile
import xml.etree.ElementTree as ET
from multiprocessing import Pool
import numpy as np, shapely
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
G = sys.argv[1]
import fetch_bgt as fb
from rd import rd_to_wgs, wgs_to_rd
from geo import fwd, X0, X1, N0, N1

ZIP = f'{G}/bgt/bruggen.zip'; CACHE = f'{G}/ahn-bruggen'; OUT = f'{G}/bruggen.pkl'
R = 0.5                                    # metres a cell
URL = ('https://service.pdok.nl/rws/ahn/wcs/v1_0?service=WCS&version=2.0.1&request=GetCoverage&CoverageId={c}'
       '&format=image/tiff&subset=x({e0},{e1})&subset=y({n0},{n1})&scalesize=x({w}),y({h})')
BIG = 1e4
DEBUG = bool(os.environ.get('BRUGGEN_DEBUG'))
def why(*a):
    if DEBUG: print('  ', *a, flush=True)
t0 = time.time()
def log(*a): print(f'[{time.time() - t0:6.1f}]', *a, flush=True)

# ---------------------------------------------------------------- the BGT's bridge parts
def read_parts():
    """[(type, level, polygon in RD)] for the current, existing decks and piers of the extract."""
    I = fb.I; out = []
    with zipfile.ZipFile(ZIP) as z:
        for name in z.namelist():
            if not name.endswith('.gml'): continue
            with z.open(name) as f:
                for ev, el in ET.iterparse(f, events=('end',)):
                    if el.tag != fb.G + 'featureMember': continue
                    o = el[0]
                    def v(k):
                        x = o.find(I + k); return x.text.strip() if x is not None and x.text else ''
                    if not (v('eindRegistratie') or v('objectEindTijd')) and v('bgt-status') == 'bestaand':
                        ty = v('bgt-typeOverbruggingsdeel') or v('typeOverbruggingsdeel')
                        if ty in ('dek', 'pijler'):
                            try: lv = int(v('relatieveHoogteligging') or 0)
                            except ValueError: lv = 0
                            g = o.find(I + 'geometrie2d')
                            if g is not None:
                                for p in fb.polygons(g): out.append((ty, lv, p))
                    el.clear()
    return out

# ---------------------------------------------------------------- the AHN
def coverage(cov, e0, n0, e1, n1, res):
    """The AHN's raster over a box in RD at res metres a cell (rows from the north), in pieces of at most 2000 cells."""
    import rasterio
    from rasterio.io import MemoryFile
    W, H = int(round((e1 - e0) / res)), int(round((n1 - n0) / res)); out = np.full((H, W), np.nan, 'f4'); step = 2000
    for j in range(0, H, step):
        for i in range(0, W, step):
            w, h = min(step, W - i), min(step, H - j)
            a0, a1, b1 = e0 + i * res, e0 + (i + w) * res, n1 - j * res; b0 = b1 - h * res
            url = URL.format(c=cov, e0=a0, e1=a1, n0=b0, n1=b1, w=w, h=h)
            for k in range(6):
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers={'user-agent': 'open-data-client/1.0'}), timeout=180) as r: b = r.read()
                    with MemoryFile(b) as f, f.open() as d: a = d.read(1).astype('f4')
                    break
                except Exception:
                    if k == 5: raise
                    time.sleep(3 + 6 * k)
            a[(a > 1e30) | (a < -100)] = np.nan; out[j:j + h, i:i + w] = a[:h, :w]
    return out

# ---------------------------------------------------------------- one bridge
def beam(B, p, q, w, kind):
    B.append([p[0], p[1], p[2], q[0], q[1], q[2], w, kind])

def bridge(job):
    """One bridge, in RD: its ground ring, deck samples, piers and beams (cached by its outline)."""
    part, decks, piers, blds, trees = job
    key = hashlib.sha1(shapely.to_wkb(shapely.set_precision(part, 0.5)) + repr(sorted((lv, round(p.area)) for p, lv in decks)).encode()).hexdigest()[:20]
    path = f'{CACHE}/{key}.pkl'
    if os.path.exists(path): return pickle.load(open(path, 'rb'))
    from scipy import ndimage as nd
    from scipy.signal import find_peaks
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    M = 14.0; a0, b0, a1, b1 = part.bounds
    e0, n0, e1, n1 = math.floor(a0 - M), math.floor(b0 - M), math.ceil(a1 + M), math.ceil(b1 + M)
    res = {'ring': np.zeros((0, 3)), 'deck': np.zeros((0, 4)), 'piers': [], 'beams': np.zeros((0, 8))}
    try: dsm = coverage('dsm_05m', e0, n0, e1, n1, R)
    except Exception as ex: print('AHN missing for a bridge at', round(a0), round(b0), ex, flush=True); return res
    H, W = dsm.shape; T = from_origin(e0, n1, R, R)
    yy, xx = np.mgrid[0:H, 0:W]; EE = e0 + (xx + .5) * R; NN = n1 - (yy + .5) * R
    levels = sorted({lv for _, lv in decks})
    top = np.zeros((H, W), 'i2')                                       # the highest deck over a cell, level + 1
    masks = {}
    for lv in levels:
        masks[lv] = rasterize([(p, 1) for p, l in decks if l == lv], (H, W), transform=T, dtype='u1', all_touched=True).astype(bool)
        top[masks[lv]] = np.maximum(top[masks[lv]], lv + 1)
    anyd = top > 0
    # under a building (the cube houses stand on the Overblaak's deck) the surface is its roof, not the deck
    bm = rasterize([(b.buffer(1.0), 1) for b in blds], (H, W), transform=T, dtype='u1', all_touched=True).astype(bool) if blds else np.zeros((H, W), bool)
    # and a crown over a canal bridge is a tree (bomen.py found them in the same AHN), not an arch
    tm = np.zeros((H, W), bool)
    for te, tn, th, tr in trees:
        r0, r1 = max(0, int((n1 - tn - tr - 1) / R)), min(H, int((n1 - tn + tr + 1) / R) + 1); c0, c1 = max(0, int((te - tr - 1 - e0) / R)), min(W, int((te + tr + 1 - e0) / R) + 1)
        if r0 < r1 and c0 < c1: tm[r0:r1, c0:c1] |= (EE[r0:r1, c0:c1] - te) ** 2 + (NN[r0:r1, c0:c1] - tn) ** 2 <= (tr + 1) ** 2
    Z = np.full((H, W), np.nan, 'f4')                                  # the top deck's height over each deck cell
    samples = []
    for lv in levels:
        vis = masks[lv] & (top == lv + 1) & np.isfinite(dsm) & ~bm
        if vis.sum() < 8: continue
        A = np.where(vis, dsm, BIG); E = nd.minimum_filter(A, 15); E = np.where(vis, E, -BIG); D = nd.maximum_filter(E, 15)
        ok = vis & (np.abs(D) < BIG / 2)
        # what stands far over the lowest deck within 15 m covers it (a cube house hangs over its own footprint)
        lo = nd.minimum_filter(np.where(ok, D, BIG), 61); ok &= D < lo + 5.5
        if not ok.any(): continue
        ok &= D < np.median(D[ok]) + 14                                 # and a pylon's top over a short deck
        ix = nd.distance_transform_edt(~ok, return_distances=False, return_indices=True); zl = nd.median_filter(D[ix[0], ix[1]], 5)
        m = masks[lv]; Z[m & (top == lv + 1)] = zl[m & (top == lv + 1)]
        s = m.copy(); s[1::4, :] = s[2::4, :] = s[3::4, :] = False; s[:, 1::4] = s[:, 2::4] = s[:, 3::4] = False
        samples.append(np.column_stack([EE[s], NN[s], zl[s], np.full(s.sum(), lv)]))
    if not samples: return res
    res['deck'] = np.concatenate(samples)
    ok = np.isfinite(Z)
    ix = nd.distance_transform_edt(~ok, return_distances=False, return_indices=True); Zf = Z[ix[0], ix[1]]
    # the ground around it, where no deck is, at 2 m
    try:
        RM = 40.0; dtm = coverage('dtm_05m', e0 - RM, n0 - RM, e1 + RM, n1 + RM, 2.0)
        h2, w2 = dtm.shape; y2, x2 = np.mgrid[0:h2, 0:w2]; E2 = e0 - RM + (x2 + .5) * 2; N2 = n1 + RM - (y2 + .5) * 2
        near = shapely.contains_xy(part.buffer(RM), E2, N2) & ~shapely.contains_xy(part.buffer(6), E2, N2) & np.isfinite(dtm)
        k = np.flatnonzero(near.ravel())
        if len(k) > 400: k = np.random.default_rng(len(k)).choice(k, 400, replace=False)
        res['ring'] = np.column_stack([E2.ravel()[k], N2.ravel()[k], dtm.ravel()[k]])
    except Exception as ex: print('no ground ring for a bridge at', round(a0), round(b0), ex, flush=True)
    # piers, up to the deck over them
    for p in piers:
        c = rasterize([(p.buffer(1.5), 1)], (H, W), transform=T, dtype='u1', all_touched=True).astype(bool) & ok
        if c.sum() >= 2: res['piers'].append((p, float(np.percentile(Z[c], 10)) - 1.0))
    if part.area < 1500: return done(path, res)
    rr = shapely.minimum_rotated_rectangle(part); cc = np.asarray(rr.exterior.coords)[:4]
    if part.area / rr.area < .15: why('winding', round(part.area / rr.area, 2)); return done(path, res)            # a winding viaduct has no one line to read along
    v1, v2 = cc[1] - cc[0], cc[2] - cc[1]; ax = v1 if np.hypot(*v1) >= np.hypot(*v2) else v2; L = np.hypot(*ax)
    if L < 50: return done(path, res)
    u = ax / L; nv = np.array([-u[1], u[0]]); o = cc[0]                 # along the bridge (s) and across it (t)
    S_ = (EE - o[0]) * u[0] + (NN - o[1]) * u[1]; T_ = (EE - o[0]) * nv[0] + (NN - o[1]) * nv[1]
    region = nd.binary_dilation(anyd, iterations=12) & ~bm & ~tm
    over = nd.binary_dilation(anyd, iterations=6)                        # a pylon's top stands over the deck, a mast beside it does not
    rel = np.where(region & np.isfinite(dsm), dsm - Zf, 0).astype('f4')
    O = nd.grey_opening(nd.maximum_filter(rel, 3), size=(5, 5)); O[~region] = 0
    s0, s1 = float(S_[anyd].min()), float(S_[anyd].max()); nb = int((s1 - s0) / 2) + 1
    bi = np.clip(((S_ - s0) / 2).astype(int), 0, nb - 1)
    # the deck's middle and half width along it, and the highest of what stands over it
    cnt = np.bincount(bi[anyd], minlength=nb); tc = np.bincount(bi[anyd], T_[anyd], minlength=nb) / np.maximum(cnt, 1)
    have = cnt > 0
    if have.sum() < 5: return done(path, res)
    tc = np.interp(np.arange(nb), np.flatnonzero(have), tc[have])
    hO = np.zeros(nb, 'f4'); np.maximum.at(hO, bi[region], O[region])
    def deck_at(s, t):
        e, n = o[0] + u[0] * s + nv[0] * t, o[1] + u[1] * s + nv[1] * t
        c = min(W - 1, max(0, int((e - e0) / R))); r = min(H - 1, max(0, int((n1 - n) / R))); return e, n, float(Zf[r, c])
    def tmid(s): return float(np.interp((s - s0) / 2, np.arange(nb), tc))
    B = []; taken = np.zeros(nb, bool)
    pk, pr = find_peaks(nd.uniform_filter1d(hO, 3), height=20, prominence=12, distance=12, width=0, rel_height=.5)
    wid = dict(zip(pk, pr['widths'] * 2))                              # metres across the peak at half its height
    for p_ in sorted(pk, key=lambda q: -hO[q]):                         # the highest first: a lower peak in its stays is a stay
        hp = float(hO[p_]); sp = s0 + 2 * p_ + 1
        why('peak', round(sp), 'h', round(hp), 'width', round(wid[p_]), 'taken', bool(taken[p_]))
        if taken[p_] or wid[p_] > max(30, .8 * hp): continue           # an arch's crown is wide; it is drawn below
        win = region & (np.abs(S_ - sp) < max(20, .35 * hp))
        apex = win & (O > .8 * hp)
        if apex.sum() < 4: continue
        sa, ta = float(S_[apex].mean()), float(T_[apex].mean()); za = float(np.nanpercentile(np.where(apex, dsm, np.nan), 95))
        ar_, ac_ = int(np.clip(np.mean(yy[apex]), 0, H - 1)), int(np.clip(np.mean(xx[apex]), 0, W - 1))
        if not over[ar_, ac_]: why(' apex not over the deck'); continue
        tlo, thi = float(np.percentile(T_[apex], 5)), float(np.percentile(T_[apex], 95))
        low = region & (np.abs(S_ - sp) < max(25, .6 * hp)) & (O > .1 * hp) & (O < .4 * hp)
        tcp = tmid(sp); side = T_ - tcp
        lc, rc = low & (side < -2), low & (side > 2)
        if lc.sum() >= 10 and rc.sum() >= 10: bases = [(float(S_[lc].mean()), float(T_[lc].mean())), (float(S_[rc].mean()), float(T_[rc].mean()))]
        elif low.sum() >= 10: bases = [(float(S_[low].mean()), float(T_[low].mean()))]
        else: bases = [(sa, ta)]
        w = 3.2 if hp > 70 else 2.4 if hp > 35 else 1.6
        wide = len(bases) == 2 and thi - tlo > 8
        tops = []; nb0 = len(B)
        for k, (sb, tb) in enumerate(bases):
            e, n, zb = deck_at(sb, tb)
            ta_ = (tlo if k == 0 else thi) if wide else ta
            e2, n2, _ = deck_at(sa, ta_); beam(B, (e, n, zb - .5), (e2, n2, za), w, 0); tops.append(((e, n, zb), (e2, n2, za)))
        if wide:
            (_, p1), (_, p2) = tops; beam(B, (p1[0], p1[1], za - 1.2), (p2[0], p2[1], za - 1.2), w * .8, 4)
        taken[max(0, p_ - int(max(20, .5 * hp) / 2)):p_ + int(max(20, .5 * hp) / 2) + 1] = True
        if hp < 30:
            if len(bases) < 2 and hp < 45: del B[nb0:]                     # a lone post without stays: a lamp mast, a flagpole
            continue
        ns0 = len(B)
        # stays: as far along the deck, each way, as the AHN saw anything over it (a car is under 4.5 m)
        hi = region & anyd & (rel > 4.5) & (np.abs(S_ - sa) > 4) & ~apex
        for d in (1, -1):
            k0 = int((sa - s0) / 2); cab = []
            for k in range(1, int(3 * hp / 2)):
                b_ = k0 + d * k
                if b_ < 0 or b_ >= nb: break
                cab.append(np.count_nonzero(hi & (bi == b_)) >= 2)
            if not cab: continue
            cab = np.array(cab); run = np.cumsum(cab) / np.arange(1, len(cab) + 1)
            ext = [k for k in range(len(cab)) if cab[k] and run[k] >= .5]
            Lc = (max(ext) + 1) * 2 if ext else 0
            if Lc < 15: continue
            ka, kb = sorted((k0, k0 + d * (Lc // 2 + 2))); taken[max(0, ka):kb + 1] = True
            zone = hi & (d * (S_ - sa) > 4) & (d * (S_ - sa) < Lc * .7)
            if zone.sum() < 6: continue
            # stays come down from the pylon to the deck; a truss or a lift span (De Hef) is about as high all along
            dd = d * (S_[hi] - sa); near, far = rel[hi][(dd > 4) & (dd < Lc / 2)], rel[hi][(dd >= Lc / 2) & (dd < Lc)]
            if not len(near) or not len(far) or np.median(near) < 8 or np.median(near) < 1.4 * np.median(far):
                why(' no stays: near', round(float(np.median(near)), 1) if len(near) else None, 'far', round(float(np.median(far)), 1) if len(far) else None); continue
            sd = T_[zone] - tmid(sa); both = (sd < -3).mean() > .2 and (sd > 3).mean() > .2
            planes = [float(np.median(sd[sd < 0])), float(np.median(sd[sd > 0]))] if both else [float(np.median(sd))]
            n_ = int(np.clip(round(Lc / 12), 3, 14))
            for j, tp in enumerate(planes):
                (bx_, by_, bz_), (ax_, ay_, az_) = tops[min(j, len(tops) - 1)] if len(tops) > 1 else tops[0]
                for i in range(1, n_ + 1):
                    sa_ = sa + d * (6 + (Lc - 6) * i / n_); f = .5 + .47 * i / n_
                    zt = bz_ + (az_ - bz_) * f; g = (zt - bz_) / max(az_ - bz_, 1)
                    e, n, zd = deck_at(sa_, tmid(sa_) + tp)
                    beam(B, (bx_ + (ax_ - bx_) * g, by_ + (ay_ - by_) * g, zt), (e, n, zd + .6), .35, 1)
        if len(B) == ns0 and len(bases) < 2 and hp < 45: del B[nb0:]
    # arches and trusses: a long rise over the deck that no pylon explains
    h2 = np.where(taken, 0, hO); on = nd.binary_closing(h2 > 10, iterations=2) & (h2 > 0) | (h2 > 10)
    lab, k = nd.label(on)
    for r_ in range(1, k + 1):
        idx = np.flatnonzero(lab == r_)
        if len(idx) * 2 < 50 or (h2[idx] > 10).mean() < .6: continue
        # an arch rises to its middle, a truss is about as high all along; a screen or a wire along the deck is neither
        hs = nd.uniform_filter1d(h2[idx], 5); n3 = len(idx); mid = hs[n3 // 5:n3 - n3 // 5]
        if not (n3 // 5 <= int(np.argmax(hs)) < n3 - n3 // 5 or (len(mid) and mid.min() > .7 * hs.max())): continue
        inrun = region & np.isin(bi, idx) & (O > 4)
        if inrun.sum() < 20: continue
        # ribs stand at the edges or down the middle; what covers the deck from side to side is a roof or a crown
        cov = np.bincount(bi[inrun & anyd], minlength=nb)[idx] / np.maximum(cnt[idx], 1)
        why('run', len(idx) * 2, 'm, cover', round(float(np.median(cov)), 2))
        if np.median(cov) > .5: continue
        sd = T_[inrun] - np.interp((S_[inrun] - s0) / 2, np.arange(nb), tc)
        both = (sd < -3).mean() > .2 and (sd > 3).mean() > .2
        planes = [(sd < 0), (sd > 0)] if both else [np.ones(len(sd), bool)]
        for pm in planes:
            tp = float(np.median(sd[pm])); hb = np.zeros(nb, 'f4'); np.maximum.at(hb, bi[inrun][pm], O[inrun][pm])
            hs = nd.uniform_filter1d(nd.median_filter(hb[idx], 5), 3)
            pts = []
            for j in range(0, len(idx), 2):
                s = s0 + 2 * idx[j] + 1; e, n, zd = deck_at(s, tmid(s) + tp); pts.append((e, n, zd + max(hs[j], 1.0) - .7, zd))
            if len(pts) < 3: continue
            beam(B, (pts[0][0], pts[0][1], pts[0][3]), pts[0][:3], 1.4, 2); beam(B, (pts[-1][0], pts[-1][1], pts[-1][3]), pts[-1][:3], 1.4, 2)
            for a, b in zip(pts[:-1], pts[1:]): beam(B, a[:3], b[:3], 1.4, 2)
            for a in pts[2:-2:2]: beam(B, (a[0], a[1], a[3]), a[:3], .3, 3)
    if B: res['beams'] = np.array(B, 'f8')
    return done(path, res)

def done(path, res):
    pickle.dump(res, open(path + '.part', 'wb'), protocol=5); os.replace(path + '.part', path); return res

# ---------------------------------------------------------------- the whole frame
def local(e, n):
    lon, lat = rd_to_wgs(np.asarray(e, 'f8'), np.asarray(n, 'f8')); return fwd(lon, lat)

if __name__ == '__main__':
    import duckdb
    os.makedirs(CACHE, exist_ok=True); os.makedirs(os.path.dirname(ZIP), exist_ok=True)
    if not os.path.exists(ZIP): fb.fetch(['overbruggingsdeel'], ZIP)
    parts = read_parts()
    log('BGT bridge parts', len(parts), dict(collections.Counter((t, l) for t, l, _ in parts).most_common(12)))
    decks = [(p, l) for t, l, p in parts if t == 'dek']; piers = [p for t, l, p in parts if t == 'pijler']
    if os.environ.get('BRUGGEN_BBOX'):
        lo0, la0, lo1, la1 = map(float, os.environ['BRUGGEN_BBOX'].split(','))
        ex, ny = wgs_to_rd(np.array([lo0, lo1]), np.array([la0, la1])); bb = shapely.box(ex.min(), ny.min(), ex.max(), ny.max())
        decks = [(p, l) for p, l in decks if p.intersects(bb)]
    # the frame in RD, a little wider
    from geo import inv
    lon, lat = inv(np.array([X0, X1, X0, X1]), np.array([N0, N0, N1, N1])); fe, fn = wgs_to_rd(lon, lat)
    frame = shapely.box(fe.min(), fn.min(), fe.max(), fn.max())
    decks = [(p, l) for p, l in decks if p.intersects(frame)]
    allp = shapely.union_all([p.buffer(.4) for p, _ in decks]) if decks else shapely.Polygon()
    comps = [c for c in shapely.get_parts(allp) if c.area >= 100]
    log('bridges', len(comps), 'of', len(list(shapely.get_parts(allp))))
    dt = shapely.STRtree([p for p, _ in decks]); pt = shapely.STRtree(piers) if piers else None
    # the 3DBAG's buildings, so a block beside a bridge is not taken for its pylon
    rows = duckdb.connect().execute(f"select wkb from read_parquet('{G}/overture/building.parquet')").fetchall()
    bg = shapely.from_wkb([bytes(r[0]) for r in rows]); bg = shapely.transform(bg, lambda c: np.column_stack(wgs_to_rd(c[:, 0], c[:, 1])))
    bt = shapely.STRtree(bg); log('buildings', len(bg))
    # the trees bomen.py measured (RD: e, n, height, crown radius), if it ran before
    import glob
    tf = sorted(glob.glob(f'{G}/ahn-bomen/*.npy')); TR = np.concatenate([np.load(f) for f in tf]) if tf else np.zeros((0, 4))
    TR = TR[TR[:, 3] > 0] if len(TR) else TR; log('trees', len(TR))
    jobs = []
    for c in comps:
        dd = [decks[i] for i in dt.query(c.buffer(.5), predicate='intersects')]
        pp = [piers[i] for i in pt.query(c.buffer(3), predicate='intersects')] if pt is not None else []
        bb_ = [bg[i] for i in bt.query(c.buffer(20), predicate='intersects')]
        x0_, y0_, x1_, y1_ = c.bounds
        tt = TR[(TR[:, 0] > x0_ - 20) & (TR[:, 0] < x1_ + 20) & (TR[:, 1] > y0_ - 20) & (TR[:, 1] < y1_ + 20) & (TR[:, 2] <= 45)] if c.area >= 1500 and len(TR) else np.zeros((0, 4))
        if len(tt): tt = tt[~shapely.contains_xy(c.buffer(-1), tt[:, 0], tt[:, 1])]   # a "tree" on the deck is its pylon, as bomen.py saw it
        jobs.append((c, dd, pp, bb_, tt))
    jobs.sort(key=lambda j: -j[0].area)
    # names: the OpenStreetMap bridge they lie in, else the road that crosses them
    L = pickle.load(open(f'{G}/osm/layers.pkl', 'rb'))
    nb_ = [(shapely.Point(x, y), n) for x, y, k, v, n, *_ in L.get('poi', []) if k == 'man_made' and v == 'bridge' and n]
    rb = [(g, nm) for g, c, link, br, tn, ly, nm, *_ in L['road'] if br and nm]
    rt = shapely.STRtree([g for g, _ in rb]) if rb else None
    # a station on a viaduct has its canopy over the deck, which the AHN shows as an arch or a pylon (Sloterdijk, Bijlmer ArenA),
    # and an arch over a road or a railway is mostly a building or a roof: arches are kept over water only
    st_ = [shapely.Point(x, y) for x, y, k, v, *_ in L.get('poi', []) if k == 'railway' and v in ('station', 'halt')]
    stt = shapely.STRtree(st_) if st_ else None
    wa_ = [g for g, *_ in L.get('water', []) if g is not None and not g.is_empty]; wt = shapely.STRtree(wa_) if wa_ else None
    del L
    out = []; stats = collections.Counter()
    with Pool(max(2, min(8, (os.cpu_count() or 4) - 2))) as pool:
        for k, (job, r) in enumerate(zip(jobs, pool.imap(bridge, jobs, chunksize=1))):
            c = job[0]; x, y = local(*np.asarray(c.exterior.coords).T); cl = shapely.Polygon(np.column_stack([x, y])).buffer(0)
            name, src = '', ''
            for p, n in nb_:
                if cl.buffer(25).contains(p): name, src = n, 'osm'; break
            if not name and rt is not None:
                ns = collections.Counter()
                for i in rt.query(cl, predicate='intersects'): ns[rb[i][1]] += rb[i][0].intersection(cl).length
                if ns and ns.most_common(1)[0][1] > 15: name, src = ns.most_common(1)[0][0], 'road'
            # the road over the Noordereiland is called after the Koninginnebrug, but the Willemsbrug's pier stands on it
            if src == 'road' and any(n == name and cl.distance(p) > 250 for p, n in nb_): src = 'far'
            b = {'name': name, 'src': src, 'ring': np.zeros((0, 3)), 'deck': np.zeros((0, 4)), 'piers': [], 'beams': np.zeros((0, 8))}
            if len(r['ring']): x, y = local(r['ring'][:, 0], r['ring'][:, 1]); b['ring'] = np.column_stack([x, y, r['ring'][:, 2]])
            if len(r['deck']): x, y = local(r['deck'][:, 0], r['deck'][:, 1]); b['deck'] = np.column_stack([x, y, r['deck'][:, 2], r['deck'][:, 3]])
            for p, z in r['piers']:
                x, y = local(*np.asarray(p.exterior.coords).T); b['piers'].append((shapely.Polygon(np.column_stack([x, y])).buffer(0), z))
            if len(r['beams']) and stt is not None and len(stt.query(cl, predicate='dwithin', distance=40)):
                r['beams'] = r['beams'][:0]; stats['by a station'] += 1
            if len(r['beams']) and ((r['beams'][:, 7] >= 2) & (r['beams'][:, 7] <= 3)).any():
                wet = sum(wa_[i].intersection(cl).area for i in wt.query(cl, predicate='intersects')) if wt is not None else 0
                if wet < 0.15 * cl.area: r['beams'] = r['beams'][(r['beams'][:, 7] < 2) | (r['beams'][:, 7] > 3)]; stats['arch on land'] += 1
            if len(r['beams']):
                bm = r['beams'].copy(); bm[:, 0], bm[:, 1] = local(bm[:, 0], bm[:, 1]); bm[:, 3], bm[:, 4] = local(bm[:, 3], bm[:, 4]); b['beams'] = bm
                stats.update(f'k{int(q)}' for q in bm[:, 7])
            stats['decks'] += len(b['deck']) > 0; stats['piers'] += len(b['piers'])
            out.append(b)
            if k % 200 == 0: log('bridge', k, '/', len(jobs), dict(stats))
    # a part with no name of its own (the south pylon of the Willemsbrug is a deck of its own) takes its neighbour's
    named = [(shapely.MultiPoint(b['deck'][:, :2]).convex_hull, b['name']) for b in out if b['src'] == 'osm' and len(b['deck'])]
    if named:
        nt = shapely.STRtree([g for g, _ in named])
        for b in out:
            if b['src'] in ('osm', 'road') or not len(b['deck']): continue
            h = shapely.MultiPoint(b['deck'][:, :2]).convex_hull; j = nt.nearest(h)
            if named[j][0].distance(h) < 60: b['name'] = named[j][1]
    pickle.dump({'v': 1, 'bridges': out}, open(OUT + '.part', 'wb'), protocol=5); os.replace(OUT + '.part', OUT)
    named = [b['name'] for b in out if len(b['beams'])]
    log('bruggen:', len(out), 'bridges', dict(stats), '- with superstructure:', ', '.join(sorted(set(n for n in named if n)))[:400])
