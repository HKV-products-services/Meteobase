"""
Maps of the annual sums without (input) and with the final Gabella correction (mean5 output), and the
difference, 2013-2018 (2019 has only one day of data). Raw totals from the run's _clutterfreq.csv (total_mm =
unfiltered input), corrected totals summed from the output file (cached in annual_sums_mean5.csv).
usage: python annual_sums_maps.py [run name, default A_edge_static_exc_prot16_mean5] [--recompute]
Writes figures/annual_sums_<tag>_all_years.png and one figure per year (annual_sums_<tag>_<year>.png).
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm

DATA = "Z:/PR/5635_10/gabella/"
NAME = next((a for a in sys.argv[1:] if not a.startswith("--")), "A_edge_static_exc_prot16_mean5")
TAG = NAME.replace("A_edge_static_exc_", "").replace("prot16_", "")  # mean5, exo2_mean5
OUT = "D:/5635.10/gabella/"
YEARS = [2013, 2014, 2015, 2016, 2017, 2018]
CACHE = OUT + f"analysis/annual_sums_{TAG}.csv"


def output_total(year):
    total = None
    with open(DATA + f"output/{year}_data_01h_gabella_{NAME}.dat") as f:
        for line in f:
            v = np.nan_to_num(np.array(line.rstrip("\r\n").replace("NA", "nan").split(","), dtype=float))
            total = v if total is None else total + v
    return total / 100


def grid(df, col):
    ix = ((df.rdx - df.rdx.min()) // 1000).astype(int)
    iy = ((df.rdy.max() - df.rdy) // 1000).astype(int)
    g = np.full((iy.max() + 1, ix.max() + 1), np.nan)
    g[iy, ix] = df[col]
    extent = [df.rdx.min() - 500, df.rdx.max() + 500, df.rdy.min() - 500, df.rdy.max() + 500]
    return g, [e / 1000 for e in extent]


def panels(axs, d, year, vmax, dmax):
    raw, ext = grid(d, f"raw_{year}")
    cor, _ = grid(d, f"cor_{year}")
    dif, _ = grid(d, f"dif_{year}")
    im0 = axs[0].imshow(raw, extent=ext, cmap="Blues", vmin=0, vmax=vmax)
    axs[1].imshow(cor, extent=ext, cmap="Blues", vmin=0, vmax=vmax)
    im2 = axs[2].imshow(dif, extent=ext, cmap="RdBu", norm=TwoSlopeNorm(0, -dmax, dmax))
    tot_raw, tot_cor = d[f"raw_{year}"].sum(), d[f"cor_{year}"].sum()
    axs[0].set_title(f"{year} zonder correctie\ngemiddeld {tot_raw / len(d):.0f} mm", fontsize=10)
    axs[1].set_title(f"{year} met Gabella-correctie\ngemiddeld {tot_cor / len(d):.0f} mm", fontsize=10)
    axs[2].set_title(f"{year} verschil (met - zonder)\n{100 * (tot_cor - tot_raw) / tot_raw:+.2f} % van volume",
                     fontsize=10)
    for a in axs:
        a.set_xticks([]); a.set_yticks([]); a.set_facecolor("0.85")
    return im0, im2


if __name__ == "__main__":
    cells = pd.read_csv(DATA + "cells_hires_RD_all.dat", sep="\t", usecols=["cellnr", "land", "rdx", "rdy"])
    d = cells[cells.land == 1].reset_index(drop=True)
    if Path(CACHE).exists() and "--recompute" not in sys.argv:
        d = pd.read_csv(CACHE)
    else:
        with ProcessPoolExecutor(max_workers=len(YEARS)) as ex:
            cor = dict(zip(YEARS, ex.map(output_total, YEARS)))
        for y in YEARS:
            d[f"raw_{y}"] = pd.read_csv(DATA + f"output/{y}_data_01h_gabella_{NAME}_clutterfreq.csv").total_mm
            d[f"cor_{y}"] = cor[y]
            d[f"dif_{y}"] = d[f"cor_{y}"] - d[f"raw_{y}"]
        d.round(2).to_csv(CACHE, index=False)
    for y in YEARS:
        print(f"{y}: raw {d[f'raw_{y}'].mean():.1f} mm, corrected {d[f'cor_{y}'].mean():.1f} mm, "
              f"max raw {d[f'raw_{y}'].max():.0f}, max corrected {d[f'cor_{y}'].max():.0f}, "
              f"min diff {d[f'dif_{y}'].min():.0f}, max diff {d[f'dif_{y}'].max():.0f}")

    VMAX, DMAX = 1400, 100  # mm; clutter cells up to ~14000 mm are clipped at VMAX, differences at +-DMAX
    fig, ax = plt.subplots(len(YEARS), 3, figsize=(13, 4.6 * len(YEARS)))
    for axs, y in zip(ax, YEARS):
        im0, im2 = panels(axs, d, y, VMAX, DMAX)
    fig.colorbar(im0, ax=ax[:, :2], shrink=0.3, extend="max", label="jaarsom [mm]", location="bottom", pad=0.02)
    fig.colorbar(im2, ax=ax[:, 2], shrink=0.6, extend="both", label="verschil [mm]", location="bottom", pad=0.02)
    plt.savefig(OUT + f"figures/annual_sums_{TAG}_all_years.png", dpi=80, bbox_inches="tight")
    plt.close(fig)

    for y in YEARS:
        fig, axs = plt.subplots(1, 3, figsize=(16, 6.5))
        im0, im2 = panels(axs, d, y, VMAX, DMAX)
        fig.colorbar(im0, ax=axs[:2], shrink=0.5, extend="max", label="jaarsom [mm]", location="bottom", pad=0.03)
        fig.colorbar(im2, ax=axs[2], shrink=0.8, extend="both", label="verschil [mm]", location="bottom", pad=0.03)
        plt.savefig(OUT + f"figures/annual_sums_{TAG}_{y}.png", dpi=100, bbox_inches="tight")
        plt.close(fig)
