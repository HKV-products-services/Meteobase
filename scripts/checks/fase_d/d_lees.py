"""Fase D (2026-11-13): maandsommen per cel en uurreeksen op toetspunten, per bron en jaar. Alleen lezen.

Bronnen:
  nieuw  : herberekening met Gabella, NetCDF op Y:\\PR\\5635_10\\output\\work\\kriging_gabella\\<jaar>\\output\\<jaar>\\
  ndb2   : productie, zip <PATH_TO_DATA>\\<jaar>.zip
  basis  : basislijn 2014 (ongefilterd, oude neerschaling), output/work/kriging/2014/output/2014/

Uitvoer in de map van dit script:
  maandsom_<bron>_<jaar>.npy : float32 (12, 345, 282), mm per maand; NaN waar de kaart geen waarde heeft
  uur_<bron>_<jaar>.csv      : mm per uur op de toetspunten (tijd = einde van het uur, UTC, zoals in de NetCDF)

Gebruik: python d_lees.py <bron> <jaar> [<jaar> ...]
"""
import csv
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import netCDF4
import numpy as np

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# UIT = Path(__file__).resolve().parent
UIT = Path(__file__).resolve().parents[3] / "output/work/validatie/D"
REPO = UIT.parents[3]
X0, Y0 = 10725, 291793  # linkeronderhoek van cel [0, 0] (x[0], y[0] in de NetCDF)

# toetspunten: naam -> RD (linkeronderhoek van de cel, zoals de R-scripts die printen)
PUNTEN = {
    "cabauw_6348": (122725, 441793),
    "ijsselstein": (133725, 447793),
    "ijsselstein_buur": (134725, 448793),
    "petten_piek_ndb2": (104725, 529793),
    "petten_station16": (105725, 530793),
    "debilt_6260": (140725, 456793),
    "eems": (244725, 610793),
    "zeeland_2017": (58725, 443793),
    "zeeland_2018": (57725, 444793),
    "zw_93725": (93725, 435793),
}


def cel_bij(lat: float, lon: float) -> tuple[int, int]:
    """RD-linkeronderhoek van de cel die het dichtst bij (lat, lon) ligt, uit cells_hires_RD_all.dat."""
    pad = REPO / "output/work/kriging_gabella/2014/cells_hires_RD_all.dat"
    a = np.genfromtxt(pad, names=True, usecols=(4, 5, 6, 7))
    k = np.argmin((a["lat"] - lat) ** 2 + ((a["lon"] - lon) * np.cos(np.radians(lat))) ** 2)
    return int(a["rdx"][k]), int(a["rdy"][k])


PUNTEN["schier_cluttercel"] = cel_bij(53.59, 6.32)  # stap-3-uitschieter 2016-06-23
PUNTEN["oost_20170719"] = cel_bij(53.03, 7.25)  # stap-3-uitschieter 2017-07-19


def dagbestanden(bron: str, jaar: int):
    """Levert (naam, Dataset) per dag, gesorteerd."""
    if bron == "nieuw":
        map_ = Path(f"Y:/PR/5635_10/output/work/kriging_gabella/{jaar}/output/{jaar}")
        for p in sorted(map_.glob(f"NDB2_{jaar}*.nc")):
            with netCDF4.Dataset(p) as ds:
                yield p.name, ds
    elif bron == "basis":
        map_ = REPO / f"output/work/kriging/{jaar}/output/{jaar}"
        for p in sorted(map_.glob(f"NDB2_{jaar}*.nc")):
            with netCDF4.Dataset(p) as ds:
                yield p.name, ds
    elif bron == "ndb2":
        with zipfile.ZipFile(f"<PATH_TO_DATA>/{jaar}.zip") as z:
            for n in sorted(n for n in z.namelist() if n.endswith(".nc")):
                with netCDF4.Dataset("mem", memory=z.read(n)) as ds:
                    yield n, ds
    else:
        raise ValueError(f"onbekende bron: {bron}")


def verwerk(bron: str, jaar: int) -> None:
    som = np.zeros((12, 345, 282), dtype=np.float64)
    geldig = np.zeros((345, 282), dtype=bool)
    idx = {k: ((y - Y0) // 1000, (x - X0) // 1000) for k, (x, y) in PUNTEN.items()}
    rijen = []
    n = 0
    for naam, ds in dagbestanden(bron, jaar):
        if n == 0:
            assert ds["x"][0] == X0 and ds["y"][0] == Y0, "ander rooster dan verwacht"
        p = ds["Precipitation"]
        p.set_auto_mask(False)
        v = p[:].astype(np.float64)  # 0,01 mm; -999 = geen waarde
        ok = v >= 0
        geldig |= ok.any(axis=0)
        mm = np.where(ok, v / 100.0, 0.0)
        maand = int(naam[9:11])
        som[maand - 1] += mm.sum(axis=0)
        for t, s in enumerate(ds["time"][:]):
            tijd = datetime.fromtimestamp(int(s), tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
            rijen.append([tijd] + [round(float(mm[t, j, i]), 2) if ok[t, j, i] else "" for (j, i) in idx.values()])
        n += 1
    som[:, ~geldig] = np.nan
    np.save(UIT / f"maandsom_{bron}_{jaar}.npy", som.astype(np.float32))
    with open(UIT / f"uur_{bron}_{jaar}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tijd"] + list(PUNTEN))
        w.writerows(rijen)
    print(f"{bron} {jaar}: {n} dagen, {len(rijen)} uren, cellen met waarde {int(geldig.sum())}", flush=True)


if __name__ == "__main__":
    bron = sys.argv[1]
    for j in sys.argv[2:]:
        verwerk(bron, int(j))
    if bron == "nieuw":
        with open(UIT / "punten.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["punt", "rdx_linksonder", "rdy_linksonder"])
            w.writerows([[k, x, y] for k, (x, y) in PUNTEN.items()])
