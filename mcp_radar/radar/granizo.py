"""CAPPI e tamanho máximo esperado do granizo (MESH; Witt et al., 1998)."""
from __future__ import annotations

import numpy as np

from ..evento import altura_feixe_km
from .leitor import Fatia


def grade(alcance_km=80.0, passo_km=1.0):
    xs = np.arange(-alcance_km, alcance_km + passo_km / 2, passo_km)
    return np.meshgrid(xs, xs)


def amostrar(f: Fatia, gx, gy, dado=None):
    """Valor do gate mais próximo de cada ponto (gx, gy) e a altura do feixe ali."""
    dado = f.dado if dado is None else dado
    r = np.hypot(gx, gy) / np.cos(np.radians(f.ele))
    az = np.degrees(np.arctan2(gx, gy)) % 360
    i = np.searchsorted(f.az, az) % len(f.az)
    ant = (i - 1) % len(f.az)
    perto_ant = np.abs((f.az[ant] - az + 180) % 360 - 180) < np.abs((f.az[i] - az + 180) % 360 - 180)
    i = np.where(perto_ant, ant, i)
    passo = f.r[1] - f.r[0]
    ib = np.floor(r / passo).astype(int)
    ok = ib < dado.shape[1]
    out = np.full(gx.shape, np.nan, np.float32)
    out[ok] = dado[i[ok], ib[ok]]
    h = altura_feixe_km(r, f.ele)
    h[~ok] = np.nan
    return out, h


def cappi(fatias: list[Fatia], niveis_km, gx, gy, movimento=None):
    """Interpola Z entre elevações nos níveis pedidos (km acima do radar).

    movimento=(u, v) em km/s desloca cada fatia para o instante da primeira, reduzindo a inclinação falsa.
    Devolve (C, amostrado) com forma (níveis, ny, nx).
    """
    t0 = fatias[0].tempo
    Z, H = [], []
    for f in fatias:
        dx = dy = 0.0
        if movimento is not None and f.tempo and t0:
            s = (f.tempo - t0).total_seconds()
            dx, dy = movimento[0] * s, movimento[1] * s
        z, h = amostrar(f, gx + dx, gy + dy)
        Z.append(z)
        H.append(h)
    Z, H = np.array(Z), np.array(H)
    C = np.full((len(niveis_km),) + gx.shape, np.nan, np.float32)
    amostrado = np.zeros(C.shape, bool)
    for k, nv in enumerate(niveis_km):
        for i in range(len(fatias) - 1):
            m = (H[i] <= nv) & (H[i + 1] > nv)
            if not m.any():
                continue
            amostrado[k][m] = True
            fr = (nv - H[i][m]) / (H[i + 1][m] - H[i][m])
            a, b = Z[i][m], Z[i + 1][m]
            v = a * (1 - fr) + b * fr
            v = np.where(np.isnan(v), np.where(np.isnan(a), b, a), v)
            C[k][m] = v
    return C, amostrado


def mesh(C, niveis_km, alt_radar_km, h0_km, h20_km, passo_km=None):
    """MESH (mm) a partir de um CAPPI. h0 e h20 em km de altitude."""
    passo = passo_km or float(np.median(np.diff(niveis_km)))
    Hm = (np.asarray(niveis_km) + alt_radar_km)[:, None, None]
    z = np.nan_to_num(C, nan=-99.0)
    W = np.clip((z - 40.0) / 10.0, 0, 1)
    E = 5e-6 * 10 ** (0.084 * np.clip(z, None, 75.0)) * W
    WT = np.clip((Hm - h0_km) / (h20_km - h0_km), 0, 1)
    SHI = 0.1 * np.sum(WT * E * (Hm >= h0_km) * passo * 1000.0, axis=0)
    return 2.54 * np.sqrt(np.maximum(SHI, 0))


def alcance_minimo_mesh(ele_max_deg, alt_radar_km, h20_km):
    """Distância abaixo da qual a elevação mais alta não alcança a isoterma de -20 °C (MESH truncado)."""
    r = np.arange(0.1, 200, 0.1)
    h = altura_feixe_km(r, ele_max_deg) + alt_radar_km
    acima = np.nonzero(h >= h20_km)[0]
    return float(r[acima[0]]) if len(acima) else np.inf


def topo_eco(C, niveis_km, limiar_dbz):
    """Nível mais alto (km acima do radar) com Z >= limiar."""
    m = np.nan_to_num(C, nan=-99) >= limiar_dbz
    idx = np.where(m.any(0), len(niveis_km) - 1 - np.argmax(m[::-1], axis=0), -1)
    return np.where(idx >= 0, np.asarray(niveis_km)[np.clip(idx, 0, None)], np.nan)
