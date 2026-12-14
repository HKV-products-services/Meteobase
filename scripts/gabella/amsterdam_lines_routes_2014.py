"""
Amsterdam clutter lines (2014, part A flag frequency) with Schiphol runways, extended runway centre lines and the
arrival (IAF) / departure (SID exit) points. Runway thresholds from eAIP Netherlands AD 2.12 EHAM, points from
ENR 4.4 (AIRAC AMDT 11-2026; runway layout unchanged since 2003, so valid for 2014). Routes between points are
NOT drawn: real tracks follow STARs/SIDs and vectoring, not straight lines.
"""
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pyproj import Transformer

OUT = "D:/5635.10/gabella/"
DATA = "Z:/PR/5635_10/gabella/"


def dms(s):
    """'521801.35N' / '0044700.55E' -> decimal degrees."""
    n = 2 if s[-1] in "NS" else 3  # degree digits
    return int(s[:n]) + int(s[n:n + 2]) / 60 + float(s[n + 2:-1]) / 3600


RWY = {  # designator: (THR, opposite end) from AD 2.12
    "04/22": ("521801.35N 0044700.55E", "521850.51N 0044810.90E"),
    "06/24": ("521720.78N 0044414.01E", "521815.66N 0044636.93E"),
    "09/27": ("521900.09N 0044451.57E", "521906.16N 0044748.83E"),
    "18C/36C": ("521953.04N 0044424.11E", "521806.42N 0044414.32E"),
    "18L/36R": ("521858.19N 0044646.89E", "521726.96N 0044638.45E"),
    "18R/36L": ("522136.93N 0044242.21E", "521942.89N 0044231.81E"),
}
LABEL = {"04/22": (1, (6, -10)), "06/24": (0, (-34, -10)), "09/27": (1, (2, 6)), "18C/36C": (0, (-40, 2)),
         "18L/36R": (1, (4, -10)), "18R/36L": (0, (-40, 0))}  # (end index, label offset in points)
POINTS = {  # ENR 4.4; IAF = arrival entry, others = SID exit points
    "ARTIP (IAF)": "523040.4N 0053408.7E", "SUGOL (IAF)": "523131.8N 0035802.5E", "RIVER (IAF)": "515446.0N 0040757.3E",
    "ANDIK": "524422N 0051614E", "ARNEM": "520547N 0060436E", "LOPIK": "515551N 0050745E", "BERGI": "524456N 0042132E",
    "VALKO": "520417N 0035023E", "LEKKO": "515527N 0044602E", "RENDI": "520342N 0054032E",
}
tr = Transformer.from_crs("EPSG:4326", "EPSG:28992", always_xy=True)


def rd(s):
    lat, lon = (dms(p) for p in s.split())
    x, y = tr.transform(lon, lat)
    return x / 1000, y / 1000


freq = pd.read_csv(DATA + "output/2014_data_01h_gabella_A_edge_NA_clutterfreq.csv")
c = pd.read_csv(OUT + "analysis/final_per_cell_2014.csv")
c["freq_day"] = c.nflag_day_A / c.n_wet_day
c["freq_night"] = c.nflag_night_A / c.n_wet_night
ix = ((freq.rdx - freq.rdx.min()) // 1000).astype(int); iy = ((freq.rdy.max() - freq.rdy) // 1000).astype(int)
ext = [(freq.rdx.min() - 500) / 1000, (freq.rdx.max() + 500) / 1000,
       (freq.rdy.min() - 500) / 1000, (freq.rdy.max() + 500) / 1000]


def grid(v):
    g = np.full((iy.max() + 1, ix.max() + 1), np.nan); g[iy, ix] = v
    return g


def overlay(a, zoom):
    for name, (p, q) in RWY.items():
        (x0, y0), (x1, y1) = rd(p), rd(q)
        u = np.array([x1 - x0, y1 - y0]); u /= np.hypot(*u)
        for (xs, ys), s in [((x0, y0), -1), ((x1, y1), 1)]:  # extended centre line 20 km beyond each end
            a.plot([xs, xs + s * 20 * u[0]], [ys, ys + s * 20 * u[1]], c="tab:blue", lw=0.9, ls="--", alpha=0.8)
        a.plot([x0, x1], [y0, y1], c="k", lw=2.5, solid_capstyle="butt")
        if zoom:  # label at the runway end, pushed outward
            end, (dx, dy) = LABEL[name]
            a.annotate(name, rd(RWY[name][end]), xytext=(dx, dy), textcoords="offset points", fontsize=7,
                       bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.7))
    for name, s in POINTS.items():
        x, y = rd(s)
        iaf = "IAF" in name
        a.plot(x, y, "^" if iaf else "o", c="tab:green" if iaf else "tab:purple", ms=7, mec="k", mew=0.5)
        a.annotate(name, (x, y), xytext=(5, -3), textcoords="offset points", fontsize=7)
    for n, (x, y) in {"Amsterdam": (121.5, 487.0), "Almere": (143.0, 486.5), "Uithoorn": (117.5, 469.0),
                      "Abcoude": (128.5, 473.5), "Haarlem": (104.0, 488.4)}.items():
        a.plot(x, y, "s", c="0.3", ms=3); a.annotate(n, (x, y), xytext=(3, 3), textcoords="offset points", fontsize=7, c="0.3")


X0, X1, Y0, Y1 = 95, 165, 455, 510
fig, a = plt.subplots(figsize=(11, 9))
im = a.imshow(grid(c.freq_day), extent=ext, cmap="magma_r", vmin=0, vmax=0.3)
overlay(a, True)
cx, cy = (X0 + X1) / 2, (Y0 + Y1) / 2
for name, s in POINTS.items():  # points outside the map: arrow at the edge pointing towards them
    x, y = rd(s)
    if X0 <= x <= X1 and Y0 <= y <= Y1:
        continue
    d = np.array([x - cx, y - cy]); t = min((X1 - cx - 1.5) / abs(d[0]) if d[0] else np.inf,
                                            (Y1 - cy - 1.5) / abs(d[1]) if d[1] else np.inf)
    ex, ey = cx + t * d[0], cy + t * d[1]
    col = "tab:green" if "IAF" in name else "tab:purple"
    a.annotate("", (ex, ey), xytext=(ex - 3 * d[0] / np.hypot(*d), ey - 3 * d[1] / np.hypot(*d)),
               arrowprops=dict(arrowstyle="-|>", color=col, lw=1.5))
    a.annotate(name.replace(" (IAF)", " (IAF)"), (ex, ey), xytext=(-8 * np.sign(d[0]) - (30 if d[0] > 0 else 0), -12 if d[1] > 0 else 6),
               textcoords="offset points", fontsize=8, color=col, fontweight="bold")
a.set_xlim(X0, X1); a.set_ylim(Y0, Y1); a.set_aspect("equal")
a.set_title("Clutterlijnen rond Schiphol, 2014: fractie natte uren geflagd door Gabella deel A, overdag (09-20 UTC)",
            fontsize=10)
a.set_xlabel("RD x [km]"); a.set_ylabel("RD y [km]")
fig.colorbar(im, ax=a, shrink=0.6, extend="max", label="fractie natte uren geflagd (deel A)")
a.plot([], [], c="k", lw=2.5, label="baan Schiphol")
a.plot([], [], c="tab:blue", ls="--", label="verlengde baanas (20 km)")
a.plot([], [], "^", c="tab:green", mec="k", label="richting naderingspunt (IAF)")
a.plot([], [], "o", c="tab:purple", mec="k", label="richting vertrekpunt (SID-exit)")
a.legend(loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=4, fontsize=8, frameon=False)
plt.savefig(OUT + "figures/amsterdam_lines_routes_2014.png", dpi=100, bbox_inches="tight")
