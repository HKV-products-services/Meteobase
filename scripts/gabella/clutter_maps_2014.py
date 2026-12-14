import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

parse = lambda l: np.array(l.rstrip("\r\n").replace("NA", "nan").split(","), dtype=float)

# --- rain removed per cell (data units 0.01 mm) ---------------------------------------
removed = None
with open("T:/2Ruud/2014_data_01h.dat") as fa, open("T:/2Ruud/2014_data_01h_gabella_partA.dat") as fb:
    for la, lb in zip(fa, fb):
        if la != lb:
            r = np.nan_to_num(parse(la) - parse(lb))
            removed = r if removed is None else removed + r
cells = pd.read_csv("X:/Historisch/Meteobase/berekening_rasters/locations/cells_hires_RD_all.dat", sep="\t", usecols=range(10))
land = cells[cells.land == 1].reset_index(drop=True)
freq = pd.read_csv("T:/2Ruud/2014_data_01h_gabella_partA_clutterfreq.csv")
land["removed_mm"] = removed / 100.0
land["freq"] = freq["freq"].to_numpy()
land.to_csv("D:/5635.10/gabella/analysis/removed_per_cell_2014.csv", index=False)
print("removed mm: max %.1f, cells > 10 mm: %d" % (land.removed_mm.max(), (land.removed_mm > 10).sum()))

# --- Meteobase cluttermap (.dat = transposed, upside-down, like spokemap .dat) --------
cm = np.genfromtxt("X:/Historisch/Meteobase/berekening_rasters/locations/cluttermap_hires_v3.dat", delimiter=",")
print("cluttermap shape", cm.shape, "values", np.unique(cm[~np.isnan(cm)])[:10])
ri, ci = land["row"].to_numpy() - 1, land["col"].to_numpy() - 1
cands = {"T": cm.T, "T_ud": cm.T[::-1], "T_lr": cm.T[:, ::-1], "T_rot": cm.T[::-1, ::-1]}
for k, g in cands.items():
    v = np.nan_to_num(g[ri, ci])
    print(f"{k:6s} clutter cells on land {int((v > 0).sum()):5d}  mean Gabella freq there {land.freq[v > 0].mean():.4f} vs elsewhere {land.freq[v == 0].mean():.4f}")
best = max(cands, key=lambda k: land.freq[np.nan_to_num(cands[k][ri, ci]) > 0].mean())
land["meteobase_clutter"] = np.nan_to_num(cands[best][ri, ci]) > 0
print("orientation used:", best)

fig, ax = plt.subplots(1, 3, figsize=(21, 8.5))
bg = dict(s=1, c="0.88")
a = ax[0]; a.scatter(land.rdx, land.rdy, **bg)
s = land[land.removed_mm > 0].sort_values("removed_mm")
sc = a.scatter(s.rdx, s.rdy, s=4, c=s.removed_mm, cmap="magma_r", vmax=s.removed_mm.quantile(0.995))
plt.colorbar(sc, ax=a, shrink=0.6, label="mm"); a.set_title("Gabella deel A 2014: verwijderde neerslag [mm]")
a = ax[1]; a.scatter(land.rdx, land.rdy, **bg)
s = land[land.freq > 0].sort_values("freq")
sc = a.scatter(s.rdx, s.rdy, s=4, c=s.freq, cmap="magma_r", vmax=s.freq.quantile(0.99))
plt.colorbar(sc, ax=a, shrink=0.6, label="fractie"); a.set_title("Gabella deel A 2014: fractie natte uren geflagd")
a = ax[2]; a.scatter(land.rdx, land.rdy, **bg)
s = land[land.meteobase_clutter]
a.scatter(s.rdx, s.rdy, s=5, c="tab:blue", label="Meteobase cluttermap v3")
s = land[land.freq > 0.1]
a.scatter(s.rdx, s.rdy, s=5, c="tab:red", label="Gabella freq > 0.1", alpha=0.7)
a.legend(loc="upper left", markerscale=3); a.set_title("Vergelijking met Meteobase cluttermap")
for a in ax:
    a.set_ylim(land.rdy.min() - 5000, land.rdy.max() + 5000); a.set_xlim(land.rdx.min() - 5000, land.rdx.max() + 5000)
    a.set_aspect("equal"); a.set_xticks([]); a.set_yticks([])
plt.tight_layout(rect=(0, 0, 1, 0.96))
plt.savefig("D:/5635.10/gabella/figures/gabella_2014_clutter.png", dpi=100)
