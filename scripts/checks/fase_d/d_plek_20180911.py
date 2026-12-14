"""Rest-plek 2018-09-11 10:00 (2026-11-13): max 80 mm in de nieuwe kaart bij RD 164725/375793, omgeving droog.
Leest (alleen lezen):
- kaart nieuw: dagbestand uit de lokale 7z (laag t = uur dat eindigt om t+1 UTC);
- radar ongefilterd (radar/2018/2018_data_01h.dat) en Gabella (radar_gabella/2018/2018_data_01h_9.dat), uren
  2018-09-11 07-11 volgens de datetimes-bestanden; kolomvolgorde en ligging uit controle_gabella/per_cel.csv;
- stations binnen 20 km uit de uur-db 2018 (datetime = begin van het uur).
Tekst naar stdout."""
import csv
import itertools
import sqlite3
import subprocess
from pathlib import Path

import netCDF4
import numpy as np

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# HIER = Path(__file__).resolve().parent
HIER = Path(__file__).resolve().parents[3] / "output/work/validatie/D"
WORK = HIER.parents[1]
X0, Y0 = 10725, 291793
XP, YP = 164725, 375793
UREN = ["2018-09-11 07:00", "2018-09-11 08:00", "2018-09-11 09:00", "2018-09-11 10:00", "2018-09-11 11:00"]

# ligging van de radarkolommen
kol = []
with open(WORK / "radar_gabella/2018/controle_gabella/per_cel.csv", newline="") as f:
    for r in csv.DictReader(f):
        kol.append((int(r["rdx"]), int(r["rdy"])))
kol = np.array(kol)
afst = np.hypot(kol[:, 0] - XP, kol[:, 1] - YP)
dichtbij = afst <= 10000                 # cellen binnen 10 km
plek = afst <= 2000                      # cellen binnen 2 km


def radar_rijen(data: Path, datetimes: Path) -> dict:
    with open(datetimes) as f:
        labels = [x.strip()[:16] for x in f][1:]
    want = {labels.index(u): u for u in UREN if u in labels}
    uit = {}
    with open(data) as f:
        for i, regel in enumerate(itertools.islice(f, max(want) + 1)):
            if i in want:
                uit[want[i]] = np.array(regel.split(","), dtype=float) / 100   # 0,01 mm -> mm
    return uit


print("1. Radar (mm/uur), label uit het datetimes-bestand: max binnen 2 km | max binnen 10 km | cellen > 5 mm binnen 10 km"
      " | mediaan binnen 10 km")
for naam, data, dt in (("ongefilterd", WORK / "radar/2018/2018_data_01h.dat", WORK / "radar/2018/2018_datetimes.dat"),
                       ("Gabella", WORK / "radar_gabella/2018/2018_data_01h_9.dat",
                        WORK / "radar_gabella/2018/2018_datetimes_9.dat")):
    for u, v in radar_rijen(data, dt).items():
        print(f"   {naam:11s} {u} | {np.nanmax(v[plek]):6.1f} | {np.nanmax(v[dichtbij]):6.1f} | "
              f"{np.sum(v[dichtbij] > 5):4d} | {np.nanmedian(v[dichtbij]):.2f}")

print("\n2. Kaart nieuw (NetCDF, uur eindigend om): max binnen 2 km | max binnen 10 km | cellen > 5 mm binnen 10 km")
arch = next((WORK / "kriging_gabella/2018/output/2018").glob("*.7z"))
nc = subprocess.run(["C:/Program Files/7-Zip/7z.exe", "e", "-so", "-r", str(arch), "NDB2_20180911.nc"],
                    capture_output=True, check=True).stdout
with netCDF4.Dataset("mem", memory=nc) as ds:
    p = ds["Precipitation"][:].astype(np.float64).filled(np.nan) / 100
yy, xx = np.mgrid[0:p.shape[1], 0:p.shape[2]]
d = np.hypot(X0 + 1000 * xx - XP, Y0 + 1000 * yy - YP)
for t in range(6, 12):
    k = p[t]
    print(f"   {t + 1:02d}:00 | {np.nanmax(k[d <= 2000]):6.1f} | {np.nanmax(k[d <= 10000]):6.1f} | "
          f"{np.sum(k[d <= 10000] > 5):4d}")

print("\n3. Stations binnen 20 km (uur-db 2018, 0,1 mm; datetime = begin van het uur; -999 ontbreekt, -1 spoor)")
db = WORK / "kriging_gabella/2018/stations/2018_uurwaarden.db"
with sqlite3.connect(f"file:{db.as_posix()}?mode=ro&immutable=1", uri=True) as con:
    st = [(i, x, y, np.hypot(x - XP, y - YP)) for i, x, y in con.execute("SELECT id, rdx, rdy FROM stations")]
    st = sorted([s for s in st if s[3] <= 20000], key=lambda s: s[3])
    for i, x, y, a in st:
        w = dict(con.execute("SELECT datetime, value FROM neerslag WHERE station_id = ? AND datetime >= '2018-09-11 06' "
                             "AND datetime < '2018-09-11 12'", (i,)).fetchall())
        reeks = " ".join(f"{w.get(k, 'x')!s:>5}" for k in sorted(w))
        print(f"   {i:7d} ({a / 1000:4.1f} km) {sorted(w)[0][11:16] if w else ''}..: {reeks}")

# 4. Toets KED-helling: natte stations in het uur (NetCDF 10:00 = stations-datetime 09:00) tegen de Gabella-radar in hun cel
print("\n4. Uur 2018-09-11 09-10 UTC: stations > 0 en de radar (Gabella / ongefilterd) in hun cel")
idx = {(x, y): k for k, (x, y) in enumerate(kol)}
rg = radar_rijen(WORK / "radar_gabella/2018/2018_data_01h_9.dat", WORK / "radar_gabella/2018/2018_datetimes_9.dat")
ro = radar_rijen(WORK / "radar/2018/2018_data_01h.dat", WORK / "radar/2018/2018_datetimes.dat")
print(f"   landelijk gem. radar Gabella per label: " + ", ".join(f"{u[11:]} {np.nanmean(v):.4f}" for u, v in rg.items()))
with sqlite3.connect(f"file:{db.as_posix()}?mode=ro&immutable=1", uri=True) as con:
    loc = {i: (x, y) for i, x, y in con.execute("SELECT id, rdx, rdy FROM stations")}
    nat = con.execute("SELECT station_id, value FROM neerslag WHERE datetime LIKE '2018-09-11 09:00%' AND value > 0").fetchall()
    n_alle = con.execute("SELECT count(*) FROM neerslag WHERE datetime LIKE '2018-09-11 09:00%' AND value >= -1").fetchone()[0]
xs, ys = [], []
for s, v in sorted(nat, key=lambda r: -r[1]):
    x, y = loc[s]
    k = idx.get((X0 + 1000 * ((int(x) - X0) // 1000), Y0 + 1000 * ((int(y) - Y0) // 1000)))
    g = rg["2018-09-11 10:00"][k] if k is not None else np.nan
    o = ro["2018-09-11 10:00"][k] if k is not None else np.nan
    xs.append(g)
    ys.append(v / 10)
    print(f"   station {s:7d} RD {int(x)}/{int(y)}: {v / 10:5.1f} mm | radar Gabella {g:5.2f} / ongef. {o:5.2f}")
print(f"   natte stations: {len(nat)} van {n_alle} met waarde; max radar Gabella binnen 10 km van de plek "
      f"{np.nanmax(rg['2018-09-11 10:00'][dichtbij]):.2f} mm, kaart 80,2 mm (verhouding "
      f"{80.2 / np.nanmax(rg['2018-09-11 10:00'][dichtbij]):.0f}); NDB2 1 031,9 mm bij ongefilterd max "
      f"{np.nanmax(ro['2018-09-11 10:00'][dichtbij]):.1f} mm (verhouding {1031.9 / np.nanmax(ro['2018-09-11 10:00'][dichtbij]):.0f})")
