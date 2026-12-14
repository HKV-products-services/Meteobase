"""
Clutter pattern before and after the radar switch De Bilt -> Herwijnen (1 March 2017).
Part A flag frequency per cell (unprotected filter with edge scaling, as used for the static mask) for
Jan-Feb and Mar-Dec of 2016 (De Bilt, seasonal control), 2017 (switch) and 2018 (Herwijnen).
2017: Mar-Dec from the split run's pass 1, Jan-Feb = whole-year pass 1 minus Mar-Dec (counts are additive).
2016/2018: one pass over the data (cached in radar_switch_2017_counts.csv).
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, "D:/5635.10/gabella")
from gabella_filter import gabella_mask_array, pixel_grid_index

DATA = "Z:/PR/5635_10/gabella/"
O = DATA + "output/"
OUT = "D:/5635.10/gabella/"
CACHE = OUT + "analysis/radar_switch_2017_counts.csv"
SWITCH = {2016: 1440, 2017: 1416, 2018: 1416}  # first row of March
GROUPS = {  # (x range, y range) [m]
    "Almere-lijn (De Bilt)": ((135000, 150000), (483000, 492000)),
    "Uithoorn-Abcoude y 472-473": ((119000, 129000), (472000, 473999)),
    "Schiphol-blob 2018": ((112000, 133000), (474000, 504000)),
    "Maasvlakte": ((59000, 63000), (441000, 445000)),
}


def counts(year):
    cells = pd.read_csv(DATA + "cells_hires_RD_all.dat", sep="\t", usecols=["land", "rdx", "rdy"])
    cells = cells[cells.land == 1].reset_index(drop=True)
    row, col, shape = pixel_grid_index(cells[["rdx", "rdy"]].rename(columns={"rdx": "x", "rdy": "y"}), cellsize=1000.0)
    res = {k: np.zeros(len(cells)) for k in ["wet_jf", "flag_jf", "wet_md", "flag_md"]}
    n = 0
    with open(DATA + f"{year}_data_01h.dat") as f:
        while lines := list(islice(f, 100)):
            v = np.vstack([np.array(l.rstrip("\r\n").replace("NA", "nan").split(","), dtype=float) for l in lines])
            m = gabella_mask_array(v * 0.01, row, col, shape, use_shape=False, scale_edges=True)
            jf = (n + np.arange(len(lines)) < SWITCH[year])[:, None]
            for per, sel in [("jf", jf), ("md", ~jf)]:
                res[f"wet_{per}"] += ((v > 0) & sel).sum(0)
                res[f"flag_{per}"] += (m & sel).sum(0)
            n += len(lines)
    return year, res


if __name__ == "__main__":
    base = pd.read_csv(O + "2017_data_01h_gabella_A_edge_static_exc_prot16_NA_clutterfreq_pass1.csv")
    md17 = pd.read_csv(O + "2017_data_01h_gabella_A_edge_static_exc_prot16_mean5_clutterfreq_pass1.csv")
    d = base[["cellnr", "rdx", "rdy"]].copy()
    d["wet_jf_2017"] = base.n_wet - md17.n_wet
    d["flag_jf_2017"] = base.n_clutter - md17.n_clutter
    d["wet_md_2017"], d["flag_md_2017"] = md17.n_wet, md17.n_clutter
    if Path(CACHE).exists():
        c = pd.read_csv(CACHE)
    else:
        with ProcessPoolExecutor(2) as ex:
            c = pd.DataFrame({f"{k}_{y}": v for y, r in ex.map(counts, [2016, 2018]) for k, v in r.items()})
        c.to_csv(CACHE, index=False)
    d = pd.concat([d, c], axis=1)
    for y in [2016, 2017, 2018]:
        for p in ["jf", "md"]:
            d[f"freq_{p}_{y}"] = d[f"flag_{p}_{y}"] / d[f"wet_{p}_{y}"].where(d[f"wet_{p}_{y}"] >= 20)
    d.to_csv(OUT + "analysis/radar_switch_2017_freq.csv", index=False)

    cols = [f"freq_{p}_{y}" for y in [2016, 2017, 2018] for p in ["jf", "md"]]
    lab = {c: ("jan-feb " if "_jf_" in c else "mrt-dec ") + c[-4:] for c in cols}
    print("Spatial correlation of flag frequency (Spearman, cells with >= 20 wet hours in both):")
    print(d[cols].rename(columns=lab).corr(method="spearman").round(2).to_string())
    print("\nMean flag frequency per group / cells > 0.1 in whole country:")
    rows = []
    for c in cols:
        r = {"periode": lab[c], "landelijk gem.": d[c].mean(), "cellen > 0.1": int((d[c] > 0.1).sum())}
        for g, ((x0, x1), (y0, y1)) in GROUPS.items():
            r[g] = d.loc[d.rdx.between(x0, x1) & d.rdy.between(y0, y1), c].mean()
        rows.append(r)
    t = pd.DataFrame(rows)
    print(t.round(3).to_string(index=False))
    t.round(4).to_csv(OUT + "analysis/radar_switch_2017_groups.csv", index=False)

    # ---- maps: rows = year, cols = Jan-Feb / Mar-Dec --------------------------------------
    ix = ((d.rdx - d.rdx.min()) // 1000).astype(int); iy = ((d.rdy.max() - d.rdy) // 1000).astype(int)
    ext = [(d.rdx.min() - 500) / 1000, (d.rdx.max() + 500) / 1000, (d.rdy.min() - 500) / 1000, (d.rdy.max() + 500) / 1000]
    fig, ax = plt.subplots(3, 2, figsize=(10, 17))
    for a, c in zip(ax.ravel(), cols):
        g = np.full((iy.max() + 1, ix.max() + 1), np.nan); g[iy, ix] = d[c]
        im = a.imshow(g, extent=ext, cmap="magma_r", vmin=0, vmax=0.2)
        radar = "De Bilt" if c.endswith("2016") or c == "freq_jf_2017" else "Herwijnen"
        a.set_title(f"{lab[c]} ({radar})\ncellen > 0,1: {int((d[c] > 0.1).sum())}", fontsize=10)
        a.set_xticks([]); a.set_yticks([]); a.set_facecolor("0.85")
    fig.colorbar(im, ax=ax, shrink=0.4, extend="max", location="bottom", pad=0.02,
                 label="fractie natte uren geflagd door deel A (zonder bescherming)")
    plt.savefig(OUT + "figures/radar_switch_2017_freq.png", dpi=80, bbox_inches="tight")
