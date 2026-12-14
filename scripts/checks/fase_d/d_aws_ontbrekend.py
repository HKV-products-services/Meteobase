"""AWS (2026-11-13): verklaren ontbrekende stationsuren de afwijking kaart - station? De kaart telt alle uren, het
station alleen zijn geldige uren (vergelijk_ndb2_jaar.R r.120). Per jaar: gem. aantal uren per AWS en samenhang
tussen ontbrekende uren en kaart - station. Alleen lezen."""
import csv
from pathlib import Path

import numpy as np

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# VAL = Path(__file__).resolve().parent.parent
VAL = Path(__file__).resolve().parents[3] / "output/work/validatie"
for jaar in range(2013, 2019):
    with open(VAL / f"H1_{jaar}_gabella/jaar_vs_ndb2/stations.csv", newline="") as f:
        a = [r for r in csv.DictReader(f) if r["groep"] == "AWS" and r["binnen"] == "TRUE"
             and float(r["n_nieuw"]) >= 0.95 * 8760 and float(r["n_oud"]) >= 0.95 * 8760]
    uren = 8784 if jaar == 2016 else 8760
    weg = np.array([1 - float(r["n_nieuw"]) / uren for r in a])
    rel = np.array([float(r["kaart_nieuw"]) / float(r["mm_nieuw"]) - 1 for r in a])
    weg_o = np.array([1 - float(r["n_oud"]) / uren for r in a])
    rel_o = np.array([float(r["kaart_ndb2"]) / float(r["mm_oud"]) - 1 for r in a])
    print(f"{jaar} | uren weg nieuw-db {100 * weg.mean():.2f} % (oud {100 * weg_o.mean():.2f} %) | kaart/station - 1: "
          f"nieuw {100 * rel.mean():+.2f} %, NDB2 {100 * rel_o.mean():+.2f} % | r(weg, afwijking) nieuw {np.corrcoef(weg, rel)[0, 1]:.2f}")
