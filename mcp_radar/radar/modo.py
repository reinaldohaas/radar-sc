"""Passos 4 e 5 em cada volume: candidatos a giro (com os testes do tutorial) e a BWER (com o teste do filtro de terreno).

Cada candidato sai com os testes que passou ou não passou, para que o operador veja por que algo é ou não é rotação.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from ..evento import altura_feixe_km
from . import granizo as G
from .velocidade import FRACAO_MAX_RETIRADA, FUNDO_FRENTE, cisalhamento

LIMIAR_GIRO = 2 * FUNDO_FRENTE   # 20e-3 s-1 com meia janela de 1 km = 40 m/s de diferença em 2 km
ZMIN_GIRO = 35.0
HMAX_GIRO = 3.0                  # km acima do radar
RMIN, RMAX = 5.0, 120.0


def giros_elevacao(c, meia_janela_km=1.0):
    """Objetos de cisalhamento ciclônico numa elevação, com os testes da emenda e do alongamento radial."""
    daz = c.get("passo_az", 1.0)
    C = cisalhamento(c["U"], c["r"], meia_janela_km, passo_az=daz)
    Cm = cisalhamento(np.where(c["emendas"], np.nan, c["U"]), c["r"], meia_janela_km, passo_az=daz)
    R = np.hypot(c["x"], c["y"])
    ok = (C >= LIMIAR_GIRO) & (R >= RMIN) & (R <= RMAX) & (c["h"] <= HMAX_GIRO)
    if c["Z"] is not None:
        ok &= np.nan_to_num(c["Z"], nan=-99) >= ZMIN_GIRO
    rot, n = ndimage.label(ok)
    out = []
    for k in range(1, n + 1):
        m = rot == k
        if m.sum() < 4:
            continue
        i = np.unravel_index(np.argmax(np.where(m, C, -np.inf)), C.shape)
        viz = m | ndimage.binary_dilation(m, iterations=1)
        sobrevive = float(np.max(np.where(viz & ~c["emendas"], Cm, 0)))
        cai = sobrevive < 0.75 * LIMIAR_GIRO
        # mesma regra de cisalhamento_azimutal: se quase tudo junto do máximo foi retirado, o teste não decide
        junto = np.hypot(c["x"] - c["x"][i], c["y"] - c["y"][i]) < 1.0
        inconclusiva = bool(cai and c["emendas"][junto].mean() > FRACAO_MAX_RETIRADA)
        xs, ys = c["x"][m], c["y"][m]
        alongado, ang = _alongamento(xs, ys)
        out.append(dict(ele=c["ele"], x=float(c["x"][i]), y=float(c["y"][i]), h=float(c["h"][i]), r=float(R[i]),
                        valor=float(C[i]), dv=float(C[i] * 2000 * meia_janela_km), gates=int(m.sum()),
                        emenda=bool(cai and not inconclusiva), emenda_inconclusiva=inconclusiva,
                        alongado_radial=bool(alongado), angulo=ang, escala_km=2 * meia_janela_km))
    return out


def _alongamento(xs, ys):
    """Objeto alongado (razão > 2) com o eixo maior a menos de 30° da direção do feixe."""
    if len(xs) < 5:
        return False, None
    P = np.cov(np.vstack([xs - xs.mean(), ys - ys.mean()]))
    w, v = np.linalg.eigh(P)
    if w[0] <= 0 or w[1] / w[0] < 4:          # razão de eixos > 2
        return False, None
    eixo = v[:, 1]
    radial = np.array([xs.mean(), ys.mean()]) / max(np.hypot(xs.mean(), ys.mean()), 1e-6)
    ang = float(np.degrees(np.arccos(min(1.0, abs(eixo @ radial)))))
    return ang < 30, round(ang)


def colunas(giros_por_elev, raio_km=2.0, ele_max=19.5, alt_radar_km=0.822):
    """Junta candidatos de elevações vizinhas a menos de raio_km. Devolve colunas com os testes."""
    validos = [[g for g in gs if not g["emenda"] and not g["emenda_inconclusiva"]] for gs in giros_por_elev]
    usados, cols = set(), []
    for e, gs in enumerate(validos):
        for a, g in enumerate(gs):
            if (e, a) in usados:
                continue
            cadeia, ult = [g], g
            usados.add((e, a))
            for e2 in range(e + 1, len(validos)):
                cand = [(b, q) for b, q in enumerate(validos[e2]) if (e2, b) not in usados and np.hypot(q["x"] - ult["x"], q["y"] - ult["y"]) <= raio_km]
                if not cand:
                    break
                b, q = max(cand, key=lambda t: t[1]["valor"])
                usados.add((e2, b))
                cadeia.append(q)
                ult = q
            r = np.mean([q["r"] for q in cadeia])
            cols.append(dict(escala_km=cadeia[0]["escala_km"], x=float(np.mean([q["x"] for q in cadeia])), y=float(np.mean([q["y"] for q in cadeia])), r=float(r),
                             n_elev=len(cadeia), hmin=min(q["h"] for q in cadeia), hmax=max(q["h"] for q in cadeia),
                             valor=max(q["valor"] for q in cadeia), dv=max(q["dv"] for q in cadeia),
                             alongado_radial=all(q["alongado_radial"] for q in cadeia),
                             teto_radar_km=float(altura_feixe_km(r, ele_max)), persistente=False))
    descartados = sum(g["emenda"] for gs in giros_por_elev for g in gs)
    return cols, descartados


def persistencia(cols, anteriores, dt_min, mov=None, raio_km=6.0):
    """Marca as colunas que já existiam no volume anterior (deslocadas com o movimento do eco, se conhecido)."""
    for c in cols:
        for a in anteriores or []:
            ax, ay = a["x"], a["y"]
            if mov is not None:
                ax += mov[0] * dt_min * 60 / 1000
                ay += mov[1] * dt_min * 60 / 1000
            if np.hypot(c["x"] - ax, c["y"] - ay) <= raio_km and a["n_elev"] >= 2 and c["n_elev"] >= 2:
                c["persistente"] = True
                c["volumes"] = a.get("volumes", 1) + 1
                break
        c.setdefault("volumes", 1)
    return cols


def leitura_giro(c):
    """Frase curta do que a coluna permite afirmar, na linguagem do tutorial."""
    if c["n_elev"] < 2:
        f = "cisalhamento em uma só elevação: não demonstra vórtice"
    elif not c["persistente"]:
        f = f"base {c['escala_km']:.0f} km: coluna em {c['n_elev']} elevações ({c['hmin']:.1f}–{c['hmax']:.1f} km), um só volume: possível vórtice, aguardar o próximo volume"
    else:
        f = f"base {c['escala_km']:.0f} km: coluna em {c['n_elev']} elevações ({c['hmin']:.1f}–{c['hmax']:.1f} km) há {c['volumes']} volumes: rotação persistente"
    if c["alongado_radial"]:
        f += "; alongada ao longo do feixe: pode ser cisalhamento linear da frente de rajada"
    if c["teto_radar_km"] < 3:
        f += f"; acima de {c['teto_radar_km']:.1f} km o radar não vê (cone de silêncio)"
    return f


# ------------------------------------------------------------------ BWER
def bwers(C, amostrado, niveis, gx, gy, fatias_v=None, fatias_u=None, fatias_z=None):
    """Cavidades de eco fraco (Z < 30 dBZ) de 1 a 100 km² entre 2 e 6 km, cercadas por >= 40 dBZ e cobertas por >= 45 dBZ.

    Teste do filtro: fração de gates com |V| < 2 m/s na cavidade (> 0,5 = suspeita) e, se houver dBuZ (sem filtro),
    se a refletividade sem filtro preenche a cavidade (então é chuva apagada pelo filtro, não BWER).
    """
    out = []
    R = np.hypot(gx, gy)
    for k, nv in enumerate(niveis):
        if not 2 <= nv <= 6:
            continue
        z = C[k]
        fraco = (np.isnan(z) | (z < 30)) & amostrado[k] & (R > 10)
        rot, n = ndimage.label(fraco)
        for j in range(1, n + 1):
            m = rot == j
            area = int(m.sum())
            if not 1 <= area <= 100:
                continue
            ii, jj = np.nonzero(m)
            if ii.min() == 0 or jj.min() == 0 or ii.max() == m.shape[0] - 1 or jj.max() == m.shape[1] - 1:
                continue
            anel = ndimage.binary_dilation(m, iterations=2) & ~m
            if np.mean(np.nan_to_num(z[anel], nan=-99) >= 40) < 0.9:
                continue
            with np.errstate(all="ignore"):
                acima = np.nanmax(C[k + 1:], axis=0)[m] if k + 1 < len(niveis) else np.array([np.nan])
            if not np.nanmedian(acima) >= 45:
                continue
            b = dict(nivel=float(nv), x=float(gx[m].mean()), y=float(gy[m].mean()), area=area, zacima=float(np.nanmedian(acima)))
            b["frac_v_quase_nula"] = _frac_v_nula(fatias_v, gx[m], gy[m], nv) if fatias_v else None
            b["dbuz_preenche"] = _dbuz_preenche(fatias_u, gx[m], gy[m], nv) if fatias_u else None
            b["suspeita"] = bool((b["frac_v_quase_nula"] or 0) > 0.5 or b["dbuz_preenche"])
            out.append(b)
    return out


def _fatia_no_nivel(fatias, gx, gy, nv):
    r = float(np.mean(np.hypot(gx, gy)))
    return min(fatias, key=lambda f: abs(float(altura_feixe_km(r, f.ele)) - nv))


def _frac_v_nula(fatias_v, gx, gy, nv):
    f = _fatia_no_nivel(fatias_v, gx, gy, nv)
    v, _ = G.amostrar(f, gx, gy)
    v = v[np.isfinite(v)]
    return round(float(np.mean(np.abs(v) < 2)), 2) if len(v) else None


def _dbuz_preenche(fatias_u, gx, gy, nv):
    f = _fatia_no_nivel(fatias_u, gx, gy, nv)
    u, _ = G.amostrar(f, gx, gy)
    u = u[np.isfinite(u)]
    return bool(len(u) and np.median(u) >= 30)
