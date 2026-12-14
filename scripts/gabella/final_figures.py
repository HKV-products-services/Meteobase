"""
Consistent summary figures for the final Gabella approach (all runs with edge scaling, --fill NA).
Figures are written to figures/final_<n>_*.png.

  1 variants_2014      removed volume per cell: A, A+B, A+static, final (A+static+protect-wet 16)
  2 monthly_2014       % of monthly volume removed per variant
  3 static_mask_2014   pass-1 flag frequency and static mask (freq > 0.1; kept / dropped by excess 1.1)
  4 amsterdam_2014     Schiphol lines: frequency (day / night), static mask, removed volume (final)
  5 all_years          static cells and % volume removed per year (final approach)
  (6 2018_vs_other_years is made by static_mask_2018_vs_other_years.py)

Input: final_per_cell_2014.csv / final_per_month_2014.csv (from final_stats_2014.py),
hotspots_2014_partA.csv (Meteobase cluttermap per cell), summary_all_years_*.csv, clutterfreq and
staticmask CSVs in the output folder.

usage: python final_figures.py [output_dir]      (default Z:/PR/5635_10/gabella/output/)
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm, ListedColormap

OUT = sys.argv[1] if len(sys.argv) > 1 else "Z:/PR/5635_10/gabella/output/"
FIG = "../figures/final_"
VAR = ["A", "A+B", "A+static", "final"]
LABEL = {"A": "A (texture)", "A+B": "A+B (texture + shape)",
         "A+static": "A + static mask (freq > 0.1, excess ≥ 1.1)",
         "final": "final: A + static mask + protect-wet 16"}
COL = {"A": "tab:blue", "A+B": "tab:orange", "A+static": "tab:green", "final": "black"}

c = pd.read_csv("final_per_cell_2014.csv")
m = pd.read_csv("final_per_month_2014.csv")
mb = pd.read_csv("hotspots_2014_partA.csv", usecols=["cellnr", "meteobase_clutter"])
c = c.merge(mb, on="cellnr", how="left")
fr = pd.read_csv(OUT + "2014_data_01h_gabella_A_edge_NA_clutterfreq.csv")[["cellnr", "freq"]]
c = c.merge(fr, on="cellnr", how="left")
cand = set(pd.read_csv(OUT + "2014_data_01h_gabella_A_edge_static_NA_staticmask.csv").cellnr)
kept = set(pd.read_csv(OUT + "2014_data_01h_gabella_A_edge_static_exc_NA_staticmask.csv").cellnr)
c["static"] = np.select([c.cellnr.isin(kept), c.cellnr.isin(cand)], [2, 1], 0)  # 2 kept, 1 dropped
c["freq_day"] = c.nflag_day_A / c.n_wet_day
c["freq_night"] = c.nflag_night_A / c.n_wet_night

x0, y0 = c.rdx.min(), c.rdy.min()
ix = ((c.rdx - x0) // 1000).astype(int).to_numpy()
iy = ((c.rdy - y0) // 1000).astype(int).to_numpy()
shape = (iy.max() + 1, ix.max() + 1)
EXT = [x0 - 500, x0 + shape[1] * 1000 - 500, y0 - 500, y0 + shape[0] * 1000 - 500]
KW = dict(origin="lower", extent=EXT, interpolation="nearest")


def grid(v):
    g = np.full(shape, np.nan)
    g[iy, ix] = np.asarray(v, dtype=float)
    return g


def background(ax):
    ax.imshow(grid(np.ones(len(c))), cmap=ListedColormap(["#eeeeee"]), **KW)


def style(ax, box=None):
    ax.set_aspect("equal")
    if box:
        ax.set_xlim(box[0], box[1]); ax.set_ylim(box[2], box[3])
        ax.tick_params(labelsize=8)
        ax.set_xticks(ax.get_xticks()); ax.set_xticklabels([f"{t/1000:.0f}" for t in ax.get_xticks()])
        ax.set_yticks(ax.get_yticks()); ax.set_yticklabels([f"{t/1000:.0f}" for t in ax.get_yticks()])
        ax.set_xlim(box[0], box[1]); ax.set_ylim(box[2], box[3])
    else:
        ax.set_xticks([]); ax.set_yticks([])


TOT = c.total_mm.sum()
pct_vol = {k: 100 * c[f"removed_mm_{k}"].sum() / TOT for k in VAR}
pct_wet = {k: 100 * c[f"nflag_{k}"].sum() / c.n_wet.sum() for k in VAR}

# ---- 1: variants -----------------------------------------------------------------------------
fig, axs = plt.subplots(2, 2, figsize=(13, 14))
for ax, k in zip(axs.flat, VAR):
    background(ax)
    v = (c[f"removed_mm_{k}"] / c.total_mm * 100).where(c[f"removed_mm_{k}"] > 0)
    im = ax.imshow(grid(v), cmap="magma_r", norm=LogNorm(0.1, 100), **KW)
    ax.set_title(f"{LABEL[k]}\nvolume removed {pct_vol[k]:.2f} %, wet cell-hours NA {pct_wet[k]:.2f} %",
                 fontsize=11)
    style(ax)
fig.colorbar(im, ax=axs, shrink=0.5, label="rain removed (% of annual cell total)")
fig.suptitle("Gabella 2014: rain set to NA per cell", fontsize=14)
fig.savefig(FIG + "1_variants_2014.png", dpi=110, bbox_inches="tight")
plt.close(fig)

# ---- 2: monthly ------------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(10, 4.5))
w = 0.2
for i, k in enumerate(VAR):
    ax.bar(m.month + (i - 1.5) * w, 100 * m[f"removed_mm_{k}"] / m.total_mm, w, color=COL[k],
           label=f"{LABEL[k]} ({pct_vol[k]:.2f} %)")
ax.set_xticks(range(1, 13)); ax.set_xticklabels(["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"])
ax.set_ylabel("% of monthly volume set to NA"); ax.legend(fontsize=9); ax.grid(axis="y", alpha=0.3)
ax.set_title("Gabella 2014: removed rain per month")
fig.tight_layout(); fig.savefig(FIG + "2_monthly_2014.png", dpi=110); plt.close(fig)

# ---- 3: static mask --------------------------------------------------------------------------
fig, axs = plt.subplots(1, 2, figsize=(14, 8))
ax = axs[0]
im = ax.imshow(grid(c.freq), cmap="magma_r", vmin=0, vmax=0.15, **KW)
fig.colorbar(im, ax=ax, shrink=0.6, extend="max", label="fraction of wet hours flagged (part A, pass 1)")
ax.set_title(f"flag frequency part A (mean {c.freq.mean():.3f})")
ax = axs[1]
background(ax)
mbc = c.meteobase_clutter.fillna(False).astype(bool)
ax.imshow(grid(np.where(mbc, 1, np.nan)), cmap=ListedColormap(["#b0b0b0"]), **KW)
ax.imshow(grid(np.where(c.static > 0, c.static, np.nan)), cmap=ListedColormap(["#fdae61", "#d7191c"]),
          vmin=0.5, vmax=2.5, **KW)
for col, lab in [("#d7191c", f"static: freq > 0.1 and excess ≥ 1.1 ({(c.static == 2).sum()})"),
                 ("#fdae61", f"freq > 0.1, dropped by excess < 1.1 ({(c.static == 1).sum()})"),
                 ("#b0b0b0", f"Meteobase cluttermap v3 ({mbc.sum()})")]:
    ax.plot([], [], "s", color=col, ms=9, label=lab)
ax.legend(loc="lower left", fontsize=9)
ax.set_title("static mask 2014")
for ax in axs:
    style(ax)
fig.suptitle("Gabella 2014: static mask", fontsize=14)
fig.tight_layout(); fig.savefig(FIG + "3_static_mask_2014.png", dpi=110); plt.close(fig)

# ---- 4: Amsterdam / Schiphol -----------------------------------------------------------------
BOX = (95000, 160000, 455000, 505000)
fig, axs = plt.subplots(2, 2, figsize=(13, 10.5))
for ax, col, ttl in [(axs[0, 0], "freq_day", "flag frequency by day (09-20 UTC)"),
                     (axs[0, 1], "freq_night", "flag frequency at night (21-08 UTC)")]:
    im = ax.imshow(grid(c[col]), cmap="magma_r", vmin=0, vmax=0.3, **KW)
    fig.colorbar(im, ax=ax, shrink=0.8, extend="max")
    ax.set_title(ttl)
ax = axs[1, 0]
background(ax)
ax.imshow(grid(np.where(mbc, 1, np.nan)), cmap=ListedColormap(["#b0b0b0"]), **KW)
ax.imshow(grid(np.where(c.static > 0, c.static, np.nan)), cmap=ListedColormap(["#fdae61", "#d7191c"]),
          vmin=0.5, vmax=2.5, **KW)
for col, lab in [("#d7191c", "static (kept)"), ("#fdae61", "freq > 0.1, dropped by excess"),
                 ("#b0b0b0", "Meteobase cluttermap v3")]:
    ax.plot([], [], "s", color=col, ms=9, label=lab)
ax.legend(loc="lower right", fontsize=8)
ax.set_title("static mask")
ax = axs[1, 1]
background(ax)
v = (c.removed_mm_final / c.total_mm * 100).where(c.removed_mm_final > 0)
im = ax.imshow(grid(v), cmap="magma_r", norm=LogNorm(0.1, 100), **KW)
fig.colorbar(im, ax=ax, shrink=0.8, label="% of annual total")
ax.set_title("rain removed, final approach")
for ax in axs.flat:
    style(ax, BOX)
    ax.annotate("Schiphol", (112000, 481000), fontsize=8, ha="center")
    ax.annotate("Uithoorn–Abcoude line", (123000, 476500), fontsize=8, ha="center")
    ax.annotate("Almere", (144000, 488000), fontsize=8, ha="center")
fig.suptitle("Gabella 2014, part A: Amsterdam/Schiphol (RD km) – more flags by day → aircraft, not anaprop",
             fontsize=13)
fig.tight_layout(); fig.savefig(FIG + "4_amsterdam_2014.png", dpi=110); plt.close(fig)

# ---- 5: all years ----------------------------------------------------------------------------
s = pd.read_csv("summary_all_years_A_edge_static_exc_prot16_NA.csv")
s = s[s.year <= 2018]
fig, axs = plt.subplots(1, 3, figsize=(14, 4))
for ax, col, lab in [(axs[0], "static_cells", "static cells"),
                     (axs[1], "pct_volume_removed", "% of volume set to NA"),
                     (axs[2], "pct_wet_cellhours_NA", "% of wet cell-hours set to NA")]:
    ax.bar(s.year, s[col], color=["tab:red" if y == 2018 else "tab:gray" for y in s.year])
    ax.set_title(lab); ax.grid(axis="y", alpha=0.3)
    for x, val in zip(s.year, s[col]):
        ax.text(x, val, f"{val:g}", ha="center", va="bottom", fontsize=8)
fig.suptitle("Final approach per year (2019 = one day, uses the 2018 mask; not shown)", fontsize=12)
fig.tight_layout(); fig.savefig(FIG + "5_all_years.png", dpi=110); plt.close(fig)

print({k: (round(pct_vol[k], 2), round(pct_wet[k], 2)) for k in VAR})
print("static kept/dropped:", (c.static == 2).sum(), (c.static == 1).sum())
z = c[(c.rdx.between(*BOX[:2])) & (c.rdy.between(*BOX[2:]))]
print("box: static kept/dropped", (z.static == 2).sum(), (z.static == 1).sum(),
      "mean freq day/night %.3f/%.3f" % (z.freq_day.mean(), z.freq_night.mean()))
