"""Verwerk de DWD-neerslag (uur en dag) tot het tussenformaat voor de db's.

Vervangt de oude versie van dit script (Python 2), die met de hand
gedownloade ZIP-bestanden uitpakte. Het downloaden en uitpakken gebeurt nu in
``scripts/download_data/grondstations_DWD/download_dwd.py``. Dit script leest
de twee CSV's die daaruit komen.

Invoer:
    dwd_uur_<van>_<tot>.csv: dwd_id, tijd (UTC, einde van het uur), waarde_mm,
    qn, rs_ind (neerslag waargenomen: 0/1).
    dwd_dag_<van>_<tot>.csv: dwd_id, tijd (DWD-datum D; meetvenster
    D 05:51 -> D+1 05:50 UTC), waarde_mm, qn.
    locaties/uurstations_selectie.csv en locaties/dagstations_selectie.csv.

Uitvoer (``uur_DE.csv`` en ``dag_DE.csv``): station_id, datetime, value
    uur: station_id = 100000 + ID; datetime = 'YYYY-MM-DD HH:MM' (einde van het
         uur, zoals bij de NL-AWS); value = round(mm * 10). Een uur met
         R1 = 0,0 en RS_IND = 1 (wel neerslag, < 0,05 mm) wordt -1, net als het
         KNMI-spoor (besluit 2026-10-12).
    dag: station_id = 200000 + ID; datetime = 'D+1 06:00' (einde van het
         meetvenster, zoals bij de NL-handregenmeters; #97, besluit
         2026-10-12); value = round(mm * 10).
    Ontbrekend = -999. Elk station heeft een volledige tijdas. Stations zonder
    één meting in de periode vallen weg (besluit 2026-10-12).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
DWD_OUTPUT = REPO / "scripts" / "download_data" / "grondstations_DWD" / "output" / "dwd"
ONTBREKEND = -999
SPOOR = -1


def lees_selectie(pad: Path) -> set[int]:
    """Lees de DWD-ID's uit een selectiebestand."""
    try:
        return set(pd.read_csv(pad)["ID"].astype(int))
    except (OSError, KeyError, ValueError) as fout:
        raise RuntimeError(f"selectiebestand onleesbaar: {pad} ({fout})") from fout


def lees_download(pad: Path, kolommen: set[str]) -> pd.DataFrame:
    """Lees een CSV van download_dwd.py en controleer de kolommen."""
    try:
        df = pd.read_csv(pad)
    except (OSError, pd.errors.ParserError) as fout:
        raise RuntimeError(f"invoer onleesbaar: {pad} ({fout})") from fout
    if not kolommen <= set(df.columns):
        raise RuntimeError(f"kolommen {sorted(kolommen - set(df.columns))} ontbreken in {pad}")
    if df.duplicated(["dwd_id", "tijd"]).any():
        raise RuntimeError(f"dubbele (dwd_id, tijd) in {pad}")
    return df


def vul_rooster(df: pd.DataFrame, sleutel: str, as_: pd.DatetimeIndex,
                selectie: set[int]) -> tuple[pd.DataFrame, dict[str, list[int]]]:
    """Selecteer stations met minstens één meting en maak de tijdas volledig."""
    in_data = set(df["dwd_id"])
    df = df[df["dwd_id"].isin(selectie) & df[sleutel].isin(as_)]
    gevuld = df.groupby("dwd_id")["value"].apply(lambda s: s.notna().any())
    met_data = sorted(gevuld[gevuld].index)
    rooster = pd.MultiIndex.from_product([met_data, as_], names=["dwd_id", sleutel])
    uit = df.set_index(["dwd_id", sleutel])["value"].reindex(rooster).reset_index()
    uit["value"] = uit["value"].fillna(ONTBREKEND).astype(int)
    verslag = {
        "in selectie, niet in data": sorted(selectie - in_data),
        "in data, niet in selectie": sorted(in_data - selectie),
        "in selectie, geen meting in periode": sorted(set(gevuld.index) - set(met_data)),
    }
    return uit, verslag


def verwerk_uur(pad: Path, selectie: set[int], start: date,
                eind: date) -> tuple[pd.DataFrame, dict[str, list[int]]]:
    """DWD-uurwaarden naar het tussenformaat (zie de moduletekst)."""
    df = lees_download(pad, {"dwd_id", "tijd", "waarde_mm", "rs_ind"})
    df["tijd"] = pd.to_datetime(df["tijd"], format="%Y-%m-%d %H:%M")
    waarde = (df["waarde_mm"] * 10).round()
    spoor = (df["waarde_mm"] == 0) & (df["rs_ind"] == 1)
    df["value"] = waarde.where(~spoor, SPOOR)
    as_ = pd.date_range(datetime.combine(start, datetime.min.time()) + timedelta(hours=1),
                        datetime.combine(eind + timedelta(days=1), datetime.min.time()), freq="h")
    uit, verslag = vul_rooster(df, "tijd", as_, selectie)
    uit["station_id"] = 100000 + uit["dwd_id"]
    uit["datetime"] = uit["tijd"].dt.strftime("%Y-%m-%d %H:%M")
    return uit[["station_id", "datetime", "value"]], verslag


def verwerk_dag(pad: Path, selectie: set[int], start: date,
                eind: date) -> tuple[pd.DataFrame, dict[str, list[int]]]:
    """DWD-dagwaarden naar het tussenformaat: label = einde venster (D+1 06:00)."""
    df = lees_download(pad, {"dwd_id", "tijd", "waarde_mm"})
    df["label"] = pd.to_datetime(df["tijd"], format="%Y-%m-%d") + timedelta(days=1)
    df["value"] = (df["waarde_mm"] * 10).round()
    as_ = pd.date_range(start, eind, freq="D")
    uit, verslag = vul_rooster(df, "label", as_, selectie)
    uit["station_id"] = 200000 + uit["dwd_id"]
    uit["datetime"] = uit["label"].dt.strftime("%Y-%m-%d") + " 06:00"
    return uit[["station_id", "datetime", "value"]], verslag


def meld(bestand: Path, uit: pd.DataFrame, verslag: dict[str, list[int]]) -> None:
    """Druk een korte samenvatting af."""
    print(f"geschreven: {bestand}")
    print(f"  stations: {uit['station_id'].nunique()}, regels: {len(uit)}, "
          f"spoor (-1): {(uit['value'] == SPOOR).sum()}, ontbrekend (-999): {(uit['value'] == ONTBREKEND).sum()}")
    for sleutel, ids in verslag.items():
        print(f"  {sleutel}: {ids}")


def main() -> int:
    """Lees de argumenten, verwerk uur en dag en schrijf de tussenbestanden."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--uur", type=Path, default=DWD_OUTPUT / "dwd_uur_20121231_20190101.csv")
    parser.add_argument("--dag", type=Path, default=DWD_OUTPUT / "dwd_dag_20121231_20190101.csv")
    parser.add_argument("--uurselectie", type=Path, default=REPO / "locaties" / "uurstations_selectie.csv")
    parser.add_argument("--dagselectie", type=Path, default=REPO / "locaties" / "dagstations_selectie.csv")
    parser.add_argument("--start", default="2013-01-01", help="eerste dag / labeldag (JJJJ-MM-DD)")
    parser.add_argument("--eind", default="2019-01-01", help="laatste dag / labeldag (JJJJ-MM-DD)")
    parser.add_argument("--uitmap", type=Path, default=REPO / "output" / "stations")
    args = parser.parse_args()
    try:
        start = datetime.strptime(args.start, "%Y-%m-%d").date()
        eind = datetime.strptime(args.eind, "%Y-%m-%d").date()
    except ValueError as fout:
        parser.error(f"ongeldige datum: {fout}")

    try:
        args.uitmap.mkdir(parents=True, exist_ok=True)
        uur, verslag_uur = verwerk_uur(args.uur, lees_selectie(args.uurselectie), start, eind)
        uur.to_csv(args.uitmap / "uur_DE.csv", index=False)
        dag, verslag_dag = verwerk_dag(args.dag, lees_selectie(args.dagselectie), start, eind)
        dag.to_csv(args.uitmap / "dag_DE.csv", index=False)
    except (RuntimeError, OSError) as fout:
        print(f"AFGEBROKEN: {fout}", file=sys.stderr)
        return 1

    meld(args.uitmap / "uur_DE.csv", uur, verslag_uur)
    meld(args.uitmap / "dag_DE.csv", dag, verslag_dag)
    return 0


if __name__ == "__main__":
    sys.exit(main())
