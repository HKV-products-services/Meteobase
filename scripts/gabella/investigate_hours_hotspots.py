"""
Open points 1 and 2 of the 2014 part A run:
 1) hours with much rain removed (2014-07-19 08:00, 2014-04-30 08:00, ...): convection or clutter?
    + diurnal cycle of the flags (many top hours around 08 UTC).
 2) Gabella-only hotspots Haarlem-Amsterdam: where exactly, when (day/night), how large.
"""
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DATA = "Z:/PR/5635_10/gabella/"
ORIG = DATA + "2014_data_01h.dat"
FILT = DATA + "output/2014_data_01h_gabella_A_NA.dat"  # part A, clutter = NA
LOC = "X:/Historisch/Meteobase/berekening_rasters/locations/"  # Meteobase cluttermap
OUT = "D:/5635.10/gabella/"
RADARS = {"De Bilt": (140687, 457071), "Den Helder": (114864, 551973)}
HOURS = ["2014-07-19 08:00", "2014-04-30 08:00", "2014-03-30 08:00", "2014-10-31 20:00"]
BOX = dict(x=(90000, 160000), y=(435000, 505000))  # Haarlem - Amsterdam - Utrecht

parse = lambda l: np.array(l.rstrip("\r\n").replace("NA", "nan").split(","), dtype=float)
removed = lambda a, b: np.where(np.isnan(b) & ~np.isnan(a), a, 0.0)  # clutter written as NA
times = pd.to_datetime(pd.read_csv(DATA + "2014_datetimes.dat")["datetimes"])
cells = pd.read_csv(DATA + "cells_hires_RD_all.dat", sep="\t", usecols=range(10))
land = cells[cells.land == 1].reset_index(drop=True)
cm = np.genfromtxt(LOC + "cluttermap_hires_v3.dat", delimiter=",").T[::-1]
land["meteobase_clutter"] = np.nan_to_num(cm[land.row - 1, land.col - 1]) > 0

want = {times.searchsorted(pd.Timestamp(h)): h for h in HOURS}
want_ctx = {i + d for i in want for d in (-1, 1)}  # hour before/after
fields = {}
flag_hod = np.zeros((24, len(land)), dtype=np.int32)  # flags per hour of day
wet_hod = np.zeros((24, len(land)), dtype=np.int32)
flag_val = []  # values of flagged cells in the box
inbox = land.rdx.between(*BOX["x"]).to_numpy() & land.rdy.between(*BOX["y"]).to_numpy()
with open(ORIG) as fa, open(FILT) as fb:
    for t, (la, lb) in enumerate(zip(fa, fb)):
        hod = times[t].hour
        a = parse(la)
        wet_hod[hod] += a > 0
        if t in want or t in want_ctx:
            fields[t] = (a, parse(lb))
        if la == lb:
            continue
        b = parse(lb)
        flag = removed(a, b) > 0
        flag_hod[hod] += flag
        flag_val.append(a[flag & inbox])
flag_val = np.concatenate(flag_val) / 100.0

land["n_flag"] = flag_hod.sum(0)
land["n_wet"] = wet_hod.sum(0)
land["freq"] = land.n_flag / land.n_wet
night = [0, 1, 2, 3, 4, 5, 6, 7, 8, 21, 22, 23]
day = [h for h in range(24) if h not in night]
land["freq_night"] = flag_hod[night].sum(0) / wet_hod[night].sum(0)
land["freq_day"] = flag_hod[day].sum(0) / wet_hod[day].sum(0)
dx, dy = land.rdx - RADARS["De Bilt"][0], land.rdy - RADARS["De Bilt"][1]
land["dist_debilt_km"] = np.hypot(dx, dy) / 1000
land["az_debilt"] = np.degrees(np.arctan2(dx, dy)) % 360

# ---- 1: selected hours -------------------------------------------------------------
print("=== Selected hours ===")
for t, h in want.items():
    a, b = fields[t]
    rem = removed(a, b)
    fl = rem > 0
    print(f"{h}: total {np.nansum(a)/100:.0f} mm·cells, removed {rem.sum()/100:.0f} ({100*rem.sum()/np.nansum(a):.0f}%), "
          f"{fl.sum()} cells flagged; flagged values: median {np.median(a[fl])/100:.2f}, p90 {np.percentile(a[fl],90)/100:.2f}, "
          f"max {a[fl].max()/100:.1f} mm; wet cells {int((a>0).sum())}; "
          f"wet cells hour before/after {int((fields[t-1][0]>0).sum())}/{int((fields[t+1][0]>0).sum())}; "
          f"flagged cells also wet before/after: {int((fl & (fields[t-1][0]>0)).sum())}/{int((fl & (fields[t+1][0]>0)).sum())}")

fig, ax = plt.subplots(len(want), 3, figsize=(15, 5.2 * len(want)))
for k, (t, h) in enumerate(want.items()):
    for j, tt in enumerate((t - 1, t, t + 1)):
        a, b = fields[tt]
        mm = a / 100.0
        rem = removed(a, b) > 0
        axk = ax[k, j]
        axk.scatter(land.rdx, land.rdy, s=0.5, c="0.9")
        w = mm > 0
        sc = axk.scatter(land.rdx[w], land.rdy[w], s=0.8, c=mm[w], cmap="viridis_r", norm=matplotlib.colors.LogNorm(0.01, 20))
        axk.scatter(land.rdx[rem], land.rdy[rem], s=3, c="red", label="geflagd (deel A)")
        for n, (x, y) in RADARS.items():
            axk.plot(x, y, "k^", ms=6)
        axk.set_title(f"{times[tt]:%Y-%m-%d %H:%M}  geflagd {int(rem.sum())}", fontsize=10)
        axk.set_aspect("equal"); axk.set_xticks([]); axk.set_yticks([])
    plt.colorbar(sc, ax=ax[k, 2], shrink=0.7, label="mm/uur")
ax[0, 0].legend(loc="upper left", markerscale=4)
plt.tight_layout()
plt.savefig(OUT + "figures/gabella_2014_tophours.png", dpi=90)

# ---- diurnal cycle --------------------------------------------------------------------
print("\n=== Diurnal cycle (all cells) ===")
dc = pd.DataFrame({"n_flag": flag_hod.sum(1), "wet": wet_hod.sum(1)})
dc["freq_%"] = 100 * dc.n_flag / dc.wet
print(dc.round(3).T.to_string())

# ---- 2: hotspots Haarlem - Amsterdam ------------------------------------------------
hot = land[inbox & (land.freq > 0.08)].sort_values("freq", ascending=False)
print(f"\n=== Hotspots in box (freq > 0.08): {len(hot)} cells, {int(hot.meteobase_clutter.sum())} in Meteobase cluttermap ===")
print(hot[["cellnr", "rdx", "rdy", "n_wet", "n_flag", "freq", "freq_day", "freq_night",
           "dist_debilt_km", "az_debilt", "meteobase_clutter"]].round(3).head(30).to_string(index=False))
print("box mean freq day/night: %.4f / %.4f" % (land.freq_day[inbox].mean(), land.freq_night[inbox].mean()))
print("flagged values in box [mm]: median %.2f, share 0.01 mm %.1f%%, share >= 0.5 mm %.1f%%"
      % (np.median(flag_val), 100 * np.mean(flag_val <= 0.01), 100 * np.mean(flag_val >= 0.5)))
land.to_csv(OUT + "analysis/hotspots_2014_partA.csv", index=False)

b = land[inbox]
fig, ax = plt.subplots(1, 3, figsize=(19, 6.5))
for a_, col, ttl in zip(ax, ["freq", "freq_day", "freq_night"],
                        ["alle uren", "dag (09-20 UTC)", "nacht (21-08 UTC)"]):
    sc = a_.scatter(b.rdx, b.rdy, s=28, marker="s", c=b[col], cmap="magma_r", vmin=0, vmax=0.25)
    mc = b[b.meteobase_clutter]
    a_.scatter(mc.rdx, mc.rdy, s=28, marker="s", facecolors="none", edgecolors="tab:blue", lw=0.8)
    x0, y0 = RADARS["De Bilt"]
    a_.plot(x0, y0, "k^", ms=9)
    for az in range(0, 360, 10):  # radials from De Bilt
        a_.plot([x0, x0 + 200000 * np.sin(np.radians(az))], [y0, y0 + 200000 * np.cos(np.radians(az))], c="0.7", lw=0.4)
    for n, (x, y) in {"Haarlem": (103921, 488391), "Amsterdam": (121479, 487016), "Schiphol": (112500, 480409),
                      "Utrecht": (136000, 455900)}.items():
        a_.annotate(n, (x, y), fontsize=8, color="tab:green")
    a_.set_xlim(*BOX["x"]); a_.set_ylim(*BOX["y"]); a_.set_aspect("equal")
    a_.set_title(f"Gabella deel A 2014, fractie natte uren geflagd: {ttl}", fontsize=10)
plt.colorbar(sc, ax=ax, shrink=0.8, label="fractie (blauw kader = Meteobase cluttermap; lijnen = radialen De Bilt per 10°)")
plt.savefig(OUT + "figures/gabella_2014_hotspots_amsterdam.png", dpi=90, bbox_inches="tight")
