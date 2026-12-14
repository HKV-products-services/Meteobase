"""Begrens de spaakfactoren tot het tekort dat de Gabella-radar van dat jaar laat zien.

Achtergrond: de spaakfactoren uit productie zijn
waarschijnlijk afgeleid uit radar mét clutter. Na het Gabella-filter tillen vooral de grote factoren (> 1,2) cellen ver
boven hun omgeving (IJsselstein, Lopik/Cabauw, Eems: tot +1 500 mm per jaar).

Regel, per jaar en per cel met factor f > 1 (kolom 10 'Sur/Azi'; alleen die past Corrections() toe, corrections.R
r.96-104):
  r       = jaarsom Gabella-radar in de cel / mediaan van de cellen in een ring van 3-6 km (zoals d_spaak_toets.py)
  f_nieuw = f               als r * f <= drempel (standaard 1,2)
          = max(1; 1/r)     als r * f >  drempel
Alleen een duidelijke overcorrectie wordt weggenomen, en dan helemaal: de cel komt uit op het niveau van de ring (of
houdt de radar als die al boven de ring ligt). Een gewone cel ligt tot ~1,10-1,15x zijn ring,
dus r * f > 1,2 is een artefact; alle cellen waar de kaart >= 1,2x de ring lag, vallen in die klasse (d_spaak_toets).
De strikte regel uit de notitie (f_nieuw = min(f; max(1; 1/r)), = drempel 1) zou ook ~3 400 kleine factoren per jaar
binnen de ruis afzwakken (landelijk ~2-3 mm); besluit 2026-11-16: drempel 1,2. De factor wordt nooit groter en nooit
kleiner dan 1. Zonder bruikbare r (geen radar in de cel, ring leeg, radar of mediaan 0) blijft f staan.

Invoer (alleen lezen):
  - factoren in de oriëntatie van Corrections() (na Roteer()):
      2013-2016: spaken/factoren/spokestats_<jaar>_hires_v5.dat
      2017:      output/work/factoren/spokestats_2017_hires_v5_herwijnen.dat (heel jaar Herwijnen, advies 2)
      2018:      output/work/factoren/spokestats_2018_hires_v5.dat (beide omgerekend, #140)
  - jaarsom Gabella-radar per cel: output/work/radar_gabella/<jaar>/controle_gabella/per_cel.csv (kolom gefilterd_mm,
    gemaakt door controle_gabella.R, cel g26 van Meteobase_generatie.ipynb)
  - locaties/cells_hires_RD_all.dat (row, col -> RD)
Ligging: factor (Row, Col) = cel (row = 805 - Col, col = Row) van cells_hires_RD_all.dat, zoals Roteer() (r.72).

Uitvoer in output/work/factoren/begrensd/:
  - spokestats_<jaar>_hires_v5.dat: zelfde tekst byte voor byte, alleen kolom 10 van de begrensde regels is anders
    (SurMed en AziMed blijven staan; Sur/Azi is daar dus niet meer AziMed/SurMed);
  - begrenzing_<jaar>.csv: per regel met f > 1 de oude factor, radar, ring, r, nieuwe factor en de reden.
De kriging leest deze bestanden via spaakfactoren() in cel g40 en Spaakbestand in scripts/hulpmiddelen/draai_kriging.ps1.

Gebruik (vanuit elke map):
  python scripts/preprocessing_corrections/begrens_spaakfactoren.py [--jaren 2013,2014] [--drempel 1.2]
"""
import argparse
import csv
import math
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
WERK = REPO / "output" / "work"
UITMAP = WERK / "factoren" / "begrensd"
NRIJ = 804                       # rijen van het radarraster vóór Roteer(): row = NRIJ + 1 - Col
KOLOM_F = 9                      # kolom 10 'Sur/Azi' (0-gebaseerd)
RING_MIN, RING_MAX = 3, 6        # km


def factorbron(jaar: int) -> Path:
    """Factorbestand in de oriëntatie van Corrections(); 2017 het hele jaar Herwijnen (advies 2)."""
    if jaar == 2017:
        return WERK / "factoren" / "spokestats_2017_hires_v5_herwijnen.dat"
    if jaar == 2018:
        return WERK / "factoren" / "spokestats_2018_hires_v5.dat"
    return REPO / "spaken" / "factoren" / f"spokestats_{jaar}_hires_v5.dat"


def lees_cellen() -> dict[tuple[int, int], tuple[int, int]]:
    """(row, col) -> (rdx, rdy) uit cells_hires_RD_all.dat."""
    cellen = {}
    with open(REPO / "locaties" / "cells_hires_RD_all.dat") as f:
        kop = f.readline().split()
        i_row, i_col, i_x, i_y = (kop.index(k) for k in ("row", "col", "rdx", "rdy"))
        for regel in f:
            d = regel.split()
            cellen[(int(d[i_row]), int(d[i_col]))] = (int(d[i_x]), int(d[i_y]))
    return cellen


class Radarraster:
    """Jaarsom Gabella-radar op een 1 km-raster in RD, met de ringmediaan per cel."""

    def __init__(self, pad: Path) -> None:
        xs, ys, mm = [], [], []
        with open(pad, newline="") as f:
            for r in csv.DictReader(f):
                xs.append(int(r["rdx"]))
                ys.append(int(r["rdy"]))
                mm.append(float(r["gefilterd_mm"]))
        x, y = np.array(xs), np.array(ys)
        if np.any((x - x.min()) % 1000) or np.any((y - y.min()) % 1000):
            raise ValueError(f"{pad}: cellen liggen niet op een raster van 1 km")
        self.x0, self.y0 = x.min(), y.min()
        self.g = np.full(((y.max() - self.y0) // 1000 + 1, (x.max() - self.x0) // 1000 + 1), np.nan)
        self.g[(y - self.y0) // 1000, (x - self.x0) // 1000] = mm
        self.n = len(mm)
        yy, xx = np.mgrid[-RING_MAX:RING_MAX + 1, -RING_MAX:RING_MAX + 1]
        afstand = np.hypot(yy, xx)
        self.ring = (afstand >= RING_MIN) & (afstand <= RING_MAX)

    def cel_en_ring(self, rdx: int, rdy: int) -> tuple[float, float]:
        """Radar in de cel en mediaan van de ring (NaN als de cel buiten het raster valt of de ring leeg is)."""
        i, j = (rdy - self.y0) // 1000, (rdx - self.x0) // 1000
        ni, nj = self.g.shape
        if not (0 <= i < ni and 0 <= j < nj):
            return math.nan, math.nan
        k = RING_MAX
        venster = np.full((2 * k + 1, 2 * k + 1), np.nan)   # aan de rand van het raster: alleen het deel dat er is
        i0, i1, j0, j1 = max(i - k, 0), min(i + k + 1, ni), max(j - k, 0), min(j + k + 1, nj)
        venster[i0 - (i - k):i1 - (i - k), j0 - (j - k):j1 - (j - k)] = self.g[i0:i1, j0:j1]
        ring = venster[self.ring]
        ring = ring[~np.isnan(ring)]
        return float(self.g[i, j]), (float(np.median(ring)) if ring.size else math.nan)


def begrens(f: float, radar: float, ring: float, drempel: float) -> tuple[float, float, str]:
    """Nieuwe factor, r en de reden."""
    if math.isnan(radar):
        return f, math.nan, "geen radar in de cel"
    if math.isnan(ring) or ring <= 0 or radar <= 0:
        return f, math.nan, "ring leeg of radar/mediaan 0"
    r = radar / ring
    if r * f <= drempel:
        return f, r, "ongewijzigd"
    nieuw = max(1.0, 1.0 / r)              # < f, want r * f > drempel >= 1
    return nieuw, r, "naar 1" if nieuw == 1.0 else "begrensd"


def verwerk(jaar: int, cellen: dict[tuple[int, int], tuple[int, int]], drempel: float) -> None:
    bron = factorbron(jaar)
    radar = Radarraster(WERK / "radar_gabella" / str(jaar) / "controle_gabella" / "per_cel.csv")
    regels = bron.read_bytes().decode("ascii").splitlines(keepends=True)
    kop = regels[0].rstrip("\r\n").split(",")
    if kop[KOLOM_F] != "Sur/Azi":
        raise ValueError(f"{bron.name}: kolom 10 heet {kop[KOLOM_F]!r}, verwacht 'Sur/Azi'")
    i_row, i_col = kop.index("Row"), kop.index("Col")

    uit, log = [regels[0]], []
    for regel in regels[1:]:
        tekst = regel.rstrip("\r\n")
        v = tekst.split(",")
        try:
            f = float(v[KOLOM_F])
        except (ValueError, IndexError):
            uit.append(regel)               # lege regel of NA: Corrections() slaat die over
            continue
        if not f > 1:
            uit.append(regel)
            continue
        row, col = NRIJ + 1 - int(v[i_col]), int(v[i_row])
        rd = cellen.get((row, col))
        if rd is None:
            nieuw, r, reden, cel, ring = f, math.nan, "cel niet in cells_hires_RD_all", math.nan, math.nan
        else:
            cel, ring = radar.cel_en_ring(*rd)
            nieuw, r, reden = begrens(f, cel, ring, drempel)
        if nieuw != f:
            v[KOLOM_F] = f"{nieuw:.15g}"
            regel = ",".join(v) + regel[len(tekst):]
        uit.append(regel)
        log.append([v[i_row], v[i_col], *(rd if rd else ("", "")), f"{f:.6f}", f"{cel:.2f}", f"{ring:.2f}",
                    f"{r:.4f}", f"{nieuw:.6f}", reden])

    # toetsen: zelfde aantal regels; alleen kolom 10 anders; nooit groter, nooit onder 1
    assert len(uit) == len(regels), (bron.name, len(uit), len(regels))
    for oud, nw in zip(regels, uit):
        if oud != nw:
            a, b = oud.rstrip("\r\n").split(","), nw.rstrip("\r\n").split(",")
            assert a[:KOLOM_F] + a[KOLOM_F + 1:] == b[:KOLOM_F] + b[KOLOM_F + 1:], (bron.name, oud)
            assert 1.0 <= float(b[KOLOM_F]) < float(a[KOLOM_F]), (bron.name, oud, nw)

    UITMAP.mkdir(parents=True, exist_ok=True)
    doel = UITMAP / f"spokestats_{jaar}_hires_v5.dat"
    if doel.resolve() == bron.resolve():
        raise ValueError("uitvoer zou de invoer overschrijven")
    doel.write_bytes("".join(uit).encode("ascii"))
    with open(UITMAP / f"begrenzing_{jaar}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Row", "Col", "rdx", "rdy", "f_oud", "radar_mm", "ring_mm", "r", "f_nieuw", "reden"])
        w.writerows(log)

    # samenvatting
    f_oud = np.array([float(x[4]) for x in log])
    f_nw = np.array([float(x[8]) for x in log])
    reden = np.array([x[9] for x in log])
    groot = f_oud > 1.2
    print(f"{jaar}: {bron.relative_to(REPO).as_posix()} -> {doel.relative_to(REPO).as_posix()} "
          f"(radar: {radar.n} cellen, drempel r*f > {drempel})")
    print(f"  regels f > 1: {len(log)}; ongewijzigd {np.sum(reden == 'ongewijzigd')}, begrensd "
          f"{np.sum(reden == 'begrensd')}, naar 1 {np.sum(reden == 'naar 1')}, zonder toets "
          f"{np.sum(~np.isin(reden, ['ongewijzigd', 'begrensd', 'naar 1']))}")
    print(f"  gemiddelde f: {f_oud.mean():.4f} -> {f_nw.mean():.4f}; max {f_oud.max():.3f} -> {f_nw.max():.3f}; "
          f"f > 1,2: {groot.sum()} -> {(f_nw > 1.2).sum()}")


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--jaren", default="2013,2014,2015,2016,2017,2018", help="komma-gescheiden, binnen 2013-2018")
    a.add_argument("--drempel", type=float, default=1.2, help="ingrijpen als r*f groter is (>= 1; 1 = strikte regel)")
    arg = a.parse_args()
    jaren = [int(j) for j in arg.jaren.split(",")]
    if not all(2013 <= j <= 2018 for j in jaren):
        raise SystemExit("jaren moeten binnen 2013-2018 liggen")
    if arg.drempel < 1:
        raise SystemExit("drempel moet >= 1 zijn")
    cellen = lees_cellen()
    for jaar in jaren:
        verwerk(jaar, cellen, arg.drempel)


if __name__ == "__main__":
    main()
