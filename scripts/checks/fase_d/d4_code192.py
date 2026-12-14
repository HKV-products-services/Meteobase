"""D4, vraag 11 (#133), 2026-11-13: hoeveel neerslag komt in nieuw via uren met statuscode 192 (alle stations
droog, radar nat: de radar gaat zonder stationscorrectie de kaart in), en zijn dat echte buien of losse plekken?

Bronnen (alleen lezen):
- H1_<jaar>_gabella/jaar_vs_ndb2/per_uur.csv (vergelijk_ndb2_jaar.R): per uur landelijk gemiddelde en maximum,
  nieuw en NDB2, plus de statuscode van nieuw uit de sessielogs. 2014 ook jaar_vs_basislijn (ongefilterd).
- voor de grootste uren de dagbestanden uit de lokale 7z (kriging_gabella/<jaar>/output/<jaar>/*.7z).
Tekst naar stdout."""
import csv
import subprocess
from pathlib import Path

import netCDF4
import numpy as np

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# HIER = Path(__file__).resolve().parent
HIER = Path(__file__).resolve().parents[3] / "output/work/validatie/D"
VAL = HIER.parent
WORK = VAL.parent
ZIP7 = "C:/Program Files/7-Zip/7z.exe"


def lees(pad: Path) -> list[dict]:
    with open(pad, newline="") as f:
        return [{k: (v if k in ("uur", "code") else float(v) if v not in ("NA", "") else np.nan) for k, v in r.items()}
                for r in csv.DictReader(f)]


def dag_uit_7z(jaar: int, dag: str) -> np.ndarray:
    """Precipitation (24, y, x) in mm voor dag 'YYYYMMDD' (NetCDF-laag t = uur dat eindigt om t+1 UTC)."""
    arch = next((WORK / f"kriging_gabella/{jaar}/output/{jaar}").glob("*.7z"))
    data = subprocess.run([ZIP7, "e", "-so", "-r", str(arch), f"NDB2_{dag}.nc"], capture_output=True, check=True).stdout
    with netCDF4.Dataset("mem", memory=data) as ds:
        return ds["Precipitation"][:].astype(np.float64).filled(np.nan) / 100


print("1. Per jaar: uren met code 192 in nieuw")
print("jaar | uren 192 | som gem. nieuw (mm) | aandeel jaarsom | idem NDB2 in die uren | uren max>10 mm nieuw / NDB2 | "
      "uren max>20 mm nieuw / NDB2 | grootste max nieuw / NDB2")
top_alle = []
for jaar in range(2013, 2019):
    pu = lees(VAL / f"H1_{jaar}_gabella/jaar_vs_ndb2/per_uur.csv")
    tot_n = np.nansum([r["gem_n"] for r in pu])
    tot_o = np.nansum([r["gem_o"] for r in pu])
    g = [r for r in pu if r["code"] == "192"]
    sn, so = np.nansum([r["gem_n"] for r in g]), np.nansum([r["gem_o"] for r in g])
    mn, mo = np.array([r["max_n"] for r in g]), np.array([r["max_o"] for r in g])
    print(f"{jaar} | {len(g)} | {sn:5.2f} | {100 * sn / tot_n:4.2f} % | {so:5.2f} ({100 * so / tot_o:4.2f} %) | "
          f"{np.sum(mn > 10)} / {np.sum(mo > 10)} | {np.sum(mn > 20)} / {np.sum(mo > 20)} | "
          f"{np.nanmax(mn):.1f} / {np.nanmax(mo):.1f}")
    for r in sorted(g, key=lambda r: -r["max_n"])[:4]:
        top_alle.append((jaar, r))

pb = lees(VAL / "H1_2014_gabella/jaar_vs_basislijn/per_uur.csv")
gb = [r for r in pb if r["code"] == "192"]
print(f"2014 tegen de basislijn (ongefilterd, oude neerschaling), dezelfde {len(gb)} uren: som gem. nieuw "
      f"{np.nansum([r['gem_n'] for r in gb]):.2f} / basislijn {np.nansum([r['gem_o'] for r in gb]):.2f} mm; uren max>20 mm "
      f"{sum(r['max_n'] > 20 for r in gb)} / {sum(r['max_o'] > 20 for r in gb)}")

print("\n2. Grootste uren met code 192 (4 per jaar): is het een bui of een losse plek?")
print("uur (eind, UTC) | max nieuw / NDB2 | landelijk gem. | cellen > 1 mm | mediaan 5x5 om de max | mediaan 21x21")
for jaar, r in top_alle:
    t = r["uur"]                                    # 'YYYY-MM-DD HH:00', einde van het uur
    dag, uur = t[:10].replace("-", ""), int(t[11:13])
    if uur == 0:                                    # 00:00 is de laatste laag van de vorige dag
        from datetime import date, timedelta
        d = date(int(dag[:4]), int(dag[4:6]), int(dag[6:])) - timedelta(days=1)
        dag, laag = d.strftime("%Y%m%d"), 23
    else:
        laag = uur - 1
    p = dag_uit_7z(jaar, dag)[laag]
    i, j = np.unravel_index(np.nanargmax(p), p.shape)
    m5 = np.nanmedian(p[max(i - 2, 0):i + 3, max(j - 2, 0):j + 3])
    m21 = np.nanmedian(p[max(i - 10, 0):i + 11, max(j - 10, 0):j + 11])
    print(f"{t} | {r['max_n']:5.1f} / {r['max_o']:5.1f} | {r['gem_n']:.3f} | {np.sum(p > 1):5d} | {m5:5.1f} | {m21:5.2f}"
          f" | RD {10725 + 1000 * j}/{291793 + 1000 * i}")
