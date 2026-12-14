"""Zet de uurneerslag van NL (AWS) en DE (DWD) in één SQLite-db (uur-db).

Vervangt de oude versie van dit script (Python 2). Schema en conventies zijn
gelijk aan productie (``04_stationsketen.md`` S6):

    stations(id INTEGER PRIMARY KEY, x INTEGER, y INTEGER, name TEXT UNIQUE)
    neerslag(datetime TEXT, value INTEGER, station_id INTEGER)

Invoer (tussenformaat station_id, datetime, value):
    uur_NL.csv  van download_uurwaarden.py
    uur_DE.csv  van download_DWD.py
Coördinaten:
    locaties/uurstations_NL.csv        NL: id, name, rdx, rdy (zoals oud r.54-55)
    locaties/uurstations_selectie.csv  DE: ID, X, Y; name 'st<ID>', x/y afgekapt
                                       op hele meters (zoals oud r.65-66)

Alleen stations die in de tussenbestanden voorkomen, komen in de tabel
``stations``. Een bestaande db met dezelfde naam wordt eerst verwijderd, zodat
het script herhaalbaar is. ``neerschalen.R`` vervangt later de tabel
``stations`` en voegt de neergeschaalde dagstations toe.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]

SCHEMA = """
    CREATE TABLE stations (
        id INTEGER PRIMARY KEY,
        x INTEGER,
        y INTEGER,
        name TEXT UNIQUE
    );
    CREATE TABLE neerslag(
        datetime TEXT,
        value INTEGER,
        station_id INTEGER
    );
"""


def lees_tussenbestand(pad: Path) -> pd.DataFrame:
    """Lees een tussenbestand en controleer kolommen en dubbelingen."""
    try:
        df = pd.read_csv(pad, dtype={"station_id": int, "datetime": str, "value": int})
    except (OSError, ValueError, pd.errors.ParserError) as fout:
        raise RuntimeError(f"tussenbestand onleesbaar: {pad} ({fout})") from fout
    if list(df.columns) != ["station_id", "datetime", "value"]:
        raise RuntimeError(f"onverwachte kolommen in {pad}: {list(df.columns)}")
    if df.duplicated(["station_id", "datetime"]).any():
        raise RuntimeError(f"dubbele (station_id, datetime) in {pad}")
    return df


def stations_nl(pad: Path, ids: set[int]) -> list[tuple[str, int, int, int]]:
    """NL-stations (name, id, x, y) voor de ID's in de data."""
    try:
        lijst = pd.read_csv(pad)
        rijen = [(str(r.name), int(r.id), int(r.rdx), int(r.rdy))
                 for r in lijst.itertuples() if int(r.id) in ids]
    except (OSError, AttributeError, ValueError) as fout:
        raise RuntimeError(f"stationslijst onleesbaar: {pad} ({fout})") from fout
    return rijen


def stations_de(pad: Path, ids: set[int]) -> list[tuple[str, int, int, int]]:
    """DE-uurstations (name, id, x, y) voor de ID's in de data (id = 100000 + ID)."""
    try:
        lijst = pd.read_csv(pad)
        rijen = [(f"st{int(r.ID)}", 100000 + int(r.ID), int(float(r[2])), int(float(r[3])))
                 for r in lijst.itertuples() if 100000 + int(r.ID) in ids]
    except (OSError, AttributeError, ValueError, IndexError) as fout:
        raise RuntimeError(f"selectiebestand onleesbaar: {pad} ({fout})") from fout
    return rijen


def schrijf_db(db: Path, stations: list[tuple[str, int, int, int]], delen: list[pd.DataFrame]) -> None:
    """Maak de db opnieuw aan en vul stations en neerslag."""
    if db.exists():
        db.unlink()
    conn = sqlite3.connect(db)
    try:
        conn.executescript(SCHEMA)
        conn.executemany("INSERT INTO stations(name,id,x,y) VALUES(?,?,?,?)", stations)
        for deel in delen:
            conn.executemany("INSERT INTO neerslag(datetime,value,station_id) VALUES(?,?,?)",
                             deel[["datetime", "value", "station_id"]].itertuples(index=False, name=None))
        conn.commit()
    except sqlite3.Error as fout:
        conn.close()
        raise RuntimeError(f"schrijven naar {db} mislukt ({fout})") from fout
    conn.close()


def controleer_db(db: Path, verwacht_rijen: int, verwacht_stations: int) -> None:
    """Controleer aantallen en of elk station_id in de tabel stations staat."""
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rijen = conn.execute("SELECT COUNT(*) FROM neerslag").fetchone()[0]
        n_stations = conn.execute("SELECT COUNT(*) FROM stations").fetchone()[0]
        wees = conn.execute("SELECT COUNT(DISTINCT station_id) FROM neerslag "
                            "WHERE station_id NOT IN (SELECT id FROM stations)").fetchone()[0]
    finally:
        conn.close()
    if rijen != verwacht_rijen or n_stations != verwacht_stations or wees:
        raise RuntimeError(f"controle mislukt: {rijen}/{verwacht_rijen} rijen, "
                           f"{n_stations}/{verwacht_stations} stations, {wees} station_id's zonder station")


def main() -> int:
    """Lees de tussenbestanden en schrijf de uur-db."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--map", type=Path, default=REPO / "output" / "stations",
                        help="map met uur_NL.csv en uur_DE.csv; hier komt ook de db")
    parser.add_argument("--db", default="2013-2018_uurwaarden.db", help="naam van de db")
    parser.add_argument("--stations-nl", type=Path, default=REPO / "locaties" / "uurstations_NL.csv")
    parser.add_argument("--stations-de", type=Path, default=REPO / "locaties" / "uurstations_selectie.csv")
    args = parser.parse_args()

    try:
        nl = lees_tussenbestand(args.map / "uur_NL.csv")
        de = lees_tussenbestand(args.map / "uur_DE.csv")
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
