"""Notitie spaakfactoren (2026-11-13): toets elke spaakfactor > 1 aan de Gabella-radar.

Per jaar en per cel met factor f > 1 uit het spaakbestand dat de kriging gebruikte (werkmap kriging_gabella/<jaar>;
2017 = Herwijnen, maart-december):
- r_radar = jaarsom radar (Gabella) in de cel / mediaan van een ring van 3-6 km. Een echte spaak heeft r_radar < 1.
- r_radar * f = waar de cel na correctie uitkomt t.o.v. de buren (1 = passend).
Klassen: passend (0,9-1,1), overcorrectie (> 1,1; sterk > 1,2), ondercorrectie (< 0,9).
Effect: overschot in de nieuwe kaart (jaarsom - mediaan ring) in de overcorrectiecellen, per cel en landelijk.
Ligging: spaak (Row, Col) = cells (row = 805 - Col, col = Row), zoals Roteer() in corrections.R r.72.
Alleen lezen; tekst naar stdout."""
import csv
from pathlib import Path

import numpy as np

from d1_radareffect import HIER, WORK, X0, Y0, radar_grid

rc = {}
with open(WORK / "kriging_gabella/2014/cells_hires_RD_all.dat") as f:
    next(f)
    for regel in f:
        d = regel.split()
        rc[(int(d[2]), int(d[3]))] = ((int(d[4]) - Y0) // 1000, (int(d[5]) - X0) // 1000)   # (row, col) -> (i, j)

NL = ~np.isnan(np.load(HIER / "maandsom_basis_2014.npy")[0])


yy, xx = np.mgrid[-6:7, -6:7]
RING = (np.hypot(yy, xx) >= 3) & (np.hypot(yy, xx) <= 6)   # ring 3-6 km: ruimer dan de breedte van een spaak


def buur_ratio(a: np.ndarray, i: int, j: int) -> tuple[float, float]:
    m = np.nanmedian(a[i - 6:i + 7, j - 6:j + 7][RING])
    return a[i, j] / m, m


print("jaar | cellen f>1 in NL | f-klasse | passend | over >1,1 | sterk >1,2 | onder <0,9 | "
      "overschot kaart in cellen >1,2 (mm, som / landelijk gem.)")
for jaar in range(2013, 2019):
    _, g = radar_grid(jaar)
    nieuw = np.load(HIER / f"maandsom_nieuw_{jaar}.npy").astype(np.float64).sum(axis=0)
    rij = []
    with open(WORK / f"kriging_gabella/{jaar}/spokestats_{jaar}_hires_v5.dat", newline="") as f:
        r = csv.reader(f)
        next(r)
        for s in r:
            try:
                fac = float(s[9])
            except ValueError:
                continue
            ij = rc.get((805 - int(s[6]), int(s[5])))
            if not fac > 1 or ij is None or not (6 <= ij[0] < 339 and 6 <= ij[1] < 276) or not NL[ij]:
                continue
            rr, _ = buur_ratio(g, *ij)
            rk, mk = buur_ratio(nieuw, *ij)
            rij.append((fac, rr, rr * fac, nieuw[ij] - mk, rk))
    a = np.array(rij)
    for naam, m in (("alle", a[:, 0] > 1), ("f 1,0-1,1", a[:, 0] <= 1.1), ("f 1,1-1,2", (a[:, 0] > 1.1) & (a[:, 0] <= 1.2)),
                    ("f > 1,2", a[:, 0] > 1.2)):
        b = a[m]
        if len(b) == 0:
            continue
        rf = b[:, 2]
        sterk = rf > 1.2
        print(f"{jaar} | {len(a)} | {naam:9s} n={len(b):4d} | {np.mean(np.abs(rf - 1) <= 0.1):4.0%} | "
              f"{np.mean(rf > 1.1):4.0%} | {sterk.sum():3d} | {np.mean(rf < 0.9):4.0%} | "
              f"{b[sterk, 3].sum():7.0f} / {b[sterk, 3].sum() / NL.sum():.3f}" +
              (f" | mediaan r_radar {np.median(b[:, 1]):.3f}, mediaan r_radar*f {np.median(rf):.3f}" if naam == "alle" else ""))
    # samenhang: voorspelt r_radar*f de piek in de kaart?
    print(f"     correlatie r_radar*f met kaart/buren: {np.corrcoef(a[:, 2], a[:, 4])[0, 1]:.2f}; "
          f"cellen met kaart >= 1,2x buren: {(a[:, 4] >= 1.2).sum()}, waarvan r_radar*f > 1,2: "
          f"{((a[:, 4] >= 1.2) & (a[:, 2] > 1.2)).sum()}")
