"""The ground as the AHN measured it (dtm_05m, PDOK WCS, CC0), resampled to 2.5 m in the bake's own frame, for what the smooth
worldwide ground (Terrarium, 31 m cells) cannot hold: the embankment that carries a road or a railway up to a bridge. bake.py
lays the approaches of a bridge on it (tools/bake/bake.py, "approaches"); the ground itself stays as it was.

Writes <G>/ras/grond.npy (int16, centimetres NAP, rows from the north; -32768 where the AHN has no ground, under buildings
and water, filled from the nearest ground within 30 m) and <G>/ras/grond.json (x0, n1, res, shape). The pieces are kept in
<G>/ahn-grond; delete grond.npy to make it again, and the pieces as well to fetch them again.

  python grond.py <G>        (needs CITY, and tools/bake on PYTHONPATH)"""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy import ndimage
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geo import X0, X1, N0, N1, inv
from rd import wgs_to_rd
import bruggen as br        # its coverage(): the AHN's WCS in pieces

G = sys.argv[1]; RES = 2.5; BLK = 1000          # cells of 2.5 m, pieces of 2.5 km
OUT = os.path.join(G, 'ras', 'grond.npy'); META = os.path.join(G, 'ras', 'grond.json'); CACHE = os.path.join(G, 'ahn-grond')
t0 = time.time()
def log(*a): print(f'[{time.time() - t0:6.1f}]', *a, flush=True)

def piece(ij):
    """One piece of the frame: the AHN over its box in RD at 2 m, then sampled at the frame's own cells."""
    i, j = ij; p = os.path.join(CACHE, f'{i}_{j}.npy')
    if os.path.exists(p): return ij, np.load(p)
    xs = X0 + (i * BLK + np.arange(BLK)) * RES; ns = N1 - (j * BLK + np.arange(BLK)) * RES
    X, Nn = np.meshgrid(xs, ns); lon, lat = inv(X.ravel(), Nn.ravel()); e, n = wgs_to_rd(lon, lat); e, n = np.asarray(e), np.asarray(n)
    e0, e1, n0, n1 = e.min() - 10, e.max() + 10, n.min() - 10, n.max() + 10
    a = br.coverage('dtm_05m', e0, n0, e1, n1, 2.0)
    ok = np.isfinite(a)
    if not ok.any(): z = np.full(X.shape, -32768, 'i2')
    else:
        d, (ii, jj) = ndimage.distance_transform_edt(~ok, return_indices=True); f = a[ii, jj]; f[d > 15] = np.nan   # 30 m at most
        r = (n1 - n) / 2.0 - .5; c = (e - e0) / 2.0 - .5
        v = ndimage.map_coordinates(np.nan_to_num(f, nan=-999), [r, c], order=1, mode='nearest')
        v[(v < -50) | ~np.isfinite(v)] = np.nan
        z = np.where(np.isfinite(v), np.round(v * 100), -32768).astype('i2').reshape(X.shape)
    np.save(p + '.part.npy', z); os.replace(p + '.part.npy', p)
    return ij, z

if __name__ == '__main__':
    if os.path.exists(OUT): print('grond: there already, delete', OUT, 'to make it again'); sys.exit(0)
    os.makedirs(CACHE, exist_ok=True); os.makedirs(os.path.dirname(OUT), exist_ok=True)
    W, H = int(np.ceil((X1 - X0) / RES)), int(np.ceil((N1 - N0) / RES))
    nb = [(i, j) for j in range(-(-H // BLK)) for i in range(-(-W // BLK))]
    Z = np.full((H, W), -32768, 'i2'); log('AHN ground', W, 'x', H, 'cells of', RES, 'm in', len(nb), 'pieces')
    with ThreadPoolExecutor(4) as ex:
        for k, ((i, j), z) in enumerate(ex.map(piece, nb)):
            h, w = min(BLK, H - j * BLK), min(BLK, W - i * BLK); Z[j * BLK:j * BLK + h, i * BLK:i * BLK + w] = z[:h, :w]
            if k % 20 == 0: log('piece', k, '/', len(nb))
    np.save(OUT + '.part.npy', Z); os.replace(OUT + '.part.npy', OUT)
    json.dump({'x0': X0, 'n1': N1, 'res': RES, 'shape': [H, W]}, open(META, 'w'))
    log('grond:', f'{(Z != -32768).mean():.0%} of the frame with ground,', OUT)
