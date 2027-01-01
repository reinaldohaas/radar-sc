"""Velocidade radial: correção da dobra, cisalhamento azimutal, máscara das emendas e busca de colunas.

Convenções: V < 0 aproxima-se do radar. No Hemisfério Sul a rotação ciclônica é horária, e a velocidade radial
diminui com o azimute através do vórtice; o cisalhamento ciclônico é calculado com sinal positivo.
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import binary_dilation, label, median_filter, uniform_filter

from ..evento import altura_feixe_km
from .leitor import Fatia, xy_polar

FUNDO_FRENTE = 10e-3   # cisalhamento típico ao longo de uma frente de rajada (s-1)
VMAX_FISICO = 80.0     # m/s: acima disso a velocidade radial é dobra mal corrigida, não vento
FRACAO_MAX_RETIRADA = 0.5   # se o teste da emenda retira mais que isso junto do máximo, ele não decide
DV_MAX = 100.0         # m/s: maior diferença de velocidade aceita entre os dois lados da janela (tornado EF4 ~ 90 m/s)


def dobra(d, vn):
    """Leva d ao intervalo [-vn, vn)."""
    return (d + vn) % (2 * vn) - vn


def vad(f: Fatia, rmin=8.0, rmax=20.0, hemisferio_sul=True):
    """Vento uniforme (u, v) em m/s que melhor explica a velocidade dobrada entre rmin e rmax (busca em grade)."""
    vn = f.vn or 31.25
    k = (f.r > rmin) & (f.r < rmax)
    D = f.dado[:, k].astype(float)
    az = np.radians(f.az)[:, None]
    melhor = (np.inf, 0.0, 0.0)
    for vel in np.arange(0.0, 41.0, 1.0):
        for dire in np.arange(0, 360, 5.0):
            u, v = -vel * np.sin(np.radians(dire)), -vel * np.cos(np.radians(dire))
            R = (u * np.sin(az) + v * np.cos(az)) * np.cos(np.radians(f.ele))
            c = np.nanmean(np.abs(dobra(D - R, vn)))
            if c < melhor[0]:
                melhor = (c, u, v)
    return melhor[1], melhor[2]


def desdobrar(f: Fatia, uv, rmax=40.0):
    """Corrige a dobra em três etapas: referência do VAD, médias locais e regiões que destoam da vizinhança larga.

    Devolve (U, x, y, r) recortados até rmax.
    """
    vn = f.vn or 31.25
    x, y, nb = xy_polar(f, rmax)
    D = f.dado[:, :nb].astype(float)
    az = np.radians(f.az)[:, None]
    R = (uv[0] * np.sin(az) + uv[1] * np.cos(az)) * np.cos(np.radians(f.ele)) * np.ones_like(D)
    U = R + dobra(D - R, vn)
    for w in ((15, 9), (7, 5)):
        ok = np.isfinite(U)
        m = uniform_filter(np.nan_to_num(U), w, mode="wrap") / np.maximum(uniform_filter(ok * 1.0, w, mode="wrap"), 1e-3)
        U = m + dobra(U - m, vn)
        U[~ok] = np.nan
    for _ in range(3):
        ref = median_filter(np.nan_to_num(U, nan=0), (21, 41), mode="wrap")
        d = U - ref
        rot, n = label(np.abs(np.nan_to_num(d)) > vn)
        for k in range(1, n + 1):
            m = rot == k
            if m.sum() >= 6:
                U[m] -= 2 * vn * np.sign(np.nanmedian(d[m]))
    return U, x, y, f.r[:nb]


def mascara_emendas(f: Fatia, nb: int, dilatar=4):
    """Gates junto das emendas da dobra: salto maior que vn entre radiais vizinhas na velocidade bruta, dilatado."""
    vn = f.vn or 31.25
    V = np.nan_to_num(f.dado[:, :nb].astype(float))
    salto = np.abs(np.diff(V, axis=0, append=V[:1])) > vn
    return binary_dilation(salto, iterations=dilatar)


def plausivel(U):
    """U sem os gates fisicamente impossíveis (|V| > VMAX_FISICO): restos de dobra mal corrigida."""
    return np.where(np.abs(U) <= VMAX_FISICO, U, np.nan)


def cisalhamento(U, r, meia_janela_km=1.0, rmin=1.5, passo_az=1.0):
    """Cisalhamento azimutal ciclônico (s-1, positivo = ciclônico no Hemisfério Sul) com meia janela em km.

    Filtro físico: descarta gates com |V| > VMAX_FISICO e pares com |ΔV| > DV_MAX antes de derivar.
    """
    U = plausivel(U)
    C = np.full(U.shape, np.nan)
    daz = np.radians(passo_az)
    for j in range(len(r)):
        if r[j] < rmin:
            continue
        k = max(1, int(round(meia_janela_km / (r[j] * daz))))
        dv = np.roll(U[:, j], -k) - np.roll(U[:, j], k)
        dv = np.where(np.abs(dv) <= DV_MAX, dv, np.nan)
        C[:, j] = -dv / (2 * k * r[j] * daz * 1e3)
    return median_filter(np.nan_to_num(C, nan=0), (3, 3))


def campos_volume(fatias_v: list[Fatia], fatias_z: list[Fatia] | None, nelev=None, rmax=40.0, ele_vad=3):
    """Desdobra todas as elevações de um volume. Lista de dicts com U, x, y, r, ele, h, Z, emendas."""
    nelev = nelev or len(fatias_v)
    uv = vad(fatias_v[min(ele_vad, len(fatias_v) - 1)])
    out = []
    for i, f in enumerate(fatias_v[:nelev]):
        U, x, y, r = desdobrar(f, uv, rmax)
        Z = None
        if fatias_z:                                     # mesma elevação, não o mesmo índice
            fz = min(fatias_z, key=lambda q: abs(q.ele - f.ele))
            if abs(fz.ele - f.ele) <= 0.2 and fz.dado[:, :len(r)].shape == U.shape:
                Z = fz.dado[:, :len(r)]
        out.append({"ele": f.ele, "U": U, "x": x, "y": y, "r": r, "h": altura_feixe_km(r, f.ele)[None, :] * np.ones_like(U),
                    "Z": Z, "emendas": mascara_emendas(f, len(r)), "vn": f.vn, "tempo": f.tempo, "uv": uv,
                    "passo_az": float(np.median(np.diff(f.az)))})
    return out


def perfil_area(campos, x0, y0, raio, meia_janela_km=1.0, zmin=15.0, sem_emendas=False):
    """Maior cisalhamento ciclônico na área, por elevação: lista de (ele, altura_km, valor, x, y)."""
    saida = []
    for c in campos:
        U = np.where(c["emendas"], np.nan, c["U"]) if sem_emendas else c["U"]
        C = cisalhamento(U, c["r"], meia_janela_km, passo_az=c.get("passo_az", 1.0))
        k = np.hypot(c["x"] - x0, c["y"] - y0) < raio
        if c["Z"] is not None:
            k &= np.nan_to_num(c["Z"], nan=-99) >= zmin
        if sem_emendas:
            k &= ~c["emendas"]
        if k.sum() < 4:
            saida.append((c["ele"], np.nan, np.nan, np.nan, np.nan))
            continue
        q = np.where(k, C, -np.inf)
        i = np.unravel_index(np.argmax(q), q.shape)
        saida.append((c["ele"], float(c["h"][i]), float(q[i]), float(c["x"][i]), float(c["y"][i])))
    return saida


def coluna(perfil, limiar=2 * FUNDO_FRENTE, raio_km=2.0, min_elev=2):
    """Há coluna? Pelo menos min_elev elevações vizinhas acima do limiar com máximos a menos de raio_km entre si."""
    melhor, atual = 0, []
    for ele, h, v, x, y in perfil:
        if np.isfinite(v) and v >= limiar and (not atual or np.hypot(x - atual[-1][3], y - atual[-1][4]) <= raio_km):
            atual.append((ele, h, v, x, y))
        else:
            atual = [(ele, h, v, x, y)] if np.isfinite(v) and v >= limiar else []
        melhor = max(melhor, len(atual))
    return melhor >= min_elev, melhor


def vortice_rankine(x, y, x0, y0, vmax, raio_km):
    """Componente radial de um vórtice de Rankine ciclônico do Hemisfério Sul (horário), em m/s."""
    dx, dy = x - x0, y - y0
    d = np.hypot(dx, dy)
    vt = np.where(d <= raio_km, vmax * d / raio_km, vmax * raio_km / np.maximum(d, 1e-6))
    # tangencial horária: (dy, -dx)/d ; radial = projeção na direção do radar (x, y)/|r|
    ut, vt_ = vt * dy / np.maximum(d, 1e-6), -vt * dx / np.maximum(d, 1e-6)
    rr = np.maximum(np.hypot(x, y), 1e-6)
    return (ut * x + vt_ * y) / rr
