"""Fase D punt 2: handregenmeter-uren nov-dec 2016 per soort (waarde/-999/geen rij), nieuw tegen productie. Alleen lezen."""
import sqlite3
from collections import Counter
from pathlib import Path

# 2026-11-13: kopie uit output/work/validatie/D (niet in git); data en uitvoer blijven daar. Oude padregel:
# REPO = Path(__file__).resolve().parents[4]
REPO = Path(__file__).resolve().parents[3]
DBS = {"nieuw": REPO / "output/work/kriging_gabella/2016/stations/2016_uurwaarden.db",
       "prod": Path("<PATH_TO_DATA>/stations/2016_uurwaarden.db")}
data = {}
for naam, p in DBS.items():
    with sqlite3.connect(f"file:{p.as_posix()}?mode=ro&immutable=1", uri=True) as con:
        data[naam] = {(d[:13], s): v for d, s, v in con.execute(
            "SELECT datetime, station_id, value FROM neerslag WHERE station_id < 6000 AND datetime > '2016-11-01 00' "
            "AND datetime <= '2017-01-01 00'")}
for m in ("11", "12"):
    keys = {k for k in set(data["nieuw"]) | set(data["prod"]) if k[0][5:7] == m or k[0].startswith("2017")}
    c = Counter()
    extra = Counter()
    for k in keys:
        a, b = data["nieuw"].get(k), data["prod"].get(k)
        sa = "geen" if a is None else ("-999" if a == -999 else "waarde")
        sb = "geen" if b is None else ("-999" if b == -999 else "waarde")
        c[(sa, sb)] += 1
        if sa == "waarde" and sb != "waarde":
            extra[sb] += max(a, 0)
        if sb == "waarde" and sa != "waarde":
            extra["-" + sa] += max(b, 0)
    n_st = len({k[1] for k in keys})
    print(m, f"{n_st} stations;", dict(c))
    print("   som (0,1 mm) waar alleen nieuw een waarde heeft, naar soort in prod:", {k: v for k, v in extra.items() if not k.startswith("-")},
          "| waar alleen prod een waarde heeft, naar soort in nieuw:", {k[1:]: v for k, v in extra.items() if k.startswith("-")})
    print(f"   = per station gemiddeld {sum(v for k, v in extra.items() if not k.startswith('-')) / n_st / 10:.2f} mm extra nieuw, "
          f"{sum(v for k, v in extra.items() if k.startswith('-')) / n_st / 10:.2f} mm extra prod")

# som over uren waar beide een waarde >= 0 hebben, per maand; en per dag de grootste verschillen
from collections import defaultdict
for m in ("11", "12"):
    a = b = 0
    per_dag = defaultdict(int)
    for k, v in data["nieuw"].items():
        if k[0][5:7] != m:
            continue
        w = data["prod"].get(k)
        if v is not None and w is not None and v >= 0 and w >= 0:
            a += v; b += w; per_dag[k[0][:10]] += v - w
    print(m, f"uren met waarde in beide: som nieuw {a / 3250:.2f}, prod {b / 3250:.2f} mm per station (325 st.)")
    print("   dagen met het grootste verschil nieuw - prod (mm per station):",
          [(d, round(s / 3250, 2)) for d, s in sorted(per_dag.items(), key=lambda x: -abs(x[1]))[:6]])
