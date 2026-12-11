# -*- coding: utf-8 -*-
"""Segunda passada nos 31 volumes de Chapecó (04/11/2026):
1. diferença de Z entre elevações vizinhas por azimute, em chuva abaixo da fusão (bloqueio parcial);
2. perda de Z no entalhe do filtro de clutter FFT: Z dos pontos com |V| perto de zero menos a média
   dos raios vizinhos (±2–4°) no mesmo alcance, comparado com pontos de |V| maior.
Saída: cache_vol/chapeco/chapeco_acumulado_2.npz
"""
import sys
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from diagnostico_chapeco import VOL, grade, ler_volume_rainbow  # noqa: E402

NB = 960
r = (np.arange(NB) + 0.5) * 0.25
db = np.arange(-20, 20.25, 0.5)
PARES = [(0, 1), (1, 2), (2, 4)]           # 0,5–0,9; 0,9–1,3; 1,3–2,4
NYQ_SIMPLES = {0: 15.63, 7: 20.83, 9: 29.95}  # Nyquist da PRF mais alta de cada grupo


def main():
    horas = sorted({f.name[:16] for f in VOL.glob("*dBZ.vol")})
    hist_par = np.zeros((len(PARES), 360, len(db) - 1), np.int32)
    hist_notch = np.zeros((3, 2, len(db) - 1), np.int64)   # grupo × (entalhe, controle)
    ir0, ir1 = np.searchsorted(r, 20), np.searchsorted(r, 80)
    for h in horas:
        vz = ler_volume_rainbow(VOL / f"{h}dBZ.vol")["slices"]
        vv = ler_volume_rainbow(VOL / f"{h}V.vol")["slices"]
        vr = ler_volume_rainbow(VOL / f"{h}RhoHV.vol")["slices"]
        Z = {i: grade(vz[i]) for i in range(14)}
        RH = {i: grade(vr[i]) for i in range(14)}
        for p, (a, b) in enumerate(PARES):
            ok = ((Z[a] >= 15) & (Z[b] >= 15) & (RH[a] >= 0.95) & (RH[b] >= 0.95))
            ok[:, :ir0] = False
            ok[:, ir1:] = False
            dz = (Z[a] - Z[b])
            ai, bi = np.nonzero(ok)
            di = np.clip(((dz[ai, bi] + 20) / 0.5).astype(int), 0, len(db) - 2)
            np.add.at(hist_par[p], (ai, di), 1)
        for i in range(14):
            g = 0 if i < 7 else (1 if i < 9 else 2)
            ny = NYQ_SIMPLES[{0: 0, 1: 7, 2: 9}[g]]
            V = grade(vv[i])
            z = Z[i]
            lin = np.where(np.isfinite(z), 10 ** (z / 10), np.nan)
            viz = np.nanmean(np.stack([np.roll(lin, s, axis=0) for s in (-4, -3, -2, 2, 3, 4)]), axis=0)
            dz = z - 10 * np.log10(viz)
            base = (z >= 15) & (RH[i] >= 0.95) & np.isfinite(dz) & np.isfinite(V)
            base[:, :np.searchsorted(r, 10)] = False
            ent = base & (np.abs(V) < 0.06 * ny)
            ctl = base & (np.abs(V) > 0.25 * ny) & (np.abs(V) < 0.5 * ny)
            hist_notch[g, 0] += np.histogram(dz[ent], db)[0]
            hist_notch[g, 1] += np.histogram(dz[ctl], db)[0]
        print(h)
    np.savez_compressed(AQUI / "cache_vol" / "chapeco" / "chapeco_acumulado_2.npz", db=db, hist_par=hist_par,
                        hist_notch=hist_notch)


if __name__ == "__main__":
    import warnings
    warnings.simplefilter("ignore")
    main()
