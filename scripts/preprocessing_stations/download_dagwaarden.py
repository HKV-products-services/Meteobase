"""Verwerk de KNMI-handregenmeters (dagneerslag) tot het tussenformaat voor de dag-db.

Vervangt de oude versie van dit script (Python 2), die de data per station
van de KNMI-website haalde. Het downloaden gebeurt nu in
``scripts/download_data/grondstations_NL/download_handregenmeters.py`` (en de
aanvulling voor 2019-01-01). Dit script leest het brede bestand dat daaruit
komt.

Invoer:
    handregenmeters_breed_2013_2019-01-01.csv: kolom YYYYMMDD en één kolom
    per station (STN) met RD in 0,1 mm, gemeten van D-1 08:00 tot D 08:00
    UTC (label = einddag); leeg = ontbrekend.
    locaties/dagstations_NL.csv: de stations die meedoen (id = STN).

Uitvoer (``dag_NL.csv``): station_id, datetime, value
    station_id = STN
    datetime   = 'YYYY-MM-DD 08:00' (einde van het meetvenster), voor elke dag
    value      = geheel getal in 0,1 mm; ontbrekend = -999
Stations zonder één meting in de periode vallen weg (besluit 2026-10-12).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
NL_OUTPUT = Path(r"<PATH_TO_DATA>\output")
ONTBREKEND = -999


def lees_stationslijst(pad: Path) -> set[int]:
    """Lees de station-ID's uit dagstations_NL.csv."""
    try:
        return set(pd.read_csv(pad)["id"].astype(int))
    except (OSError, KeyError, ValueError) as fout:
        raise RuntimeError(f"stationslijst onleesbaar: {pad} ({fout})") from fout


def lees_breed(pad: Path) -> pd.DataFrame:
    """Lees het brede handregenmeterbestand en zet het om naar lang formaat."""
    try:
        breed = pd.read_csv(pad)
    except (OSError, pd.errors.ParserError) as fout:
        raise RuntimeError(f"invoer onleesbaar: {pad} ({fout})") from fout
    if "YYYYMMDD" not in breed.columns:
        raise RuntimeError(f"kolom YYYYMMDD ontbreekt in {pad}")
    if breed["YYYYMMDD"].duplicated().any():
        raise RuntimeError(f"dubbele dagen in {pad}: {breed['YYYYMMDD'][breed['YYYYMMDD'].duplicated()].head().tolist()}")
    lang = breed.melt(id_vars="YYYYMMDD", var_name="stn", value_name="waarde")
    lang["dag"] = pd.to_datetime(lang["YYYYMMDD"].astype(int).astype(str), format="%Y%m%d")
    lang["station_id"] = lang["stn"].astype(int)
    return lang[["station_id", "dag", "waarde"]]


def naar_tussenformaat(lang: pd.DataFrame, stations: set[int],
                       start: date, eind: date) -> tuple[pd.DataFrame, dict[str, list[int]]]:
    """Selecteer stations, maak de dagas volledig en zet de waarden om."""
    as_ = pd.date_range(start, eind, freq="D")
    in_data = set(lang["station_id"])
    lang = lang[lang["station_id"].isin(stations) & lang["dag"].isin(as_)]
    gevuld = lang.groupby("station_id")["waarde"].apply(lambda s: s.notna().any())
    met_data = sorted(gevuld[gevuld].index)

    rooster = pd.MultiIndex.from_product([met_data, as_], names=["station_id", "dag"])
    uit = lang.set_index(["station_id", "dag"])["waarde"].reindex(rooster).reset_index()
    if not (uit["waarde"].dropna() % 1 == 0).all():
        raise RuntimeError("niet-gehele waarden gevonden; verwacht 0,1 mm als geheel getal")
    if (uit["waarde"].dropna() < 0).any():
        raise RuntimeError("negatieve dagwaarden gevonden; niet verwacht voor RD")
    uit["value"] = uit["waarde"].fillna(ONTBREKEND).astype(int)
    uit["datetime"] = uit["dag"].dt.strftime("%Y-%m-%d") + " 08:00"

    verslag = {
        "in lijst, niet in data": sorted(stations - in_data),
        "in data, niet in lijst": sorted(in_data - stations),
        "in lijst, geen meting in periode": sorted(set(gevuld.index) - set(met_data)),
    }
    return uit[["station_id", "datetime", "value"]], verslag


def main() -> int:
    """Lees de argumenten, verwerk en schrijf het tussenbestand."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--invoer", type=Path, default=NL_OUTPUT / "handregenmeters_breed_2013_2019-01-01.csv")
    parser.add_argument("--stations", type=Path, default=REPO / "locaties" / "dagstations_NL.csv")
    parser.add_argument("--start", default="2013-01-01", help="eerste labeldag (JJJJ-MM-DD)")
    parser.add_argument("--eind", default="2019-01-01", help="laatste labeldag (JJJJ-MM-DD)")
    parser.add_argument("--uitmap", type=Path, default=REPO / "output" / "stations")
    args = parser.parse_args()
    try:
        start = datetime.strptime(args.start, "%Y-%m-%d").date()
        eind = datetime.strptime(args.eind, "%Y-%m-%d").date()
    except ValueError as fout:
        parser.error(f"ongeldige datum: {fout}")

    try:
        uit, verslag = naar_tussenformaat(lees_breed(args.invoer), lees_stationslijst(args.stations),
                                          start, eind)
        args.uitmap.mkdir(parents=True, exist_ok=True)
        bestand = args.uitmap / "dag_NL.csv"
        uit.to_csv(bestand, index=False)
    except (RuntimeError, OSError) as fout:
        print(f"AFGEBROKEN: {fout}", file=sys.stderr)
        return 1

    print(f"geschreven: {bestand}")
    print(f"  stations: {uit['station_id'].nunique()}, regels: {len(uit)}, "
          f"ontbrekend (-999): {(uit['value'] == ONTBREKEND).sum()}")
    for sleutel, ids in verslag.items():
        print(f"  {sleutel}: {ids}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
