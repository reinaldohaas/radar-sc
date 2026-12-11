# -*- coding: utf-8 -*-
"""Bloqueio parcial do feixe (PBB) do radar de Chapecó com o SRTM (tiles Terrarium, ver relevo.py).

Feixe de 1,0°, refração 4/3, antena a 822 m (altitude do sensor no XML do Rainbow). Fração bloqueada do
feixe circular (Bech et al., 2003), acumulada ao longo do raio. Saída: cache_vol/chapeco/chapeco_pbb.npz.
"""
from pathlib import Path

import numpy as np

from relevo import Mosaico

AQUI = Path(__file__).resolve().parent
LAT0, LON0, ALT0 = -27.048790, -52.603740, 822.0
R_EF = 8495e3
ELES = [0.5, 0.9, 1.3, 1.8, 2.4]
BW = 1.0


def destino(lat, lon, az, d_km):
    R = 6371.0
    la, lo, a = np.radians(lat), np.radians(lon), np.radians(az)
    dd = d_km / R
    la2 = np.arcsin(np.sin(la) * np.cos(dd) + np.cos(la) * np.sin(dd) * np.cos(a))
    lo2 = lo + np.arctan2(np.sin(a) * np.sin(dd) * np.cos(la), np.cos(dd) - np.sin(la) * np.sin(la2))
    return np.degrees(la2), np.degrees(lo2)


def fracao(y, a):
    """Fração da área de um círculo de raio a abaixo de uma corda a altura y do centro (y<-a: 0)."""
    y = np.clip(y, -a, a)
    return (y * np.sqrt(a ** 2 - y ** 2) + a ** 2 * np.arcsin(y / a) + np.pi * a ** 2 / 2) / (np.pi * a ** 2)


def main():
    perto = Mosaico(LAT0, LON0, 20, 13)
    longe = Mosaico(LAT0, LON0, 160, 10)
    az = np.arange(0, 360, 0.5) + 0.25
    r = np.arange(0.125, 160, 0.25)
    A, Rk = np.meshgrid(az, r, indexing="ij")
    la, lo = destino(LAT0, LON0, A, Rk)
    terreno = np.where(Rk <= 18, perto(la, lo), longe(la, lo))
    # picos isolados do SRTM (ex.: 2404 m a 257,75°, 64 km): limita a 300 m acima da mediana local
    from scipy.ndimage import median_filter
    terreno = np.minimum(terreno, median_filter(terreno, size=(5, 5), mode="nearest") + 300)
    chao = float(perto(LAT0, LON0))
    out = {"az": az, "r": r, "terreno": terreno.astype(np.float32), "chao": chao}
    rm = Rk * 1e3
    for e in ELES:
        h = np.sqrt(rm ** 2 + R_EF ** 2 + 2 * rm * R_EF * np.sin(np.radians(e))) - R_EF + ALT0
        a = rm * np.tan(np.radians(BW / 2))
        # altura do terreno corrigida pela curvatura já está em h (h é altitude do centro do feixe)
        pbb = fracao(terreno - h, a)
        out[f"pbb_{e}"] = np.maximum.accumulate(pbb, axis=1).astype(np.float32)
        out[f"h_{e}"] = h.astype(np.float32)
    # ângulo do horizonte: maior elevação aparente do terreno
    elev_ap = np.degrees(np.arctan2(terreno - ALT0 - rm ** 2 / (2 * R_EF), rm))
    out["horizonte"] = elev_ap.max(axis=1).astype(np.float32)
    np.savez_compressed(AQUI / "cache_vol" / "chapeco" / "chapeco_pbb.npz", **out)
    print("chão no radar (SRTM):", round(chao, 1), "m; antena:", ALT0, "m")
    for e in ELES:
        p = out[f"pbb_{e}"]
        i100 = np.searchsorted(r, 100)
        print(e, "PBB>50% a 100 km em", np.sum(p[:, i100] > 0.5) / 2, "graus de azimute;",
              "PBB>10%:", np.sum(p[:, i100] > 0.1) / 2)


if __name__ == "__main__":
    main()
