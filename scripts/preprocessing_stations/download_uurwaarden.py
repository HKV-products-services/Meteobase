"""Verwerk de KNMI-AWS-uurneerslag tot het tussenformaat voor de uur-db.

Vervangt de oude versie van dit script (Python 2), die de data per station
van de KNMI-website haalde. Het downloaden gebeurt nu in
``scripts/download_data/grondstations_NL/download_aws.py`` (en de aanvulling
voor 2019-01-01). Dit script leest het brede bestand dat daaruit komt.

Invoer:
    aws_uur_breed_2013_2019-01-01.csv: kolommen YYYYMMDD, HH (1-24, UTC,
    einde van het uur), en één kolom per station (STN) in 0,1 mm;
    -1 = spoor (< 0,05 mm), leeg = ontbrekend.
    locaties/uurstations_NL.csv: de stations die meedoen (id = 6000 + STN).

Uitvoer (``uur_NL.csv``): station_id, datetime, value
    station_id = 6000 + STN
    datetime   = 'YYYY-MM-DD HH:MM' (UTC, einde van het uur; HH 24 -> 00:00
                 van de volgende dag), voor elk uur van de periode
    value      = geheel getal in 0,1 mm; -1 blijft staan (de kriging zet het
                 om naar 0,025 mm); ontbrekend = -999
Stations zonder één meting in de periode vallen weg (besluit 2026-10-12).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
NL_OUTPUT = Path(r"<PATH_TO_DATA>\output")
ONTBREKEND = -999


def lees_stationslijst(pad: Path) -> set[int]:
    """Lees de station-ID's (6xxx) uit uurstations_NL.csv."""
    try:
        return set(pd.read_csv(pad)["id"].astype(int))
    except (OSError, KeyError, ValueError) as fout:
        raise RuntimeError(f"stationslijst onleesbaar: {pad} ({fout})") from fout


def lees_breed(pad: Path) -> pd.DataFrame:
    """Lees het brede AWS-bestand en zet het om naar lang formaat."""
    try:
        breed = pd.read_csv(pad)
    except (OSError, pd.errors.ParserError) as fout:
        raise RuntimeError(f"invoer onleesbaar: {pad} ({fout})") from fout
    if not {"YYYYMMDD", "HH"} <= set(breed.columns):
        raise RuntimeError(f"kolommen YYYYMMDD en HH ontbreken in {pad}")
    if breed.duplicated(["YYYYMMDD", "HH"]).any():
        raise RuntimeError(f"dubbele tijdstippen (YYYYMMDD, HH) in {pad}")
    lang = breed.melt(id_vars=["YYYYMMDD", "HH"], var_name="stn", value_name="waarde")
    # HH 1-24 = einde van het uur; HH 24 wordt zo 00:00 van de volgende dag
    lang["tijd"] = (pd.to_datetime(lang["YYYYMMDD"].astype(int).astype(str), format="%Y%m%d")
                    + pd.to_timedelta(lang["HH"].astype(int), unit="h"))
    lang["station_id"] = 6000 + lang["stn"].astype(int)
    return lang[["station_id", "tijd", "waarde"]]


def naar_tussenformaat(lang: pd.DataFrame, stations: set[int],
                       start: date, eind: date) -> tuple[pd.DataFrame, dict[str, list[int]]]:
    """Selecteer stations, maak de tijdas volledig en zet de waarden om."""
    as_ = pd.date_range(datetime.combine(start, datetime.min.time()) + timedelta(hours=1),
                        datetime.combine(eind + timedelta(days=1), datetime.min.time()), freq="h")
    in_data = set(lang["station_id"])
    lang = lang[lang["station_id"].isin(stations) & lang["tijd"].isin(as_)]
    gevuld = lang.groupby("station_id")["waarde"].apply(lambda s: s.notna().any())
    met_data = sorted(gevuld[gevuld].index)

    rooster = pd.MultiIndex.from_product([met_data, as_], names=["station_id", "tijd"])
    uit = lang.set_index(["station_id", "tijd"])["waarde"].reindex(rooster).reset_index()
    if not (uit["waarde"].dropna() % 1 == 0).all():
        raise RuntimeError("niet-gehele waarden gevonden; verwacht 0,1 mm als geheel getal")
    uit["value"] = uit["waarde"].fillna(ONTBREKEND).astype(int)
    uit["datetime"] = uit["tijd"].dt.strftime("%Y-%m-%d %H:%M")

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
    parser.add_argument("--invoer", type=Path, default=NL_OUTPUT / "aws_uur_breed_2013_2019-01-01.csv")
    parser.add_argument("--stations", type=Path, default=REPO / "locaties" / "uurstations_NL.csv")
    parser.add_argument("--start", default="2013-01-01", help="eerste dag (JJJJ-MM-DD)")
    parser.add_argument("--eind", default="2019-01-01", help="laatste dag (JJJJ-MM-DD)")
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
        bestand = args.uitmap / "uur_NL.csv"
        uit.to_csv(bestand, index=False)
    except (RuntimeError, OSError) as fout:
        print(f"AFGEBROKEN: {fout}", file=sys.stderr)
        return 1

    print(f"geschreven: {bestand}")
    print(f"  stations: {uit['station_id'].nunique()}, regels: {len(uit)}, "
          f"spoor (-1): {(uit['value'] == -1).sum()}, ontbrekend (-999): {(uit['value'] == ONTBREKEND).sum()}")
    for sleutel, ids in verslag.items():
        print(f"  {sleutel}: {ids}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
