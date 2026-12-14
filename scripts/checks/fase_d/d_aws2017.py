"""AWS 2017 (2026-11-13): waarom sluit de nieuwe kaart in 2017 minder goed aan op de AWS dan NDB2?
1. Per jaar (2013-2018) uit stations.csv (vergelijk_ndb2_jaar.R): AWS binnen het masker met >= 95 % van de uren;
   gem. |kaart - station| en gem. kaart - station, nieuw en NDB2. Let op: NDB2 wordt in 2013-2016 en 2018 met de
   productie-uur-db vergeleken (mm_oud), in 2017 met de nieuwe (geen productie-db).
2. 2017 per station en per maand: station uit de nieuwe uur-db, kaart nieuw en NDB2 in de stationscel (maandsommen
   van d_lees.py). Welke stations en maanden maken het verschil?
Alleen lezen; tekst naar stdout."""
import csv
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# HIER = Path(__file__).resolve().parent
HIER = Path(__file__).resolve().parents[3] / "output/work/validatie/D"
VAL = HIER.parent
WORK = VAL.parent
X0, Y0 = 10725, 291793


def aws(jaar: int) -> list[dict]:
    with open(VAL / f"H1_{jaar}_gabella/jaar_vs_ndb2/stations.csv", newline="") as f:
        rijen = [r for r in csv.DictReader(f) if r["groep"] == "AWS" and r["binnen"] == "TRUE"]
    uit = []
    for r in rijen:
        d = {k: float(r[k]) for k in ("mm_oud", "n_oud", "mm_nieuw", "n_nieuw", "kaart_nieuw", "kaart_ndb2")}
        if d["n_oud"] >= 0.95 * 8760 and d["n_nieuw"] >= 0.95 * 8760:
            d["id"] = int(r["station_id"])
            uit.append(d)
    return uit


print("1. Per jaar: AWS | n | |nieuw - st| | |NDB2 - st(oud)| | nieuw - st | NDB2 - st(oud) | station nieuw/oud")
for jaar in range(2013, 2019):
    a = aws(jaar)
    dn = np.array([x["kaart_nieuw"] - x["mm_nieuw"] for x in a])
    do = np.array([x["kaart_ndb2"] - x["mm_oud"] for x in a])
    st = sum(x["mm_nieuw"] for x in a) / sum(x["mm_oud"] for x in a)
    print(f"{jaar} | {len(a)} | {np.mean(np.abs(dn)):5.1f} | {np.mean(np.abs(do)):5.1f} | {dn.mean():+5.1f} "
          f"({100 * dn.mean() / np.mean([x['mm_nieuw'] for x in a]):+.1f} %) | {do.mean():+5.1f} | {st:.3f}")

a = aws(2017)
print("\n2a. 2017 per station, gesorteerd op |nieuw - st| - |NDB2 - st|: id | station | nieuw - st | NDB2 - st")
for x in sorted(a, key=lambda x: -(abs(x["kaart_nieuw"] - x["mm_nieuw"]) - abs(x["kaart_ndb2"] - x["mm_nieuw"]))):
    print(f"  {x['id']} | {x['mm_nieuw']:6.1f} | {x['kaart_nieuw'] - x['mm_nieuw']:+6.1f} | {x['kaart_ndb2'] - x['mm_nieuw']:+6.1f}")

# 2b. per maand
db = WORK / "kriging_gabella/2017/stations/2017_uurwaarden.db"
ids = [x["id"] for x in a]
with sqlite3.connect(f"file:{db.as_posix()}?mode=ro&immutable=1", uri=True) as con:
    loc = {i: (x, y) for i, x, y in con.execute("SELECT id, rdx, rdy FROM stations")}
    ms = defaultdict(float)
    for s, d, v in con.execute(f"SELECT station_id, datetime, value FROM neerslag WHERE station_id IN "
                               f"({','.join(map(str, ids))}) AND datetime >= '2017-01-01' AND datetime < '2018-01-01' "
                               f"AND value >= -1"):
        ms[(s, int(d[5:7]))] += 0.025 if v == -1 else v / 10
N = np.load(HIER / "maandsom_nieuw_2017.npy").astype(np.float64)
O = np.load(HIER / "maandsom_ndb2_2017.npy").astype(np.float64)
print("\n2b. 2017 per maand (gem. over de AWS): station | nieuw - st | NDB2 - st | |nieuw - st| | |NDB2 - st|")
tn = to = 0.0
for m in range(1, 13):
    dn, do, st = [], [], []
    for s in ids:
        i, j = (int(loc[s][1]) - Y0) // 1000, (int(loc[s][0]) - X0) // 1000
        st.append(ms[(s, m)])
        dn.append(N[m - 1, i, j] - ms[(s, m)])
        do.append(O[m - 1, i, j] - ms[(s, m)])
    dn, do = np.array(dn), np.array(do)
    tn += dn.mean()
    to += do.mean()
    print(f"  {m:2d} | {np.mean(st):6.1f} | {dn.mean():+5.2f} | {do.mean():+5.2f} | {np.mean(np.abs(dn)):5.2f} | "
          f"{np.mean(np.abs(do)):5.2f}")
print(f"  som van de maandgemiddelden: nieuw {tn:+.1f}, NDB2 {to:+.1f} mm")
