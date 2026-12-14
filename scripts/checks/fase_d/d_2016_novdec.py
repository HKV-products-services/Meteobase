"""Fase D punt 2 (2026-11-13): waarom ligt nov-dec 2016 nieuw boven NDB2? Handregenmeters per Meteobase-dag
(08-08 uur, label D 08:00): dagwaarde (nieuwe dag-db), som van de nieuwe uurwaarden, som van de productie-uurwaarden.
Alleen lezen."""
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# REPO = Path(__file__).resolve().parents[4]
REPO = Path(__file__).resolve().parents[3]
DAG = REPO / "output/stations/2013-2018_dagwaarden.db"
NIEUW = REPO / "output/work/kriging_gabella/2016/stations/2016_uurwaarden.db"
PROD = Path("<PATH_TO_DATA>/stations/2016_uurwaarden.db")


def ro(p: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{p.as_posix()}?mode=ro&immutable=1", uri=True)


def dagsommen(pad: Path) -> dict:
    """{(station, dag 'YYYY-MM-DD'): (som 0,1 mm van uren >= 0, aantal -999, aantal uren)} voor 2016-09-01 t/m 2017-01-01."""
    uit = defaultdict(lambda: [0, 0, 0])
    with ro(pad) as con:
        for d, s, v in con.execute("SELECT datetime, station_id, value FROM neerslag WHERE station_id < 6000 "
                                   "AND datetime > '2016-08-31 08' AND datetime <= '2017-01-01 08'"):
            t = datetime.strptime(d[:16], "%Y-%m-%d %H:%M")
            dag = (t + timedelta(hours=15, minutes=59)).strftime("%Y-%m-%d")  # uur 09:00..08:00 -> dag met label 08:00
            r = uit[(s, dag)]
            r[0] += max(v, 0) if v != -999 else 0
            r[1] += v == -999
            r[2] += 1
    return uit


with ro(DAG) as con:
    obs = {(s, d[:10]): v for d, s, v in con.execute(
        "SELECT datetime, station_id, value FROM neerslag WHERE station_id < 6000 AND datetime >= '2016-09-01' "
        "AND datetime < '2017-01-02'")}
nw, pr = dagsommen(NIEUW), dagsommen(PROD)

print("maand | stationdagen | dagwaarde | som nieuw-uur | som prod-uur  (gem. mm per station, alleen dagen waar alle drie "
      "compleet zijn) | dagen prod-uur met -999 waar nieuw compleet | idem omgekeerd")
for m in ("09", "10", "11", "12"):
    sl = [k for k in obs if k[1][5:7] == m and k in nw and k in pr]
    vol = [k for k in sl if obs[k] >= 0 and nw[k][1] == 0 and pr[k][1] == 0 and nw[k][2] == 24 and pr[k][2] == 24]
    st = {k[0] for k in vol}
    f = 10 * len(st)
    print(f"  {m} | {len(vol):5d} | {sum(obs[k] for k in vol) / f:6.1f} | {sum(nw[k][0] for k in vol) / f:6.1f} | "
          f"{sum(pr[k][0] for k in vol) / f:6.1f} | {sum(1 for k in sl if nw[k][1] == 0 and pr[k][1] > 0):5d} | "
          f"{sum(1 for k in sl if pr[k][1] == 0 and nw[k][1] > 0):5d}")

# grootste verschillen nieuw-uur min prod-uur per dag (nov-dec), waar beide compleet
vers = []
for k in obs:
    if k[1][5:7] in ("11", "12") and k in nw and k in pr and nw[k][1] == 0 and pr[k][1] == 0:
        vers.append((nw[k][0] - pr[k][0], k, obs[k], nw[k][0], pr[k][0]))
vers.sort(reverse=True)
per_dag = defaultdict(lambda: [0, 0])
for d, k, *_ in vers:
    per_dag[k[1]][0] += d
    per_dag[k[1]][1] += 1
print("\ndagen met de grootste som (nieuw-uur - prod-uur) over alle complete stations, 0,1 mm:")
for dag, (s, n) in sorted(per_dag.items(), key=lambda x: -x[1][0])[:8]:
    print(f"  {dag}: {s:7d} over {n} stations")
print("\ngrootste stationdagen (station, dag, dagwaarde, som nieuw-uur, som prod-uur; 0,1 mm):")
for d, k, o, a, b in vers[:10]:
    print(f"  {k[0]:5d} {k[1]} {o:5d} {a:5d} {b:5d}")
gelijk_obs = sum(1 for d, k, o, a, b in vers if a == o)
print(f"\nnov-dec: stationdagen compleet in beide {len(vers)}; som nieuw-uur = dagwaarde in {gelijk_obs}; "
      f"som prod-uur = dagwaarde in {sum(1 for d, k, o, a, b in vers if b == o)}")
