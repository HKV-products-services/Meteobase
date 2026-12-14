"""Download DWD-neerslag (uur en dag) voor de Meteobase-stationsselectie.

Haalt per station het ZIP-archief op van DWD Open Data (map ``historical``),
leest het gegevensbestand uit het archief en schrijft de waarden binnen de
gevraagde periode naar een lange CSV per resolutie. Daarnaast een rapport
met de dekking per station en per jaar.

Bronnen:
    uur: .../climate/hourly/precipitation/historical/  (R1, mm, UTC, uur-eindigend)
    dag: .../climate/daily/more_precip/historical/     (RS, mm, datum D = D 06 UTC -> D+1 06 UTC)

Het script zet niets om naar de KNMI-conventie (0,1 mm, uur 24, ID + 100000).
Dat gebeurt in de stap naar de database (stap C3 van het stappenplan), zodat
de ruwe waarden hier controleerbaar blijven.

Gebruik (vanuit de hoofdmap van de repo):
    python scripts/download_data/grondstations_DWD/download_dwd.py --dry-run
    python scripts/download_data/grondstations_DWD/download_dwd.py
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

BASIS_URL = "https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate"
REPO = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Product:
    """Eigenschappen van één DWD-product (uur of dag)."""

    naam: str
    map_url: str
    zip_prefix: str
    beschrijving: str
    waardekolom: str
    tijdformaat: str
    selectie: Path


PRODUCTEN = {
    "uur": Product(
        naam="uur",
        map_url=f"{BASIS_URL}/hourly/precipitation/historical/",
        zip_prefix="stundenwerte_RR",
        beschrijving="RR_Stundenwerte_Beschreibung_Stationen.txt",
        waardekolom="R1",
        tijdformaat="%Y%m%d%H",
        selectie=REPO / "locaties" / "uurstations_selectie.csv",
    ),
    "dag": Product(
        naam="dag",
        map_url=f"{BASIS_URL}/daily/more_precip/historical/",
        zip_prefix="tageswerte_RR",
        beschrijving="RR_Tageswerte_Beschreibung_Stationen.txt",
        waardekolom="RS",
        tijdformaat="%Y%m%d",
        selectie=REPO / "locaties" / "dagstations_selectie.csv",
    ),
}


def haal_op(url: str, pogingen: int = 3, wacht_s: float = 5.0) -> bytes:
    """Haal een URL op, met een paar herhalingen bij netwerkfouten."""
    for poging in range(1, pogingen + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as antwoord:
                return antwoord.read()
        except (urllib.error.URLError, TimeoutError) as fout:
            if poging == pogingen:
                raise RuntimeError(f"ophalen mislukt na {pogingen} pogingen: {url} ({fout})") from fout
            print(f"  poging {poging} mislukt ({fout}); opnieuw over {wacht_s:.0f} s")
            time.sleep(wacht_s)
    raise AssertionError("onbereikbaar")


def lees_selectie(pad: Path) -> list[int]:
    """Lees de station-ID's (DWD-nummers) uit een selectiebestand."""
    try:
        with pad.open(encoding="utf-8-sig", newline="") as f:
            return [int(rij["ID"]) for rij in csv.DictReader(f)]
    except (OSError, KeyError, ValueError) as fout:
        raise RuntimeError(f"selectiebestand onleesbaar: {pad} ({fout})") from fout


def zoek_zips(index_html: str, prefix: str) -> dict[int, list[tuple[date, date, str]]]:
    """Zoek per station de ZIP-namen met begin- en einddatum in de mapindex."""
    patroon = re.compile(rf"{prefix}_(\d{{5}})_(\d{{8}})_(\d{{8}})_hist\.zip")
    zips: dict[int, list[tuple[date, date, str]]] = {}
    gezien: set[str] = set()
    for m in patroon.finditer(index_html):
        if m.group(0) in gezien:  # elke naam staat twee keer in de index (link en tekst)
            continue
        gezien.add(m.group(0))
        begin = datetime.strptime(m.group(2), "%Y%m%d").date()
        einde = datetime.strptime(m.group(3), "%Y%m%d").date()
        zips.setdefault(int(m.group(1)), []).append((begin, einde, m.group(0)))
    return zips


def lees_product(zip_bytes: bytes, product: Product) -> pd.DataFrame:
    """Lees het gegevensbestand ('produkt_*') uit een ZIP-archief."""
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            namen = [n for n in zf.namelist() if n.startswith("produkt_")]
            if len(namen) != 1:
                raise ValueError(f"verwacht één 'produkt_'-bestand, gevonden: {namen}")
            df = pd.read_csv(io.BytesIO(zf.read(namen[0])), sep=";",
                             skipinitialspace=True, encoding="latin-1")
    except (zipfile.BadZipFile, ValueError, pd.errors.ParserError) as fout:
        raise RuntimeError(f"ZIP onleesbaar ({fout})") from fout
    df.columns = [c.strip() for c in df.columns]
    if product.waardekolom not in df.columns:
        raise RuntimeError(f"kolom {product.waardekolom} ontbreekt; kolommen: {list(df.columns)}")
    df["tijd"] = pd.to_datetime(df["MESS_DATUM"].astype(str), format=product.tijdformaat)
    return df


def tijdas(product: Product, start: date, eind: date) -> pd.DatetimeIndex:
    """Verwachte tijdstempels binnen de periode (uur: uur-eindigend)."""
    if product.naam == "uur":
        return pd.date_range(datetime.combine(start, datetime.min.time()) + timedelta(hours=1),
                             datetime.combine(eind + timedelta(days=1), datetime.min.time()),
                             freq="h")
    return pd.date_range(start, eind, freq="D")


def verwerk_product(product: Product, start: date, eind: date, uitmap: Path,
                    dry_run: bool, alleen: list[int] | None) -> list[dict[str, object]]:
    """Download en verwerk alle geselecteerde stations van één product."""
    print(f"\n== {product.naam}: {product.map_url}")
    stations = alleen or lees_selectie(product.selectie)
    index = haal_op(product.map_url).decode("latin-1")
    zips = zoek_zips(index, product.zip_prefix)
    verwacht = tijdas(product, start, eind)

    ruwmap = uitmap / "raw" / product.naam
    if not dry_run:
        ruwmap.mkdir(parents=True, exist_ok=True)
        (ruwmap / product.beschrijving).write_bytes(haal_op(product.map_url + product.beschrijving))

    rapport: list[dict[str, object]] = []
    delen: list[pd.DataFrame] = []
    for sid in stations:
        kandidaten = [z for z in zips.get(sid, []) if z[0] <= eind and z[1] >= start]
        regel: dict[str, object] = {"product": product.naam, "dwd_id": sid,
                                    "zip": "", "zip_van": "", "zip_tot": "",
                                    "verwacht": len(verwacht), "aanwezig": 0,
                                    "ontbrekend": len(verwacht), "status": "", "opmerking": ""}
        if not kandidaten:
            andere = zips.get(sid, [])
            regel["status"] = "geen ZIP" if not andere else "buiten periode"
            regel["opmerking"] = ", ".join(f"{b:%Y%m%d}-{e:%Y%m%d}" for b, e, _ in andere)
            print(f"  {sid:6d} {regel['status']} {regel['opmerking']}")
            rapport.append(regel)
            continue
        begin, einde, naam = max(kandidaten, key=lambda z: z[1])
        regel.update({"zip": naam, "zip_van": f"{begin:%Y-%m-%d}", "zip_tot": f"{einde:%Y-%m-%d}"})
        if dry_run:
            regel["status"] = "zou downloaden"
            print(f"  {sid:6d} {naam}")
            rapport.append(regel)
            continue

        doel = ruwmap / naam
        try:
            inhoud = doel.read_bytes() if doel.exists() else haal_op(product.map_url + naam)
            if not doel.exists():
                doel.write_bytes(inhoud)
            df = lees_product(inhoud, product)
        except (OSError, RuntimeError) as fout:
            regel["status"] = f"fout: {fout}"
            print(f"  {sid:6d} {regel['status']}")
            rapport.append(regel)
            continue

        df = df[df["tijd"].isin(verwacht)]
        waarde = df[product.waardekolom].where(df[product.waardekolom] >= 0)
        uit = pd.DataFrame({"dwd_id": sid, "tijd": df["tijd"], "waarde_mm": waarde,
                            "qn": df.iloc[:, 2]})
        if product.naam == "uur":
            uit["rs_ind"] = df["RS_IND"].where(df["RS_IND"] >= 0)
        delen.append(uit)
        aanwezig = int(waarde.notna().sum())
        regel.update({"aanwezig": aanwezig, "ontbrekend": len(verwacht) - aanwezig,
                      "status": "ok" if aanwezig == len(verwacht) else "gaten"})
        print(f"  {sid:6d} {naam}: {aanwezig}/{len(verwacht)} waarden")
        rapport.append(regel)

    if delen:
        alles = pd.concat(delen, ignore_index=True)
        formaat = "%Y-%m-%d %H:%M" if product.naam == "uur" else "%Y-%m-%d"
        alles["tijd"] = alles["tijd"].dt.strftime(formaat)
        bestand = uitmap / f"dwd_{product.naam}_{start:%Y%m%d}_{eind:%Y%m%d}.csv"
        alles.to_csv(bestand, index=False)
        print(f"  geschreven: {bestand} ({len(alles)} regels)")
        schrijf_jaardekking(alles, product, uitmap, start, eind)
    return rapport


def schrijf_jaardekking(alles: pd.DataFrame, product: Product, uitmap: Path,
                        start: date, eind: date) -> None:
    """Schrijf het aantal aanwezige waarden per station en jaar."""
    jaar = alles["tijd"].str[:4]
    tabel = (alles.assign(jaar=jaar, aanwezig=alles["waarde_mm"].notna())
             .pivot_table(index="dwd_id", columns="jaar", values="aanwezig", aggfunc="sum")
             .fillna(0).astype(int))
    bestand = uitmap / f"dekking_{product.naam}_per_jaar_{start:%Y%m%d}_{eind:%Y%m%d}.csv"
    tabel.to_csv(bestand)
    print(f"  geschreven: {bestand}")


def main() -> int:
    """Lees de argumenten en verwerk de gevraagde producten."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start", default="2012-12-31", help="eerste datum (JJJJ-MM-DD)")
    parser.add_argument("--eind", default="2019-01-01", help="laatste datum (JJJJ-MM-DD)")
    parser.add_argument("--uitmap", type=Path, default=Path(__file__).resolve().parent / "output" / "dwd",
                        help="uitvoermap (standaard output/dwd naast dit script)")
    parser.add_argument("--product", choices=["uur", "dag", "beide"], default="beide")
    parser.add_argument("--stations", type=int, nargs="*",
                        help="alleen deze DWD-ID's (om te testen); standaard de selectiebestanden")
    parser.add_argument("--dry-run", action="store_true",
                        help="alleen tonen welke ZIP's gedownload zouden worden")
    args = parser.parse_args()

    try:
        start = datetime.strptime(args.start, "%Y-%m-%d").date()
        eind = datetime.strptime(args.eind, "%Y-%m-%d").date()
    except ValueError as fout:
        parser.error(f"ongeldige datum: {fout}")
    if eind < start:
        parser.error("--eind ligt vóór --start")

    if not args.dry_run:
        args.uitmap.mkdir(parents=True, exist_ok=True)
    namen = ["uur", "dag"] if args.product == "beide" else [args.product]
    rapport: list[dict[str, object]] = []
    try:
        for naam in namen:
            rapport += verwerk_product(PRODUCTEN[naam], start, eind, args.uitmap,
                                       args.dry_run, args.stations)
    except RuntimeError as fout:
        print(f"\nAFGEBROKEN: {fout}", file=sys.stderr)
        return 1

    tabel = pd.DataFrame(rapport)
    print("\n== samenvatting")
    print(tabel.groupby(["product", "status"]).size().to_string())
    if not args.dry_run:
        bestand = args.uitmap / f"rapport_{start:%Y%m%d}_{eind:%Y%m%d}.csv"
        tabel.to_csv(bestand, index=False)
        print(f"rapport: {bestand}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
