"""
Map per year (2013-2018): Meteobase cluttermap v3 vs static mask of the final approach, with the
part A flag frequency (pass 1) faintly in the background.  -> figures/final_7_masks_per_year.png

Meteobase cluttermap per cell from hotspots_2014_partA.csv (column meteobase_clutter, derived from
cluttermap_hires_v3.dat with the orientation check in clutter_maps_2014.py).

usage: python masks_per_year.py [output_dir]      (default Z:/PR/5635_10/gabella/output/)
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap

OUT = sys.argv[1] if len(sys.argv) > 1 else "Z:/PR/5635_10/gabella/output/"
NAME = "A_edge_static_exc_prot16_NA"
YEARS = [2013, 2014, 2015, 2016, 2017, 2018]

mb = pd.read_csv("hotspots_2014_partA.csv", usecols=["cellnr", "rdx", "rdy", "meteobase_clutter"])
mb["meteobase_clutter"] = mb.meteobase_clutter.fillna(False).astype(bool)

x0, y0 = mb.rdx.min(), mb.rdy.min()
ix = ((mb.rdx - x0) // 1000).astype(int).to_numpy()
iy = ((mb.rdy - y0) // 1000).astype(int).to_numpy()
shape = (iy.max() + 1, ix.max() + 1)
KW = dict(origin="lower", interpolation="nearest",
          extent=[x0 - 500, x0 + shape[1] * 1000 - 500, y0 - 500, y0 + shape[0] * 1000 - 500])


def grid(v):
    g = np.full(shape, np.nan)
    g[iy, ix] = np.asarray(v, dtype=float)
    return g


def pass1(y):
    f = ("2014_data_01h_gabella_A_edge_static_exc_NA_clutterfreq.csv" if y == 2014
         else f"{y}_data_01h_gabella_{NAME}_clutterfreq_pass1.csv")
    return pd.read_csv(OUT + f).set_index("cellnr").loc[mb.cellnr]


CAT = ListedColormap(["#2c7bb6", "#d7191c", "#7b3294"])  # Meteobase only, static only, both
fig, axs = plt.subplots(2, 3, figsize=(17, 12.5), gridspec_kw=dict(wspace=0.03, hspace=0.08))
for ax, y in zip(axs.flat, YEARS):
    freq = pass1(y).freq.to_numpy()
    static = mb.cellnr.isin(pd.read_csv(OUT + f"{y}_data_01h_gabella_{NAME}_staticmask.csv").cellnr).to_numpy()
    met = mb.meteobase_clutter.to_numpy()
    cat = np.select([met & static, static, met], [2, 1, 0], np.nan)
    im = ax.imshow(grid(freq), cmap="Greys", vmin=0, vmax=0.1, alpha=0.6, **KW)
    ax.imshow(grid(cat), cmap=CAT, vmin=-0.5, vmax=2.5, **KW)
    ax.set_title(f"{y}: static {static.sum()} (of which {(static & met).sum()} also Meteobase)", fontsize=11)
    ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
for col, lab in zip(CAT.colors, [f"Meteobase cluttermap v3 only", "static mask only (final approach)",
                                 "both"]):
    axs[0, 0].plot([], [], "s", color=col, ms=9, label=lab)
axs[0, 0].legend(loc="lower left", fontsize=9, title=f"Meteobase: {mb.meteobase_clutter.sum()} cells",
                 title_fontsize=9)
cb = fig.colorbar(im, ax=axs, shrink=0.4, extend="max", pad=0.02)
cb.set_label("background: fraction of wet hours flagged by part A (pass 1)")
fig.suptitle("Static mask (freq > 0.1 and excess ≥ 1.1) vs Meteobase cluttermap, per year", fontsize=14)
fig.savefig("../figures/final_7_masks_per_year.png", dpi=110, bbox_inches="tight")

for y in YEARS:
    s = set(pd.read_csv(OUT + f"{y}_data_01h_gabella_{NAME}_staticmask.csv").cellnr)
    m = set(mb.cellnr[mb.meteobase_clutter])
    print(y, "static", len(s), "both", len(s & m), "Meteobase-only", len(m - s))
