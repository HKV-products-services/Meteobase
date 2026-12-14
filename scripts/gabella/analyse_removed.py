import numpy as np
import pandas as pd

times = pd.read_csv("T:/2Ruud/2014_datetimes.dat")["datetimes"]
parse = lambda l: np.array(l.rstrip("\r\n").replace("NA", "nan").split(","), dtype=float)
bins = [0, 1, 2, 5, 10, 20, 50, 100, 1e9]
h_rem = np.zeros(len(bins) - 1); h_all = np.zeros(len(bins) - 1)
rows = []
with open("T:/2Ruud/2014_data_01h.dat") as fa, open("T:/2Ruud/2014_data_01h_gabella_partA.dat") as fb:
    for t, (la, lb) in enumerate(zip(fa, fb)):
        if la == lb:
            a = parse(la); rows.append((times[t], np.nansum(a), 0.0, 0, np.nanmax(a, initial=0)))
            h_all += np.histogram(a[a > 0], bins)[0]
            continue
        a, b = parse(la), parse(lb)
        rem = np.nan_to_num(a - b)
        h_all += np.histogram(a[a > 0], bins)[0]; h_rem += np.histogram(a[rem > 0], bins)[0]
        rows.append((times[t], np.nansum(a), rem.sum(), int((rem > 0).sum()), np.nanmax(a, initial=0)))
df = pd.DataFrame(rows, columns=["time", "total", "removed", "n_flag", "max_value"])
df["time"] = pd.to_datetime(df["time"])
print("rain removed: %.3f%% of total" % (100 * df.removed.sum() / df.total.sum()))
m = df.groupby(df.time.dt.month)[["total", "removed", "n_flag"]].sum()
m["pct_removed"] = 100 * m.removed / m.total
print(m.round(3).to_string())
print("value class of flagged cells (data units):")
for lo, hi, r, a in zip(bins[:-1], bins[1:], h_rem, h_all):
    print(f"  [{lo:g},{hi:g}) flagged {int(r):9d} of {int(a):10d} wet = {100 * r / max(a, 1):.2f}%")
print("hours with most removed rain:")
print(df.sort_values("removed", ascending=False).head(8).to_string(index=False))
df.to_csv("D:/5635.10/gabella/analysis/removed_per_hour.csv", index=False)
