"""
Date of the radar switch De Bilt -> Herwijnen as seen in the data. Two sets of signature cells from
radar_switch_2017_freq.csv (part A flag frequency Mar-Dec): De Bilt-only (2016 > 0.1, 2018 < 0.04) and
Herwijnen-only (2018 > 0.1, 2016 < 0.04). Per hour of 2016 and 2017: flagged and wet cells in each set.
Daily/weekly flag frequency of both sets shows when the pattern changes.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import islice

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, "D:/5635.10/gabella")
from gabella_filter import gabella_mask_array, pixel_grid_index

DATA = "Z:/PR/5635_10/gabella/"
OUT = "D:/5635.10/gabella/"
f = pd.read_csv(OUT + "analysis/radar_switch_2017_freq.csv")
SETS = {"De Bilt-cellen": ((f.freq_md_2016 > 0.1) & (f.freq_md_2018 < 0.04)).to_numpy(),
        "Herwijnen-cellen": ((f.freq_md_2018 > 0.1) & (f.freq_md_2016 < 0.04)).to_numpy()}


def per_hour(year):
    cells = pd.read_csv(DATA + "cells_hires_RD_all.dat", sep="\t", usecols=["land", "rdx", "rdy"])
    cells = cells[cells.land == 1].reset_index(drop=True)
    row, col, shape = pixel_grid_index(cells[["rdx", "rdy"]].rename(columns={"rdx": "x", "rdy": "y"}), cellsize=1000.0)
    out = []
    with open(DATA + f"{year}_data_01h.dat") as fh:
        while lines := list(islice(fh, 100)):
            v = np.vstack([np.array(l.rstrip("\r\n").replace("NA", "nan").split(","), dtype=float) for l in lines])
            m = gabella_mask_array(v * 0.01, row, col, shape, use_shape=False, scale_edges=True)
            out.append(np.column_stack([np.column_stack([m[:, s].sum(1), (v[:, s] > 0).sum(1)]) for s in SETS.values()]))
    t = pd.DataFrame(np.vstack(out), columns=[f"{k}_{s}" for s in SETS for k in ["flag", "wet"]])
    t["time"] = pd.to_datetime(pd.read_csv(DATA + f"{year}_datetimes.dat")["datetimes"]).to_numpy()
    return t


if __name__ == "__main__":
    print({k: int(v.sum()) for k, v in SETS.items()})
    with ProcessPoolExecutor(2) as ex:
        t = pd.concat(list(ex.map(per_hour, [2016, 2017])), ignore_index=True)
    t.to_csv(OUT + "analysis/radar_switch_date_hourly.csv", index=False)
    w = t.set_index("time").resample("W").sum()
    dd = t.set_index("time").resample("D").sum()
    fig, ax = plt.subplots(figsize=(13, 4.5))
    for s, c in zip(SETS, ["tab:blue", "tab:red"]):
        ax.plot(w.index, w[f"flag_{s}"] / w[f"wet_{s}"], "o-", ms=3, c=c, label=f"{s} ({int(SETS[s].sum())})")
    ax.axvline(pd.Timestamp("2017-03-01"), c="0.3", ls="--", label="1 maart 2017")
    ax.set_ylabel("fractie natte cel-uren geflagd (per week)"); ax.legend()
    plt.tight_layout(); plt.savefig(OUT + "figures/radar_switch_date.png", dpi=90)
    sub = dd.loc["2016-11-01":"2017-03-31"]
    print((sub[[f"flag_{s}" for s in SETS]].to_numpy() / sub[[f"wet_{s}" for s in SETS]].clip(lower=1).to_numpy()).round(3)
          .__repr__() if False else pd.DataFrame({s: (sub[f"flag_{s}"] / sub[f"wet_{s}"].clip(lower=1)).round(3) for s in SETS}
                                                 | {f"wet_{s}": sub[f"wet_{s}"] for s in SETS}).to_string())
