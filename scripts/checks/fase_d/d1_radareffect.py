"""Fase D1 (2026-11-13): zuiver radareffect van het Gabella-filter, los van de neerschaling.

Bronnen (alleen lezen):
- radar_gabella/<jaar>/controle_gabella/per_cel.csv: jaarsom radar per cel, ongefilterd en gefilterd (uitvoer van
  controle_gabella.R, cel g26 van Meteobase_generatie). Dit is het zuivere radareffect (voor kriging).
- maandsom_nieuw_2014.npy en maandsom_basis_2014.npy (d_lees.py): kaart nieuw (Gabella, nieuwe neerschaling) en
  basislijn kriging/2014 (ongefilterd, oude neerschaling, NL-masker aan).
Het kaartverschil basislijn - nieuw bevat radarfilter + neerschaling (+ masker). Door het per cel naast het
radarverschil te leggen, splitsen we het in een radardeel en een rest.
Schrijft tekst naar stdout en d1_radareffect_2014.png, d1_radar_per_jaar.csv naar deze map."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# HIER = Path(__file__).resolve().parent
HIER = Path(__file__).resolve().parents[3] / "output/work/validatie/D"
WORK = HIER.parents[1]
X0, Y0, NY, NX = 10725, 291793, 345, 282
JAREN = range(2013, 2019)


def radar_grid(jaar: int) -> tuple[np.ndarray, np.ndarray]:
    """Jaarsom radar (mm) per cel als 345x282-raster: (ongefilterd, gefilterd); NaN buiten de radarcellen."""
    org = np.full((NY, NX), np.nan)
    fil = np.full((NY, NX), np.nan)
    with open(WORK / f"radar_gabella/{jaar}/controle_gabella/per_cel.csv", newline="") as f:
        for r in csv.DictReader(f):
            i, j = (int(r["rdy"]) - Y0) // 1000, (int(r["rdx"]) - X0) // 1000
            if 0 <= i < NY and 0 <= j < NX:
                org[i, j] = float(r["origineel_mm"])
                fil[i, j] = float(r["gefilterd_mm"])
    return org, fil


def rd(i: int, j: int) -> str:
    return f"{X0 + 1000 * j} / {Y0 + 1000 * i}"


# --- 1. Radareffect per jaar (alle cellen met radar) ---
print("1. Zuiver radareffect Gabella per jaar (jaarsom radar, alle radarcellen)")
print("jaar | cellen | gem. ongef. | gem. gef. | weg % | cellen dR>20 | >100 | >300 mm | max dR (RD)")
rij_csv = []
for jaar in JAREN:
    o, g = radar_grid(jaar)
    d = o - g
    ok = ~np.isnan(d)
    imax = np.unravel_index(np.nanargmax(d), d.shape)
    print(f"{jaar} | {ok.sum()} | {np.nanmean(o):7.1f} | {np.nanmean(g):7.1f} | "
          f"{100 * np.nansum(d) / np.nansum(o):4.2f} | {(d > 20).sum():5d} | {(d > 100).sum():4d} | "
          f"{(d > 300).sum():4d} | {d[imax]:6.0f} ({rd(*imax)}) | negatief (gef. > ongef.): {(d < -1).sum()}")
    rij_csv.append([jaar, ok.sum(), round(np.nanmean(o), 2), round(np.nanmean(g), 2),
                    round(100 * np.nansum(d) / np.nansum(o), 3), (d > 20).sum(), (d > 100).sum(), (d > 300).sum(),
                    round(d[imax], 1), rd(*imax)])
with open(HIER / "d1_radar_per_jaar.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["jaar", "cellen", "gem_ongef_mm", "gem_gef_mm", "weg_pct", "n_dR_gt20", "n_dR_gt100", "n_dR_gt300",
                "max_dR_mm", "max_rd"])
    w.writerows(rij_csv)

# --- 2. 2014: kaartverschil splitsen ---
o, g = radar_grid(2014)
dR = o - g                                    # radar: wat het filter weghaalt
N = np.load(HIER / "maandsom_nieuw_2014.npy").astype(np.float64).sum(axis=0)
B = np.load(HIER / "maandsom_basis_2014.npy").astype(np.float64).sum(axis=0)
NL = ~np.isnan(B) & ~np.isnan(dR)             # NL-masker van de basislijn en radar aanwezig
dK = np.where(NL, B - N, np.nan)              # kaart: basislijn - nieuw

print("\n2. Kaart 2014 binnen het NL-masker (cellen:", NL.sum(), ")")
print(f"   landelijk: basislijn {np.nanmean(np.where(NL, B, np.nan)):.1f} mm, nieuw {np.nanmean(np.where(NL, N, np.nan)):.1f}"
      f" mm, verschil {np.nanmean(dK):+.2f} mm; radarfilter haalt hier gemiddeld {np.nanmean(np.where(NL, dR, np.nan)):.2f}"
      " mm uit de radar")
klassen = [("filter vrijwel niets (dR < 2 mm)", dR < 2), ("2-20 mm", (dR >= 2) & (dR < 20)),
           ("20-100 mm", (dR >= 20) & (dR < 100)), ("100-300 mm", (dR >= 100) & (dR < 300)), (">= 300 mm", dR >= 300)]
print("   klasse dR | cellen | gem. dR | gem. dK | mediaan dK | p5 / p95 dK | dK/dR (som) | aandeel in landelijk verschil")
tot = np.nansum(dK)
for naam, m in klassen:
    m = m & NL
    if m.sum() == 0:
        continue
    print(f"   {naam:32s} | {m.sum():6d} | {dR[m].mean():7.1f} | {dK[m].mean():+7.1f} | {np.median(dK[m]):+6.1f} | "
          f"{np.percentile(dK[m], 5):+6.1f} / {np.percentile(dK[m], 95):+6.1f} | "
          f"{dK[m].sum() / dR[m].sum() if dR[m].sum() > 0 else float('nan'):5.2f} | {100 * dK[m].sum() / tot:6.1f} %")

# lineaire fit dK = a + b*dR over cellen met dR >= 20 mm: b = deel van de radarverlaging dat in de kaart terechtkomt
m = NL & (dR >= 20)
b, a = np.polyfit(dR[m], dK[m], 1)
r = np.corrcoef(dR[m], dK[m])[0, 1]
print(f"\n   fit cellen dR >= 20 mm: dK = {a:+.1f} + {b:.2f} * dR (r = {r:.2f}, n = {m.sum()})")
r_all = np.corrcoef(dR[NL], dK[NL])[0, 1]
print(f"   correlatie dK met dR over alle NL-cellen: r = {r_all:.2f}")

# rest = dK zonder radardeel; radardeel geschat als b*dR in cellen met dR >= 2, anders 0
radardeel = np.where(NL & (dR >= 2), b * dR, 0.0)
rest = dK - radardeel
print(f"   landelijk: radardeel {np.nansum(np.where(NL, radardeel, np.nan)) / NL.sum():+.2f} mm, rest (neerschaling e.d.)"
      f" {np.nanmean(rest):+.2f} mm; rest per cel p1/p99 {np.nanpercentile(rest, 1):+.1f} / "
      f"{np.nanpercentile(rest, 99):+.1f} mm, |rest| > 20 mm in {(np.abs(rest) > 20).sum()} cellen")

print("\n   grootste radarverlagingen 2014 en wat er in de kaart van overblijft:")
print("   RD | radar ongef. -> gef. | kaart basislijn -> nieuw")
for k in np.argsort(np.where(NL, dR, -np.inf), axis=None)[::-1][:12]:
    i, j = np.unravel_index(k, dR.shape)
    print(f"   {rd(i, j)} | {o[i, j]:6.0f} -> {g[i, j]:5.0f} | {B[i, j]:6.0f} -> {N[i, j]:5.0f}")
print("\n   grootste rest |dK - radardeel| (niet door het filter verklaard):")
for k in np.argsort(np.where(NL, np.abs(rest), -np.inf), axis=None)[::-1][:12]:
    i, j = np.unravel_index(k, dR.shape)
    print(f"   {rd(i, j)} | dR {dR[i, j]:6.1f} | basislijn {B[i, j]:6.0f} nieuw {N[i, j]:6.0f} | rest {rest[i, j]:+6.1f}")

# maandelijks: landelijk kaartverschil per maand
Bm = np.load(HIER / "maandsom_basis_2014.npy").astype(np.float64)
Nm = np.load(HIER / "maandsom_nieuw_2014.npy").astype(np.float64)
print("\n   per maand landelijk (NL): basislijn - nieuw, mm: " +
      " ".join(f"{(Bm[k][NL] - Nm[k][NL]).mean():+.2f}" for k in range(12)))

# --- figuur ---
ext = [X0 / 1000, (X0 + NX * 1000) / 1000, Y0 / 1000, (Y0 + NY * 1000) / 1000]
fig, ax = plt.subplots(1, 3, figsize=(16, 6.5), constrained_layout=True)
for a_, veld, titel, vmax in [
        (ax[0], np.where(NL, dR, np.nan), "Radar: ongefilterd - Gabella (mm/jaar)", 100),
        (ax[1], dK, "Kaart: basislijn - nieuw (mm/jaar)", 100),
        (ax[2], rest, f"Rest: kaartverschil - {b:.2f} x radarverschil (mm/jaar)", 50)]:
    im = a_.imshow(veld, origin="lower", extent=ext, cmap="RdBu_r", vmin=-vmax, vmax=vmax)
    a_.set_title(titel, fontsize=10)
    a_.set_xlabel("RD x (km)")
    fig.colorbar(im, ax=a_, shrink=0.8)
ax[0].set_ylabel("RD y (km)")
fig.suptitle("D1 2014: radareffect Gabella tegen kaartverschil (binnen NL-masker)")
fig.savefig(HIER / "d1_radareffect_2014.png", dpi=110)
print("\nfiguur: d1_radareffect_2014.png")
