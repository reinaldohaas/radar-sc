"""Figure 1 of the JOSS paper. Synthetic data only: python paper/make_figure.py"""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from mcp_radar import sintetico as syn
from mcp_radar.radar import velocidade as vel
from mcp_radar.radar.leitor import Fatia

VN, X0, Y0, NB, DR = 31.25, -19.6, 20.0, 140, 0.5


def sweep(vmax, radius, u=40.0):
    x, y, h = syn.geometria(0.5, NB, DR)
    vr = syn.vento_com_vortice(u, 0, vmax, radius, X0, Y0, 0)(x, y, h, 0)
    f = Fatia(0.5, np.arange(360.0), (np.arange(NB) + 0.5) * DR, vel.dobra(vr, VN), None, VN)
    return x, y, f, vel.campos_volume([f], None, rmax=70, ele_vad=0)[0]


def peak_shear(case):
    c = sweep(*case)[3]
    near = np.hypot(c["x"] - X0, c["y"] - Y0) < 3
    return 1e3 * np.nanmax(vel.cisalhamento(c["U"], c["r"], 1.0)[near])


def main():
    radii = np.array([1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0])
    cases = [(v, r) for v in (20, 30) for r in radii]
    with ProcessPoolExecutor(4) as pool:
        values = np.reshape(list(pool.map(peak_shear, cases)), (2, -1))
    measured = {20: values[0], 30: values[1]}
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.4, 3.3), layout="constrained")
    x, y, f, _ = sweep(30, 2.0)
    m = a.pcolormesh(x, y, f.dado, cmap="RdBu_r", vmin=-VN, vmax=VN, shading="gouraud", rasterized=True)
    a.plot(X0, Y0, "o", mfc="none", mec="k", ms=16, mew=1.5)
    a.plot(0, 0, "^k")
    a.set(xlim=(-50, 50), ylim=(-50, 50), aspect="equal", xlabel="km east of the radar", ylabel="km north of the radar")
    a.set_title("(a) Recorded radial velocity", loc="left", fontsize=10)
    fig.colorbar(m, ax=a, label="m s$^{-1}$", shrink=0.85)

    for vmax, color, mark in ((20, "#2a78d6", "o"), (30, "#c2410c", "s")):
        got = measured[vmax]
        b.plot(radii, 1e3 * vmax / (1e3 * radii), "--", color=color, lw=1.2)
        b.plot(radii, got, mark, color=color, label=f"{vmax} m s$^{{-1}}$")
        print(vmax, np.round(got, 1), np.round(vmax / radii, 1))
    b.axhline(20, color="#55534e", lw=1, ls=":")
    b.text(4, 20.6, "column threshold", ha="right", fontsize=8, color="#55534e")
    b.set(xlabel="vortex radius (km)", ylabel="azimuthal shear (10$^{-3}$ s$^{-1}$)", ylim=(0, 32))
    b.set_title("(b) Measured (symbols), exact (dashed)", loc="left", fontsize=10)
    b.legend(title="peak wind", frameon=False)
    out = Path(__file__).parent / "figures"
    out.mkdir(exist_ok=True)
    fig.savefig(out / "synthetic.png", dpi=200)


if __name__ == "__main__":
    main()
