"""
Why does 2018 have ~5x more static cells (854) than 2013-2017 (148-227)?

Compares the static mask and the pass-1 (unprotected) clutter statistics of 2018 with 2013-2017
(final settings A_edge_static_exc_prot16_NA; for 2014 the identical unprotected run
A_edge_static_exc_NA is used for pass 1).

Panels:
 a) static mask: 2018 only / 2018 and >= 1 other year / other years only
 b) freq 2018 - mean freq 2013-2017       (freq = n_clutter / n_wet)
 c) n_wet 2018 / mean n_wet 2013-2017     (dry year -> smaller denominator)
 d) n_clutter 2018 - mean 2013-2017       (more flagged hours in absolute terms?)

usage: python static_mask_2018_vs_other_years.py [data_dir]
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap, TwoSlopeNorm

OUT = sys.argv[1] if len(sys.argv) > 1 else "Z:/PR/5635_10/gabella/output/"
FIG = sys.argv[2] if len(sys.argv) > 2 else "../figures/gabella_static_mask_2018_vs_other_years.png"
NAME = "A_edge_static_exc_prot16_NA"
OTHER = [2013, 2014, 2015, 2016, 2017]


def pass1(y):
    if y == 2014:
        return pd.read_csv(OUT + "2014_data_01h_gabella_A_edge_static_exc_NA_clutterfreq.csv")
    return pd.read_csv(OUT + f"{y}_data_01h_gabella_{NAME}_clutterfreq_pass1.csv")


def static(y):
    return set(pd.read_csv(OUT + f"{y}_data_01h_gabella_{NAME}_staticmask.csv").cellnr)


base = pass1(2018).set_index("cellnr")[["rdx", "rdy"]]
f = {y: pass1(y).set_index("cellnr").loc[base.index] for y in OTHER + [2018]}
s = {y: static(y) for y in OTHER + [2018]}

mean = lambda col: np.mean([f[y][col].to_numpy() for y in OTHER], axis=0)
d_freq = f[2018]["freq"].to_numpy() - mean("freq")
r_wet = f[2018]["n_wet"].to_numpy() / mean("n_wet")
d_clut = f[2018]["n_clutter"].to_numpy() - mean("n_clutter")

n_other = np.array([sum(c in s[y] for y in OTHER) for c in base.index])
in18 = np.array([c in s[2018] for c in base.index])
cat = np.full(len(base), np.nan)
cat[~in18 & (n_other == 0)] = 0
cat[in18 & (n_other == 0)] = 1
cat[in18 & (n_other > 0)] = 2
cat[~in18 & (n_other > 0)] = 3

# grid (rdx/rdy on 1000 m grid; origin="lower" -> north up)
x0, y0 = base.rdx.min(), base.rdy.min()
ix = ((base.rdx - x0) // 1000).astype(int).to_numpy()
iy = ((base.rdy - y0) // 1000).astype(int).to_numpy()
shape = (iy.max() + 1, ix.max() + 1)
ext = [x0 - 500, x0 + shape[1] * 1000 - 500, y0 - 500, y0 + shape[0] * 1000 - 500]


def grid(v):
    g = np.full(shape, np.nan)
    g[iy, ix] = v
    return g


fig, axs = plt.subplots(2, 2, figsize=(13, 14))
kw = dict(origin="lower", extent=ext, interpolation="nearest")

ax = axs[0, 0]
cmap = ListedColormap(["#e6e6e6", "#d7301f", "#08306b", "#6baed6"])
ax.imshow(grid(cat), cmap=cmap, vmin=-0.5, vmax=3.5, **kw)
labels = [f"2018 only ({int((cat == 1).sum())})",
          f"2018 and >= 1 of 2013-17 ({int((cat == 2).sum())})",
          f"2013-17 only, not 2018 ({int((cat == 3).sum())})"]
for c, l in zip(cmap.colors[1:], labels):
    ax.plot([], [], "s", color=c, ms=10, label=l)
ax.legend(loc="lower left", fontsize=9)
ax.set_title(f"a) static mask 2018 ({len(s[2018])} cells) vs 2013-2017")

ax = axs[0, 1]
im = ax.imshow(grid(d_freq), cmap="RdBu_r", norm=TwoSlopeNorm(0, -0.08, 0.08), **kw)
fig.colorbar(im, ax=ax, shrink=0.7, label="freq 2018 - mean 2013-17 (-)")
ax.set_title(f"b) flagged fraction of wet hours (mean 2018 {f[2018].freq.mean():.3f}, "
             f"2013-17 {np.mean([f[y].freq.mean() for y in OTHER]):.3f})")

ax = axs[1, 0]
im = ax.imshow(grid(r_wet), cmap="BrBG", norm=TwoSlopeNorm(1, 0.6, 1.4), **kw)
fig.colorbar(im, ax=ax, shrink=0.7, label="n_wet 2018 / mean 2013-17 (-)")
ax.set_title(f"c) wet hours (median ratio {np.median(r_wet):.2f})")

ax = axs[1, 1]
im = ax.imshow(grid(d_clut), cmap="RdBu_r", norm=TwoSlopeNorm(0, -60, 60), **kw)
fig.colorbar(im, ax=ax, shrink=0.7, label="n_clutter 2018 - mean 2013-17 (h)")
ax.set_title(f"d) flagged hours (sum 2018 / mean 2013-17 = "
             f"{f[2018].n_clutter.sum() / np.mean([f[y].n_clutter.sum() for y in OTHER]):.2f})")

for ax in axs.flat:
    ax.set_aspect("equal")
    ax.set_xticks([]); ax.set_yticks([])
fig.suptitle("Gabella part A (pass 1): 2018 compared with 2013-2017", fontsize=14)
fig.tight_layout()
fig.savefig(FIG, dpi=110)

# numbers for the text
print("static cells per year:", {y: len(s[y]) for y in OTHER + [2018]})
print("categories 2018-only / both / other-only:", [(cat == k).sum() for k in (1, 2, 3)])
st = in18 & (n_other == 0)
print("2018-only cells: median n_wet ratio %.2f, median d_freq %.3f, median d_clutter %.1f"
      % (np.median(r_wet[st]), np.median(d_freq[st]), np.median(d_clut[st])))
print("all cells:       median n_wet ratio %.2f, median d_freq %.3f, median d_clutter %.1f"
      % (np.median(r_wet), np.median(d_freq), np.median(d_clut)))
# would the 2018-only cells pass the freq criterion with an average-year denominator?
f_alt = f[2018]["n_clutter"].to_numpy() / mean("n_wet")
print("2018-only cells with n_clutter_2018 / mean n_wet_2013-17 > 0.1:", int((f_alt[st] > 0.1).sum()),
      "of", int(st.sum()))
