"""
download_metadata_handregenmeters.py

Downloads KNMI manual rain-gauge (handregenmeters) station metadata
from the monv/reeksen API. Saves to output/metadata_handregenmeters.csv.

API behaviour note: the endpoint returns HTTP 500 if ANY station number in a
batch request does not exist. Because the set of valid station numbers is not
known in advance, each station is queried individually using a thread pool so
the total wall-clock time stays under ~20 s.
"""

import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from tqdm import tqdm

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
API_URL     = "https://www.daggegevens.knmi.nl/klimatologie/monv/reeksen"
OUTPUT_DIR  = Path(r"<PATH_TO_DATA>\output")
OUTPUT_FILE = OUTPUT_DIR / "metadata_handregenmeters.csv"
MAX_WORKERS = 20

# Regex: "# 820         Teteringen"
# Matches:  #  <whitespace>  <integer STN>  <whitespace>  <NAME starting with a letter>
# Excluded via negative lookahead: lines containing ':', ',' or the word 'NAME'
STATION_RE = re.compile(
    r"^#(?!.*[,:])(?!.*\bNAME\b)\s+(\d+)\s+([A-Za-z'].+?)\s*$"
)


def fetch(stns: str) -> tuple[int, str]:
    """POST one request; return (status_code, response_text)."""
    params = {
        "start": "20130101",
        "end":   "20130101",
        "stns":  stns,
        "fmt":   "csv",
    }
    r = requests.post(API_URL, data=params, timeout=60)
    return r.status_code, r.text


def comment_lines(raw: str) -> list[str]:
    return [ln for ln in raw.splitlines() if ln.startswith("#")]


def parse_stations(raw: str) -> list[tuple[int, str]]:
    """Return (STN, NAME) pairs from the comment block."""
    results = []
    for ln in comment_lines(raw):
        m = STATION_RE.match(ln)
        if m:
            results.append((int(m.group(1)), m.group(2).strip()))
    return results


def query_one(stn: int) -> tuple[int, str] | None:
    """
    Query a single station. Returns (STN, NAME) if found, None otherwise.
    HTTP 500 means the station does not exist — silently ignored.
    """
    status, raw = fetch(str(stn))
    if status != 200:
        return None
    matched = parse_stations(raw)
    return matched[0] if matched else None


# ---------------------------------------------------------------------------
# STEP 1 — Test the API connection for a single known station
# ---------------------------------------------------------------------------
def step1_fetch_single() -> str:
    print("=" * 60)
    print("STEP 1 — Test API connection (STN 820)")
    print("=" * 60)

    status, raw = fetch("820")
    print(f"HTTP status: {status}")

    if status != 200:
        print(f"ERROR: unexpected status code {status}")
        sys.exit(1)
    if not raw.strip():
        print("ERROR: response is empty")
        sys.exit(1)

    print(f"{len(raw.splitlines())} lines in response\n")
    for ln in raw.splitlines():
        print(ln)

    print("\nStep 1 OK\n")
    return raw


# ---------------------------------------------------------------------------
# STEP 2 — Identify and test the metadata regex
# ---------------------------------------------------------------------------
def step2_test_regex(raw: str) -> None:
    print("=" * 60)
    print("STEP 2 — Test metadata regex")
    print("=" * 60)
    print(f"Regex: {STATION_RE.pattern}\n")

    matched, unmatched = [], []
    for ln in comment_lines(raw):
        if STATION_RE.match(ln):
            print(f"  MATCH:    {ln}")
            matched.append(ln)
        else:
            print(f"  NO MATCH: {ln}")
            unmatched.append(ln)

    found_820 = any("820" in ln for ln in matched)
    if not found_820:
        print("\nERROR: station 820 / Teteringen was NOT matched.")
        print("Byte dump of comment lines containing '820':")
        for ln in comment_lines(raw):
            if "820" in ln:
                print(f"  {[hex(b) for b in ln.encode('utf-8')]}")
        sys.exit(1)

    print(f"\nMatched: {len(matched)}  |  Unmatched: {len(unmatched)}")
    print("\nStep 2 OK\n")


# ---------------------------------------------------------------------------
# STEP 3 — Test with a batch of known-valid stations (810–829)
# ---------------------------------------------------------------------------
def step3_batch_test() -> None:
    print("=" * 60)
    print("STEP 3 — Batch test with known-valid stations (810–829)")
    print("=" * 60)
    print("Note: the API returns HTTP 500 for batches containing any non-existent")
    print("station number. This test uses STN 810–829 which are all known to exist.\n")

    stns_str = ":".join(str(s) for s in range(810, 830))
    status, raw = fetch(stns_str)
    print(f"HTTP status: {status}")

    if status != 200:
        print(f"ERROR: batch request failed with HTTP {status}")
        print(raw[:500])
        sys.exit(1)

    print("\nComment lines:")
    for ln in comment_lines(raw):
        print(f"  {ln}")

    matched = parse_stations(raw)
    unmatched = [ln for ln in comment_lines(raw) if not STATION_RE.match(ln)]

    print(f"\nStations found: {len(matched)}")
    for stn, name in matched:
        print(f"  STN {stn:4d}  {name}")

    print(f"\nNon-matching comment lines ({len(unmatched)}):")
    for ln in unmatched:
        print(f"  {ln}")

    if len(matched) < 2:
        print("\nERROR: fewer than 2 stations found — batch parsing is broken.")
        print("Full raw response:")
        print(raw)
        sys.exit(1)

    print("\nStep 3 OK\n")


# ---------------------------------------------------------------------------
# STEP 4 — Download metadata for all stations 1–999 (parallel individual queries)
# ---------------------------------------------------------------------------
def step4_download_all() -> list[tuple[int, str]]:
    print("=" * 60)
    print("STEP 4 — Download all stations 1–999 (parallel, 20 workers)")
    print("=" * 60)
    print("HTTP 500 = station does not exist — silently skipped.\n")

    all_stations: dict[int, str] = {}

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(query_one, stn): stn for stn in range(1, 1000)}
        for future in tqdm(as_completed(futures), total=999, unit="stn"):
            result = future.result()
            if result is not None:
                stn, name = result
                all_stations[stn] = name

    result = sorted(all_stations.items())
    print(f"\nTotal unique stations found: {len(result)}")
    print("\nStep 4 OK\n")
    return result


# ---------------------------------------------------------------------------
# STEP 5 — Save metadata
# ---------------------------------------------------------------------------
def step5_save(stations: list[tuple[int, str]]) -> None:
    print("=" * 60)
    print("STEP 5 — Save metadata")
    print("=" * 60)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    header = "STN,NAME"
    lines  = [header] + [f"{stn},{name}" for stn, name in stations]
    OUTPUT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Rows written: {len(stations)}")
    if len(stations) < 50:
        print("WARNING: fewer than 50 stations found — review Step 4 output above.")

    print(f"Saved to: {OUTPUT_FILE}\n")
    print("CSV contents:")
    print("\n".join(lines))
    print("\nStep 5 OK")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    raw = step1_fetch_single()
    step2_test_regex(raw)
    step3_batch_test()
    stations = step4_download_all()
    step5_save(stations)
