"""
Diurnal cycle of the Amsterdam clutter lines (Schiphol aircraft hypothesis), 2014 (radar De Bilt).
Part A only (A_edge_NA, no static mask, no protection): flag = NA in output where input has data.
Per local hour (Europe/Amsterdam) and per group of cells: fraction of all cell-hours flagged and wet,
compared with background cells in the same region. Schiphol night regime: 23-06 local.
"""
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA = "Z:/PR/5635_10/gabella/"
ORIG = DATA + "2014_data_01h.dat"
FILT = DATA + "output/2014_data_01h_gabella_A_edge_NA.dat"
OUT = "D:/5635.10/gabella/"

freq = pd.read_csv(DATA + "output/2014_data_01h_gabella_A_edge_NA_clutterfreq.csv")
x, y, fr = freq.rdx, freq.rdy, freq.freq
region = x.between(95000, 165000) & y.between(455000, 510000)
groups = {
    "Uithoorn-Abcoude (E-W)": x.between(117000, 130000) & y.between(472000, 474999) & (fr > 0.15),
    "Almere (SW-NE)": x.between(135000, 150000) & y.between(483000, 491999) & (fr > 0.12),
    "achtergrond regio": region & (fr < 0.03),
}
idx = {k: np.flatnonzero(v.to_numpy()) for k, v in groups.items()}
for k, v in idx.items():
    print(f"{k}: {len(v)} cells")

times = pd.to_datetime(pd.read_csv(DATA + "2014_datetimes.dat")["datetimes"])
local_hour = times.dt.tz_localize("UTC").dt.tz_convert("Europe/Amsterdam").dt.hour.to_numpy()

parse = lambda l: np.array(l.rstrip("\r\n").replace("NA", "nan").split(","), dtype=float)
flag = {k: np.zeros(24) for k in idx}
wet = {k: np.zeros(24) for k in idx}
n_h = np.zeros(24)
with open(ORIG) as fo, open(FILT) as ff:
    for t, (lo, lf) in enumerate(zip(fo, ff)):
        h = local_hour[t]
        n_h[h] += 1
        o = parse(lo)
        f = np.isnan(parse(lf)) & ~np.isnan(o) if lf != lo else np.zeros(len(o), bool)
        for k, i in idx.items():
            flag[k][h] += f[i].sum() / len(i)
            wet[k][h] += (o[i] > 0).sum() / len(i)

df = pd.DataFrame({"hour_local": range(24), "n_hours": n_h})
for k in idx:
    df[f"flag_{k}"] = flag[k] / n_h  # fraction of all hours flagged
    df[f"wet_{k}"] = wet[k] / n_h
    df[f"freq_{k}"] = flag[k] / np.maximum(wet[k], 1)  # flagged / wet (as in clutterfreq)
df.to_csv(OUT + "analysis/amsterdam_lines_diurnal_2014.csv", index=False)

night = np.isin(df.hour_local, [23, 0, 1, 2, 3, 4, 5])
bg = df["flag_achtergrond regio"]
print("\nfraction of hours flagged (excess over background), local time")
for k in list(idx)[:2]:
    ex = df[f"flag_{k}"] - bg
    print(f"{k}: night 23-06 {df[f'flag_{k}'][night].mean():.3f} (excess {ex[night].mean():.3f}), "
          f"day 07-22 {df[f'flag_{k}'][~night].mean():.3f} (excess {ex[~night].mean():.3f}), "
          f"ratio excess night/day {ex[night].mean() / ex[~night].mean():.2f}")
print(f"background: night {bg[night].mean():.3f}, day {bg[~night].mean():.3f}")
print(df.round(3).to_string(index=False))

fig, ax = plt.subplots(1, 2, figsize=(13, 4.5))
for k, c in zip(idx, ["tab:red", "tab:blue", "0.4"]):
    ax[0].plot(df.hour_local, df[f"flag_{k}"], "o-", c=c, label=k)
    ax[1].plot(df.hour_local, df[f"wet_{k}"], "o-", c=c, label=k)
for a, t in zip(ax, ["Fractie van alle uren geflagd (deel A)", "Fractie van alle uren nat (> 0 mm)"]):
    a.axvspan(-0.5, 5.5, color="0.9"); a.axvspan(22.5, 23.5, color="0.9")
    a.set_xlabel("uur (lokale tijd, begin uur)"); a.set_title(t, fontsize=11); a.set_xticks(range(0, 24, 3))
ax[0].legend(fontsize=9)
ax[0].text(0, ax[0].get_ylim()[1] * 0.95, "nachtregime Schiphol", fontsize=8, va="top")
plt.tight_layout()
plt.savefig(OUT + "figures/amsterdam_lines_diurnal_2014.png", dpi=90)
