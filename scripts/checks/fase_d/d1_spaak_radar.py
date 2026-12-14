"""Fase D1 (2026-11-13): radar (gefilterd en ongefilterd) / mediaan 8 buren op de cellen waar de spaakfactor een
piek in de nieuwe kaart geeft (uit d1_spaakpieken.py). Alleen lezen."""
import numpy as np

from d1_radareffect import HIER, X0, Y0, radar_grid

CELLEN = {2016: [(133725, 447793), (122725, 440793), (120725, 438793), (127725, 443793)],
          2018: [(246725, 613793), (241725, 615793), (245725, 610793), (245725, 615793), (244725, 610793)]}


def verh(a: np.ndarray, x: int, y: int) -> str:
    i, j = (y - Y0) // 1000, (x - X0) // 1000
    buur = [a[i + di, j + dj] for di in (-1, 0, 1) for dj in (-1, 0, 1) if (di, dj) != (0, 0)]
    return f"{a[i, j]:6.0f} ({a[i, j] / np.nanmedian(buur):.2f}x)"


for jaar, cellen in CELLEN.items():
    o, g = radar_grid(jaar)
    nieuw = np.load(HIER / f"maandsom_nieuw_{jaar}.npy").astype(np.float64).sum(axis=0)
    print(f"{jaar}: RD | radar ongef. | radar Gabella | kaart nieuw")
    for x, y in cellen:
        print(f"  {x}/{y} | {verh(o, x, y)} | {verh(g, x, y)} | {verh(nieuw, x, y)}")
