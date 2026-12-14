"""Fase D (2026-11-13): toetspunten (D3), resterende clutter (punt 1) en productie-artefacten (punt 5).
Leest de uitvoer van d_lees.py (maandsom_*.npy, uur_*.csv), per_uur.csv van vergelijk_ndb2_jaar.R, de uur-db's en
enkele dagbestanden op Y:. Alleen lezen; schrijft tekst naar stdout en figuren/csv naar deze map."""
import csv
import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import netCDF4
import numpy as np
from scipy import ndimage

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# HIER = Path(__file__).resolve().parent
HIER = Path(__file__).resolve().parents[3] / "output/work/validatie/D"
REPO = HIER.parents[3]
VAL = HIER.parent
X0, Y0 = 10725, 291793
JAREN = range(2013, 2019)


def ij(x: int, y: int) -> tuple[int, int]:
    return (y - Y0) // 1000, (x - X0) // 1000


def jaarsom(bron: str, jaar: int) -> np.ndarray:
    return np.load(HIER / f"maandsom_{bron}_{jaar}.npy").astype(np.float64).sum(axis=0)


# NL-masker = cellen met waarde in de basislijn (kriging met NL-masker, 41 555 cellen)
NL = ~np.isnan(jaarsom("basis", 2014))
# ring 2-8 km voor de lokale mediaan (zoals de Gabella-analyse: kandidaten >= 2x hun omgeving)
yy, xx = np.mgrid[-8:9, -8:9]
RING = (np.hypot(yy, xx) >= 2) & (np.hypot(yy, xx) <= 8)


def lokale_mediaan(a: np.ndarray) -> np.ndarray:
    b = np.where(np.isnan(a), np.nan, a)
    return ndimage.generic_filter(b, np.nanmedian, footprint=RING, mode="constant", cval=np.nan)


def uurreeks(bron: str, jaar: int) -> dict:
    with open(HIER / f"uur_{bron}_{jaar}.csv") as f:
        r = csv.DictReader(f)
        return {row["tijd"]: row for row in r}


def per_uur(jaar: int) -> dict:
    with open(VAL / f"H1_{jaar}_gabella/jaar_vs_ndb2/per_uur.csv") as f:
        return {r["uur"]: r for r in csv.DictReader(f)}


def station(jaar: int, sid: int) -> dict:
    p = REPO / f"output/work/kriging_gabella/{jaar}/stations/{jaar}_uurwaarden.db"
    with sqlite3.connect(f"file:{p.as_posix()}?mode=ro&immutable=1", uri=True) as con:
        return {d[:16]: v for d, v in con.execute("SELECT datetime, value FROM neerslag WHERE station_id = ?", (sid,))}


def mm(v):
    return None if v is None or v < -1 else (0.025 if v == -1 else v / 10)


print("=" * 100)
print("D3a/b. IJsselstein (#142) en Petten: jaarsom van de cel (mm) en de lokale mediaan (ring 2-8 km), nieuw / NDB2")
punten = {"IJsselstein": (133725, 447793), "IJsselstein buur": (134725, 448793), "Petten piek NDB2": (104725, 529793),
          "Petten station 16": (105725, 530793)}
js = {(b, j): jaarsom(b, j) for b in ("nieuw", "ndb2") for j in JAREN}
js[("basis", 2014)] = jaarsom("basis", 2014)
med = {k: lokale_mediaan(v) for k, v in js.items()}
for naam, (x, y) in punten.items():
    r, c = ij(x, y)
    regels = [f"{j}: {js[('nieuw', j)][r, c]:6.0f} ({med[('nieuw', j)][r, c]:4.0f}) / {js[('ndb2', j)][r, c]:6.0f} "
              f"({med[('ndb2', j)][r, c]:4.0f})" for j in JAREN]
    print(f"  {naam} (RD {x}, {y}); basislijn 2014: {js[('basis', 2014)][r, c]:.0f} mm")
    for k in range(0, 6, 3):
        print("     " + " | ".join(regels[k:k + 3]))

print("=" * 100)
print("D3c. Cabauw (AWS 6348): jaarsom station / kaart nieuw / NDB2 (mm); dagsommen op de sprongdagen en de uren met code 192")
from datetime import datetime, timedelta


def eind(t: str) -> str:
    """Stationsuren hebben de begintijd, kaarturen de eindtijd: een uur verschuiven."""
    return (datetime.strptime(t, "%Y-%m-%d %H:%M") + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")


for j in JAREN:
    st = station(j, 6348)
    u_n, u_o = uurreeks("nieuw", j), uurreeks("ndb2", j)
    tot_st = tot_n = tot_o = 0.0
    n = 0
    for t, v in st.items():
        e = eind(t)
        if mm(v) is None or e not in u_n or u_n[e]["cabauw_6348"] == "" or u_o[e]["cabauw_6348"] == "":
            continue
        tot_st += mm(v); tot_n += float(u_n[e]["cabauw_6348"]); tot_o += float(u_o[e]["cabauw_6348"]); n += 1
    print(f"  {j}: {n} uren met station: station {tot_st:6.1f}, nieuw {tot_n:6.1f}, NDB2 {tot_o:6.1f}")
u_n, u_o, u_b, st = uurreeks("nieuw", 2014), uurreeks("ndb2", 2014), uurreeks("basis", 2014), station(2014, 6348)
pu = per_uur(2014)
for dag in ("2014-03-30", "2014-03-31", "2014-06-12", "2014-06-13", "2014-07-18", "2014-07-19"):
    uren = [(datetime.strptime(dag, "%Y-%m-%d") + timedelta(hours=h + 1)).strftime("%Y-%m-%d %H:%M") for h in range(24)]
    s = lambda u: sum(float(u[t]["cabauw_6348"] or 0) for t in uren)
    s_st = sum(mm(st.get((datetime.strptime(t, "%Y-%m-%d %H:%M") - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"))) or 0 for t in uren)
    print(f"  {dag} (00-24 UTC): station {s_st:5.1f}, nieuw {s(u_n):5.1f}, basislijn {s(u_b):5.1f}, NDB2 {s(u_o):5.1f} mm")
    for t in uren:
        a, b, c = float(u_n[t]["cabauw_6348"] or 0), float(u_b[t]["cabauw_6348"] or 0), float(u_o[t]["cabauw_6348"] or 0)
        if max(a, b, c) >= 3:
            v = mm(st.get((datetime.strptime(t, "%Y-%m-%d %H:%M") - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")))
            print(f"      {t} code {pu[t]['code']}: station {v}, nieuw {a:.1f}, basislijn {b:.1f}, NDB2 {c:.1f}")

print("=" * 100)
print("D3d. Stap-3-uitschieters en artefacten (punt 5): landelijk gemiddelde en maximum per uur, nieuw / NDB2 (mm)")
toets = {2014: ["2014-05-26 02:00", "2014-06-09 06:00", "2014-06-09 07:00"],
         2015: ["2015-05-02 08:00", "2015-05-02 12:00"],
         2016: [f"2016-06-23 {h:02d}:00" for h in range(13, 18)],
         2017: [f"2017-07-19 {h:02d}:00" for h in range(18, 23)] + ["2017-06-03 04:00"] + [f"2017-08-24 {h:02d}:00" for h in range(11, 14)],
         2018: ["2018-09-11 10:00"]}
for j, uren in toets.items():
    pu = per_uur(j)
    for t in uren:
        r = pu.get(t)
        if r:
            print(f"  {t} code {r['code']:>3}: gem {float(r['gem_n']):.3f} / {float(r['gem_o']):.3f}, max {float(r['max_n']):6.1f} / {float(r['max_o']):7.1f}, r {r['r']}")
for naam, j, uren in (("schier_cluttercel", 2016, toets[2016]), ("oost_20170719", 2017, toets[2017][:5])):
    u_n, u_o = uurreeks("nieuw", j), uurreeks("ndb2", j)
    print(f"  cel {naam}: " + "; ".join(f"{t[11:13]}u {u_n[t][naam] or '-'} / {u_o[t][naam] or '-'}" for t in uren))
with open(HIER / "punten.csv") as f:
    PUNT = {r["punt"]: (int(r["rdx_linksonder"]), int(r["rdy_linksonder"])) for r in csv.DictReader(f)}
for naam, j in (("schier_cluttercel", 2016), ("oost_20170719", 2017)):
    r, c = ij(*PUNT[naam])
    print(f"  jaarsom cel {naam} (RD {PUNT[naam]}) {j}: nieuw {js[('nieuw', j)][r, c]:.0f} (mediaan {med[('nieuw', j)][r, c]:.0f}), "
          f"NDB2 {js[('ndb2', j)][r, c]:.0f} (mediaan {med[('ndb2', j)][r, c]:.0f}) mm")


def max_cel(jaar: int, uur: str, bron_pad: str):
    """Plek en waarde van het maximum in een uur uit een dagbestand (NetCDF, tijd = einde van het uur)."""
    t = datetime.strptime(uur, "%Y-%m-%d %H:%M")
    dag = (t - timedelta(minutes=1)).strftime("%Y%m%d")
    with netCDF4.Dataset(bron_pad.format(jaar=jaar, dag=dag)) as ds:
        p = ds["Precipitation"]; p.set_auto_mask(False)
        tijden = [datetime.utcfromtimestamp(int(s)).strftime("%Y-%m-%d %H:%M") for s in ds["time"][:]]
        a = p[tijden.index(uur)].astype(float)
    a[a < 0] = np.nan
    r, c = np.unravel_index(np.nanargmax(a), a.shape)
    buur = a[max(r - 2, 0):r + 3, max(c - 2, 0):c + 3]
    return a[r, c] / 100, X0 + 1000 * c, Y0 + 1000 * r, np.nanmedian(buur) / 100, int(np.sum(a / 100 > 20))


print("  plek van het maximum in nieuw (mm, RD linksonder, mediaan 5x5 om de cel, cellen > 20 mm):")
for j, t in ((2018, "2018-09-11 10:00"), (2017, "2017-08-08 05:00"), (2018, "2018-08-07 05:00"), (2014, "2014-07-19 08:00")):
    v, x, y, m5, n20 = max_cel(j, t, "Y:/PR/5635_10/output/work/kriging_gabella/{jaar}/output/{jaar}/NDB2_{dag}.nc")
    print(f"     {t}: max {v:.1f} mm bij RD {x}, {y}; mediaan 5x5 {m5:.1f} mm; {n20} cellen > 20 mm")

print("=" * 100)
print("Punt 1. Resterende clutter: cellen met jaarsom >= 2x de lokale mediaan (ring 2-8 km), binnen het NL-masker en daarbuiten")
rijen = []
for j in JAREN:
    for b in ("nieuw", "ndb2"):
        a, m = js[(b, j)], med[(b, j)]
        vlag = (a >= 2 * m) & ~np.isnan(a)
        n_nl, n_buiten = int((vlag & NL).sum()), int((vlag & ~NL).sum())
        over = np.nansum(np.where(vlag & NL, a - m, 0))
        top = np.nanmax(np.where(vlag, a, np.nan)) if vlag.any() else np.nan
        rijen.append((j, b, n_nl, n_buiten, over / NL.sum(), top))
        print(f"  {j} {b:5s}: in NL {n_nl:4d} cellen, buiten NL {n_buiten:4d}; overschot binnen NL {over / NL.sum():5.2f} mm "
              f"op het landelijk gemiddelde; hoogste jaarsom {top:6.0f} mm")
with open(HIER / "clutter_kandidaten.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["jaar", "bron", "rdx_linksonder", "rdy_linksonder", "binnen_NL", "jaarsom_mm", "lokale_mediaan_mm", "factor"])
    for j in (2017, 2018):
        for b in ("nieuw", "ndb2"):
            a, m = js[(b, j)], med[(b, j)]
            for r, c in zip(*np.where((a >= 2 * m) & ~np.isnan(a))):
                w.writerow([j, b, X0 + 1000 * c, Y0 + 1000 * r, bool(NL[r, c]), round(a[r, c]), round(m[r, c]), round(a[r, c] / m[r, c], 2)])
print("  top 8 cellen nieuw 2017 en 2018 (RD linksonder, jaarsom, mediaan, factor; NDB2 in dezelfde cel):")
for j in (2017, 2018):
    a, m, o = js[("nieuw", j)], med[("nieuw", j)], js[("ndb2", j)]
    f = np.where(~np.isnan(a) & (m > 0), a / m, 0)
    for k in np.argsort(f, axis=None)[::-1][:8]:
        r, c = np.unravel_index(k, f.shape)
        print(f"     {j}: RD {X0 + 1000 * c}, {Y0 + 1000 * r}  {a[r, c]:6.0f} / {m[r, c]:4.0f} = {f[r, c]:.1f}x  "
              f"(NDB2 {o[r, c]:6.0f}){'' if NL[r, c] else '  buiten NL'}")

# figuur: factor jaarsom / lokale mediaan, nieuw en NDB2, 2017 en 2018
fig, ax = plt.subplots(2, 2, figsize=(11, 12))
for k, j in enumerate((2017, 2018)):
    for l, b in enumerate(("nieuw", "ndb2")):
        a, m = js[(b, j)], med[(b, j)]
        f = np.where(np.isnan(a), np.nan, a / m)
        im = ax[k, l].imshow(f, origin="lower", vmin=0.5, vmax=2.5, cmap="RdYlBu_r",
                             extent=(X0 / 1000, X0 / 1000 + 282, Y0 / 1000, Y0 / 1000 + 345))
        ax[k, l].contour(np.arange(282) + X0 / 1000 + 0.5, np.arange(345) + Y0 / 1000 + 0.5, NL.astype(float), [0.5], colors="k", linewidths=0.4)
        ax[k, l].set_title(f"{b} {j}: jaarsom / lokale mediaan (2-8 km)", fontsize=9)
        ax[k, l].set_xlabel("RD x (km)", fontsize=8); ax[k, l].set_ylabel("RD y (km)", fontsize=8)
fig.colorbar(im, ax=ax, shrink=0.6, label="factor")
fig.savefig(HIER / "clutter_factor_2017_2018.png", dpi=110)
print("  figuur: clutter_factor_2017_2018.png; lijst: clutter_kandidaten.csv")
