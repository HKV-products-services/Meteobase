"""
What is left in the corrected annual sums? Ratio of each cell's annual total to its local median (8 km, robust:
cells >= 1.3x excluded from the median) for the raw input and the final exo2 output. A ratio map removes the
climatological gradient and shows clutter (> 1) and beam blockage / spokes (< 1). Counts per class per year.
"""
import sys

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm

sys.path.insert(0, "D:/5635.10/gabella")
from gabella_filter import local_excess

OUT = "D:/5635.10/gabella/"
TAG = sys.argv[1] if len(sys.argv) > 1 else "exo2_mean5"  # tag of annual_sums_<tag>.csv (annual_sums_maps.py)
d = pd.read_csv(OUT + f"analysis/annual_sums_{TAG}.csv")
YEARS = [2013, 2014, 2015, 2016, 2017, 2018]


def ratio(v):
    r = local_excess(d.rdx, d.rdy, v, exclude=np.zeros(len(v), bool), radius=8000)
    return local_excess(d.rdx, d.rdy, v, exclude=r >= 1.3, radius=8000)


rows = []
for y in YEARS:
    for k in ["raw", "cor"]:
        r = ratio(d[f"{k}_{y}"].to_numpy())
        d[f"r_{k}_{y}"] = r
        rows.append(dict(year=y, data=k, **{f">= {e}": int((r >= e).sum()) for e in (1.2, 1.3, 1.5, 2)},
                         **{f"<= {e}": int((r <= e).sum()) for e in (0.8, 0.7)},
                         excess_volume_pct=round(100 * np.clip(d[f"{k}_{y}"] * (1 - 1 / r), 0, None)[r >= 1.2].sum()
                                                 / d[f"{k}_{y}"].sum(), 2)))
t = pd.DataFrame(rows)
print(t.to_string(index=False))
t.to_csv(OUT + f"analysis/remaining_anomalies_{TAG}.csv", index=False)
d.to_csv(OUT + f"analysis/remaining_anomalies_per_cell_{TAG}.csv", index=False)

ix = ((d.rdx - d.rdx.min()) // 1000).astype(int); iy = ((d.rdy.max() - d.rdy) // 1000).astype(int)
ext = [(d.rdx.min() - 500) / 1000, (d.rdx.max() + 500) / 1000, (d.rdy.min() - 500) / 1000, (d.rdy.max() + 500) / 1000]
for ys in ([2014, 2018],):
    fig, ax = plt.subplots(len(ys), 2, figsize=(12, 7.2 * len(ys)))
    for row, y in zip(ax, ys):
        for a, k, ttl in zip(row, ["raw", "cor"], ["zonder correctie", f"met correctie ({TAG})"]):
            g = np.full((iy.max() + 1, ix.max() + 1), np.nan); g[iy, ix] = d[f"r_{k}_{y}"]
            im = a.imshow(g, extent=ext, cmap="RdBu_r", norm=TwoSlopeNorm(1, 0.6, 1.4))
            a.set_title(f"{y} {ttl}: cellen >= 1,3x lokaal: {int((d[f'r_{k}_{y}'] >= 1.3).sum())}", fontsize=10)
            a.set_xticks([]); a.set_yticks([]); a.set_facecolor("0.85")
    fig.colorbar(im, ax=ax, shrink=0.4, extend="both", location="bottom", pad=0.02,
                 label="jaarsom / lokale mediaan (8 km)")
    plt.savefig(OUT + f"figures/remaining_anomalies_2014_2018_{TAG}.png", dpi=80, bbox_inches="tight")
