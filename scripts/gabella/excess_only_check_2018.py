"""
Are the 2018 excess-only candidates (total >= 2 x local median, not in the static mask) clutter or real rain?
Per hour, compare each candidate cell with the mean of its surroundings (non-candidate, non-static cells at
2-8 km). Clutter: much of the cell's total falls in hours when the surroundings are dry, or the cell is
systematically higher than its surroundings in wet hours too. Reference: 500 random ordinary cells.
Groups: NE band (x > 230 km, y > 540 km), Wadden coast, SW (Maasvlakte/Zeeland), rest.
"""
import sys

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

sys.path.insert(0, "D:/5635.10/gabella")
from gabella_filter import local_excess

DATA = "Z:/PR/5635_10/gabella/"
O = DATA + "output/"
OUT = "D:/5635.10/gabella/"
d = pd.read_csv(O + "2018_data_01h_gabella_A_edge_static_exc_prot16_NA_clutterfreq_pass1.csv")
st = d.cellnr.isin(pd.read_csv(O + "2018_data_01h_gabella_A_edge_static_exc_prot16_mean5_staticmask.csv").cellnr).to_numpy()
r = local_excess(d.rdx, d.rdy, d.total_mm.to_numpy(), exclude=st, radius=8000)
r = local_excess(d.rdx, d.rdy, d.total_mm.to_numpy(), exclude=st | (r >= 1.3), radius=8000)
cand = (r >= 2) & ~st
ordinary = ~st & (r < 1.3)
rng = np.random.default_rng(0)
ref = rng.choice(np.flatnonzero(ordinary), 500, replace=False)
x, y = d.rdx.to_numpy(), d.rdy.to_numpy()
group = np.where(x > 230000, "NO-grens", np.where(y > 590000, "Waddenkust", np.where(x < 90000, "ZW (Maasvlakte/Zeeland)", "overig")))
targets = np.concatenate([np.flatnonzero(cand), ref])
labels = np.concatenate([group[cand], np.full(len(ref), "referentie (willekeurig)")])

tree = cKDTree(np.column_stack([x, y]))
pool = ordinary
nbrs = [[j for j in tree.query_ball_point([x[i], y[i]], 8000) if pool[j] and np.hypot(x[j] - x[i], y[j] - y[i]) >= 2000]
        for i in targets]
own = np.zeros(len(targets)); own_drysurr = np.zeros(len(targets)); surr = np.zeros(len(targets))
n_wet_drysurr = np.zeros(len(targets))
with open(DATA + "2018_data_01h.dat") as fh:
    for line in fh:
        v = np.nan_to_num(np.array(line.rstrip("\r\n").replace("NA", "nan").split(","), dtype=float)) / 100
        s = np.array([v[n].mean() for n in nbrs])
        o = v[targets]
        dry = s < 0.02
        own += o; surr += s; own_drysurr += np.where(dry, o, 0); n_wet_drysurr += (dry & (o > 0))
res = pd.DataFrame({"group": labels, "total": own, "surr_total": surr, "ratio_to_surr": own / surr,
                    "share_total_dry_surroundings": own_drysurr / own, "wet_hours_dry_surroundings": n_wet_drysurr})
print(res.groupby("group").agg(n=("total", "size"), total_mm=("total", "median"), ratio_to_surr=("ratio_to_surr", "median"),
                               share_dry_surr=("share_total_dry_surroundings", "median"),
                               wet_h_dry_surr=("wet_hours_dry_surroundings", "median")).round(2).to_string())
res.to_csv(OUT + "analysis/excess_only_check_2018.csv", index=False)
