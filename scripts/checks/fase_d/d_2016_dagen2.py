"""Fase D punt 2: Meteobase-dagen met radaruren die ontbreken (alle handregenmeters -999): dagwaarde tegen som van
de uurwaarden, nieuw en productie; plus het landelijke kaartgemiddelde in die ontbrekende uren. Alleen lezen."""
import csv
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# HIER = Path(__file__).resolve().parent
HIER = Path(__file__).resolve().parents[3] / "output/work/validatie/D"
REPO = HIER.parents[3]
P = {"nieuw": REPO / "output/work/kriging_gabella/2016/stations/2016_uurwaarden.db",
     "prod": Path("<PATH_TO_DATA>/stations/2016_uurwaarden.db")}
DAG = REPO / "output/stations/2013-2018_dagwaarden.db"


def ro(p):
    return sqlite3.connect(f"file:{Path(p).as_posix()}?mode=ro&immutable=1", uri=True)


def mbdag(d: str) -> str:
    t = datetime.strptime(d[:16], "%Y-%m-%d %H:%M")
    return (t + timedelta(hours=15, minutes=59)).strftime("%Y-%m-%d")


som = {k: defaultdict(int) for k in P}
gat = defaultdict(set)  # dag -> uren waarin alle handregenmeters -999 (radar ontbreekt), volgens nieuw
for k, p in P.items():
    with ro(p) as con:
        rows = con.execute("SELECT datetime, station_id, value FROM neerslag WHERE station_id < 6000 AND "
                           "datetime >= '2016-01-01' AND datetime <= '2017-01-01 08'").fetchall()
    per_uur = defaultdict(lambda: [0, 0])
    for d, s, v in rows:
        if v >= 0:
            som[k][(s, mbdag(d))] += v
        per_uur[d[:16]][0] += v == -999
        per_uur[d[:16]][1] += 1
    if k == "nieuw":
        for u, (a, n) in per_uur.items():
            if a == n:
                gat[mbdag(u)].add(u)
with ro(DAG) as con:
    obs = {(s, d[:10]): v for d, s, v in con.execute("SELECT datetime, station_id, value FROM neerslag WHERE station_id < 6000 "
                                                      "AND datetime >= '2016-01-01' AND datetime < '2017-01-02'")}
kaart = {}
with open(HIER.parent / "H1_2016_gabella/jaar_vs_ndb2/per_uur.csv") as f:
    for r in csv.DictReader(f):
        kaart[r["uur"]] = (float(r["gem_n"]), float(r["gem_o"]))

print("Meteobase-dag | radaruren weg | gem. dagwaarde | som uur nieuw | som uur prod | kaart in de gat-uren nieuw / NDB2 (mm)")
tot = [0.0, 0.0, 0.0, 0.0]
for dag in sorted(gat):
    if not (1 <= len(gat[dag]) <= 3):
        continue
    ks = [k for k in obs if k[1] == dag and obs[k] >= 0 and k in som["nieuw"] and k in som["prod"]]
    if not ks:
        continue
    n = len(ks)
    o = sum(obs[k] for k in ks) / n / 10
    a = sum(som["nieuw"][k] for k in ks) / n / 10
    b = sum(som["prod"][k] for k in ks) / n / 10
    # tijdstempel in de uur-db is begin van het uur; in per_uur.csv einde van het uur
    kn = sum(kaart.get((datetime.strptime(u, "%Y-%m-%d %H:%M") + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"), (0, 0))[0] for u in gat[dag])
    ko = sum(kaart.get((datetime.strptime(u, "%Y-%m-%d %H:%M") + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"), (0, 0))[1] for u in gat[dag])
    if o > 0.5:
        print(f"  {dag} | {len(gat[dag])} ({', '.join(sorted(u[11:13] for u in gat[dag]))}) | {o:5.2f} | {a:5.2f} | {b:5.2f} | {kn:4.2f} / {ko:4.2f}")
    tot = [tot[0] + o, tot[1] + a, tot[2] + b, tot[3] + 1]
print(f"alle dagen 2016 met 1-3 radaruren weg ({int(tot[3])}): som dagwaarde {tot[0]:.2f}, uur nieuw {tot[1]:.2f}, uur prod {tot[2]:.2f} mm (gem. per station)")
