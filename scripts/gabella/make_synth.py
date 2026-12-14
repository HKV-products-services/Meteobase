"""Synthetic file in the 2014_data_01h.dat format (no header, NA nodata, integers) on the real land cells."""
import numpy as np
import pandas as pd

cells = pd.read_csv("X:/Historisch/Meteobase/berekening_rasters/locations/cells_hires_RD_all.dat", sep="\t", usecols=range(10))
land = cells[cells["land"] == 1].reset_index(drop=True)
x, y = land["rdx"].to_numpy() / 1000, land["rdy"].to_numpy() / 1000
rng = np.random.default_rng(3)
rows = []
for t in range(30):
    cx, cy = rng.uniform(x.min(), x.max()), rng.uniform(y.min(), y.max())
    v = np.round(40 * np.exp(-(((x - cx) / 60) ** 2 + ((y - cy) / 40) ** 2)))
    v[np.argmin(np.hypot(x - 150, y - 450))] = 300   # persistent clutter cell
    rows.append(v)
a = np.array(rows)
a[:, :5] = np.nan                                     # a few nodata cells
a[7, 1000] = 250                                      # one-off spike
pd.DataFrame(a).to_csv("synth_01h.dat", header=False, index=False, na_rep="NA", float_format="%.10g", lineterminator="\n")
print("clutter cell index", np.argmin(np.hypot(x - 150, y - 450)), "spike value in surroundings", a[7, 1000])
