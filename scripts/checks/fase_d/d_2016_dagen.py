"""Fase D punt 2: per station de Meteobase-dagen 2016-11-07..11 en 12-21..23: dagwaarde nieuw-db, som nieuw-uur, som prod-uur."""
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# REPO = Path(__file__).resolve().parents[4]
REPO = Path(__file__).resolve().parents[3]
P = {"nieuw": REPO / "output/work/kriging_gabella/2016/stations/2016_uurwaarden.db",
     "prod": Path("<PATH_TO_DATA>/stations/2016_uurwaarden.db")}
DAG = REPO / "output/stations/2013-2018_dagwaarden.db"
DAGEN = ["2016-11-07", "2016-11-08", "2016-11-09", "2016-11-10", "2016-11-11", "2016-12-21", "2016-12-22", "2016-12-23"]


def ro(p):
    return sqlite3.connect(f"file:{Path(p).as_posix()}?mode=ro&immutable=1", uri=True)


som = {k: defaultdict(lambda: [0, 0]) for k in P}
for k, p in P.items():
    with ro(p) as con:
        for d, s, v in con.execute("SELECT datetime, station_id, value FROM neerslag WHERE station_id < 6000 AND "
                                   "((datetime > '2016-11-06 08' AND datetime <= '2016-11-11 08') OR "
                                   "(datetime > '2016-12-20 08' AND datetime <= '2016-12-23 08'))"):
            t = datetime.strptime(d[:16], "%Y-%m-%d %H:%M")
            dag = (t + timedelta(hours=15, minutes=59)).strftime("%Y-%m-%d")
            r = som[k][(s, dag)]
            if v == -999:
                r[1] += 1
            else:
                r[0] += max(v, 0)
with ro(DAG) as con:
    obs = {(s, d[:10]): v for d, s, v in con.execute("SELECT datetime, station_id, value FROM neerslag WHERE station_id < 6000")}
for dag in DAGEN:
    ks = [k for k in som["nieuw"] if k[1] == dag and k in som["prod"]]
    beide = [k for k in ks if som["nieuw"][k][1] == 0 and som["prod"][k][1] == 0]
    n_obs = sum(1 for k in beide if obs.get(k, -999) >= 0)
    gel_n = sum(1 for k in beide if som["nieuw"][k][0] == obs.get(k))
    gel_p = sum(1 for k in beide if som["prod"][k][0] == obs.get(k))
    sn = sum(som["nieuw"][k][0] for k in beide) / max(len(beide), 1) / 10
    sp = sum(som["prod"][k][0] for k in beide) / max(len(beide), 1) / 10
    so = sum(obs[k] for k in beide if obs.get(k, -999) >= 0) / max(n_obs, 1) / 10
    print(f"{dag} (08-08): stations compleet in beide {len(beide)}, met dagwaarde {n_obs}; gem. dagwaarde {so:.2f}, "
          f"nieuw-uur {sn:.2f}, prod-uur {sp:.2f} mm; som gelijk aan dagwaarde: nieuw {gel_n}, prod {gel_p}")
