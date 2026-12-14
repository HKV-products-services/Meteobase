"""Zet de dagneerslag van NL (handregenmeters) en DE (DWD) in één SQLite-db (dag-db).

Vervangt de oude versie van dit script (Python 2). De dag-db is de invoer van
``neerschalen.R``, dat de dagwaarden met de radar over 24 uur verdeelt en in
de uur-db zet. Schema en conventies zijn gelijk aan productie
(``04_stationsketen.md`` S7), behalve het DE-label:

    stations(id INTEGER PRIMARY KEY, x INTEGER, y INTEGER, name TEXT UNIQUE)
    neerslag(datetime TEXT, value INTEGER, station_id INTEGER)

    NL: 'D 08:00' (einde van het venster D-1 08:00 -> D 08:00)
    DE: 'D+1 06:00' voor DWD-datum D (einde van het venster); productie
        gebruikte 'D 06:00' en zette DE-dagwaarden daardoor een dag te vroeg
        (#97, besluit 2026-10-12). neerschalen.R blijft hiervoor ongewijzigd.

Invoer (tussenformaat station_id, datetime, value):
    dag_NL.csv  van download_dagwaarden.py
    dag_DE.csv  van download_DWD.py
Coördinaten:
    locaties/dagstations_NL.csv        NL: id, name, rdx, rdy (zoals oud r.54)
    locaties/dagstations_selectie.csv  DE: ID, X, Y; name 'dst_<ID>', x/y
                                       afgerond op hele meters (zoals oud r.66)

Alleen stations die in de tussenbestanden voorkomen, komen in de db. Een
bestaande db met dezelfde naam wordt eerst verwijderd.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from uurstations_toDB import controleer_db, lees_tussenbestand, schrijf_db

REPO = Path(__file__).resolve().parents[2]


def stations_nl(pad: Path, ids: set[int]) -> list[tuple[str, int, int, int]]:
    """NL-dagstations (name, id, x, y) voor de ID's in de data."""
    try:
        lijst = pd.read_csv(pad)
        rijen = [(str(r.name), int(r.id), int(r.rdx), int(r.rdy))
                 for r in lijst.itertuples() if int(r.id) in ids]
    except (OSError, AttributeError, ValueError) as fout:
        raise RuntimeError(f"stationslijst onleesbaar: {pad} ({fout})") from fout
    return rijen


def stations_de(pad: Path, ids: set[int]) -> list[tuple[str, int, int, int]]:
    """DE-dagstations (name, id, x, y) voor de ID's in de data (id = 200000 + ID)."""
    try:
        lijst = pd.read_csv(pad)
        rijen = [(f"dst_{int(r.ID)}", 200000 + int(r.ID), int(round(float(r[2]))), int(round(float(r[3]))))
                 for r in lijst.itertuples() if 200000 + int(r.ID) in ids]
    except (OSError, AttributeError, ValueError, IndexError) as fout:
        raise RuntimeError(f"selectiebestand onleesbaar: {pad} ({fout})") from fout
    return rijen


def main() -> int:
    """Lees de tussenbestanden en schrijf de dag-db."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--map", type=Path, default=REPO / "output" / "stations",
                        help="map met dag_NL.csv en dag_DE.csv; hier komt ook de db")
    parser.add_argument("--db", default="2013-2018_dagwaarden.db", help="naam van de db")
    parser.add_argument("--stations-nl", type=Path, default=REPO / "locaties" / "dagstations_NL.csv")
    parser.add_argument("--stations-de", type=Path, default=REPO / "locaties" / "dagstations_selectie.csv")
    args = parser.parse_args()

    try:
        nl = lees_tussenbestand(args.map / "dag_NL.csv")
        de = lees_tussenbestand(args.map / "dag_DE.csv")
        stations = (stations_nl(args.stations_nl, set(nl["station_id"]))
                    + stations_de(args.stations_de, set(de["station_id"])))
        zonder_coord = (set(nl["station_id"]) | set(de["station_id"])) - {s[1] for s in stations}
        if zonder_coord:
            raise RuntimeError(f"stations zonder coördinaten: {sorted(zonder_coord)}")
        db = args.map / args.db
        schrijf_db(db, stations, [nl, de])
        controleer_db(db, len(nl) + len(de), len(stations))
    except (RuntimeError, OSError) as fout:
        print(f"AFGEBROKEN: {fout}", file=sys.stderr)
        return 1

    print(f"geschreven: {db}")
    print(f"  stations: {len(stations)} (NL {nl['station_id'].nunique()}, DE {de['station_id'].nunique()}), "
          f"rijen: {len(nl) + len(de)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
