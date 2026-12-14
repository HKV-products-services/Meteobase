"""Fase D punt 1: aantal cellen binnen NL met jaarsom >= 1,5x de lokale mediaan (ring 2-8 km), per jaar; top 5 nieuw."""
import numpy as np
from scipy import ndimage
from pathlib import Path

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# HIER = Path(__file__).resolve().parent
HIER = Path(__file__).resolve().parents[3] / "output/work/validatie/D"
X0, Y0 = 10725, 291793
yy, xx = np.mgrid[-8:9, -8:9]
RING = (np.hypot(yy, xx) >= 2) & (np.hypot(yy, xx) <= 8)
NL = ~np.isnan(np.load(HIER / "maandsom_basis_2014.npy").sum(axis=0))
for j in range(2013, 2019):
    uit = []
    for b in ("nieuw", "ndb2"):
        a = np.load(HIER / f"maandsom_{b}_{j}.npy").astype(float).sum(axis=0)
        m = ndimage.generic_filter(a, np.nanmedian, footprint=RING, mode="constant", cval=np.nan)
        f = np.where(NL & (m > 0), a / m, 0)
        uit.append(f"{b} {int((f >= 1.5).sum()):3d}")
        if b == "nieuw":
            top = [(X0 + 1000 * c, Y0 + 1000 * r, round(float(f[r, c]), 2), round(float(a[r, c]))) for r, c in
                   zip(*np.unravel_index(np.argsort(f, axis=None)[::-1][:5], f.shape))]
    print(j, "cellen >= 1,5x:", ", ".join(uit), "| top nieuw (RD, factor, mm):", top)
