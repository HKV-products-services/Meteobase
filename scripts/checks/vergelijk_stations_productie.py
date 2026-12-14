"""Vergelijk de nieuwe stations-db's met de productie-db's van Meteobase.

Telt per bron het aandeel gelijke waarden. Er tellen alleen paren waarin
beide db's een waarde hebben (geen -999). Verschillen tussen 0 en -1 (spoor)
worden apart geteld. Voor de DE-dagstations vergelijkt het script op twee
manieren: met het productielabel D tegen het nieuwe label D+1 (#97, zo hoort
het te passen) en met hetzelfde label (ter controle; dat hoort niet te
passen).

Verwacht resultaat (2026-10-12):
    NL-AWS 2018 en NL-hand 2018: 100 %
    NL-AWS 2014: 99,1 %; de rest is productie 0 tegen nieuw -1 (bekend)
    DE-uur: ~96-97 %; de rest is 0 -> -1 (het nieuwe DE-spoor)
    DE-dag 2018: 99,9 % bij D tegen D+1; ~40 % bij hetzelfde label

Gebruik (vanuit de hoofdmap van de repo):
    python scripts/checks/vergelijk_stations_productie.py
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PROD = Path(r"<PATH_TO_DATA>\stations")
ONTBREKEND = -999

Sleutel = tuple[int, str]


def lees(db: Path, waar: str) -> dict[Sleutel, int]:
    """Lees (station_id, datetime) -> value uit een db (alleen-lezen)."""
    if not db.exists():
        raise FileNotFoundError(db)
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return {(s, t): v for s, t, v in
                conn.execute(f"SELECT station_id, datetime, value FROM neerslag WHERE {waar}")}
    finally:
        conn.close()


def vergelijk(naam: str, prod: dict[Sleutel, int], nieuw: dict[Sleutel, int],
              sleutel: Callable[[Sleutel], Sleutel] = lambda k: k) -> None:
    """Druk het aandeel gelijke waarden en de soort verschillen af."""
    paren = [(v, nieuw[sleutel(k)]) for k, v in prod.items()
             if sleutel(k) in nieuw and v != ONTBREKEND and nieuw[sleutel(k)] != ONTBREKEND]
    if not paren:
        print(f"{naam}: geen paren")
        return
    gelijk = sum(a == b for a, b in paren)
    spoor = Counter((a, b) for a, b in paren if a != b and a in (0, -1) and b in (0, -1))
    print(f"{naam}: paren {len(paren)}, gelijk {gelijk / len(paren):.2%}, verschil {len(paren) - gelijk}; "
          f"waarvan alleen 0<->-1: {sum(spoor.values())} {dict(spoor)}")


def plus_een_dag(k: Sleutel) -> Sleutel:
    """Schuif het label één dag op (productielabel D -> nieuw label D+1)."""
    t = datetime.strptime(k[1], "%Y-%m-%d %H:%M") + timedelta(days=1)
    return k[0], t.strftime("%Y-%m-%d %H:%M")


def main() -> int:
    """Voer de vergelijkingen uit."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dbmap", type=Path, default=REPO / "output" / "stations")
    parser.add_argument("--prod", type=Path, default=PROD, help="map met de productie-db's")
    parser.add_argument("--jaren", type=int, nargs="+", default=[2014, 2018])
    args = parser.parse_args()

    try:
        for jaar in args.jaren:
            waar = f"datetime BETWEEN '{jaar}-01-01 01:00' AND '{jaar + 1}-01-01 00:00'"
            prod = lees(args.prod / f"{jaar}_uurwaarden.db", waar + " AND station_id < 200000")
            nieuw = lees(args.dbmap / "2013-2018_uurwaarden.db", waar)
            vergelijk(f"{jaar} NL-AWS", {k: v for k, v in prod.items() if 6000 <= k[0] < 7000}, nieuw)
            vergelijk(f"{jaar} DE-uur", {k: v for k, v in prod.items() if k[0] >= 100000}, nieuw)

        prod_dag = lees(args.prod / "2018_dagwaarden.db", "datetime BETWEEN '2018-01-01' AND '2018-12-31 23:00'")
        nieuw_dag = lees(args.dbmap / "2013-2018_dagwaarden.db", "1=1")
        vergelijk("2018 NL-hand", {k: v for k, v in prod_dag.items() if k[0] < 200000}, nieuw_dag)
        de = {k: v for k, v in prod_dag.items() if k[0] >= 200000}
        vergelijk("2018 DE-dag, productielabel D tegen nieuw D+1", de, nieuw_dag, plus_een_dag)
        vergelijk("2018 DE-dag, zelfde label (hoort niet te passen)", de, nieuw_dag)
    except (OSError, sqlite3.Error) as fout:
        print(f"AFGEBROKEN: {fout}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
