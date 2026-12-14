"""
download_metadata_aws.py

Downloads KNMI AWS station metadata from the uurgegevens API.
Saves to output/metadata_aws_stations.csv.
"""

import re
import sys
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
API_URL     = "https://www.daggegevens.knmi.nl/klimatologie/uurgegevens"
PARAMS      = {"start": "20130101", "end": "20130101", "stns": "ALL", "vars": "RH", "fmt": "csv"}
OUTPUT_DIR  = Path(r"<PATH_TO_DATA>\output")
OUTPUT_FILE = OUTPUT_DIR / "metadata_aws_stations.csv"

# Regex: "# 209         4.518       52.465      0.00        IJmond"
# Groups: (STN) (LON) (LAT) (ALT) (NAME)
STATION_RE  = re.compile(
    r"^#\s+(\d+)\s+([\d.-]+)\s+([\d.-]+)\s+([\d.-]+)\s+(.+?)\s*$"
)

# ---------------------------------------------------------------------------
# STEP 1 — Test the API connection
# ---------------------------------------------------------------------------
def step1_fetch() -> str:
    """POST to the API, print status + comment lines, return raw text."""
    print("=" * 60)
    print("STEP 1 — Test API connection")
    print("=" * 60)

    response = requests.post(API_URL, data=PARAMS, timeout=60)
    print(f"HTTP status: {response.status_code}")

    if response.status_code != 200:
        print(f"ERROR: unexpected status code {response.status_code}")
        print(response.text[:500])
        sys.exit(1)

    raw = response.text
    if not raw.strip():
        print("ERROR: response is empty")
        sys.exit(1)

    comment_lines = [ln for ln in raw.splitlines() if ln.startswith("#")]
    if not comment_lines:
        print("ERROR: no comment lines found in response")
        print("First 500 chars of response:")
        print(raw[:500])
        sys.exit(1)

    print(f"\nComment lines ({len(comment_lines)} total):")
    for ln in comment_lines:
        print(ln)

    print("\nStep 1 OK\n")
    return raw


# ---------------------------------------------------------------------------
# STEP 2 — Identify and test the metadata regex
# ---------------------------------------------------------------------------
def step2_test_regex(raw: str) -> list[str]:
    """Apply STATION_RE to every comment line and report matches."""
    print("=" * 60)
    print("STEP 2 — Test metadata regex")
    print("=" * 60)
    print(f"Regex: {STATION_RE.pattern}\n")

    comment_lines = [ln for ln in raw.splitlines() if ln.startswith("#")]
    matched, unmatched = [], []

    for ln in comment_lines:
        if STATION_RE.match(ln):
            print(f"  MATCH:    {ln}")
            matched.append(ln)
        else:
            print(f"  NO MATCH: {ln}")
            unmatched.append(ln)

    print(f"\nMatched: {len(matched)}  |  Unmatched: {len(unmatched)}")

    if len(matched) < 10:
        print("\nWARNING: fewer than 10 stations matched — review the NO MATCH lines above.")
        print("Full raw comment block:")
        for ln in comment_lines:
            print(repr(ln))
        sys.exit(1)

    print("\nStep 2 OK\n")
    return matched


# ---------------------------------------------------------------------------
# STEP 3 — Extract and save metadata
# ---------------------------------------------------------------------------
def step3_save(matched_lines: list[str]) -> None:
    """Parse matched lines, write CSV, print summary."""
    print("=" * 60)
    print("STEP 3 — Extract and save metadata")
    print("=" * 60)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    rows = []
    for ln in matched_lines:
        m = STATION_RE.match(ln)
        if not m:
            continue
        stn  = int(m.group(1))
        lon  = float(m.group(2))
        lat  = float(m.group(3))
        alt  = float(m.group(4))
        name = m.group(5).strip()
        rows.append((stn, name, lon, lat, alt))

    rows.sort(key=lambda r: r[0])

    header = "STN,NAME,LON_east,LAT_north,ALT_m"
    lines  = [header] + [f"{stn},{name},{lon},{lat},{alt}" for stn, name, lon, lat, alt in rows]

    OUTPUT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Stations found: {len(rows)}")
    if len(rows) < 40:
        print("WARNING: fewer than 40 stations — check unmatched lines in Step 2 output.")

    print(f"\nSaved to: {OUTPUT_FILE}\n")
    print("CSV contents:")
    print("\n".join(lines))
    print("\nStep 3 OK")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    raw     = step1_fetch()
    matched = step2_test_regex(raw)
    step3_save(matched)
