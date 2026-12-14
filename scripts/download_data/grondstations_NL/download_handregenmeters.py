"""
download_handregenmeters.py

Downloads KNMI manual rain-gauge (handregenmeters) daily data (2013-2018)
from the monv/reeksen API, one station at a time, and reshapes to wide format.

Steps:
  1. Test API connection (station 10, 2-day window)
  2. Test parsing for a single station
  3. Download all stations 1-999 → output/raw/monv_stn{nr:03d}_2013_2018.csv
  4. Parse all raw files and reshape to wide format
  5. Save wide CSV → output/handregenmeters_breed_2013_2018.csv

Note on station 820: the task spec referenced STN 820 (Teteringen) for the
connection test, but that station has no measurement data in 2013-2018.
STN 10 (Hollum) is used instead as it is the first station in the metadata
known to have data.

Note on the API: non-existent station numbers return HTTP 500. Existing stations
that were not operational in 2013-2018 return HTTP 200 with zero data lines.
"""

import sys
import time
from pathlib import Path

import pandas as pd
import requests
from tqdm import tqdm

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
API_URL    = "https://www.daggegevens.knmi.nl/klimatologie/monv/reeksen"
OUTPUT_DIR = Path(r"<PATH_TO_DATA>\output")
RAW_DIR    = OUTPUT_DIR / "raw"
WIDE_FILE  = OUTPUT_DIR / "handregenmeters_breed_2013_2018.csv"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
RAW_DIR.mkdir(parents=True, exist_ok=True)


def post(params: dict) -> requests.Response:
    return requests.post(API_URL, data=params, timeout=60)


def data_lines(text: str) -> list[str]:
    """Return non-comment, non-blank lines."""
    return [ln for ln in text.splitlines() if not ln.startswith("#") and ln.strip()]


def parse_df(text: str) -> pd.DataFrame | None:
    """
    Parse raw CSV text into a DataFrame with columns STN, YYYYMMDD, RD.
    Returns None if the header line cannot be found.
    """
    header_line = None
    for ln in text.splitlines():
        if ln.startswith("#") and "STN" in ln and "YYYYMMDD" in ln:
            header_line = ln.lstrip("# ").strip()
            break
    if header_line is None:
        return None

    col_names = [c.strip() for c in header_line.split(",")]
    rows = []
    for ln in text.splitlines():
        if not ln.startswith("#") and ln.strip():
            rows.append([v.strip() for v in ln.split(",")])

    if not rows:
        return None

    df = pd.DataFrame(rows, columns=col_names)
    # Keep only the columns we need
    keep = [c for c in ["STN", "YYYYMMDD", "RD"] if c in df.columns]
    df = df[keep].copy()
    df["STN"]      = df["STN"].astype(int)
    df["YYYYMMDD"] = df["YYYYMMDD"].astype(int)
    df["RD"]       = pd.to_numeric(df["RD"], errors="coerce")
    return df


# ---------------------------------------------------------------------------
# STEP 1 — Test the API connection for a single known station
# ---------------------------------------------------------------------------
def step1_test_connection() -> str:
    print("=" * 60)
    print("STEP 1 — Test API connection (STN 10)")
    print("=" * 60)
    print("Note: task spec said STN 820 but that station has no data in 2013.")
    print("Using STN 10 (Hollum) which is confirmed to have data.\n")

    r = post({"start": "20130101", "end": "20130102",
              "stns": "10", "fmt": "csv"})

    print(f"HTTP status: {r.status_code}")

    if r.status_code != 200:
        print(f"ERROR: unexpected status {r.status_code}")
        print(r.text[:500])
        sys.exit(1)

    if not r.text.strip():
        print("ERROR: empty response")
        sys.exit(1)

    dlines = data_lines(r.text)
    print(f"\nAll non-comment lines ({len(dlines)} total):")
    for ln in dlines:
        print(f"  {ln}")

    if not dlines:
        print("\nERROR: response contains no data lines")
        print("Full response:")
        print(r.text)
        sys.exit(1)

    print("\nStep 1 OK\n")
    return r.text


# ---------------------------------------------------------------------------
# STEP 2 — Test parsing for a single station
# ---------------------------------------------------------------------------
def step2_parse(raw: str) -> None:
    print("=" * 60)
    print("STEP 2 — Test parsing for a single station")
    print("=" * 60)

    df = parse_df(raw)

    if df is None:
        print("ERROR: could not parse response")
        print("Raw lines:")
        for ln in raw.splitlines():
            print(f"  {repr(ln)}")
        sys.exit(1)

    print(f"Dataframe shape: {df.shape}")
    print(df.to_string(index=False))

    print("\nStep 2 OK\n")


# ---------------------------------------------------------------------------
# STEP 3 — Download all stations 1-999
# ---------------------------------------------------------------------------
def step3_download_all() -> None:
    print("=" * 60)
    print("STEP 3 — Download all stations 1-999")
    print("=" * 60)
    print("Skipping existing files (restart-safe).")
    print("HTTP 500 = station does not exist — silently skipped.")
    print("No data lines = station not operational in 2013-2018 — skipped.\n")

    downloaded = 0
    skipped_exists = 0
    skipped_no_data = 0
    skipped_no_stn = 0

    for nr in tqdm(range(1, 1000), unit="stn"):
        out_file = RAW_DIR / f"monv_stn{nr:03d}_2013_2018.csv"

        if out_file.exists():
            skipped_exists += 1
            downloaded += 1  # count as available
            continue

        r = post({"start": "20130101", "end": "20181231",
                  "stns": str(nr), "fmt": "csv"})

        if r.status_code == 500:
            skipped_no_stn += 1
            continue

        if r.status_code != 200:
            tqdm.write(f"  WARNING: STN {nr} returned HTTP {r.status_code} — skipping")
            continue

        dlines = data_lines(r.text)
        if not dlines:
            skipped_no_data += 1
            continue

        out_file.write_text(r.text, encoding="utf-8")
        downloaded += 1

    print(f"\nStations with data (files saved/existed): {downloaded}")
    print(f"Skipped — file already existed:          {skipped_exists}")
    print(f"Skipped — station does not exist (500):  {skipped_no_stn}")
    print(f"Skipped — no data in 2013-2018:          {skipped_no_data}")

    if downloaded < 50:
        print(f"\nERROR: only {downloaded} stations downloaded — expected at least 50")
        sys.exit(1)

    print("\nStep 3 OK\n")


# ---------------------------------------------------------------------------
# STEP 4 — Parse and reshape to wide format
# ---------------------------------------------------------------------------
def step4_reshape() -> pd.DataFrame:
    print("=" * 60)
    print("STEP 4 — Parse and reshape to wide format")
    print("=" * 60)

    raw_files = sorted(RAW_DIR.glob("monv_stn*_2013_2018.csv"))
    print(f"Raw files found: {len(raw_files)}")

    frames = []
    for f in raw_files:
        df = parse_df(f.read_text(encoding="utf-8", errors="replace"))
        if df is not None and not df.empty:
            frames.append(df)

    if not frames:
        print("ERROR: no valid data files found")
        sys.exit(1)

    combined = pd.concat(frames, ignore_index=True)
    print(f"\nCombined dataframe shape: {combined.shape}")
    print("First 3 rows:")
    print(combined.head(3).to_string(index=False))

    print("\nPivoting to wide format ...")
    try:
        wide = combined.pivot_table(
            index="YYYYMMDD",
            columns="STN",
            values="RD",
            aggfunc="first",
        )
    except Exception as exc:
        print(f"ERROR during pivot: {exc}")
        print(combined.head(10).to_string())
        sys.exit(1)

    wide.columns = [str(c) for c in wide.columns]
    wide.columns.name = None
    wide = wide.reset_index()

    print(f"\nWide dataframe shape: {wide.shape}")
    print("First 3 rows:")
    print(wide.iloc[:3, :8].to_string(index=False))

    expected_rows = 2191  # 2013-2018 incl. leap year 2016
    if wide.shape[0] < expected_rows * 0.95:
        print(f"WARNING: expected ~{expected_rows} rows, got {wide.shape[0]}")

    print("\nStep 4 OK\n")
    return wide


# ---------------------------------------------------------------------------
# STEP 5 — Save wide CSV
# ---------------------------------------------------------------------------
def step5_save(wide: pd.DataFrame) -> None:
    print("=" * 60)
    print("STEP 5 — Save wide CSV")
    print("=" * 60)

    wide.to_csv(WIDE_FILE, index=False)

    size_mb = WIDE_FILE.stat().st_size / 1e6
    rows, cols = wide.shape
    print(f"Saved to: {WIDE_FILE}")
    print(f"File size: {size_mb:.1f} MB")
    print(f"Rows: {rows:,}  |  Columns: {cols}")

    print("\nStep 5 OK")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    raw  = step1_test_connection()
    step2_parse(raw)
    step3_download_all()
    wide = step4_reshape()
    step5_save(wide)
