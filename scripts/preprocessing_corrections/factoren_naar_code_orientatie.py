"""Reken spaakfactoren (spokestats) om van de oriëntatie 804 x 748 (noord boven) naar de oriëntatie van Corrections().

Achtergrond: in de levering `spaken/factoren/` staan `spokestats_2013..2016` en
`_2017_bilt` in de oriëntatie die `functions/corrections.R` verwacht (de matrix na `Roteer()`, 748 x 804: Row = kolom
van het 804 x 748-raster, Col = 805 - rij). `spokestats_2017_hires_v5_herwijnen.dat` en `spokestats_2018_hires_v5.dat`
staan in de oriëntatie 804 x 748 met noord boven (Row = rij, Col = kolom). Zonder omrekening past `Corrections()` ze
op de verkeerde cellen toe.

Omrekening: Row_code = Col_noord, Col_code = 805 - Row_noord. Alleen de kolommen Row en Col veranderen; alle andere
tekst blijft byte voor byte gelijk. De invoer wordt alleen gelezen; de uitvoer gaat naar <uitmap> met dezelfde naam.

Toetsen (stopt met een fout als 1 of 2 niet klopt):
  1. vóór: alle (Row, Col) liggen op de spaakkaart van de radar zoals gelezen (804 x 748);
  2. na: alle (Row_code, Col_code) liggen op dezelfde kaart na Roteer() (748 x 804), en terugrekenen geeft de invoer;
  3. info: met een jaarbestand radar (uur x landcel): spaaktekort (omgeving / spaak) op de omgerekende en op de
     niet-omgerekende ligging; bij de juiste ligging is het tekort > 1 (zoals 2014: 1,038).

Gebruik (vanuit de hoofdmap van de repo):
  python scripts/preprocessing_corrections/factoren_naar_code_orientatie.py <spokestats> <spaakkaart .asc> <uitmap>
      [--radar <jaar>_data_01h.dat --cellen locaties/cells_hires_RD_all.dat]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NRIJ, NKOL = 804, 748


def roteer(m: np.ndarray) -> np.ndarray:
    """Zoals Roteer() in corrections.R: transponeren en dan de kolommen omkeren."""
    return m.T[:, ::-1]


def lees_kaart(pad: Path) -> np.ndarray:
    m = np.genfromtxt(pad, skip_header=6)
    if m.shape != (NRIJ, NKOL):
        raise ValueError(f"{pad.name}: vorm {m.shape}, verwacht {(NRIJ, NKOL)}")
    return np.nan_to_num(m) > 0


def omrekenen(regels: list[str]) -> tuple[list[str], np.ndarray, np.ndarray]:
    kop = regels[0].rstrip("\r\n").split(",")
    i_row, i_col = kop.index("Row"), kop.index("Col")
    uit = [regels[0]]
    oud, nieuw = [], []
    for r in regels[1:]:
        if not r.strip():
            uit.append(r)
            continue
        eind = r[len(r.rstrip("\r\n")):]
        v = r.rstrip("\r\n").split(",")
        row, col = int(v[i_row]), int(v[i_col])
        v[i_row], v[i_col] = str(col), str(NRIJ + 1 - row)
        oud.append((row, col))
        nieuw.append((int(v[i_row]), int(v[i_col])))
        uit.append(",".join(v) + eind)
    return uit, np.array(oud), np.array(nieuw)


def spaaktekort(rij: np.ndarray, kol: np.ndarray, som: np.ndarray, op_spaak: np.ndarray) -> float:
    """Mediaan van omgeving (niet-spaak, <= 2 cellen) / spaakcel op de jaarsom (804 x 748)."""
    uit = []
    for r, c in zip(rij - 1, kol - 1):
        if not (0 <= r < NRIJ and 0 <= c < NKOL) or np.isnan(som[r, c]):
            continue
        rr, cc = slice(max(0, r - 2), r + 3), slice(max(0, c - 2), c + 3)
        o = som[rr, cc][~op_spaak[rr, cc]]
        o = o[~np.isnan(o)]
        if len(o) >= 3 and o.mean() >= 20:
            uit.append(o.mean() / max(som[r, c], 0.1))
    return float(np.median(uit)) if uit else float("nan")


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("spokestats", type=Path)
    a.add_argument("spaakkaart", type=Path)
    a.add_argument("uitmap", type=Path)
    a.add_argument("--radar", type=Path)
    a.add_argument("--cellen", type=Path)
    arg = a.parse_args()

    # als bytes lezen: read_text() zou CRLF naar LF omzetten en de regeleinden van de levering niet behouden
    regels = arg.spokestats.read_bytes().decode("ascii").splitlines(keepends=True)
    uit, oud, nieuw = omrekenen(regels)
    kaart = lees_kaart(arg.spaakkaart)
    voor = kaart[oud[:, 0] - 1, oud[:, 1] - 1].sum()
    kaart_code = roteer(kaart)
    na = kaart_code[nieuw[:, 0] - 1, nieuw[:, 1] - 1].sum()
    terug = np.column_stack([NRIJ + 1 - nieuw[:, 1], nieuw[:, 0]])
    print(f"{arg.spokestats.name}: {len(oud)} cellen")
    print(f"  1. vóór, op {arg.spaakkaart.name} zoals gelezen (804 x 748): {voor} van {len(oud)}")
    print(f"  2. na, op dezelfde kaart na Roteer() (748 x 804): {na} van {len(nieuw)}; terugrekenen = invoer: {np.array_equal(terug, oud)}")
    if voor != len(oud) or na != len(nieuw) or not np.array_equal(terug, oud):
        sys.exit("toets 1 of 2 mislukt: niets weggeschreven")

    if arg.radar and arg.cellen:
        cel = pd.read_csv(arg.cellen, sep=r"\s+", usecols=["land", "row", "col"])
        cel = cel[cel.land == 1]
        som = np.zeros(len(cel))
        for blok in pd.read_csv(arg.radar, header=None, dtype=np.float32, chunksize=500, na_values=["NA"]):
            x = blok.to_numpy()
            x[np.isnan(x) | (x < 0)] = 0
            som += x.sum(axis=0)
        jaar = np.full((NRIJ, NKOL), np.nan)
        jaar[cel.row.to_numpy() - 1, cel.col.to_numpy() - 1] = som / 100
        f = pd.read_csv(arg.spokestats)
        groot = (f.iloc[:, 9] > 1).to_numpy()
        # ligging in het 804 x 748-raster: noord-oriëntatie (invoer) = (Row, Col); code-oriëntatie terug = (805 - Col_code, Row_code) = zelfde cel
        sp = np.zeros((NRIJ, NKOL), dtype=bool)
        sp[oud[groot, 0] - 1, oud[groot, 1] - 1] = True
        t_juist = spaaktekort(oud[groot, 0], oud[groot, 1], jaar, sp)
        # zou je de invoer NIET omrekenen, dan past Corrections() de factor toe op cel (rij = 805 - Col, kol = Row)
        fout_r, fout_k = NRIJ + 1 - oud[groot, 1], oud[groot, 0]
        sp2 = np.zeros((NRIJ, NKOL), dtype=bool)
        ok = (fout_r >= 1) & (fout_r <= NRIJ) & (fout_k >= 1) & (fout_k <= NKOL)
        sp2[fout_r[ok] - 1, fout_k[ok] - 1] = True
        t_fout = spaaktekort(fout_r[ok], fout_k[ok], jaar, sp2)
        print(f"  3. radar {arg.radar.name}: spaaktekort (omgeving/spaak) op de omgerekende ligging {t_juist:.3f} "
              f"({groot.sum()} cellen met factor > 1); zonder omrekening (verkeerde cellen) {t_fout:.3f}; > 1 = spaak lager dan ernaast")

    arg.uitmap.mkdir(parents=True, exist_ok=True)
    doel = arg.uitmap / arg.spokestats.name
    if doel.resolve() == arg.spokestats.resolve():
        sys.exit("uitmap is de invoermap: niets weggeschreven")
    doel.write_text("".join(uit), encoding="ascii", newline="")
    print(f"  weggeschreven: {doel}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError) as fout:
        sys.exit(f"omrekening mislukt: {fout}")
