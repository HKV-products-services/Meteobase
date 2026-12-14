"""AWS 2017 (2026-11-13): radar (ongefilterd, Gabella) en kaart rond de AWS met de grootste afwijking. Alleen lezen."""
import sqlite3
import numpy as np
from d1_radareffect import radar_grid, X0, Y0, HIER, WORK
db = WORK / "kriging_gabella/2017/stations/2017_uurwaarden.db"
con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro&immutable=1", uri=True)
loc = {i: (x, y, n) for i, x, y, n in con.execute("SELECT id, rdx, rdy, id FROM stations WHERE id IN (6330,6260,6277,6310,6267,6240,6270)")}
o, g = radar_grid(2017)
N = np.load(HIER / "maandsom_nieuw_2017.npy").astype(float).sum(0)
O = np.load(HIER / "maandsom_ndb2_2017.npy").astype(float).sum(0)
for s, (x, y, n) in loc.items():
    i, j = (int(y) - Y0) // 1000, (int(x) - X0) // 1000
    w = (slice(i - 3, i + 4), slice(j - 3, j + 4))
    print(s, n, int(x), int(y), f"| radar ongef {o[i,j]:.0f} gef {g[i,j]:.0f} (max 7x7 gef {np.nanmax(g[w]):.0f}, mediaan {np.nanmedian(g[w]):.0f})",
          f"| kaart nieuw {N[i,j]:.0f} (max 7x7 {np.nanmax(N[w]):.0f}) NDB2 {O[i,j]:.0f}")
