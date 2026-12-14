"""
Effect of --protect-wet 16 (do not flag peaks with >= 16 of 24 wet neighbours) on the final
2014 approach (A + edge scaling + static 0.1/excess 1.1, fill NA): rain given back per hour,
top hours (convection vs anaprop) and the cells that dominated the removed volume.
"""
import numpy as np
import pandas as pd

DATA = "Z:/PR/5635_10/gabella/"
ORIG = DATA + "2014_data_01h.dat"
BASE = DATA + "output/2014_data_01h_gabella_A_edge_static_exc_NA.dat"
PROT = DATA + "output/2014_data_01h_gabella_A_edge_static_exc_prot16_NA.dat"
OUT = "D:/5635.10/gabella/"
CELLS = {"Den Bosch": (150725, 409793), "Den Bosch 2": (149725, 409793), "Groningen": (236725, 579793),
         "Twente/Nordhorn": (267725, 500793), "Hardenberg": (247725, 510793),
         "Wadden N Schiermonnikoog": (214725, 624793), "Hoogersmilde": (222725, 545793)}
HOURS = ["2014-07-19 08:00", "2014-03-30 08:00", "2014-04-30 08:00", "2014-10-31 20:00"]

parse = lambda l: np.array(l.rstrip("\r\n").replace("NA", "nan").split(","), dtype=float)
removed = lambda a, b: np.where(np.isnan(b) & ~np.isnan(a), a, 0.0) / 100
times = pd.to_datetime(pd.read_csv(DATA + "2014_datetimes.dat")["datetimes"])
cells = pd.read_csv(DATA + "cells_hires_RD_all.dat", sep="\t", usecols=range(10))
land = cells[cells.land == 1].reset_index(drop=True)
idx = {k: land.index[(land.rdx == x) & (land.rdy == y)][0] for k, (x, y) in CELLS.items()}
want = {times.searchsorted(pd.Timestamp(h)): h for h in HOURS}

rows, cell_rows = [], []
rem_base_cell = np.zeros(len(land)); rem_prot_cell = np.zeros(len(land)); total = np.zeros(len(land))
with open(ORIG) as fo, open(BASE) as fb, open(PROT) as fp:
    for t, (lo, lb, lp) in enumerate(zip(fo, fb, fp)):
        o = parse(lo)
        total += np.nan_to_num(o) / 100
        rb = removed(o, parse(lb)) if lb != lo else np.zeros(len(o))
        rp = removed(o, parse(lp)) if lp != lo else np.zeros(len(o))
        rem_base_cell += rb; rem_prot_cell += rp
        rows.append((times[t], np.nansum(o) / 100, rb.sum(), rp.sum(), int((rb > 0).sum()), int((rp > 0).sum())))
        if t in want:
            cell_rows.append({"hour": want[t], **{k: f"{o[i] / 100:.1f} mm: {'NA' if rb[i] > 0 else 'kept'} -> "
                                                    f"{'NA' if rp[i] > 0 else 'kept'}" for k, i in idx.items()}})
df = pd.DataFrame(rows, columns=["time", "total", "removed_base", "removed_prot", "n_base", "n_prot"])
df["given_back"] = df.removed_base - df.removed_prot
df.to_csv(OUT + "analysis/protect_wet_per_hour_2014.csv", index=False)

tot = df.total.sum()
print(f"volume removed: final {100 * df.removed_base.sum() / tot:.2f}%  with protection {100 * df.removed_prot.sum() / tot:.2f}%")
print(f"cell-hours set to NA: final {df.n_base.sum()}  with protection {df.n_prot.sum()} "
      f"({100 * (1 - df.n_prot.sum() / df.n_base.sum()):.1f}% fewer)")
print("\nselected hours (removed mm-cells: final -> protected):")
for t, h in want.items():
    r = df.iloc[t]
    print(f"  {h}: total {r.total:.0f}, removed {r.removed_base:.0f} ({100 * r.removed_base / r.total:.0f}%) -> "
          f"{r.removed_prot:.0f} ({100 * r.removed_prot / r.total:.0f}%), cells {r.n_base} -> {r.n_prot}")
print("\nselected cells in those hours:")
print(pd.DataFrame(cell_rows).set_index("hour").T.to_string())
print("\nhours with most rain given back:")
print(df.sort_values("given_back", ascending=False).head(10).round(1).to_string(index=False))
m = df.groupby(df.time.dt.month)[["total", "removed_base", "removed_prot"]].sum()
print("\nper month % removed:")
print((100 * m[["removed_base", "removed_prot"]].div(m.total, axis=0)).round(2).T.to_string())
land["removed_final_mm"] = rem_base_cell; land["removed_prot_mm"] = rem_prot_cell; land["total_mm"] = total
land.to_csv(OUT + "analysis/protect_wet_per_cell_2014.csv", index=False)
