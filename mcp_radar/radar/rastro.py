"""Chegada prevista a pontos e rastro da área atingida, a partir do Zmax e do movimento do eco.

Chegada: a máscara de eco acima do limiar é deslocada com o movimento do eco (extrapolação linear), minuto a minuto,
até cobrir o ponto. A faixa de incerteza vem dos vetores dos pares de volumes usados no movimento.

Rastro: entre dois volumes consecutivos o campo é deslocado minuto a minuto com o movimento do eco e o máximo é
acumulado; sem isso, a 25 m/s, o eco anda 9 km entre volumes de 6 min e o rastro sai em pedaços.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage


def _desloca(campo, dx_km, dy_km, passo):
    """Campo deslocado de (dx, dy) km na grade (y nas linhas), vizinho mais próximo, fora vira NaN."""
    return ndimage.shift(campo, (dy_km / passo, dx_km / passo), order=0, mode="constant", cval=np.nan)


def chegada(zmax, gx, gy, vetores, pontos, limiar_dbz, horizonte_min=60, folga_km=1.0):
    """Minutos até a área com Zmax >= limiar cobrir cada ponto, para cada vetor (u, v) em m/s.

    pontos: {nome: (x_km, y_km)}. Devolve {nome: {"minutos": [por vetor], "ja_sobre": bool, "distancia_km": d}}.
    """
    passo = float(gx[0, 1] - gx[0, 0])
    m = np.nan_to_num(zmax, nan=-99) >= limiar_dbz
    if folga_km > 0:
        m = ndimage.binary_dilation(m, iterations=max(1, int(round(folga_km / passo))))
    out = {}
    x0, y0 = gx[0, 0], gy[0, 0]
    ys, xs = np.nonzero(m)
    for nome, (x, y) in pontos.items():
        d = float(np.min(np.hypot(gx[m] - x, gy[m] - y))) if m.any() else None
        i, j = int(round((y - y0) / passo)), int(round((x - x0) / passo))
        dentro = 0 <= i < m.shape[0] and 0 <= j < m.shape[1]
        ja = bool(dentro and m[i, j])
        mins = []
        for u, v in vetores:
            achou = None
            for t in range(0, horizonte_min + 1):
                xa, ya = x - u * t * 0.06, y - v * t * 0.06       # ponto levado para trás no tempo
                ii, jj = int(round((ya - y0) / passo)), int(round((xa - x0) / passo))
                if 0 <= ii < m.shape[0] and 0 <= jj < m.shape[1] and m[ii, jj]:
                    achou = t
                    break
            mins.append(achou)
        out[nome] = {"minutos": mins, "ja_sobre": ja, "distancia_km": None if d is None else round(d, 1)}
    return out


def acumular(campos, tempos, movs, gx, gy, passo_min=1.0):
    """Máximo acumulado e instante da primeira passagem acima de cada valor, com interpolação por advecção.

    campos: lista de grades (mesmo tamanho) nos instantes tempos (datetime); movs: (u, v) m/s de cada intervalo
    (len = len(campos) - 1). Devolve (maximo, minutos_desde_o_primeiro) onde minutos é o instante do máximo.
    """
    passo = float(gx[0, 1] - gx[0, 0])
    mx = np.full(gx.shape, np.nan)
    quando = np.full(gx.shape, np.nan)

    def soma(c, t_min):
        nonlocal mx, quando
        c = np.where(np.isfinite(c), c, -np.inf)
        novo = c > np.nan_to_num(mx, nan=-np.inf)
        mx = np.where(novo, c, mx)
        quando = np.where(novo, t_min, quando)

    t0 = tempos[0]
    for k in range(len(campos) - 1):
        a, b = campos[k], campos[k + 1]
        ta = (tempos[k] - t0).total_seconds() / 60
        dt = (tempos[k + 1] - tempos[k]).total_seconds() / 60
        u, v = movs[k] if movs[k] is not None else (0.0, 0.0)
        n = max(1, int(round(dt / passo_min)))
        for s in range(n):
            f = s / n
            # avança o volume anterior e recua o seguinte; pondera pela proximidade no tempo
            fa = _desloca(a, u * f * dt * 0.06, v * f * dt * 0.06, passo)
            fb = _desloca(b, -u * (1 - f) * dt * 0.06, -v * (1 - f) * dt * 0.06, passo)
            c = np.where(np.isfinite(fa) & np.isfinite(fb), (1 - f) * fa + f * fb, np.where(np.isfinite(fa), fa, fb))
            soma(c, ta + f * dt)
    soma(campos[-1], (tempos[-1] - t0).total_seconds() / 60)
    mx = np.where(np.isfinite(mx), mx, np.nan)
    return mx, quando


def grade_polar_max(x, y, valor, gx, gy):
    """Maior valor dos gates (x, y, valor) dentro de cada célula da grade cartesiana."""
    passo = float(gx[0, 1] - gx[0, 0])
    j = np.round((x - gx[0, 0]) / passo).astype(int)
    i = np.round((y - gy[0, 0]) / passo).astype(int)
    ok = np.isfinite(valor) & (i >= 0) & (i < gx.shape[0]) & (j >= 0) & (j < gx.shape[1])
    out = np.full(gx.shape, -np.inf)
    np.maximum.at(out, (i[ok], j[ok]), valor[ok])
    return np.where(np.isfinite(out), out, np.nan)


def mancha_perto(mask, gx, gy, cx, cy):
    """A mancha conexa da máscara mais próxima de (cx, cy)."""
    rot, n = ndimage.label(mask)
    if n == 0:
        return mask
    d = np.where(mask, np.hypot(gx - cx, gy - cy), np.inf)
    return rot == rot[np.unravel_index(np.argmin(d), d.shape)]


def forma(mask, gx, gy):
    """Área (km²), comprimento e largura (km, pelos eixos principais) de uma máscara."""
    passo = float(gx[0, 1] - gx[0, 0])
    if mask.sum() < 3:
        return {"area_km2": float(mask.sum() * passo ** 2), "comprimento_km": None, "largura_km": None}
    xs, ys = gx[mask], gy[mask]
    P = np.cov(np.vstack([xs - xs.mean(), ys - ys.mean()]))
    w, vec = np.linalg.eigh(P)
    e1 = vec[:, 1]
    p1 = (xs - xs.mean()) * e1[0] + (ys - ys.mean()) * e1[1]
    p2 = -(xs - xs.mean()) * e1[1] + (ys - ys.mean()) * e1[0]
    return {"area_km2": round(float(mask.sum() * passo ** 2)), "comprimento_km": round(float(np.ptp(p1) + passo), 1),
            "largura_km": round(float(np.ptp(p2) + passo), 1),
            "orientacao_graus": round(float((np.degrees(np.arctan2(e1[0], e1[1])) + 180) % 180))}


def contornos_latlon(campo, gx, gy, nivel, xy_para_latlon, lat0, lon0, min_pontos=6):
    """Polígonos do contorno campo = nivel em lat/lon (lista de listas de [lon, lat])."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots()
    cs = ax.contour(gx, gy, np.nan_to_num(campo, nan=-99), levels=[nivel])
    polis = []
    for seg in cs.allsegs[0]:
        if len(seg) < min_pontos:
            continue
        la, lo = xy_para_latlon(seg[:, 0], seg[:, 1], lat0, lon0)
        polis.append([[round(float(a), 5), round(float(b), 5)] for a, b in zip(lo, la)])
    plt.close(fig)
    return polis
