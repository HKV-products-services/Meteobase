"""
Check and summarise the final Gabella output for all years.

Format check (what the R script reads): same number of lines and columns as the input, CRLF line
endings, every token unchanged except clutter -> NA (or -> neighbour mean for --fill mean runs). Summary per year: % of rain volume and of wet
cell-hours set to NA, number of static cells (all hours NA).

usage: python check_all_years.py <name>   e.g. A_edge_static_exc_prot16_NA
"""
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

DATA = "Z:/PR/5635_10/gabella/"
NAME = sys.argv[1] if len(sys.argv) > 1 else "A_edge_static_exc_prot16_NA"
YEARS = [2013, 2014, 2015, 2016, 2017, 2018, 2019]
# --fill mean runs: clutter gets the neighbour mean instead of NA. Then pct_volume_removed = NET
# volume change (input - output) and pct_wet_cellhours_NA = % of wet cell-hours whose value changed.
MEAN = "mean" in NAME


def check_year(year):
    fin = DATA + f"{year}_data_01h.dat"
    fout = DATA + f"output/{year}_data_01h_gabella_{NAME}.dat"
    n_lines = n_changed_lines = n_bad = n_crlf = 0
    total = removed = 0.0
    n_wet = n_na = 0
    with open(fin, newline="") as fa, open(fout, newline="") as fb:
        for la, lb in zip(fa, fb):
            n_lines += 1
            n_crlf += lb.endswith("\r\n")
            ta = la.rstrip("\r\n").split(",")
            a = np.array(ta, dtype=object)
            va = pd.to_numeric(pd.Series(ta), errors="coerce").to_numpy()
            total += np.nansum(va)
            n_wet += int((va > 0).sum())
            if la == lb:
                continue
            n_changed_lines += 1
            tb = np.array(lb.rstrip("\r\n").split(","), dtype=object)
            if len(tb) != len(a):
                n_bad += 1
                continue
            diff = a != tb
            if MEAN:  # clutter -> integer neighbour mean; nodata must stay NA
                vb = pd.to_numeric(pd.Series(tb), errors="coerce").to_numpy()
                n_bad += int((diff & ((a == "NA") | (tb == "NA"))).sum())
                removed += np.nansum(va[diff]) - np.nansum(vb[diff])  # net change
                n_na += int((diff & (va > 0)).sum())
                continue
            n_bad += int((diff & (tb != "NA")).sum())  # anything other than X -> NA is an error
            gone = diff & (tb == "NA")
            removed += np.nansum(va[gone])
            n_na += int((gone & (va > 0)).sum())
        extra = sum(1 for _ in fa) + sum(1 for _ in fb)  # lines left in either file = length mismatch
    static = pd.read_csv(DATA + f"output/{year}_data_01h_gabella_{NAME}_staticmask.csv")
    return dict(year=year, hours=n_lines, length_mismatch=extra, crlf_lines=n_crlf, bad_tokens=n_bad,
                hours_changed=n_changed_lines, static_cells=len(static),
                pct_volume_removed=round(100 * removed / total, 3),
                pct_wet_cellhours_NA=round(100 * n_na / max(n_wet, 1), 3),
                mean_total_mm=round(total / 100 / 50752, 1))


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=len(YEARS)) as ex:
        res = list(ex.map(check_year, YEARS))
    df = pd.DataFrame(res)
    print(df.to_string(index=False))
    df.to_csv(f"D:/5635.10/gabella/analysis/summary_all_years_{NAME}.csv", index=False)
    ok = (df.length_mismatch == 0) & (df.bad_tokens == 0) & (df.crlf_lines == df.hours)  # output must be CRLF
    print("FORMAT OK for all years" if ok.all() else f"FORMAT PROBLEMS in {df.year[~ok].tolist()}")
