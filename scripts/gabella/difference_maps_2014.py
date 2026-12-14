"""
Difference maps 2014: no filter vs Gabella part A, A+B, and both with static clutter mask
(all runs with --fill NA). Removed rain per cell = sum of original values where the
filtered file has NA and the original not.
"""
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm

DATA = "Z:/PR/5635_10/gabella/"
ORIG = DATA + "2014_data_01h.dat"
RUNS = DATA + "output/2014_data_01h_gabella_{}.dat"
import sys

# optional argument: suffix of the run names, e.g. "edge" for the runs with edge scaling
SUFFIX = f"_{sys.argv[1]}" if len(sys.argv) > 1 else ""
VARIANTS = {"A": f"A{SUFFIX}_NA", "A+B": f"AB{SUFFIX}_NA", "A + statisch": f"A{SUFFIX}_static_NA",
            "A+B + statisch": f"AB{SUFFIX}_static02_NA"}
# static threshold: 0.1 for A, 0.2 for A+B (its flag frequency is about twice as high);
# AB_static_NA (threshold 0.1, 1167 cells, 3.1 % of volume) was too aggressive
LOC = "X:/Historisch/Meteobase/berekening_rasters/locations/"
OUT = "D:/5635.10/gabella/"

parse = lambda l: np.array(l.rstrip("\r\n").replace("NA", "nan").split(","), dtype=float)
cells = pd.read_csv(DATA + "cells_hires_RD_all.dat", sep="\t", usecols=range(10))
land = cells[cells.land == 1].reset_index(drop=True)

files = [open(ORIG)] + [open(RUNS.format(v)) for v in VARIANTS.values()]
total = np.zeros(len(land))
removed = {k: np.zeros(len(land)) for k in VARIANTS}
n_rem = {k: np.zeros(len(land), dtype=np.int32) for k in VARIANTS}
try:
    for lines in zip(*files):
        o = parse(lines[0])
        total += np.nan_to_num(o)
        for k, line in zip(VARIANTS, lines[1:]):
            if line == lines[0]:
                continue
            gone = np.isnan(parse(line)) & ~np.isnan(o)
            removed[k] += np.where(gone, o, 0.0)
            n_rem[k] += gone & (o > 0)
finally:
    for f in files:
        f.close()

land["total_mm"] = total / 100
for k in VARIANTS:
    land[f"removed_{k}_mm"] = removed[k] / 100
    land[f"nflag_{k}"] = n_rem[k]
land.to_csv(OUT + f"analysis/difference_per_cell_2014{SUFFIX}.csv", index=False)

print(f"original: mean annual total {land.total_mm.mean():.0f} mm")
for k, v in VARIANTS.items():
    r = land[f"removed_{k}_mm"]
    static = pd.read_csv(RUNS.format(v).replace(".dat", "_staticmask.csv")) if "statisch" in k else []
    print(f"{k:15s}: removed {100 * r.sum() / land.total_mm.sum():.2f}% of volume, mean {r.mean():.2f} mm/cell, "
          f"max {r.max():.0f} mm, wet cell-hours set to NA {int(land[f'nflag_{k}'].sum())}, static cells {len(static)}")

# ---- maps -------------------------------------------------------------------------------
panels = [
    ("total_mm", "Geen filter: jaarsom 2014 [mm]", "Blues", None),
    ("removed_A_mm", "Verwijderd door A [mm]", "magma_r", "log"),
    ("removed_A+B_mm", "Verwijderd door A+B [mm]", "magma_r", "log"),
    ("extra_B", "Extra verwijderd door B (A+B − A) [mm]", "magma_r", "log"),
    ("extra_static_A", "Extra door statisch masker (A) [mm]", "magma_r", "log"),
    ("extra_static_AB", "Extra door statisch masker (A+B) [mm]", "magma_r", "log"),
]
land["extra_B"] = land["removed_A+B_mm"] - land["removed_A_mm"]
land["extra_static_A"] = land["removed_A + statisch_mm"] - land["removed_A_mm"]
land["extra_static_AB"] = land["removed_A+B + statisch_mm"] - land["removed_A+B_mm"]
fig, ax = plt.subplots(2, 3, figsize=(20, 15))
for a, (col, title, cmap, scale) in zip(ax.ravel(), panels):
    v = land[col]
    a.scatter(land.rdx, land.rdy, s=0.6, c="0.9")
    if scale == "log":
        s = land[v > 0.01].assign(v=v).sort_values("v")
        sc = a.scatter(s.rdx, s.rdy, s=0.8, c=s.v, cmap=cmap, norm=LogNorm(0.1, 100))
        title += f"\nsom {v.sum() / land.total_mm.sum() * 100:.2f}% van volume, gem. {v.mean():.2f} mm"
    else:
        sc = a.scatter(land.rdx, land.rdy, s=0.8, c=v, cmap=cmap, vmin=v.quantile(0.005), vmax=v.quantile(0.995))
    plt.colorbar(sc, ax=a, shrink=0.7)
    a.set_title(title, fontsize=11)
    a.set_aspect("equal"); a.set_xticks([]); a.set_yticks([])
plt.tight_layout()
plt.savefig(OUT + f"figures/gabella_2014_difference_maps{SUFFIX}.png", dpi=90)
