"""Vergelijk de uur-db van de oude en de nieuwe regel in het neerschalen (stap A5/A3/A4, 16_stappenplan_herberekening.md).

Gebruik (Python-omgeving stable):
    python -I scripts/checks/vergelijk_uurdb_neerschalen.py [<werkmap stap 13>] [<oude uur-db>] [<nieuwe uur-db>]
Standaard: werkmap output/work/stations/stap13 (vanaf de repo van dit script), oud
2013-2018_uurwaarden_oude_regel_2026-10-14.db, nieuw 2013-2018_uurwaarden_na_stap13_bewaard.db; de dag-db
2013-2018_dagwaarden.db staat in de werkmap. Namen van stations uit locaties/.

Leest alleen. Indeling per dagvenster (24 uur) van een dagstation:
  A  dagwaarde ontbreekt (-999)
  B1 dagwaarde bekend, radar ontbreekt in 1-3 uren (in de oude uur-db: 1-3 uren -999)
  B2 dagwaarde bekend, radar ontbreekt in > 3 uren
  D  dagwaarde bekend, radar compleet
Verwacht: verschillen alleen in A en B1.
"""
import csv
import sqlite3
import sys
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
REPO = Path(__file__).resolve().parents[2]                     # scripts/checks/<dit script> -> repo
W = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "output" / "work" / "stations" / "stap13"
OUD = Path(sys.argv[2]) if len(sys.argv) > 2 else W / "2013-2018_uurwaarden_oude_regel_2026-10-14.db"
NIEUW = Path(sys.argv[3]) if len(sys.argv) > 3 else W / "2013-2018_uurwaarden_na_stap13_bewaard.db"
DAG = W / "2013-2018_dagwaarden.db"
NDAG, NUUR = 2190, 52560
for _p in (OUD, NIEUW, DAG, REPO / "locaties" / "alle_stations_met_kolomnrs_hires.csv"):
    if not _p.is_file():
        sys.exit(f"bestand ontbreekt: {_p}")


def verbind(pad: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{pad.as_posix()}?mode=ro", uri=True)


def lees_alles(pad: Path) -> tuple[np.ndarray, np.ndarray]:
    """station_id en value in rowid-volgorde (NULL -> -99999)."""
    cur = verbind(pad).execute("SELECT station_id, IFNULL(value, -99999) FROM neerslag ORDER BY rowid")
    delen = []
    while True:
        rij = cur.fetchmany(2_000_000)
        if not rij:
            break
        delen.append(np.array(rij, dtype=np.int64))
    a = np.concatenate(delen)
    return a[:, 0], a[:, 1]


def namen() -> dict[int, str]:
    uit: dict[int, str] = {}
    try:
        with open(REPO / "locaties" / "dagstations_met_kolomnrs.csv", encoding="utf-8", errors="replace") as f:
            for r in csv.reader(f):
                if r and r[0].isdigit():
                    uit[int(r[0])] = r[1]
    except OSError as e:
        print("namen niet gelezen:", e)
    return uit


id_o, v_o = lees_alles(OUD)
id_n, v_n = lees_alles(NIEUW)
print(f"rijen oud {len(v_o):,}, nieuw {len(v_n):,}; station_id per rij gelijk: {len(id_o) == len(id_n) and bool((id_o == id_n).all())}")
print(f"NULL-waarden: oud {(v_o == -99999).sum()}, nieuw {(v_n == -99999).sum()}")
anders = v_o != v_n
st_anders = np.unique(id_o[anders])

# dagwaarden zoals neerschalen.R ze leest
dag: dict[int, np.ndarray] = {}
for sid, val in verbind(DAG).execute(
        "SELECT station_id, value FROM neerslag WHERE datetime BETWEEN '2013-01-01 09:00' AND '2018-12-31 08:00' "
        "ORDER BY station_id, rowid"):
    dag.setdefault(sid, []).append(val)
dag = {k: np.array(v) for k, v in dag.items() if len(v) == NDAG}
print(f"dagstations met {NDAG} dagwaarden: {len(dag)}; stations met een verschil: {len(st_anders)} "
      f"(allemaal dagstations: {set(st_anders.tolist()) <= set(dag)})")

# stationstabel en AWS-uurwaarden voor A4
xy: dict[int, tuple[float, float]] = {}
with open(REPO / "locaties" / "alle_stations_met_kolomnrs_hires.csv", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        xy[int(r["id"])] = (float(r["rdx"]), float(r["rdy"]))
aws_ids = sorted(i for i in xy if 6000 <= i <= 6999)
t0 = np.datetime64("2013-01-01T00:00")
aws = {i: np.full(NUUR + 48, -99999, dtype=np.int64) for i in aws_ids}
for sid, dt, val in verbind(NIEUW).execute(
        "SELECT station_id, datetime, value FROM neerslag WHERE station_id BETWEEN 6000 AND 6999"):
    if sid in aws and val is not None:
        k = int((np.datetime64(dt.replace(" ", "T")) - t0) // np.timedelta64(1, "h"))
        if 0 <= k < len(aws[sid]):
            aws[sid][k] = val
aws_ids = [i for i in aws_ids if (aws[i] != -99999).any()]

nm = namen()
klassen = ["A", "B1", "B2", "D"]
tel = {k: dict(vensters=0, veranderd=0, uren_weg=0, mm_oud=0.0, mm_nieuw=0.0) for k in klassen}
per_jaar = {j: dict(A=0, B1=0, uren_weg=0) for j in range(2013, 2019)}
fout_verwacht: list[str] = []
a_per_station: dict[int, int] = {}
b1 = dict(vensters=0, uren=0, uren_aws_bekend=0, uren_aws_nat=0, vensters_aws_nat=0, mm_aws=0.0, mm_dag=0.0)
start_jaar = (np.datetime64("2013-01-01") + np.arange(NDAG)).astype("datetime64[Y]").astype(int) + 1970

for sid, d in dag.items():
    rij = np.flatnonzero(id_o == sid)
    if len(rij) != NUUR or rij[-1] - rij[0] + 1 != NUUR:
        fout_verwacht.append(f"{sid}: {len(rij)} uren of niet aaneengesloten")
        continue
    O = v_o[rij].reshape(NDAG, 24)
    N = v_n[rij].reshape(NDAG, 24)
    n_mis = (O == -999).sum(1)
    k = np.where(d == -999, "A", np.where(n_mis == 0, "D", np.where(n_mis <= 3, "B1", "B2")))
    ver = (O != N).any(1)
    weg = ((O >= -1) & (N == -999)).sum(1)
    for kl in klassen:
        g = k == kl
        tel[kl]["vensters"] += int(g.sum())
        tel[kl]["veranderd"] += int((ver & g).sum())
        tel[kl]["uren_weg"] += int(weg[g].sum())
        tel[kl]["mm_oud"] += float(np.where(O[g] >= 0, O[g], 0).sum()) / 10
        tel[kl]["mm_nieuw"] += float(np.where(N[g] >= 0, N[g], 0).sum()) / 10
    for j in range(2013, 2019):
        gj = start_jaar == j
        per_jaar[j]["A"] += int((gj & (k == "A")).sum())
        per_jaar[j]["B1"] += int((gj & (k == "B1")).sum())
        per_jaar[j]["uren_weg"] += int(weg[gj].sum())
    # verwachtingen van de nieuwe regel
    if ((k == "A") & ~(N == -999).all(1)).any():
        fout_verwacht.append(f"{sid}: A-venster niet helemaal -999")
    if ((k == "B1") & ((N == -999) != (O == -999)).any(1)).any():
        fout_verwacht.append(f"{sid}: B1-venster: -999 niet precies op de ontbrekende uren")
    if (((k == "B2") | (k == "D")) & ver).any():
        fout_verwacht.append(f"{sid}: B2- of D-venster veranderd")
    a_per_station[sid] = int((k == "A").sum())
    # A4: regende het bij het dichtstbijzijnde AWS in de ontbrekende uren van B1? (alleen NL-stations)
    if sid < 2e5 and aws_ids:
        x, y = xy.get(sid, (np.nan, np.nan))
        a1 = min(aws_ids, key=lambda i: (xy[i][0] - x) ** 2 + (xy[i][1] - y) ** 2)
        for j in np.flatnonzero(k == "B1"):
            b1["vensters"] += 1
            b1["mm_dag"] += d[j] / 10
            uren = np.flatnonzero(N[j] == -999)
            kk = 9 + 24 * j + uren                              # uur dat eindigt op 2013-01-01 09:00 + 24j + h
            w = aws[a1][kk]
            bekend = w != -99999
            nat = bekend & (w >= 1)
            b1["uren"] += len(uren)
            b1["uren_aws_bekend"] += int(bekend.sum())
            b1["uren_aws_nat"] += int(nat.sum())
            b1["mm_aws"] += float(w[nat].sum()) / 10
            b1["vensters_aws_nat"] += int(nat.any())

print("\nPer klasse (alle dagstations, 2013-2018):")
print(f"  {'klasse':6s} {'vensters':>9s} {'veranderd':>9s} {'uren weg':>9s} {'mm oud':>10s} {'mm nieuw':>10s}")
for kl in klassen:
    t = tel[kl]
    print(f"  {kl:6s} {t['vensters']:9,d} {t['veranderd']:9,d} {t['uren_weg']:9,d} {t['mm_oud']:10,.0f} {t['mm_nieuw']:10,.0f}")
print("\nPer jaar (vensters A, vensters B1, stationsuren die uit de kriging vallen):")
for j, t in per_jaar.items():
    print(f"  {j}: A {t['A']:5,d}  B1 {t['B1']:5,d}  uren weg {t['uren_weg']:7,d}")
print("\nVerwachting nieuwe regel:", "alles klopt" if not fout_verwacht else f"{len(fout_verwacht)} afwijkingen")
for r in fout_verwacht[:10]:
    print("  ", r)
print("\nStations met de meeste A-vensters (dagen zonder dagwaarde, nu helemaal weggelaten):")
for sid, n in sorted(a_per_station.items(), key=lambda t: -t[1])[:10]:
    print(f"  {sid:6d} {nm.get(sid, '?'):20s} {n:5d} van {NDAG} dagen")
print("\nA4: B1-vensters bij NL-stations, ontbrekende uren tegen het dichtstbijzijnde AWS:")
print(f"  vensters {b1['vensters']:,}; ontbrekende uren {b1['uren']:,}, waarvan AWS bekend {b1['uren_aws_bekend']:,}, "
      f"AWS nat (>= 0,1 mm) {b1['uren_aws_nat']:,}; vensters met AWS-regen in die uren {b1['vensters_aws_nat']:,}; "
      f"AWS-som in die uren {b1['mm_aws']:,.0f} mm tegen dagsom van die vensters {b1['mm_dag']:,.0f} mm")

print("\nSteekproef Deurne (908), venster 2014-06-05 09:00 t/m 06-06 08:00:")
rij = np.flatnonzero(id_o == 908)
if len(rij) == NUUR:
    j = int((np.datetime64("2014-06-05") - np.datetime64("2013-01-01")) // np.timedelta64(1, "D"))
    print(f"  dagwaarde {dag[908][j] / 10} mm")
    print("  oud  :", v_o[rij].reshape(NDAG, 24)[j].tolist())
    print("  nieuw:", v_n[rij].reshape(NDAG, 24)[j].tolist())
for sid in (230, 977):
    rij = np.flatnonzero(id_o == sid)
    if len(rij) != NUUR:
        continue
    O = v_o[rij].reshape(NDAG, 24); N = v_n[rij].reshape(NDAG, 24)
    a = dag[sid] == -999
    print(f"\n{nm.get(sid, sid)} ({sid}): dagen zonder dagwaarde {a.sum()} van {NDAG}; "
          f"oud in die dagen {np.where(O[a] >= 0, O[a], 0).sum() / 10:,.0f} mm radar als meting, "
          f"nieuw: {(N[a] == -999).all(1).sum()} dagen helemaal -999")
