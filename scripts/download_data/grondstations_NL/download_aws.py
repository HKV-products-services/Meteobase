"""
download_aws.py

Downloads KNMI AWS hourly rainfall data (2013-2018) from the uurgegevens API,
reshapes to wide format (one column per station), and saves as CSV.

Steps:
  1. Test API connection (one-day request)
  2. Download full dataset 2013-2018 in 85-day chunks → output/aws_uur_raw.csv
  3. Parse raw CSV and reshape to wide format
  4. Save wide CSV → output/aws_uur_breed_2013_2018.csv
"""

import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
API_URL    = "https://www.daggegevens.knmi.nl/klimatologie/uurgegevens"
OUTPUT_DIR = Path(r"<PATH_TO_DATA>\output")
RAW_FILE   = OUTPUT_DIR / "aws_uur_raw.csv"
WIDE_FILE  = OUTPUT_DIR / "aws_uur_breed_2013_2018.csv"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

CHUNK_DAYS = 85  # API returns HTML for requests >= 87 days; stay safely below


def post(params: dict) -> requests.Response:
    return requests.post(API_URL, data=params, timeout=300)


def date_chunks(start: date, end: date, chunk_days: int):
    """Yield (chunk_start, chunk_end) date pairs covering start..end."""
    cur = start
    while cur <= end:
        yield cur, min(cur + timedelta(days=chunk_days - 1), end)
        cur += timedelta(days=chunk_days)


def first_data_lines(text: str, n: int) -> list[str]:
    """Return first n non-comment, non-blank lines."""
    result = []
    for ln in text.splitlines():
        if not ln.startswith("#") and ln.strip():
            result.append(ln)
            if len(result) == n:
                break
    return result


# ---------------------------------------------------------------------------
# STEP 1 — Test the API connection
# ---------------------------------------------------------------------------
def step1_test_connection() -> None:
    print("=" * 60)
    print("STEP 1 — Test API connection")
    print("=" * 60)

    r = post({"start": "20130101", "end": "20130101",
              "stns": "ALL", "vars": "RH", "fmt": "csv"})

    print(f"HTTP status: {r.status_code}")

    if r.status_code != 200:
        print(f"ERROR: unexpected status {r.status_code}")
        print(r.text[:500])
        sys.exit(1)

    if not r.text.strip():
        print("ERROR: empty response")
        sys.exit(1)

    lines = first_data_lines(r.text, 10)
    if not lines:
        print("ERROR: response contains no data lines")
        print("Full response (first 500 chars):")
        print(r.text[:500])
        sys.exit(1)

    print(f"\nFirst 10 data lines:")
    for ln in lines:
        print(f"  {ln}")

    print("\nStep 1 OK\n")


# ---------------------------------------------------------------------------
# STEP 2 — Download full dataset 2013-2018
# ---------------------------------------------------------------------------
def step2_download_raw() -> None:
    print("=" * 60)
    print("STEP 2 — Download full dataset 2013-2018")
    print("=" * 60)

    start_date = date(2013, 1, 1)
    end_date   = date(2018, 12, 31)
    chunks     = list(date_chunks(start_date, end_date, CHUNK_DAYS))
    print(f"API limit: {CHUNK_DAYS} days/request  ->  {len(chunks)} chunks\n")

    first_chunk = True
    total_data_lines = 0

    with RAW_FILE.open("w", encoding="utf-8") as out_fh:
        for i, (cs, ce) in enumerate(chunks, 1):
            print(f"  Chunk {i}/{len(chunks)}: {cs} – {ce} ...", end=" ", flush=True)

            if i > 1:
                time.sleep(1)  # avoid rate-limiting between requests

            r = post({"start": cs.strftime("%Y%m%d"), "end": ce.strftime("%Y%m%d"),
                      "stns": "ALL", "vars": "RH", "fmt": "csv"})

            if r.status_code != 200 or r.text.strip().startswith("<!DOCTYPE"):
                print(f"\nERROR: chunk {i} returned HTTP {r.status_code} or HTML")
                print(r.text[:300])
                sys.exit(1)

            lines = r.text.splitlines(keepends=True)
            chunk_data = 0
            for ln in lines:
                is_comment = ln.startswith("#")
                is_data    = not is_comment and ln.strip()
                if first_chunk:
                    out_fh.write(ln)
                elif is_data:
                    out_fh.write(ln)
                if is_data:
                    total_data_lines += 1
                    chunk_data += 1

            first_chunk = False
            print(f"ok  ({chunk_data:,} rows, {total_data_lines:,} total)")

    size_mb = RAW_FILE.stat().st_size / 1e6
    print(f"\nFile saved: {RAW_FILE}  ({size_mb:.1f} MB)")
    print(f"Total data lines: {total_data_lines:,}")

    if RAW_FILE.stat().st_size == 0:
        print("ERROR: file is empty")
        sys.exit(1)

    if size_mb < 50:
        print(f"ERROR: file is only {size_mb:.1f} MB — expected at least 50 MB")
        sys.exit(1)

    data_lines = []
    with RAW_FILE.open(encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            if not ln.startswith("#") and ln.strip():
                data_lines.append(ln.rstrip())
                if len(data_lines) == 5:
                    break

    print("\nFirst 5 data lines:")
    for ln in data_lines:
        print(f"  {ln}")

    print("\nStep 2 OK\n")


# ---------------------------------------------------------------------------
# STEP 3 — Parse raw CSV and reshape to wide format
# ---------------------------------------------------------------------------
def step3_reshape() -> pd.DataFrame:
    print("=" * 60)
    print("STEP 3 — Parse and reshape to wide format")
    print("=" * 60)

    header_line = None
    with RAW_FILE.open(encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            if ln.startswith("#") and "STN" in ln and "YYYYMMDD" in ln:
                header_line = ln.lstrip("# ").strip()
                break

    if header_line is None:
        print("ERROR: could not find data header line in raw file")
        sys.exit(1)

    col_names = [c.strip() for c in header_line.split(",")]
    print(f"Columns detected: {col_names}")

    print("Reading data rows ...")
    rows = []
    with RAW_FILE.open(encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            if not ln.startswith("#") and ln.strip():
                rows.append([v.strip() for v in ln.split(",")])

    print(f"Raw rows read: {len(rows):,}")

    df = pd.DataFrame(rows, columns=col_names)
    df["STN"]      = df["STN"].astype(int)
    df["YYYYMMDD"] = df["YYYYMMDD"].astype(int)
    df["HH"]       = df["HH"].astype(int)
    df["RH"]       = pd.to_numeric(df["RH"], errors="coerce")

    print(f"\nRaw dataframe shape: {df.shape}")
    print("First 3 rows:")
    print(df.head(3).to_string(index=False))

    print("\nPivoting to wide format ...")
    try:
        wide = df.pivot_table(
            index=["YYYYMMDD", "HH"],
            columns="STN",
            values="RH",
            aggfunc="first",
        )
    except Exception as exc:
        print(f"ERROR during pivot: {exc}")
        print(df.head(10).to_string())
        sys.exit(1)

    wide.columns = [str(c) for c in wide.columns]
    wide.columns.name = None
    wide = wide.reset_index()

    print(f"\nWide dataframe shape: {wide.shape}")
    print("First 3 rows:")
    print(wide.iloc[:3, :8].to_string(index=False))

    expected_rows = 2191 * 24  # 2013-2018 incl. leap year 2016 = 52584
    if wide.shape[0] < expected_rows * 0.95:
        print(f"WARNING: expected ~{expected_rows} rows, got {wide.shape[0]}")

    print("\nStep 3 OK\n")
    return wide


# ---------------------------------------------------------------------------
# STEP 4 — Save wide CSV
# ---------------------------------------------------------------------------
def step4_save(wide: pd.DataFrame) -> None:
    print("=" * 60)
    print("STEP 4 — Save wide CSV")
    print("=" * 60)

    wide.to_csv(WIDE_FILE, index=False)

    size_mb = WIDE_FILE.stat().st_size / 1e6
    rows, cols = wide.shape
    print(f"Saved to: {WIDE_FILE}")
    print(f"File size: {size_mb:.1f} MB")
    print(f"Rows: {rows:,}  |  Columns: {cols}")

    print("\nStep 4 OK")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    step1_test_connection()
    step2_download_raw()
    wide = step3_reshape()
    step4_save(wide)
