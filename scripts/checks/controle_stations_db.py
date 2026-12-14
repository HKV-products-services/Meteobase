"""Controleer de stations-db's onafhankelijk tegen de bronbestanden.

Rekent elke verwachte waarde opnieuw uit de downloads uit, met alleen ``csv``
en ``sqlite3`` (dus niet met de code van de stationsscripts), en vergelijkt die
met de inhoud van de uur-db en de dag-db. Controleert ook dubbelingen, de
volledigheid van de tijdas en de labels rond de jaargrens.

Regels:
    NL-AWS   id 6000+STN, HH 1-24 -> einde van het uur, -1 blijft, leeg -> -999
    NL-hand  id STN, label D 08:00, leeg -> -999
    DE-uur   id 100000+ID, round(mm*10); R1 = 0 en RS_IND = 1 -> -1; leeg -> -999
    DE-dag   id 200000+ID, DWD-datum D -> label D+1 06:00, round(mm*10); leeg -> -999

Gebruik (vanuit de hoofdmap van de repo):
    python scripts/checks/controle_stations_db.py
Exitcode 0 als alle controles slagen, anders 1.
"""

from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
NL_OUTPUT = Path(r"<PATH_TO_DATA>\output")
DWD_OUTPUT = REPO / "scripts" / "download_data" / "grondstations_DWD" / "output" / "dwd"
ONTBREKEND = -999

Sleutel = tuple[int, str]


def lees_ids(pad: Path, kolom: str) -> set[int]:
    """Lees een kolom met station-ID's uit een CSV."""
    with pad.open(encoding="utf-8-sig", newline="") as f:
        return {int(r[kolom]) for r in csv.DictReader(f)}


def verwacht_nl_uur(pad: Path, lijst: set[int], t0: datetime, t1: datetime) -> dict[Sleutel, int]:
    """Verwachte NL-AWS-uurwaarden uit het brede bestand."""
    uit: dict[Sleutel, int] = {}
    with pad.open(newline="") as f:
        for r in csv.DictReader(f):
            t = datetime.strptime(r["YYYYMMDD"].split(".")[0], "%Y%m%d") + timedelta(hours=int(float(r["HH"])))
            if not t0 <= t <= t1:
                continue
            for k, v in r.items():
                if k in ("YYYYMMDD", "HH") or 6000 + int(k) not in lijst:
                    continue
                uit[(6000 + int(k), t.strftime("%Y-%m-%d %H:%M"))] = int(float(v)) if v else ONTBREKEND
    return uit


def verwacht_nl_dag(pad: Path, lijst: set[int], d0: datetime, d1: datetime) -> dict[Sleutel, int]:
    """Verwachte NL-handregenmeterwaarden uit het brede bestand."""
    uit: dict[Sleutel, int] = {}
    with pad.open(newline="") as f:
        for r in csv.DictReader(f):
            d = datetime.strptime(r["YYYYMMDD"].split(".")[0], "%Y%m%d")
            if not d0 <= d <= d1:
                continue
            for k, v in r.items():
                if k == "YYYYMMDD" or int(k) not in lijst:
                    continue
                uit[(int(k), d.strftime("%Y-%m-%d 08:00"))] = int(float(v)) if v else ONTBREKEND
    return uit


def verwacht_de_uur(pad: Path, lijst: set[int], t0: datetime, t1: datetime) -> dict[Sleutel, int]:
    """Verwachte DE-uurwaarden uit de DWD-download."""
    uit: dict[Sleutel, int] = {}
    with pad.open(newline="") as f:
        for r in csv.DictReader(f):
            t = datetime.strptime(r["tijd"], "%Y-%m-%d %H:%M")
            if not t0 <= t <= t1 or int(r["dwd_id"]) not in lijst:
                continue
            if not r["waarde_mm"]:
                v = ONTBREKEND
            elif float(r["waarde_mm"]) == 0 and r["rs_ind"] not in ("", "nan") and float(r["rs_ind"]) == 1:
                v = -1
            else:
                v = int(round(float(r["waarde_mm"]) * 10))
            uit[(100000 + int(r["dwd_id"]), r["tijd"])] = v
    return uit


def verwacht_de_dag(pad: Path, lijst: set[int], d0: datetime, d1: datetime) -> dict[Sleutel, int]:
    """Verwachte DE-dagwaarden uit de DWD-download (label D+1 06:00)."""
    uit: dict[Sleutel, int] = {}
    with pad.open(newline="") as f:
        for r in csv.DictReader(f):
            d = datetime.strptime(r["tijd"], "%Y-%m-%d") + timedelta(days=1)
            if not d0 <= d <= d1 or int(r["dwd_id"]) not in lijst:
                continue
            v = int(round(float(r["waarde_mm"]) * 10)) if r["waarde_mm"] else ONTBREKEND
            uit[(200000 + int(r["dwd_id"]), d.strftime("%Y-%m-%d 06:00"))] = v
    return uit


def vergelijk(db: Path, verwacht: dict[Sleutel, int], n_tijd: int, naam: str) -> tuple[bool, dict[Sleutel, int]]:
    """Vergelijk de db met de verwachte waarden; geef (geslaagd, db-inhoud) terug."""
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rijen = conn.execute("SELECT station_id, datetime, value FROM neerslag").fetchall()
        dubbel = conn.execute("SELECT COUNT(*) FROM (SELECT station_id, datetime FROM neerslag "
                              "GROUP BY 1, 2 HAVING COUNT(*) > 1)").fetchone()[0]
    finally:
        conn.close()
    db_map = {(s, t): v for s, t, v in rijen}
    per_station = Counter(s for s, _, _ in rijen)
    met_data = {s for (s, _), v in verwacht.items() if v != ONTBREKEND}
    afwijkend = sum(1 for k, v in verwacht.items() if k[0] in met_data and k in db_map and db_map[k] != v)
    ontbreekt = sum(1 for k in verwacht if k[0] in met_data and k not in db_map)
    extra = sum(1 for k, v in db_map.items() if k not in verwacht and v != ONTBREKEND)
    onvolledig = {s: n for s, n in per_station.items() if n != n_tijd}
    zonder_meting = sorted(s for s in per_station if s not in met_data)
    geslaagd = (not dubbel and not onvolledig and not afwijkend and not ontbreekt and not extra
                and not zonder_meting and set(per_station) == met_data)
    print(f"== {naam}: {len(rijen)} rijen, {len(per_station)} stations (met data in bron: {len(met_data)})")
    print(f"   dubbel: {dubbel} | tijdas != {n_tijd}: {onvolledig or 'geen'}")
    print(f"   afwijkend: {afwijkend} | bron ontbreekt in db: {ontbreekt} | db zonder bron: {extra} | "
          f"stations zonder meting: {zonder_meting or 'geen'}")
    print(f"   {'GESLAAGD' if geslaagd else 'MISLUKT'}")
    return geslaagd, db_map


def controleer_labels(uur: dict[Sleutel, int], dag: dict[Sleutel, int]) -> bool:
    """Controleer de labels rond de jaargrens."""
    verplicht_uur = [(6260, "2013-01-01 01:00"), (6260, "2019-01-01 00:00"),
                     (100357, "2013-01-01 01:00"), (100357, "2019-01-02 00:00")]
    verplicht_dag = [(10, "2013-01-01 08:00"), (10, "2019-01-01 08:00"),
                     (200357, "2013-01-01 06:00"), (200357, "2019-01-01 06:00")]
    ontbrekend = [k for k in verplicht_uur if k not in uur] + [k for k in verplicht_dag if k not in dag]
    print(f"== jaargrens: {'alle labels aanwezig' if not ontbrekend else f'ONTBREKEND: {ontbrekend}'}")
    return not ontbrekend


def main() -> int:
    """Voer alle controles uit."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dbmap", type=Path, default=REPO / "output" / "stations")
    parser.add_argument("--nl", type=Path, default=NL_OUTPUT, help="map met de brede NL-bestanden")
    parser.add_argument("--dwd", type=Path, default=DWD_OUTPUT, help="map met de DWD-CSV's")
    args = parser.parse_args()

    t0, t1 = datetime(2013, 1, 1, 1), datetime(2019, 1, 2, 0)
    d0, d1 = datetime(2013, 1, 1), datetime(2019, 1, 1)
    loc = REPO / "locaties"
    try:
        verwacht_uur = verwacht_nl_uur(args.nl / "aws_uur_breed_2013_2019-01-01.csv",
                                       lees_ids(loc / "uurstations_NL.csv", "id"), t0, t1)
        verwacht_uur |= verwacht_de_uur(args.dwd / "dwd_uur_20121231_20190101.csv",
                                        lees_ids(loc / "uurstations_selectie.csv", "ID"), t0, t1)
        verwacht_dag = verwacht_nl_dag(args.nl / "handregenmeters_breed_2013_2019-01-01.csv",
                                       lees_ids(loc / "dagstations_NL.csv", "id"), d0, d1)
        verwacht_dag |= verwacht_de_dag(args.dwd / "dwd_dag_20121231_20190101.csv",
                                        lees_ids(loc / "dagstations_selectie.csv", "ID"), d0, d1)
        ok_uur, uur = vergelijk(args.dbmap / "2013-2018_uurwaarden.db", verwacht_uur, 52608, "uur-db")
        ok_dag, dag = vergelijk(args.dbmap / "2013-2018_dagwaarden.db", verwacht_dag, 2192, "dag-db")
        ok_labels = controleer_labels(uur, dag)
    except (OSError, KeyError, ValueError, sqlite3.Error) as fout:
        print(f"AFGEBROKEN: {fout}", file=sys.stderr)
        return 1
    return 0 if ok_uur and ok_dag and ok_labels else 1


if __name__ == "__main__":
    sys.exit(main())
