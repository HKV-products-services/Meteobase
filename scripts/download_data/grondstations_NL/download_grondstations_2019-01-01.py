"""
download_grondstations_2019-01-01.py

Losse aanvulling: voegt ALLEEN 1 januari 2019 toe aan de grondstationdata
(AWS-uurneerslag RH en handregenmeters-dagneerslag RD) in het "breed" formaat
(ruwe waarden; -1 = trace en NaN = missing blijven behouden).

Werkwijze (respecteert de projectafspraak "originelen nooit overschrijven"):
  1. Download 2019-01-01 ruw -> aparte bestanden in output/raw/ (datumsuffix).
  2. Pivoteer naar breed en lijn uit op de BESTAANDE kolomset (34 AWS / 322 hand).
  3. Schrijf NIEUWE gecombineerde bestanden = bestaande breed + 2019-rij.
     De bestaande *_2013_2018-bestanden blijven volledig intact.

De ruwe breed is leidend: analyse-scripts lezen deze en passen zelf de
tracecorrectie (-1 -> 0,025 mm) toe. De _filled-bestanden worden door geen
analyse-script gelezen en worden hier daarom niet meer aangemaakt.

Nieuwe 2019-stations (niet in de historische kolomset) worden NIET opgenomen in
de gecombineerde bestanden, maar wel gerapporteerd in de verificatie.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import requests

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DATE          = "20190101"           # de enige dag die we toevoegen
DATE_TAG      = "2019-01-01"

AWS_URL       = "https://www.daggegevens.knmi.nl/klimatologie/uurgegevens"
HAND_URL      = "https://www.daggegevens.knmi.nl/klimatologie/monv/reeksen"

ROOT          = Path(r"<PATH_TO_DATA>")
OUTPUT_DIR    = ROOT / "output"
RAW_DIR       = OUTPUT_DIR / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

# Ruwe 2019-downloads (apart; raken bestaande raw-bestanden niet aan)
AWS_RAW_2019  = RAW_DIR / f"aws_uur_raw_{DATE_TAG}.csv"
HAND_RAW_2019 = RAW_DIR / f"monv_handregenmeters_{DATE_TAG}_raw.csv"

# Bestaande breed-bestanden (input, worden NIET overschreven)
AWS_BREED_IN   = OUTPUT_DIR / "aws_uur_breed_2013_2018.csv"
HAND_BREED_IN  = OUTPUT_DIR / "handregenmeters_breed_2013_2018.csv"

# Nieuwe gecombineerde bestanden (output)
AWS_BREED_OUT  = OUTPUT_DIR / f"aws_uur_breed_2013_{DATE_TAG}.csv"
HAND_BREED_OUT = OUTPUT_DIR / f"handregenmeters_breed_2013_{DATE_TAG}.csv"

CHECK_FILE    = OUTPUT_DIR / f"check_grondstations_{DATE_TAG}.csv"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def download(url: str, params: dict) -> str:
    """POST naar de KNMI-API en geef de tekstrespons terug (of stop bij fout)."""
    try:
        r = requests.post(url, data=params, timeout=300)
    except requests.RequestException as exc:
        raise SystemExit(f"FOUT: netwerkfout bij {url}: {exc}") from exc

    if r.status_code != 200:
        raise SystemExit(f"FOUT: HTTP {r.status_code} bij {url}\n{r.text[:300]}")
    if r.text.strip().startswith("<!DOCTYPE"):
        raise SystemExit(f"FOUT: HTML i.p.v. data van {url} (verzoek te groot?)")
    if not r.text.strip():
        raise SystemExit(f"FOUT: lege respons van {url}")
    return r.text


def parse_knmi(text: str, value_col: str) -> pd.DataFrame:
    """
    Parse KNMI-CSV (met #-commentaarheaders) naar een lange DataFrame met
    kolommen STN, YYYYMMDD, (HH,) <value_col>. Kolommen worden op naam
    geselecteerd, zodat extra kolommen (bv. SX) genegeerd worden.
    """
    header_line = None
    for ln in text.splitlines():
        if ln.startswith("#") and "STN" in ln and "YYYYMMDD" in ln:
            header_line = ln.lstrip("# ").strip()
            break
    if header_line is None:
        raise SystemExit("FOUT: geen dataheader (STN,YYYYMMDD,...) in respons")

    col_names = [c.strip() for c in header_line.split(",")]
    rows = [
        [v.strip() for v in ln.split(",")]
        for ln in text.splitlines()
        if not ln.startswith("#") and ln.strip()
    ]
    if not rows:
        raise SystemExit("FOUT: respons bevat geen datalijnen")

    df = pd.DataFrame(rows, columns=col_names)
    keep = ["STN", "YYYYMMDD"] + (["HH"] if "HH" in df.columns else []) + [value_col]
    df = df[keep].copy()
    df["STN"] = df["STN"].astype(int)
    df["YYYYMMDD"] = df["YYYYMMDD"].astype(int)
    if "HH" in df.columns:
        df["HH"] = df["HH"].astype(int)
    df[value_col] = pd.to_numeric(df[value_col], errors="coerce")  # leeg -> NaN
    return df


def existing_stations(path: Path, index_cols: list[str]) -> list[str]:
    """Kolomnamen (stations) van een bestaand breed-bestand, in bestandsvolgorde."""
    head = pd.read_csv(path, nrows=1)
    return [c for c in head.columns if c not in index_cols]


def combine_and_save(existing_path: Path, new_rows: pd.DataFrame, out_path: Path,
                     label: str) -> pd.DataFrame:
    """Lees bestaand breed-bestand, plak de nieuwe rij(en) eronder, schrijf weg."""
    existing = pd.read_csv(existing_path)
    combined = pd.concat([existing, new_rows[existing.columns]], ignore_index=True)
    combined.to_csv(out_path, index=False)
    print(f"  {label}: {existing.shape[0]} -> {combined.shape[0]} rijen  "
          f"({combined.shape[1]} kolommen)  -> {out_path.name}")
    return combined


# ---------------------------------------------------------------------------
# AWS
# ---------------------------------------------------------------------------
def process_aws() -> dict:
    print("=" * 70)
    print("AWS-uurneerslag (RH) — 2019-01-01")
    print("=" * 70)

    text = download(AWS_URL, {"start": DATE, "end": DATE,
                              "stns": "ALL", "vars": "RH", "fmt": "csv"})
    AWS_RAW_2019.write_text(text, encoding="utf-8")
    print(f"  Ruwe download opgeslagen: {AWS_RAW_2019.name}")

    long = parse_knmi(text, "RH")
    wide = long.pivot_table(index=["YYYYMMDD", "HH"], columns="STN",
                            values="RH", aggfunc="first")
    wide.columns = [str(c) for c in wide.columns]
    stn_2019 = list(wide.columns)
    wide = wide.reset_index()

    hist = existing_stations(AWS_BREED_IN, ["YYYYMMDD", "HH"])
    nieuw_niet_opgenomen = sorted(set(stn_2019) - set(hist), key=int)
    hist_zonder_2019 = sorted(set(hist) - set(stn_2019), key=int)

    # Uitlijnen op historische kolomset (ontbrekende -> NaN), kolomvolgorde = historie
    new_breed = wide.reindex(columns=["YYYYMMDD", "HH"] + hist)

    print(f"  Nieuwe rijen: {new_breed.shape[0]} (uur 1-24)  |  stations uitgelijnd: {len(hist)}")
    print(f"  2019-stations NIET opgenomen (niet in historie): {nieuw_niet_opgenomen}")
    print(f"  Historische stations zonder 2019-data (-> NaN): {hist_zonder_2019}")

    print("\n  Wegschrijven gecombineerd AWS-breedbestand:")
    combine_and_save(AWS_BREED_IN, new_breed, AWS_BREED_OUT, "breed")

    n_trace = int((new_breed[hist] == -1).sum().sum())
    n_nan = int(new_breed[hist].isna().sum().sum())
    print(f"  In 2019-rijen: {n_trace} trace(-1)-waarden, {n_nan} ontbrekend (NaN).")

    return {"bron": "AWS", "nieuwe_rijen": new_breed.shape[0],
            "stations_uitgelijnd": len(hist),
            "nieuwe_stations_niet_opgenomen": ";".join(nieuw_niet_opgenomen),
            "historische_stations_zonder_data": ";".join(hist_zonder_2019),
            "trace_waarden": n_trace, "nan_waarden": n_nan}


# ---------------------------------------------------------------------------
# Handregenmeters
# ---------------------------------------------------------------------------
def process_hand() -> dict:
    print("\n" + "=" * 70)
    print("Handregenmeters (RD) — 2019-01-01")
    print("=" * 70)

    text = download(HAND_URL, {"start": DATE, "end": DATE,
                               "stns": "ALL", "fmt": "csv"})
    HAND_RAW_2019.write_text(text, encoding="utf-8")
    print(f"  Ruwe download opgeslagen: {HAND_RAW_2019.name}")

    long = parse_knmi(text, "RD")
    wide = long.pivot_table(index="YYYYMMDD", columns="STN",
                            values="RD", aggfunc="first")
    wide.columns = [str(c) for c in wide.columns]
    stn_2019 = list(wide.columns)
    wide = wide.reset_index()

    hist = existing_stations(HAND_BREED_IN, ["YYYYMMDD"])
    nieuw_niet_opgenomen = sorted(set(stn_2019) - set(hist), key=int)
    hist_zonder_2019 = sorted(set(hist) - set(stn_2019), key=int)

    new_breed = wide.reindex(columns=["YYYYMMDD"] + hist)

    print(f"  Nieuwe rijen: {new_breed.shape[0]} (1 dag)  |  stations uitgelijnd: {len(hist)}")
    print(f"  2019-stations NIET opgenomen (niet in historie): {nieuw_niet_opgenomen}")
    print(f"  Historische stations zonder 2019-data (-> NaN): {len(hist_zonder_2019)} "
          f"stations, bv. {hist_zonder_2019[:10]}")

    print("\n  Wegschrijven gecombineerd hand-breedbestand:")
    combine_and_save(HAND_BREED_IN, new_breed, HAND_BREED_OUT, "breed")

    n_trace = int((new_breed[hist] == -1).sum().sum())
    n_nan = int(new_breed[hist].isna().sum().sum())
    print(f"  In 2019-rij: {n_trace} trace(-1)-waarden, {n_nan} ontbrekend (NaN).")

    return {"bron": "hand", "nieuwe_rijen": new_breed.shape[0],
            "stations_uitgelijnd": len(hist),
            "nieuwe_stations_niet_opgenomen": ";".join(nieuw_niet_opgenomen),
            "historische_stations_zonder_data": ";".join(hist_zonder_2019),
            "trace_waarden": n_trace, "nan_waarden": n_nan}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    samenvatting = [process_aws(), process_hand()]

    pd.DataFrame(samenvatting).to_csv(CHECK_FILE, index=False)
    print("\n" + "=" * 70)
    print(f"Verificatie-overzicht opgeslagen: {CHECK_FILE.name}")
    print("=" * 70)
    print(pd.DataFrame(samenvatting).to_string(index=False))
    print("\nKlaar. Bestaande *_2013_2018-bestanden zijn ongewijzigd gebleven.")
