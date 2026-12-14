"""
Consistent 2014 statistics for the summary figures (all runs with edge scaling, --fill NA).

Variants (output/2014_data_01h_gabella_<NAME>.dat):
  A            A_edge_NA                     part A only
  A+B          AB_edge_NA                    part A + part B
  A+static     A_edge_static_exc_NA          part A + static mask (freq > 0.1 and excess >= 1.1)
  final        A_edge_static_exc_prot16_NA   A+static + --protect-wet 16  (= agreed final approach)

Same definitions as check_all_years.py: a cell-hour is "set to NA" when the input is a number and
the output is NA; volume removed = sum of those input values / total; wet cell-hours NA = those with
input > 0 / all wet cell-hours.
Writes analysis/final_per_cell_2014.csv and analysis/final_per_month_2014.csv.

usage: python final_stats_2014.py [data_dir]                  everything (parallel over hour blocks)
       python final_stats_2014.py data_dir --block i n parts  only block i of n -> parts/block_i.npz
       python final_stats_2014.py data_dir --combine parts    combine the blocks
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import islice

import numpy as np
import pandas as pd

DATA = sys.argv[1] if len(sys.argv) > 1 else "Z:/PR/5635_10/gabella/"
VARIANTS = {"A": "A_edge_NA", "A+B": "AB_edge_NA",
            "A+static": "A_edge_static_exc_NA", "final": "A_edge_static_exc_prot16_NA"}
NIGHT = {0, 1, 2, 3, 4, 5, 6, 7, 8, 21, 22, 23}  # UTC, same as investigate_hours_hotspots.py
NHOURS = 8760


def parse(line):
    return np.array(line.rstrip(b"\r\n").replace(b"NA", b"nan").split(b","), dtype=float)


def run_block(i, n, parts):
    """Hours [i*NHOURS//n, (i+1)*NHOURS//n) for all variants; arrays in 0.01 mm."""
    t0, t1 = i * NHOURS // n, (i + 1) * NHOURS // n
    times = pd.to_datetime(pd.read_csv(DATA + "2014_datetimes.dat").iloc[:, 0])
    files = [open(DATA + "2014_data_01h.dat", "rb")] + \
            [open(DATA + f"output/2014_data_01h_gabella_{v}.dat", "rb") for v in VARIANTS.values()]
    nv = len(VARIANTS)
    out = None
    for t, lines in enumerate(zip(*[islice(f, t0, t1) for f in files]), start=t0):
        night, mon = int(times[t].hour in NIGHT), times[t].month - 1
        a = parse(lines[0])
        if out is None:
            nc = len(a)
            out = dict(tot=np.zeros(nc), wet=np.zeros((2, nc), int), mtot=np.zeros(12),
                       rem=np.zeros((nv, nc)), nfl=np.zeros((nv, 2, nc), int), mrem=np.zeros((nv, 12)))
        out["tot"] += np.nan_to_num(a)
        out["wet"][night] += a > 0
        out["mtot"][mon] += np.nansum(a)
        for k, lb in enumerate(lines[1:]):
            if lb == lines[0]:
                continue
            b = parse(lb)
            fl = np.isnan(b) & ~np.isnan(a)
            out["rem"][k][fl] += a[fl]
            out["nfl"][k, night] += fl & (a > 0)   # static cells: dry hours are NA too, not counted
            out["mrem"][k, mon] += a[fl].sum()
    for f in files:
        f.close()
    os.makedirs(parts, exist_ok=True)
    np.savez(os.path.join(parts, f"block_{i}.npz"), **out)


def combine(parts):
    blocks = [np.load(os.path.join(parts, f)) for f in sorted(os.listdir(parts)) if f.endswith(".npz")]
    r = {k: sum(b[k] for b in blocks) for k in blocks[0].files}
    s = 0.01  # 0.01 mm -> mm
    cells = pd.read_csv(DATA + "cells_hires_RD_all.dat", sep="\t")
    land = cells[cells.land == 1].reset_index(drop=True)[["cellnr", "rdx", "rdy"]]
    land["total_mm"] = r["tot"] * s
    land["n_wet_day"], land["n_wet_night"] = r["wet"][0], r["wet"][1]
    land["n_wet"] = land.n_wet_day + land.n_wet_night
    month = pd.DataFrame({"month": range(1, 13), "total_mm": r["mtot"] * s})
    for k, key in enumerate(VARIANTS):
        land[f"removed_mm_{key}"] = r["rem"][k] * s
        land[f"nflag_day_{key}"], land[f"nflag_night_{key}"] = r["nfl"][k, 0], r["nfl"][k, 1]
        land[f"nflag_{key}"] = r["nfl"][k].sum(0)
        month[f"removed_mm_{key}"] = r["mrem"][k] * s
    here = os.path.dirname(os.path.abspath(__file__))
    land.to_csv(os.path.join(here, "final_per_cell_2014.csv"), index=False)
    month.to_csv(os.path.join(here, "final_per_month_2014.csv"), index=False)
    print(f"blocks: {len(blocks)}")
    for key in VARIANTS:
        print(f"{key:9s} volume removed {100 * land[f'removed_mm_{key}'].sum() / land.total_mm.sum():.3f} %, "
              f"wet cell-hours NA {100 * land[f'nflag_{key}'].sum() / land.n_wet.sum():.3f} %")


if __name__ == "__main__":
    if "--block" in sys.argv:
        j = sys.argv.index("--block")
        run_block(int(sys.argv[j + 1]), int(sys.argv[j + 2]), sys.argv[j + 3])
    elif "--combine" in sys.argv:
        combine(sys.argv[sys.argv.index("--combine") + 1])
    else:
        n, parts = 8, os.path.join(os.path.dirname(os.path.abspath(__file__)), "_parts_2014")
        with ProcessPoolExecutor(4) as ex:
            list(ex.map(run_block, range(n), [n] * n, [parts] * n))
        combine(parts)
