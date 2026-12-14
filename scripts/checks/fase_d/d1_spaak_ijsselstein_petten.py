"""Fase D1 (2026-11-13): toets of de piek bij IJsselstein (nieuw) en die bij Petten (NDB2) uit dezelfde twee
spaakfactoren komen (spokestats rij 376/kol 347 en 377/348, radar De Bilt).
- Met Roteer() (onze code, corrections.R r.72) liggen ze op RD 133725/447793 en 134725/448793 (IJsselstein).
- Zonder Roteer() (oriëntatie 804 x 748 van cells_hires_RD_all.dat) op RD 104725/529793 en 105725/528793 (Petten).
Per jaar: factor, en jaarsom cel / mediaan van de 8 buurcellen in nieuw en NDB2. Alleen lezen."""
import csv
from pathlib import Path

import numpy as np

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# HIER = Path(__file__).resolve().parent
HIER = Path(__file__).resolve().parents[3] / "output/work/validatie/D"
REPO = HIER.parents[3]
X0, Y0 = 10725, 291793
CELLEN = {"IJsselstein": [(133725, 447793), (134725, 448793)], "Petten": [(104725, 529793), (105725, 528793)]}
SPAAK = [(376, 347), (377, 348)]


def factoren(jaar: int) -> list[str]:
    naam = "spokestats_2017_hires_v5_bilt.dat" if jaar == 2017 else f"spokestats_{jaar}_hires_v5.dat"
    pad = REPO / "spaken/factoren" / naam
    uit = {}
    with open(pad, newline="") as f:
        for r in csv.reader(f):
            if r[0] == "1" and (int(r[5]), int(r[6])) in SPAAK:
                uit[(int(r[5]), int(r[6]))] = float(r[9])
    return [f"{uit.get(s, float('nan')):.2f}" for s in SPAAK]


def verhouding(a: np.ndarray, x: int, y: int) -> str:
    i, j = (y - Y0) // 1000, (x - X0) // 1000
    buur = [a[i + di, j + dj] for di in (-1, 0, 1) for dj in (-1, 0, 1) if (di, dj) != (0, 0)]
    return f"{a[i, j]:5.0f} ({a[i, j] / np.nanmedian(buur):.2f}x)"


print("jaar | factor 376/347, 377/348 (2017: _bilt, alleen jan-feb) | bron | IJsselstein 2 cellen | Petten 2 cellen")
for jaar in range(2013, 2019):
    f = factoren(jaar) if jaar <= 2017 else ["-", "-"]
    for bron in ("nieuw", "ndb2"):
        a = np.load(HIER / f"maandsom_{bron}_{jaar}.npy").astype(np.float64).sum(axis=0)
        tekst = " | ".join(", ".join(verhouding(a, x, y) for x, y in c) for c in CELLEN.values())
        print(f"{jaar} | {', '.join(f)} | {bron:5s} | {tekst}")
