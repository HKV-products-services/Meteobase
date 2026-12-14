"""
Diurnal cycle of the part A flags (anaprop signature), 2014, whole country. Part A only (A_edge_NA: no static
mask, no protection): flag = NA in output where the input has data. Per UTC hour and season: flagged / wet
cell-hours, and removed volume / total volume. Writes analysis/anaprop_hourly_2014.csv.
"""
import numpy as np
import pandas as pd

DATA = "Z:/PR/5635_10/gabella/"
ORIG = DATA + "2014_data_01h.dat"
FILT = DATA + "output/2014_data_01h_gabella_A_edge_NA.dat"
OUT = "D:/5635.10/gabella/"
SEASON = {12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM", 6: "JJA", 7: "JJA", 8: "JJA",
          9: "SON", 10: "SON", 11: "SON"}

times = pd.to_datetime(pd.read_csv(DATA + "2014_datetimes.dat")["datetimes"])
parse = lambda l: np.array(l.rstrip("\r\n").replace("NA", "nan").split(","), dtype=float)
rows = []
with open(ORIG) as fo, open(FILT) as ff:
    for t, (lo, lf) in enumerate(zip(fo, ff)):
        o = parse(lo)
        f = np.isnan(parse(lf)) & ~np.isnan(o) if lf != lo else np.zeros(len(o), bool)
        rows.append((times[t].hour, SEASON[times[t].month], int((o > 0).sum()), int((f & (o > 0)).sum()),
                     np.nansum(o) / 100, o[f].sum() / 100))
df = pd.DataFrame(rows, columns=["hour_utc", "season", "wet", "flag", "total", "removed"])
df.to_csv(OUT + "analysis/anaprop_hourly_2014_raw.csv", index=False)

g = df.groupby(["hour_utc", "season"])[["wet", "flag", "total", "removed"]].sum()
freq = (100 * g.flag / g.wet).unstack().round(2)[["DJF", "MAM", "JJA", "SON"]]
a = df.groupby("hour_utc")[["wet", "flag", "total", "removed"]].sum()
freq["jaar"] = (100 * a.flag / a.wet).round(2)
freq["volume_jaar"] = (100 * a.removed / a.total).round(2)
freq["natte_celuren_jaar_mln"] = (a.wet / 1e6).round(2)
freq.to_csv(OUT + "analysis/anaprop_hourly_2014.csv")
print(freq.to_string())
