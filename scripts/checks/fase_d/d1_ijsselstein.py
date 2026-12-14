"""Fase D1 (2026-11-13): waar komt de piek bij IJsselstein vandaan? Jaarsom 2014 in een venster van 9x9 km rond
RD 133725/447793 voor nieuw, basislijn, NDB2 en radar (ongefilterd). Alleen lezen."""
import numpy as np

from d1_radareffect import HIER, X0, Y0, radar_grid

ic, jc = (447793 - Y0) // 1000, (133725 - X0) // 1000
o, g = radar_grid(2014)
velden = {
    "nieuw": np.load(HIER / "maandsom_nieuw_2014.npy").astype(np.float64).sum(axis=0),
    "basislijn": np.load(HIER / "maandsom_basis_2014.npy").astype(np.float64).sum(axis=0),
    "ndb2": np.load(HIER / "maandsom_ndb2_2014.npy").astype(np.float64).sum(axis=0),
    "radar ongef.": o,
}
for naam, v in velden.items():
    print(f"\n{naam} 2014 (rijen noord -> zuid; kolom x = {X0 + 1000 * (jc - 4)} .. {X0 + 1000 * (jc + 4)})")
    for i in range(ic + 4, ic - 5, -1):
        print(f"  y={Y0 + 1000 * i}: " + " ".join(f"{v[i, j]:5.0f}" for j in range(jc - 4, jc + 5)))
