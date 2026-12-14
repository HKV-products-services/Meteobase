"""Fase D1 (2026-11-13): radareffect Gabella per jaar binnen en buiten het NL-masker, en wat de nieuwe kaart doet op
de cellen met de grootste radarverlaging. Alleen lezen; tekst naar stdout."""
import numpy as np

from d1_radareffect import HIER, JAREN, radar_grid, rd

NL = ~np.isnan(np.load(HIER / "maandsom_basis_2014.npy")[0])
print("jaar | weg % NL | gem. dR NL | gem. dR buiten NL | cellen dR>100 NL / buiten | 3 grootste dR in NL: RD, "
      "radar ongef. -> gef., kaart nieuw, NDB2")
for jaar in JAREN:
    o, g = radar_grid(jaar)
    d = o - g
    ok = ~np.isnan(d)
    nieuw = np.load(HIER / f"maandsom_nieuw_{jaar}.npy").astype(np.float64).sum(axis=0)
    ndb2 = np.load(HIER / f"maandsom_ndb2_{jaar}.npy").astype(np.float64).sum(axis=0)
    binnen, buiten = ok & NL, ok & ~NL
    top = np.argsort(np.where(binnen, d, -np.inf), axis=None)[::-1][:3]
    tekst = "; ".join(f"{rd(*np.unravel_index(k, d.shape))}: {o.flat[k]:.0f}->{g.flat[k]:.0f}, {nieuw.flat[k]:.0f}, "
                      f"{ndb2.flat[k]:.0f}" for k in top)
    print(f"{jaar} | {100 * d[binnen].sum() / o[binnen].sum():4.2f} | {d[binnen].mean():5.1f} | {d[buiten].mean():5.1f} | "
          f"{(d[binnen] > 100).sum()} / {(d[buiten] > 100).sum()} | {tekst}")
