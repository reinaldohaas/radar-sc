# -*- coding: utf-8 -*-
"""Mapa de visibilidade do terreno pelo radar de Chapecó (SRTM): onde cada elevação do feixe atinge o terreno
e pode gerar clutter, comparado com o eco fixo observado nos 31 volumes de 04/11/2026.

Um ponto do terreno é candidato a clutter numa elevação e se:
  - é visível da antena (sua elevação aparente é ≥ à de todo o terreno antes dele no mesmo azimute), e
  - está dentro do feixe: elevação aparente ≥ e − 0,5° (lóbulo principal, −3 dB) ou ≥ e − 1,0° (borda, −12 dB).
Usa o terreno de cache_vol/chapeco/chapeco_pbb.npz (bloqueio_chapeco.py) e o eco de RhoHV < 0,8 de
cache_vol/chapeco/chapeco_acumulado.npz (diagnostico_chapeco.py). Figura: relatorio/figuras/chp_visibilidade.png.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from scipy.ndimage import binary_dilation  # noqa: E402

from figuras_relatorio_chapeco import CACHE, FIG, mapa_base, polar_latlon  # noqa: E402

ALT0 = 822.0
R_EF = 8495e3
ELES = [(0, 0.5), (1, 0.9), (2, 1.3), (4, 2.4)]
RAIO = 60.0


def visibilidade():
    p = np.load(CACHE / "chapeco_pbb.npz")
    r = p["r"] * 1e3
    t = p["terreno"].astype(float)
    ap = np.degrees(np.arctan((t - ALT0) / r - r / (2 * R_EF)))     # elevação aparente do terreno
    antes = np.maximum.accumulate(np.concatenate([np.full((ap.shape[0], 1), -90.0), ap[:, :-1]], axis=1), axis=1)
    visivel = ap >= antes
    return p["az"], p["r"], ap, visivel


def para_grade_radar(m):
    """720 azimutes de 0,5° × bins de 0,25 km até 160 km  →  360 × 960 (azimute inteiro, até 240 km)."""
    g = np.zeros((360, 960), bool)
    g[:, :m.shape[1]] = m.reshape(360, 2, m.shape[1]).any(axis=1)
    return g


def main():
    az, r, ap, vis = visibilidade()
    d = np.load(CACHE / "chapeco_acumulado.npz")
    nb = np.searchsorted(r, RAIO)
    obs_all = d["n_clut"] / len(d["horas"])
    linhas = []
    fig, axs = plt.subplots(2, 2, figsize=(11, 10.5))
    cmap = ListedColormap(["#f6c28b", "#c0392b"])
    for ax, (i, e) in zip(axs.flat, ELES):
        principal = vis & (ap >= e - 0.5)
        borda = vis & (ap >= e - 1.0) & ~principal
        obs = obs_all[i] >= 0.5
        prev = para_grade_radar(principal | borda)
        tol = np.ones((3, 3), bool)
        prev_t, obs_t = binary_dilation(prev, tol), binary_dilation(obs, tol)
        cl = np.where(obs & prev_t, 3, np.where(obs, 1, np.where(prev & ~obs_t, 2, 0)))[:, :nb]
        la, lo = polar_latlon(np.arange(361), np.append(d["r"][:nb] - 0.125, d["r"][nb - 1] + 0.125))
        ax.pcolormesh(lo, la, np.ma.masked_equal(cl, 0), cmap=ListedColormap(["#1f77b4", "#f6c28b", "#8e1b10"]),
                      vmin=0.5, vmax=3.5, shading="flat")
        mapa_base(ax, RAIO)
        ax.set_title(f"{e}°: terreno no feixe (SRTM) × eco fixo observado, até {RAIO:.0f} km")
        ax.legend(handles=[Patch(color="#8e1b10", label="eco fixo observado onde o SRTM prevê terreno no feixe"),
                           Patch(color="#1f77b4", label="eco fixo observado sem terreno previsto (SRTM)"),
                           Patch(color="#f6c28b", label="terreno previsto no feixe, sem eco fixo depois do filtro")],
                  fontsize=6.5, loc="lower left")
        # concordância, até 60 km, com tolerância de 1 bin e 1° (posição e largura do feixe)
        pred = prev[:, :nb]
        obsn = obs[:, :nb]
        pd = binary_dilation(pred, tol)
        od = binary_dilation(obsn, tol)
        for a, b in [(0, 5), (5, 20), (20, 60)]:
            j0, j1 = np.searchsorted(d["r"], a), np.searchsorted(d["r"], b)
            no = obsn[:, j0:j1].sum()
            npred = pred[:, j0:j1].sum()
            linhas.append((e, f"{a}–{b} km", int(no), 100 * (obsn & pd)[:, j0:j1].sum() / max(no, 1),
                           int(npred), 100 * (pred & od)[:, j0:j1].sum() / max(npred, 1),
                           100 * pred[:, j0:j1].mean()))
    fig.tight_layout()
    fig.savefig(FIG / "chp_visibilidade.png")
    plt.close(fig)
    print("elev | faixa | pontos com eco fixo | % explicados pelo SRTM | pontos previstos | % previstos com eco fixo"
          " | % da área prevista")
    for l in linhas:
        print(f"{l[0]} | {l[1]} | {l[2]} | {l[3]:.0f}% | {l[4]} | {l[5]:.0f}% | {l[6]:.1f}%")


if __name__ == "__main__":
    import warnings
    warnings.simplefilter("ignore")
    main()
