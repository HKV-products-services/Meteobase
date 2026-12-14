"""
Candidate extension of the static mask: cells whose unfiltered annual total is >= E x the local median
(8 km, excluding candidates) regardless of the part A flag frequency (large clutter blobs that part A
does not flag: Maasvlakte, Wadden, ...). Checks whether candidates are clutter rather than real rain:
- n_wet ratio: wet hours of the cell / local median wet hours (clutter echoes also in dry hours -> > 1;
  a real local rain maximum has more mm, not many more wet hours);
- persistence: candidate in how many years (real rain maxima do not stay in the same cell year after year).
Uses only the pass-1 clutterfreq CSVs (n_wet, total_mm of the unfiltered input).
"""
import sys

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, "D:/5635.10/gabella")
from gabella_filter import local_excess

O = "Z:/PR/5635_10/gabella/output/"
OUT = "D:/5635.10/gabella/"
E = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
PASS1 = {y: O + f"{y}_data_01h_gabella_A_edge_static_exc_prot16_NA_clutterfreq_pass1.csv" for y in range(2013, 2019)}
PASS1[2014] = O + "2014_data_01h_gabella_A_edge_static_exc_NA_clutterfreq.csv"
PASS1[2017] = O + "2017_data_01h_gabella_A_edge_static_exc_prot16_mean5_clutterfreq_pass1.csv"  # Mar-Dec
MASK = {y: O + f"{y}_data_01h_gabella_A_edge_static_exc_prot16_mean5_staticmask.csv" for y in range(2013, 2019)}


def ratio(d, col, exclude, radius=8000):
    r = local_excess(d.rdx, d.rdy, d[col].to_numpy(), exclude=exclude, radius=radius)
    return local_excess(d.rdx, d.rdy, d[col].to_numpy(), exclude=exclude | (r >= 1.3), radius=radius)


res, rows = {}, []
for y, f in PASS1.items():
    d = pd.read_csv(f)
    st = d.cellnr.isin(pd.read_csv(MASK[y]).cellnr).to_numpy()
    r_tot = ratio(d, "total_mm", st)
    cand = (r_tot >= E) & ~st
    r_wet = ratio(d, "n_wet", st | cand)
    res[y] = d.assign(static=st, r_tot=r_tot, r_wet=r_wet, cand=cand)
    rest = ~st & ~cand
    rows.append(dict(year=y, static=int(st.sum()), new=int(cand.sum()),
                     pct_volume_new=round(100 * (d.total_mm[cand] - d.total_mm[cand] / r_tot[cand]).sum() / d.total_mm.sum(), 2),
                     med_r_wet_new=round(np.median(r_wet[cand]), 2) if cand.any() else np.nan,
                     share_new_r_wet_gt_1_2=round((r_wet[cand] > 1.2).mean(), 2) if cand.any() else np.nan,
                     p99_r_tot_rest=round(np.percentile(r_tot[rest], 99), 2)))
t = pd.DataFrame(rows)
cnt = sum(res[y].cand.astype(int) for y in res)
radar = {y: "DB" if y <= 2016 else "HW" for y in res}
for y in res:
    same = [z for z in res if z != y and radar[z] == radar[y]]
    t.loc[t.year == y, "new_also_cand_or_static_other_year_same_radar"] = round(
        np.mean([any(res[z].cand[i] or res[z].static[i] for z in same) for i in np.flatnonzero(res[y].cand)]), 2)
print(f"E = {E}")
print(t.to_string(index=False))
t.to_csv(OUT + f"analysis/excess_only_candidates_E{E:g}.csv", index=False)

d0 = res[2013]
fig, ax = plt.subplots(2, 3, figsize=(15, 13))
for a, y in zip(ax.ravel(), res):
    d = res[y]
    a.scatter(d.rdx / 1000, d.rdy / 1000, s=0.3, c="0.85")
    a.scatter(d.rdx[d.static] / 1000, d.rdy[d.static] / 1000, s=3, c="0.35", label="statisch masker nu")
    c = d[d.cand]
    sc = a.scatter(c.rdx / 1000, c.rdy / 1000, s=6, c=c.r_wet, cmap="viridis", vmin=0.8, vmax=2,
                   label=f"nieuw: jaarsom >= {E:g} x lokale mediaan")
    a.set_title(f"{y} ({'De Bilt' if y <= 2016 else 'Herwijnen' if y > 2017 else 'Herwijnen, mrt-dec'}): "
                f"{int(d.cand.sum())} nieuwe cellen", fontsize=10)
    a.set_aspect("equal"); a.set_xticks([]); a.set_yticks([])
ax[0, 0].legend(loc="upper left", fontsize=8, markerscale=3)
fig.colorbar(sc, ax=ax, shrink=0.4, location="bottom", pad=0.02, extend="both",
             label="nieuwe cellen: natte uren / lokale mediaan natte uren")
plt.savefig(OUT + f"figures/excess_only_candidates_E{E:g}.png", dpi=80, bbox_inches="tight")
