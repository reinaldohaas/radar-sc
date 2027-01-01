"""Deslocamento do eco entre volumes (correlação cruzada) e chegada prevista aos municípios."""
from __future__ import annotations

import numpy as np

from ..evento import latlon_para_xy

MUNICIPIOS_PADRAO = {   # sedes aproximadas no oeste catarinense e norte gaúcho, para o radar de Chapecó
    "Chapecó": (-27.10, -52.62), "Xanxerê": (-26.88, -52.40), "Concórdia": (-27.23, -52.03), "Palmitos": (-27.07, -53.16),
    "Erechim": (-27.63, -52.27), "São Lourenço do Oeste": (-26.36, -52.85), "Frederico Westphalen": (-27.36, -53.39),
    "Joaçaba": (-27.17, -51.50), "São Miguel do Oeste": (-26.73, -53.52), "Xaxim": (-26.96, -52.54), "Guatambu": (-27.13, -52.79),
    "Cordilheira Alta": (-26.98, -52.61), "Coronel Freitas": (-26.91, -52.70), "Seara": (-27.15, -52.31), "Pinhalzinho": (-26.85, -52.99),
    "Quilombo": (-26.73, -52.72), "São Carlos": (-27.08, -53.00), "Nonoai": (-27.36, -52.77), "Faxinal dos Guedes": (-26.85, -52.26),
    "Itá": (-27.29, -52.32), "Caibi": (-27.07, -53.25)}


VMAX_ECO = 35.0        # m/s: deslocamento de eco mais rápido aceito (sistemas no sul do Brasil raramente passam de 25)
RMIN_ECO = 12.0        # km: ecos mais perto do radar ficam fora (eco de terreno parado puxa o pico para zero)
DISPERSAO_MAX = 6.0    # m/s: acima disso os pares de volumes discordam e o movimento é marcado instável


def _subpixel(jan, i, j):
    """Pico da correlação refinado por parábola em cada eixo (frações de célula)."""
    def p(a, b, c):
        d = a - 2 * b + c
        return 0.0 if d >= 0 else 0.5 * (a - c) / d
    di = p(jan[i - 1, j], jan[i, j], jan[i + 1, j]) if 0 < i < jan.shape[0] - 1 else 0.0
    dj = p(jan[i, j - 1], jan[i, j], jan[i, j + 1]) if 0 < j < jan.shape[1] - 1 else 0.0
    return i + di, j + dj


def deslocamento(z0, z1, gx, gy, dt_min, cx=0.0, cy=0.0, caixa_km=120.0, corr_min=0.3):
    """(u, v, corr) em m/s do eco numa caixa centrada em (cx, cy), pela correlação de Z (30–55 dBZ) de dois volumes.

    Ecos a menos de RMIN_ECO km do radar são zerados; a busca vai só até VMAX_ECO; o pico é refinado por parábola.
    """
    passo = float(gx[0, 1] - gx[0, 0])
    perto = np.hypot(gx, gy) < RMIN_ECO
    z0 = np.where(perto, np.nan, z0)
    z1 = np.where(perto, np.nan, z1)
    ic, jc = np.argmin(np.abs(gy[:, 0] - cy)), np.argmin(np.abs(gx[0] - cx))
    h = int(caixa_km / 2 / passo)
    sl = (slice(max(ic - h, 0), ic + h), slice(max(jc - h, 0), jc + h))
    a = np.clip(np.nan_to_num(z0[sl]), 30, 55) - 30
    b = np.clip(np.nan_to_num(z1[sl]), 30, 55) - 30
    if a.std() < 1 or b.std() < 1:
        return None
    a, b = (a - a.mean()) / a.std(), (b - b.mean()) / b.std()
    c = np.fft.fftshift(np.real(np.fft.ifft2(np.fft.fft2(b) * np.conj(np.fft.fft2(a)))) / a.size)
    i0, j0 = np.array(c.shape) // 2
    m = max(2, int(np.ceil(VMAX_ECO * dt_min * 60 / 1000 / passo)))
    jan = c[i0 - m:i0 + m + 1, j0 - m:j0 + m + 1]
    i, j = np.unravel_index(np.argmax(jan), jan.shape)
    if jan[i, j] < corr_min:
        return None
    fi, fj = _subpixel(jan, i, j)
    dy, dx = (fi - m) * passo, (fj - m) * passo
    u, v = dx * 1000 / (dt_min * 60), dy * 1000 / (dt_min * 60)
    if np.hypot(u, v) > VMAX_ECO:
        return None
    return u, v, float(jan[i, j])


def combinar(pares):
    """Mediana de vários pares (u, v, corr); devolve (u, v, corr, qc) com a dispersão entre pares."""
    ok = [p for p in pares if p is not None]
    if not ok:
        return None
    U = np.array([p[0] for p in ok]); V = np.array([p[1] for p in ok])
    u, v = float(np.median(U)), float(np.median(V))
    disp = float(np.median(np.hypot(U - u, V - v))) if len(ok) > 1 else None
    estavel = disp is not None and disp <= DISPERSAO_MAX
    qc = {"pares_usados": len(ok), "pares_tentados": len(pares),
          "vetores_por_par_m_s": [[round(float(a), 1), round(float(b), 1)] for a, b in zip(U, V)],
          "dispersao_m_s": None if disp is None else round(disp, 1), "estavel": bool(estavel),
          "teste": f"mediana de até {len(pares)} pares de volumes consecutivos; estável se a dispersão mediana ≤ {DISPERSAO_MAX:.0f} m/s; "
                   f"caixa de 120 km centrada na área, sem ecos a menos de {RMIN_ECO:.0f} km do radar, busca até {VMAX_ECO:.0f} m/s"}
    return u, v, float(np.median([p[2] for p in ok])), qc


def chegadas(mascara, gx, gy, mov, municipios, lat0, lon0, horizonte_min=60, passo_min=2):
    """Primeiro instante em que a área (deslocada com mov) cobre cada município. Lista de (minutos, nome)."""
    if mov is None or not mascara.any():
        return []
    u, v = mov[:2]
    passo = float(gx[0, 1] - gx[0, 0])
    x0, y0 = gx[0, 0], gy[0, 0]
    out = []
    for nome, (la, lo) in municipios.items():
        x, y = latlon_para_xy(la, lo, lat0, lon0)
        for t in range(0, horizonte_min + 1, passo_min):
            xs, ys = x - u * t * 0.06, y - v * t * 0.06
            i, j = int(round((ys - y0) / passo)), int(round((xs - x0) / passo))
            if 0 <= i < mascara.shape[0] and 0 <= j < mascara.shape[1] and mascara[i, j]:
                out.append((t, nome))
                break
    return sorted(out)
