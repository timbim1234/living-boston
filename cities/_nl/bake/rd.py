"""RD New (EPSG:28992) to and from WGS84, by the approximation formulas of Schreutelaar (better than a metre in the
Netherlands). No PROJ: a PROJ installation elsewhere on the machine can shadow the one the bake would use."""
import numpy as np
X0, Y0, PHI0, LAM0 = 155000.0, 463000.0, 52.15517440, 5.38720621
K = [(0, 1, 3235.65389), (2, 0, -32.58297), (0, 2, -0.24750), (2, 1, -0.84978), (0, 3, -0.06550), (2, 2, -0.01709),
     (1, 0, -0.00738), (4, 0, 0.00530), (2, 3, -0.00039), (4, 1, 0.00033), (1, 1, -0.00012)]
L = [(1, 0, 5260.52916), (1, 1, 105.94684), (1, 2, 2.45656), (3, 0, -0.81885), (1, 3, 0.05594), (3, 1, -0.05607),
     (0, 1, 0.01199), (3, 2, -0.00256), (1, 4, 0.00128), (0, 2, 0.00022), (2, 0, -0.00022), (5, 0, 0.00026)]
R = [(0, 1, 190094.945), (1, 1, -11832.228), (2, 1, -114.221), (0, 3, -32.391), (1, 0, -0.705), (3, 1, -2.340),
     (1, 3, -0.608), (0, 2, -0.008), (2, 3, 0.148)]
S = [(1, 0, 309056.544), (0, 2, 3638.893), (2, 0, 73.077), (1, 2, -157.984), (3, 0, 59.788), (0, 1, 0.433),
     (2, 2, -6.439), (1, 1, -0.032), (0, 4, 0.092), (1, 4, -0.054)]

def rd_to_wgs(x, y):
    dx, dy = (np.asarray(x, float) - X0) * 1e-5, (np.asarray(y, float) - Y0) * 1e-5
    lat = PHI0 + sum(c * dx ** p * dy ** q for p, q, c in K) / 3600
    lon = LAM0 + sum(c * dx ** p * dy ** q for p, q, c in L) / 3600
    return lon, lat

def wgs_to_rd(lon, lat):
    dp, dl = 0.36 * (np.asarray(lat, float) - PHI0), 0.36 * (np.asarray(lon, float) - LAM0)
    return X0 + sum(c * dp ** p * dl ** q for p, q, c in R), Y0 + sum(c * dp ** p * dl ** q for p, q, c in S)
