"""Fase D1 (2026-11-13): geven andere spaakfactoren ook losse pieken in de nieuwe kaart (zoals IJsselstein)?
Per jaar alle cellen met factor >= 1,2 uit het spaakbestand dat de kriging gebruikte (werkmap kriging_gabella/<jaar>;
2017 zonder jan-feb _bilt). Ligging met Roteer() (corrections.R r.72): spaak (Row, Col) = cells (col = Row,
row = 805 - Col). Per cel: jaarsom nieuw / mediaan 8 buren, ook voor NDB2. Alleen lezen."""
import csv
from pathlib import Path

import numpy as np

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# HIER = Path(__file__).resolve().parent
HIER = Path(__file__).resolve().parents[3] / "output/work/validatie/D"
WORK = HIER.parents[1]
X0, Y0 = 10725, 291793

rc = {}
with open(WORK / "kriging_gabella/2014/cells_hires_RD_all.dat") as f:
    next(f)
    for regel in f:
        d = regel.split()
        rc[(int(d[2]), int(d[3]))] = (int(d[5]), int(d[4]))   # (row, col) -> (rdx, rdy)


def verh(a: np.ndarray, x: int, y: int) -> float:
    i, j = (y - Y0) // 1000, (x - X0) // 1000
    if not (1 <= i < a.shape[0] - 1 and 1 <= j < a.shape[1] - 1):
        return float("nan")
    buur = [a[i + di, j + dj] for di in (-1, 0, 1) for dj in (-1, 0, 1) if (di, dj) != (0, 0)]
    return a[i, j] / np.nanmedian(buur) if np.isfinite(a[i, j]) else float("nan")


print("jaar | cellen f>=1,2 op land | daarvan nieuw >= 1,2x buren | grootste (RD, radar, factor, nieuw x, NDB2 x)")
for jaar in range(2013, 2019):
    nieuw = np.load(HIER / f"maandsom_nieuw_{jaar}.npy").astype(np.float64).sum(axis=0)
    ndb2 = np.load(HIER / f"maandsom_ndb2_{jaar}.npy").astype(np.float64).sum(axis=0)
    rijen = []
    with open(WORK / f"kriging_gabella/{jaar}/spokestats_{jaar}_hires_v5.dat", newline="") as f:
        r = csv.reader(f)
        next(r)
        for s in r:
            fac = float(s[9]) if s[9] not in ("", "NA") else float("nan")
            if not fac >= 1.2:
                continue
            xy = rc.get((805 - int(s[6]), int(s[5])))
            if xy is None:
                continue
            vn, vp = verh(nieuw, *xy), verh(ndb2, *xy)
            if np.isfinite(vn):
                rijen.append((vn, xy, s[0], fac, vp))
    piek = sorted([x for x in rijen if x[0] >= 1.2], reverse=True)
    tekst = "; ".join(f"{x[1][0]}/{x[1][1]} r{x[2]} f{x[3]:.2f} {x[0]:.2f}x {x[4]:.2f}x" for x in piek[:6])
    print(f"{jaar} | {len(rijen)} | {len(piek)} | {tekst}")
