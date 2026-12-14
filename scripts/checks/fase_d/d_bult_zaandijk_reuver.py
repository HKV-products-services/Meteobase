"""Bult bij Zaandijk en Reuver in 2014 (2026-11-13): nieuw ligt ~35 mm boven de omgeving, de basislijn had er een kuil.
Toets: is het station zelf natter dan zijn buren op de dagen dat het een geldige dagwaarde heeft?
Bronnen (alleen lezen): dag-db output/stations/2013-2018_dagwaarden.db (NL label D 08:00, 0,1 mm, -999 ontbreekt),
uur-db nieuw (kriging_gabella/2014/stations) en oude regel (stations/stap13), maandsommen kaart (d_lees.py).
Tekst naar stdout."""
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# HIER = Path(__file__).resolve().parent
HIER = Path(__file__).resolve().parents[3] / "output/work/validatie/D"
WORK = HIER.parents[1]
REPO = WORK.parents[1]
X0, Y0 = 10725, 291793
PLEKKEN = {"Zaandijk": (115725, 498793), "Reuver": (202725, 365793)}


def ro(p: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{p.as_posix()}?mode=ro&immutable=1", uri=True)


with ro(REPO / "output/stations/2013-2018_dagwaarden.db") as con:
    st = {i: (x, y, n) for i, x, y, n in con.execute("SELECT id, x, y, name FROM stations")}
    dag = defaultdict(dict)
    for d, s, v in con.execute("SELECT datetime, station_id, value FROM neerslag WHERE station_id < 6000 AND "
                               "datetime > '2014-01-01' AND datetime <= '2015-01-01 08'"):
        dag[s][d[:10]] = v

N = np.load(HIER / "maandsom_nieuw_2014.npy").astype(np.float64).sum(axis=0)
B = np.load(HIER / "maandsom_basis_2014.npy").astype(np.float64).sum(axis=0)
from d1_radareffect import radar_grid
_, G = radar_grid(2014)
yy, xx = np.mgrid[-6:7, -6:7]
RING = (np.hypot(yy, xx) >= 3) & (np.hypot(yy, xx) <= 6)


def ring(a: np.ndarray, i: int, j: int) -> float:
    return float(np.nanmedian(a[i - 6:i + 7, j - 6:j + 7][RING]))


cellen = {}
with open(WORK / "kriging_gabella/2014/cells_hires_RD_all.dat") as f:
    next(f)
    for regel in f:
        d = regel.split()
        cellen[(int(d[5]), int(d[4]))] = (int(d[2]), int(d[3]))      # (rdx, rdy) -> (row, col)
spaak = {}
with open(WORK / "kriging_gabella/2014/spokestats_2014_hires_v5.dat") as f:
    next(f)
    for regel in f:
        d = regel.strip().split(",")
        try:
            spaak[(int(d[5]), int(d[6]))] = max(spaak.get((int(d[5]), int(d[6])), 1.0), float(d[9]))
        except ValueError:
            pass
nieuw_db = WORK / "kriging_gabella/2014/stations/2014_uurwaarden.db"
oud_db = WORK / "stations/stap13/2013-2018_uurwaarden_oude_regel_2026-10-14.db"

for plek, (xp, yp) in PLEKKEN.items():
    kand = sorted((np.hypot(x - xp, y - yp), i) for i, (x, y, n) in st.items() if i < 6000)
    a, s = kand[0]
    x, y, naam = st[s]
    geldig = {d: v for d, v in dag[s].items() if v >= 0}
    ontbreekt = 365 - len(geldig)
    buren = [i for d_, i in kand[1:] if d_ <= 15000]
    # op de dagen dat het station geldig is: som station en som per buur (alleen buren die die dag ook geldig zijn)
    verh = []
    for b in buren:
        gem = [d for d in geldig if dag[b].get(d, -999) >= 0]
        if len(gem) >= 0.9 * len(geldig):
            sb = sum(dag[b][d] for d in gem)
            if sb > 0:
                verh.append(sum(geldig[d] for d in gem) / sb)
    i, j = (int(y) - Y0) // 1000, (int(x) - X0) // 1000
    with ro(nieuw_db) as c1, ro(oud_db) as c2:
        weg = c1.execute("SELECT count(*) FROM neerslag WHERE station_id = ? AND value = -999 AND datetime >= '2014-01-01' "
                         "AND datetime < '2015-01-01'", (s,)).fetchone()[0]
        uren_weg = [r[0] for r in c1.execute("SELECT datetime FROM neerslag WHERE station_id = ? AND value = -999 AND "
                                             "datetime >= '2014-01-01' AND datetime < '2015-01-01'", (s,))]
        oud = dict(c2.execute("SELECT datetime, value FROM neerslag WHERE station_id = ? AND datetime >= '2014-01-01' "
                              "AND datetime < '2015-01-01'", (s,)).fetchall())
    oud_som_weg = sum(max(oud.get(u, 0), 0) for u in uren_weg) / 10
    print(f"\n{plek}: station {s} {naam} (RD {x}/{y}, {a / 1000:.1f} km van de plek)")
    print(f"  dagen 2014 zonder geldige dagwaarde: {ontbreekt}; uren -999 in nieuwe uur-db: {weg}; de oude regel vulde die "
          f"uren met de radar: som {oud_som_weg:.1f} mm")
    print(f"  som geldige dagen: {sum(geldig.values()) / 10:.1f} mm over {len(geldig)} dagen")
    if verh:
        print(f"  station / buur op gemeenschappelijke geldige dagen ({len(verh)} buren < 15 km): mediaan "
              f"{np.median(verh):.3f}, p25-p75 {np.percentile(verh, 25):.3f}-{np.percentile(verh, 75):.3f}")
    else:
        print("  geen vergelijking met buren mogelijk (te weinig geldige dagen)")
    print(f"  kaart in de stationscel: basislijn {B[i, j]:.0f}, nieuw {N[i, j]:.0f} mm")
    # cel met de grootste bult in nieuw binnen 4 km, en daar radar (Gabella) en spaakfactor
    w = (slice(i - 4, i + 5), slice(j - 4, j + 5))
    k = np.unravel_index(np.nanargmax(N[w] / ring(N, i, j)), N[w].shape)
    ib, jb = i - 4 + k[0], j - 4 + k[1]
    xb, yb = X0 + 1000 * jb, Y0 + 1000 * ib
    rc = cellen.get((xb, yb))
    f = spaak.get((rc[1], 805 - rc[0]), 1.0) if rc else float("nan")
    print(f"  hoogste cel nieuw binnen 4 km: RD {xb}/{yb}: nieuw {N[ib, jb]:.0f} ({N[ib, jb] / ring(N, ib, jb):.2f}x ring), "
          f"basislijn {B[ib, jb]:.0f} ({B[ib, jb] / ring(B, ib, jb):.2f}x), radar Gabella {G[ib, jb]:.0f} "
          f"({G[ib, jb] / ring(G, ib, jb):.2f}x), spaakfactor 2014 {f:.2f}")
