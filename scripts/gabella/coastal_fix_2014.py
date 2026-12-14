"""
Effect of edge scaling in part A (count only neighbours inside the land set, scale n_p) on
cells near the coast/border, 2014. Compares the runs without (A_NA, AB_NA) and with
(A_edge_NA, AB_edge_NA) edge scaling; needs difference_maps_2014.py run for both.
"""
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUTDIR = "Z:/PR/5635_10/gabella/output/2014_data_01h_gabella_"
LOC = "X:/Historisch/Meteobase/berekening_rasters/locations/"
OUT = "D:/5635.10/gabella/"
MAASVLAKTE = dict(x=(55000, 70000), y=(436000, 447000))

old = pd.read_csv(OUT + "analysis/difference_per_cell_2014.csv")
new = pd.read_csv(OUT + "analysis/difference_per_cell_2014_edge.csv")
d = old[["cellnr", "rdx", "rdy", "row", "col", "total_mm"]].copy()
for k in ["A", "A+B", "A + statisch", "A+B + statisch"]:
    d[f"old_{k}"] = old[f"removed_{k}_mm"]
    d[f"new_{k}"] = new[f"removed_{k}_mm"]
for run in ["A", "AB"]:
    d[f"freq_old_{run}"] = pd.read_csv(OUTDIR + f"{run}_NA_clutterfreq.csv").freq.to_numpy()
    d[f"freq_new_{run}"] = pd.read_csv(OUTDIR + f"{run}_edge_NA_clutterfreq.csv").freq.to_numpy()
d["static_old_A"] = d.cellnr.isin(pd.read_csv(OUTDIR + "A_static_NA_staticmask.csv").cellnr)
d["static_new_A"] = d.cellnr.isin(pd.read_csv(OUTDIR + "A_edge_static_NA_staticmask.csv").cellnr)
d["static_old_AB"] = d.cellnr.isin(pd.read_csv(OUTDIR + "AB_static02_NA_staticmask.csv").cellnr)
d["static_new_AB"] = d.cellnr.isin(pd.read_csv(OUTDIR + "AB_edge_static02_NA_staticmask.csv").cellnr)
cm = np.genfromtxt(LOC + "cluttermap_hires_v3.dat", delimiter=",").T[::-1]
d["meteobase_clutter"] = np.nan_to_num(cm[d.row - 1, d.col - 1]) > 0

# number of 5x5 neighbours outside the land set
occ = np.zeros((d.row.max() + 5, d.col.max() + 5), bool)
occ[d.row + 2, d.col + 2] = True
d["n_out"] = 24 - np.array([occ[r:r + 5, c:c + 5].sum() - 1 for r, c in zip(d.row, d.col)])
d["edge_class"] = pd.cut(d.n_out, [-1, 0, 3, 6, 9, 12, 24], labels=["0", "1-3", "4-6", "7-9", "10-12", ">12"])

print("=== Mean flag frequency by number of neighbours outside land set ===")
print(d.groupby("edge_class", observed=True)[["freq_old_A", "freq_new_A", "freq_old_AB", "freq_new_AB"]]
      .mean().round(4).assign(n=d.edge_class.value_counts()).to_string())

print("\n=== Volume removed [% of total] ===")
tot = d.total_mm.sum()
edge = d.n_out > 0
for k in ["A", "A+B", "A + statisch", "A+B + statisch"]:
    print(f"{k:15s}: old {100 * d[f'old_{k}'].sum() / tot:.2f}%  new {100 * d[f'new_{k}'].sum() / tot:.2f}%   "
          f"edge cells only: old {100 * d.loc[edge, f'old_{k}'].sum() / d.total_mm[edge].sum():.2f}%  "
          f"new {100 * d.loc[edge, f'new_{k}'].sum() / d.total_mm[edge].sum():.2f}%")
print(f"interior cells identical (A): {np.allclose(d.loc[~edge, 'old_A'], d.loc[~edge, 'new_A'])}")
for run in ["A", "AB"]:
    print(f"static cells {run}: old {int(d[f'static_old_{run}'].sum())}, new {int(d[f'static_new_{run}'].sum())}, "
          f"new on edge {int((d[f'static_new_{run}'] & edge).sum())}")

mv = d[d.rdx.between(*MAASVLAKTE["x"]) & d.rdy.between(*MAASVLAKTE["y"])]
print("\n=== Maasvlakte / Hoek van Holland (Meteobase clutter cells) ===")
print(mv[mv.meteobase_clutter][["rdx", "rdy", "n_out", "total_mm", "freq_old_A", "freq_new_A", "old_A", "new_A",
                                "static_new_A", "static_new_AB"]].round(3).to_string(index=False))

print("\n=== Edge cells with largest increase in removed rain (A) ===")
d["gain_A"] = d["new_A"] - d["old_A"]
print(d.sort_values("gain_A", ascending=False)[["rdx", "rdy", "n_out", "total_mm", "old_A", "new_A", "freq_new_A",
                                                "meteobase_clutter"]].head(15).round(2).to_string(index=False))
d.to_csv(OUT + "analysis/coastal_fix_2014.csv", index=False)

# ---- maps ---------------------------------------------------------------------------
fig, ax = plt.subplots(1, 3, figsize=(21, 8.5))
for a, (col, title, vmax) in zip(ax, [("freq_old_A", "Deel A zonder randschaling: fractie geflagd", 0.15),
                                       ("freq_new_A", "Deel A met randschaling: fractie geflagd", 0.15),
                                       ("gain_A", "Extra verwijderd door randschaling (A) [mm]", 20)]):
    a.scatter(d.rdx, d.rdy, s=1, c="0.9")
    s = d[d[col] > 0].sort_values(col)
    sc = a.scatter(s.rdx, s.rdy, s=3, c=s[col], cmap="magma_r", vmin=0, vmax=vmax)
    plt.colorbar(sc, ax=a, shrink=0.6)
    st = d[d.static_new_A & ~d.static_old_A]
    a.scatter(st.rdx, st.rdy, s=12, facecolors="none", edgecolors="tab:blue", lw=0.8,
              label="nieuw in statisch masker (A)")
    a.set_title(title, fontsize=11)
    a.set_aspect("equal"); a.set_xticks([]); a.set_yticks([])
ax[0].legend(loc="upper left")
plt.tight_layout()
plt.savefig(OUT + "figures/gabella_2014_coastal_fix.png", dpi=90)
