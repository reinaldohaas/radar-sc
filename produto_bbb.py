# -*- coding: utf-8 -*-
r"""Produto BBB (bom, bonito e barato) do radar de Chapecó: refletividade máxima na coluna com possíveis
assinaturas de tempo severo, para substituir a animação do PPI de 0,5° na página.

Para cada volume (a cada ~6 min), a partir dos arquivos dBZ, V, RhoHV e ZDR do Rainbow5:
  1. Refletividade máxima na coluna (todas as 14 elevações) numa grade de 1 km.
  2. Velocidade radial limpa (pontos isolados de dual-PRF removidos) e corrigida do dobramento por regiões
     contíguas, nas elevações baixas (0,5° a 2,4°).
  3. Possíveis assinaturas, sempre "possíveis", nunca aviso:
     ROT  rotação ciclônica (horária, no Hemisfério Sul): V(az−k) − V(az+k) >= 40 m/s entre dois pontos a
          0,5–5 km um do outro na mesma distância, com Z >= 35 dBZ, feixe a até 3 km do solo, de 5 a 120 km
          do radar, em pelo menos 3 elevações, sem salto > 0,8·Vn no caminho e como máximo isolado ao longo
          do feixe (a 4–8 km, dos dois lados, cai abaixo de 0,7 do pico). Este último teste descarta o
          cisalhamento linear da frente de rajada quando o feixe corre ao longo da linha. Cheio = também
          no volume anterior, a até 18 km.
     DET  possíveis detritos: junto de uma ROT, pontos com Z >= 45 dBZ, RhoHV < 0,85 e |ZDR| < 1,5 dB nas duas
          elevações mais baixas. Sem ROT por perto, CC baixo em núcleo forte costuma ser granizo.
     VEN  vento forte em linha reta: |V| >= VEN_V a até 1 km do solo, em área >= 2 km². A velocidade radial
          é só a componente ao longo do feixe: o vento real é igual ou maior.
     DIV  divergência na varredura mais baixa (possível explosão descendente): V(r+d) − V(r−d) >= DIV_DV
          com 2d <= 4 km, a até 60 km do radar.
  4. Rastro da última hora: máximos acumulados de ROT, VEN e DIV na grade de 1 km.
Saídas: um PNG por volume, o rastro da última hora no último volume e um CSV com as assinaturas.
Os limiares são um ponto de partida, ajustados num único caso (04/11/2026); precisam ser verificados em dias
com e sem eventos antes de ir para a página.

Uso:  python produto_bbb.py PASTA_VOL PASTA_SAIDA [AAAAMMDDHHMM_inicio AAAAMMDDHHMM_fim]
Convenção: V < 0 aproxima-se do radar.
"""
import csv
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from matplotlib.colors import BoundaryNorm, ListedColormap

NIVEIS = [10, 20, 30, 40, 45, 50, 55, 60, 65]
CMAP = ListedColormap(["#e6e6e6", "#c8c8c8", "#a9cfa4", "#f5e663", "#f2b134", "#e8702a", "#d62728", "#9b1d6a"])
NORM = BoundaryNorm(NIVEIS, CMAP.N)
RAIO_MAPA = 130.0
from leitor_vol import ler_volume_rainbow

VARS = ("dBZ", "V", "RhoHV", "ZDR", "KDP")
ELEV_BAIXAS = 5            # 0,5° a 2,4°
R_EFF = 8495.0             # raio efetivo da Terra (4/3), km
GRADE_KM, ALC_KM = 0.5, 240.0
ROT_ISOL = 0.7            # núcleo isolado: a 4–8 km do centro, ao longo do feixe, o cisalhamento cai abaixo de 0,7 do pico dos dois lados
PASSO_MAX = 0.8          # maior salto entre pontos vizinhos no caminho de ROT/DIV, em fração de Vn
ROT_DV, ROT_DMIN, ROT_DMAX, ROT_RMIN, ROT_RMAX, ROT_HMAX, ROT_NELEV = 40.0, 0.5, 5.0, 5.0, 120.0, 3.0, 3
VEN_V, VEN_HMAX, VEN_AREA = 25.0, 1.0, 2.0
DIV_DV, DIV_DMAX, DIV_RMAX, DIV_NMAX = 30.0, 4.0, 60.0, 3   # só as DIV_NMAX mais fortes vão para a figura
JANELA_RASTRO = timedelta(minutes=60)
ZDR_VIES = 0.6             # viés do ZDR medido em chuva fraca em 4/11 (artigo echo_em_arco); conferir periodicamente
H0_MSL, H20_MSL = 4.9, 7.4  # isotermas de 0 °C e −20 °C (km de altitude) para o MESH; no sistema, vir do ERA5/GFS do dia
GRZ_MESH, GRZ_GRANDE, GRZ_HMAX = 15.0, 25.0, 1.5   # MESH (mm) e altura máxima do feixe (km) para o sinal de granizo baixo
CHU_1H, CHU_FORTE, CHU_RMAX = 30.0, 50.0, 150.0    # chuva em 1 h (mm) e alcance máximo da estimativa (km)
# coordenadas aproximadas das sedes; as do mapa (MAPA=True) são rotuladas
CIDADES = {"Chapecó": (-27.10, -52.62, True), "Xanxerê": (-26.88, -52.40, True), "Concórdia": (-27.23, -52.03, True),
           "Palmitos": (-27.07, -53.16, True), "Erechim": (-27.63, -52.27, True), "São Lourenço do Oeste": (-26.36, -52.85, True),
           "Frederico Westphalen": (-27.36, -53.39, True), "Joaçaba": (-27.17, -51.50, False), "São Miguel do Oeste": (-26.73, -53.52, False),
           "Xaxim": (-26.96, -52.54, False), "Guatambu": (-27.13, -52.79, False), "Cordilheira Alta": (-26.98, -52.61, False),
           "Coronel Freitas": (-26.91, -52.70, False), "Seara": (-27.15, -52.31, False), "Pinhalzinho": (-26.85, -52.99, False),
           "Quilombo": (-26.73, -52.72, False), "São Carlos": (-27.08, -53.00, False), "Nonoai": (-27.36, -52.77, False),
           "Faxinal dos Guedes": (-26.85, -52.26, False), "Itá": (-27.29, -52.32, False), "Aeroporto de Chapecó": (-27.134, -52.650, False)}
MOV_CAIXA, MOV_BUSCA, MOV_CORR = 80.0, 25.0, 0.3   # caixa (km) e deslocamento máximo (km) da correlação; correlação mínima
CONV_Z, CONV_H, CONV_KM = 40.0, (5.0, 9.0), 5.0      # convecção: Z >= 40 dBZ entre 5 e 9 km acima do radar, a até 5 km do ponto
PREV_MIN, SEV_AREA = 60, 20.0                       # horizonte da chegada prevista (min) e área mínima da área severa (km²)
EST_INMET = (-52.6358, -27.0853)   # estação automática do INMET em Chapecó (A895), para conferir a chuva
RUMOS = ["N", "NNE", "NE", "ENE", "L", "ESE", "SE", "SSE", "S", "SSO", "SO", "OSO", "O", "ONO", "NO", "NNO"]


def onde(lat, lon):
    """'12 km a SSO de Chapecó': cidade mais próxima da lista e rumo a partir dela."""
    melhor = None
    for nome, (la, lo, _) in CIDADES.items():
        dx = (lon - lo) * 111.32 * np.cos(np.radians(la))
        dy = (lat - la) * 111.132
        d = np.hypot(dx, dy)
        if melhor is None or d < melhor[0]:
            melhor = (d, nome, np.degrees(np.arctan2(dx, dy)) % 360)
    d, nome, rumo = melhor
    de = "do" if nome.startswith("Aeroporto") else "de"
    return f"junto {de} {nome}" if d < 2 else f"{d:.0f} km a {RUMOS[int((rumo + 11.25) // 22.5) % 16]} {de} {nome}"


# ---------------------------------------------------------------- leitura
def volumes(pasta):
    """Agrupa os arquivos por horário (AAAAMMDDHHMMSS); só horários com as quatro variáveis."""
    grupos = {}
    for f in Path(pasta).glob("*.vol"):
        m = re.match(r"(\d{14})\d\d(dBZ|V|RhoHV|ZDR|KDP)\.vol$", f.name)
        if m:
            grupos.setdefault(m.group(1), {})[m.group(2)] = f
    return {datetime.strptime(k, "%Y%m%d%H%M%S"): v for k, v in sorted(grupos.items()) if len(v) == len(VARS)}


def nyquists(arq):
    raw = Path(arq).read_bytes()
    x = raw[:raw.find(b"<!-- END XML -->")].decode("utf-8", "replace")
    return [float(v) for v in re.findall(r'<dynv min="[^"]+" max="([^"]+)"', x)]


def ler(arqs):
    vols = {v: ler_volume_rainbow(arqs[v]) for v in VARS}
    vn = nyquists(arqs["V"])
    lat0, lon0 = vols["dBZ"]["lat0"], vols["dBZ"]["lon0"]
    fatias = []
    for i, s in enumerate(vols["dBZ"]["slices"]):
        nb = min(vols[v]["slices"][i]["data"].shape[1] for v in VARS)
        d = {v: vols[v]["slices"][i]["data"][:, :nb].astype("f4") for v in VARS}
        e = s["ele_deg"]
        r = s["ranges_km"][:nb]
        az = np.radians(s["azimuths"])[:, None]
        rg = r[None, :] * np.cos(np.radians(e))
        d.update(ele=e, vn=vn[i], az_graus=s["azimuths"], r=np.broadcast_to(r[None, :], d["dBZ"].shape), x=rg * np.sin(az), y=rg * np.cos(az),
                 h=np.broadcast_to((r * np.sin(np.radians(e)) + r ** 2 / (2 * R_EFF))[None, :], d["dBZ"].shape),
                 rstep=s["rstep_km"], hora=s["time"])
        fatias.append(d)
    return lat0, lon0, fatias


# ---------------------------------------------------------------- velocidade
def limpar(V, vn):
    """Remove pontos que diferem da mediana 3x3 por mais de 0,5·Vn (erros de dual-PRF, ruído)."""
    p = np.pad(V, ((1, 1), (0, 0)), mode="wrap")
    p = np.pad(p, ((0, 0), (1, 1)), constant_values=np.nan)
    w = np.lib.stride_tricks.sliding_window_view(p, (3, 3))
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            med = np.nanmedian(w.reshape(*V.shape, 9), axis=-1)
            n = np.isfinite(w).reshape(*V.shape, 9).sum(-1)
    out = V.copy()
    out[(np.abs(V - med) > 0.5 * vn) | (n < 4)] = np.nan
    return out


def dealias(V, vn, limiar=None, min_gates=12):
    """Correção do dobramento por regiões contíguas (como em echo_em_arco/radar/analise_velocidade.py):
    une pontos vizinhos com |dV| <= limiar e soma a cada região o múltiplo de 2·Vn que minimiza o salto na
    fronteira com as regiões já resolvidas. Regiões menores que min_gates ficam mascaradas."""
    limiar = limiar or min(10.0, 0.45 * vn)
    ok = np.isfinite(V)
    if ok.sum() < min_gates:
        return np.full(V.shape, np.nan, "f4")
    ids = -np.ones(V.shape, int)
    ids[ok] = np.arange(ok.sum())
    A = np.r_[ids[:, :-1].ravel(), ids.ravel()]
    B = np.r_[ids[:, 1:].ravel(), np.roll(ids, -1, axis=0).ravel()]
    VA = np.r_[V[:, :-1].ravel(), V.ravel()]
    VB = np.r_[V[:, 1:].ravel(), np.roll(V, -1, axis=0).ravel()]
    val = (A >= 0) & (B >= 0)
    A, B, VA, VB = A[val], B[val], VA[val], VB[val]
    liga = np.abs(VA - VB) <= limiar
    n = int(ok.sum())
    _, rot = connected_components(coo_matrix((np.ones(liga.sum()), (A[liga], B[liga])), shape=(n, n)), directed=False)
    tam = np.bincount(rot)
    offs = {int(np.argmax(tam)): 0.0}
    RA, RB = rot[A], rot[B]
    dif = RA != RB
    RA, RB, VA, VB = RA[dif], RB[dif], VA[dif], VB[dif]
    pend = {int(r) for r in np.nonzero(tam >= min_gates)[0]} - set(offs)
    while pend:
        res = np.array(sorted(offs))
        a_res, b_res = np.isin(RA, res), np.isin(RB, res)
        c, cont = np.unique(np.r_[RB[a_res & ~b_res], RA[b_res & ~a_res]], return_counts=True)
        sel = [(int(k), int(m)) for k, m in zip(c, cont) if int(k) in pend]
        if not sel:
            break
        melhor = max(sel, key=lambda t: t[1])[0]
        m1, m2 = (RB == melhor) & a_res, (RA == melhor) & b_res
        off_a = np.array([offs[int(q)] for q in RA[m1]]) if m1.any() else np.zeros(0)
        off_b = np.array([offs[int(q)] for q in RB[m2]]) if m2.any() else np.zeros(0)
        ref = np.r_[VA[m1] + off_a, VB[m2] + off_b]
        ali = np.r_[VB[m1], VA[m2]]
        offs[melhor] = round(float(np.median(ref - ali)) / (2 * vn)) * 2 * vn
        pend.discard(melhor)
    out = np.full(V.shape, np.nan, "f4")
    rots = -np.ones(V.shape, int)
    rots[ok] = rot
    for k, o in offs.items():
        m = rots == k
        out[m] = V[m] + o
    return out


# ---------------------------------------------------------------- assinaturas
def cis_azimutal(V, r, vn):
    """Maior V(az−k) − V(az+k) (ciclônico no HS) entre pontos a ROT_DMIN–ROT_DMAX km um do outro, só se no
    caminho entre eles nenhum salto entre raios vizinhos passar de PASSO_MAX·Vn (emendas da correção de
    dobramento e erros de dual-PRF dão saltos de 2·Vn)."""
    melhor = np.full(V.shape, np.nan, "f4")
    S = np.abs(V - np.roll(V, -1, axis=0))
    S[~np.isfinite(S)] = np.inf
    M = np.full(V.shape, -np.inf, "f4")
    for k in range(1, 30):
        M = np.maximum(M, np.maximum(np.roll(S, k, axis=0), np.roll(S, -(k - 1), axis=0)))
        arco = 2 * k * r * np.radians(1.0)
        ok = (arco >= ROT_DMIN) & (arco <= ROT_DMAX) & (M <= PASSO_MAX * vn)
        if not ok.any():
            break
        d = np.roll(V, k, axis=0) - np.roll(V, -k, axis=0)
        melhor = np.fmax(melhor, np.where(ok, d, np.nan))
    return melhor


def div_radial(V, rstep, vn):
    melhor = np.full(V.shape, np.nan, "f4")
    S = np.full(V.shape, np.inf, "f4")
    S[:, :-1] = np.abs(V[:, 1:] - V[:, :-1])
    S[~np.isfinite(S)] = np.inf
    M = np.full(V.shape, -np.inf, "f4")
    for n in range(1, int(DIV_DMAX / (2 * rstep)) + 1):
        a = np.full(V.shape, np.inf, "f4")
        b = np.full(V.shape, np.inf, "f4")
        a[:, n:] = S[:, :-n]          # salto entre j−n e j−n+1
        b[:, :-(n - 1) or None] = S[:, n - 1:]   # salto entre j+n−1 e j+n
        M = np.maximum(M, np.maximum(a, b))
        d = np.full(V.shape, np.nan, "f4")
        d[:, n:-n] = V[:, 2 * n:] - V[:, :-2 * n]
        melhor = np.fmax(melhor, np.where(M <= PASSO_MAX * vn, d, np.nan))
    return melhor


def zonas(mascara, f):
    """Rótulos das zonas conexas e, para cada uma, comprimento e largura (4·desvio-padrão nos eixos principais)."""
    lab, n = ndimage.label(mascara, structure=np.ones((3, 3)))
    if n == 0:
        return lab, {}
    idx = np.arange(1, n + 1)
    x, y = f["x"], f["y"]
    m = [ndimage.mean(v, lab, idx) for v in (x, y, x * x, y * y, x * y)]
    dims = {}
    for i, (mx, my, mxx, myy, mxy) in zip(idx, zip(*m)):
        c = np.array([[mxx - mx * mx, mxy - mx * my], [mxy - mx * my, myy - my * my]])
        ev = np.sqrt(np.clip(np.linalg.eigvalsh(c), 0, None)) * 4
        dims[int(i)] = (float(ev[1]), float(ev[0]))
    return lab, dims


def objetos(mascara, campo, f, minimo_km2=0.0, zona=None):
    """Objetos conexos de uma máscara polar: centróide (x, y), máximo do campo e área."""
    lab, n = ndimage.label(mascara, structure=np.ones((3, 3)))
    out = []
    if n == 0:
        return out
    area_gate = f["r"] * np.radians(1.0) * f["rstep"]
    idx = np.arange(1, n + 1)
    area = ndimage.sum(area_gate, lab, idx)
    for i, a in zip(idx, area):
        if a < minimo_km2:
            continue
        m = lab == i
        j = np.nanargmax(np.where(m, np.abs(campo), -np.inf))
        L, W = (0.0, 0.0)
        if zona is not None:
            ia, ib = np.unravel_index(j, campo.shape)
            n0, n1 = int(4 / f["rstep"]), int(8 / f["rstep"]) + 1
            raios = [(ia + d) % campo.shape[0] for d in (-1, 0, 1)]
            lados = [campo[raios, max(ib - n1, 0):max(ib - n0, 0)], campo[raios, ib + n0:ib + n1]]
            L, W = [float(np.nanmax(q)) / abs(float(campo.flat[j])) if q.size and np.isfinite(q).any() else 0.0 for q in lados]
        out.append(dict(x=float(f["x"].flat[j]), y=float(f["y"].flat[j]), valor=float(campo.flat[j]),
                        h=float(f["h"].flat[j]), ele=f["ele"], area=float(a), L=L, W=W))
    return out


def agrupar(objs, raio=3.0):
    """Une objetos de elevações diferentes a até `raio` km; devolve grupos com as elevações envolvidas."""
    grupos = []
    for o in sorted(objs, key=lambda o: -abs(o["valor"])):
        for g in grupos:
            if np.hypot(g["x"] - o["x"], g["y"] - o["y"]) <= raio:
                g["eles"].add(o["ele"])
                g["valor"] = max(g["valor"], o["valor"], key=abs)
                break
        else:
            grupos.append(dict(x=o["x"], y=o["y"], valor=o["valor"], h=o["h"], eles={o["ele"]}, L=o.get("L", 0.0), W=o.get("W", 0.0)))
    return grupos


_GX = np.arange(-ALC_KM, ALC_KM, GRADE_KM) + GRADE_KM / 2
_GX, _GY = np.meshgrid(_GX, _GX)
_GAZ = np.degrees(np.arctan2(_GX, _GY)) % 360
_GR = np.hypot(_GX, _GY)


def amostrar(f, campo, mascara=None):
    """Valor do ponto do raio mais próximo em cada célula da grade (sem falhas longe do radar)."""
    if "_ia" not in f:
        az = f["az_graus"]
        ia = np.searchsorted(az, _GAZ) % len(az)
        ib_ = (ia - 1) % len(az)
        dist = lambda i: np.abs((az[i] - _GAZ + 180) % 360 - 180)
        f["_ia"] = np.where(dist(ib_) < dist(ia), ib_, ia)
        f["_ib"] = (_GR / np.cos(np.radians(f["ele"])) / f["rstep"]).astype(int)
    ia, ib = f["_ia"], f["_ib"]
    ok = ib < campo.shape[1]
    vals = np.full(_GR.shape, np.nan, "f4")
    c = campo if mascara is None else np.where(mascara, campo, np.nan)
    vals[ok] = c[ia[ok], ib[ok]]
    return vals


def acumular(grade, f, campo, mascara):
    np.fmax(grade, np.abs(amostrar(f, campo, mascara)), out=grade)


def mesh(fatias, alt0):
    """MESH (Witt et al., 1998) na grade: SHI = 0,1·∫ W(H)·E(Z) dH acima da isoterma de 0 °C; MESH = 2,54·SHI^0,5 (mm)."""
    Z = np.stack([amostrar(f, f["dBZ"]) for f in fatias])
    H = np.stack([alt0 + (_GR / np.cos(np.radians(f["ele"]))) * np.sin(np.radians(f["ele"]))
                  + (_GR / np.cos(np.radians(f["ele"]))) ** 2 / (2 * R_EFF) for f in fatias])   # km de altitude
    dH = np.gradient(H, axis=0) * 1000.0
    E = 5e-6 * 10 ** (0.084 * np.nan_to_num(Z, nan=0.0)) * np.clip((np.nan_to_num(Z) - 40) / 10, 0, 1)
    W = np.clip((H - H0_MSL) / (H20_MSL - H0_MSL), 0, 1)
    shi = 0.1 * np.sum(W * E * dH, axis=0)
    out = 2.54 * np.sqrt(shi)
    out[_GR > 200] = np.nan    # longe, o feixe mais baixo já passa da isoterma
    return out


def f_zdr(d):
    return np.where(d <= 0, 27.0, np.where(d <= 1.74, 19 * d + 27, 60.0))


def chuva_taxa(f):
    """Taxa de chuva (mm/h) na elevação mais baixa: R(KDP) = 40,5·KDP^0,85 no núcleo (Z >= 45, KDP >= 0,5),
    onde o granizo distorce o Z; fora dele, Z = 200·R^1,6 com Z limitado a 53 dBZ."""
    Z, K, C = f["dBZ"], f["KDP"], f["RhoHV"]
    rz = (10 ** (np.minimum(Z, 53) / 10) / 200) ** (1 / 1.6)
    with np.errstate(invalid="ignore"):
        rk = 40.5 * np.clip(K, 0, None) ** 0.85
    r = np.where((Z >= 45) & (K >= 0.5), rk, rz)
    return np.where((Z >= 20) & (C >= 0.85) & (f["r"] <= CHU_RMAX), r, np.nan)


def deslocamento(z0, z1, cx, cy, dt_min):
    """Vetor de deslocamento (m/s, para leste e para norte) do eco numa caixa de MOV_CAIXA km centrada em (cx, cy),
    pela correlação cruzada da refletividade de dois volumes seguidos (grade de 1 km). Devolve também a correlação."""
    passo = max(1, int(round(1.0 / GRADE_KM)))
    a0, a1 = z0[::passo, ::passo], z1[::passo, ::passo]
    n = a0.shape[0]
    ic, jc = int((cy + ALC_KM) / (GRADE_KM * passo)), int((cx + ALC_KM) / (GRADE_KM * passo))
    h = int(MOV_CAIXA / 2)
    sl = (slice(max(ic - h, 0), min(ic + h, n)), slice(max(jc - h, 0), min(jc + h, n)))
    b0 = np.clip(np.nan_to_num(a0[sl], nan=0.0), 30, 55) - 30
    b1 = np.clip(np.nan_to_num(a1[sl], nan=0.0), 30, 55) - 30
    if b0.std() < 1 or b1.std() < 1:
        return None
    b0, b1 = (b0 - b0.mean()) / b0.std(), (b1 - b1.mean()) / b1.std()
    c = np.real(np.fft.ifft2(np.fft.fft2(b1) * np.conj(np.fft.fft2(b0)))) / b0.size
    c = np.fft.fftshift(c)
    i0, j0 = np.array(c.shape) // 2
    m = int(MOV_BUSCA)
    jan = c[i0 - m:i0 + m + 1, j0 - m:j0 + m + 1]
    i, j = np.unravel_index(np.argmax(jan), jan.shape)

    def sub(cm, c0, cp):     # ajuste de parábola: posição do pico abaixo de 1 km
        d = cm - 2 * c0 + cp
        return 0.0 if d >= 0 else 0.5 * (cm - cp) / d
    fi = i + (sub(jan[i - 1, j], jan[i, j], jan[i + 1, j]) if 0 < i < jan.shape[0] - 1 else 0.0)
    fj = j + (sub(jan[i, j - 1], jan[i, j], jan[i, j + 1]) if 0 < j < jan.shape[1] - 1 else 0.0)
    dy, dx = (fi - m) * GRADE_KM * passo, (fj - m) * GRADE_KM * passo
    return dx * 1000 / (dt_min * 60), dy * 1000 / (dt_min * 60), float(jan[i, j])


def areas_severas(rastro, rot_g, div_g, zmax):
    """Máscara das áreas severas: vento forte perto do solo dentro do núcleo convectivo (Z máx >= 45 dBZ), granizo
    provável no chão ou a até 4 km de rotação ou divergência. O vento forte da região estratiforme atrás da linha fica
    de fora: ele cobre milhares de km² e não diz onde está a frente que vai chegar."""
    nucleo = ndimage.binary_closing(np.nan_to_num(zmax) >= 45, iterations=2)
    if "alto" in rastro:
        # a banda brilhante (~4 km acima do radar) passa de 45 dBZ na chuva estratiforme: exige eco forte acima dela.
        # A menos de 15 km o radar não alcança essa altura.
        conv = ndimage.binary_opening(np.nan_to_num(rastro["alto"]) >= CONV_Z)
        nucleo &= (ndimage.distance_transform_edt(~conv) * GRADE_KM <= CONV_KM) | (_GR < 15)
    m = ndimage.maximum_filter(np.nan_to_num(rastro["ven"]), size=5) >= VEN_V
    m = ndimage.binary_closing(m & nucleo, iterations=3)
    # núcleos >= 55 dBZ: onde o feixe é quase perpendicular ao deslocamento, o radar não vê o vento, mas vê o núcleo
    forte = ndimage.binary_opening(np.nan_to_num(zmax) >= 55, iterations=2)
    m |= ndimage.binary_dilation(forte, iterations=4)
    m |= np.nan_to_num(rastro["grz"]) >= GRZ_MESH
    for g in list(rot_g) + sorted(div_g, key=lambda g: -g["valor"])[:DIV_NMAX]:
        m |= np.hypot(_GX - g["x"], _GY - g["y"]) <= 4
    lab, n = ndimage.label(m)
    if n:
        area = ndimage.sum(m, lab, np.arange(1, n + 1)) * GRADE_KM ** 2
        ok = np.nonzero(area >= SEV_AREA)[0] + 1
        m = np.isin(lab, ok)
        lab, n = ndimage.label(m)
    return lab, n


def chegadas(lab, n, z0, z1, dt_min, lat0, lon0):
    """Para cada área severa: deslocamento e, para cada cidade, o primeiro instante (até PREV_MIN) em que a área,
    deslocada com esse vetor, cobre a cidade. Supõe velocidade e forma constantes."""
    out = []
    for k in range(1, n + 1):
        mk = lab == k
        cy, cx = _GY[mk].mean(), _GX[mk].mean()
        mv = deslocamento(z0, z1, cx, cy, dt_min) if z0 is not None else None
        if mv is None or mv[2] < MOV_CORR:
            out.append(dict(x=cx, y=cy, u=None, v=None, corr=None if mv is None else mv[2], cidades=[], area=mk.sum() * GRADE_KM ** 2))
            continue
        u, v, corr = mv
        cid = []
        for nome, (la, lo, _) in CIDADES.items():
            x = (lo - lon0) * 111.32 * np.cos(np.radians(lat0))
            y = (la - lat0) * 111.132
            for tmin in range(0, PREV_MIN + 1, 2):
                xs, ys = x - u * tmin * 60 / 1000, y - v * tmin * 60 / 1000
                i, j = int((ys + ALC_KM) / GRADE_KM), int((xs + ALC_KM) / GRADE_KM)
                if 0 <= i < mk.shape[0] and 0 <= j < mk.shape[1] and mk[i, j]:
                    cid.append((tmin, nome))
                    break
        out.append(dict(x=cx, y=cy, u=u, v=v, corr=corr, cidades=sorted(cid), area=mk.sum() * GRADE_KM ** 2))
    return out


def obj_grade(g, limiar, area_min=4.0):
    """Áreas da grade acima do limiar: posição e valor do máximo de cada uma."""
    m = np.nan_to_num(g) >= limiar
    lab, n = ndimage.label(m)
    out = []
    for i in range(1, n + 1):
        mm = lab == i
        if mm.sum() * GRADE_KM ** 2 < area_min:
            continue
        j = np.nanargmax(np.where(mm, g, -np.inf))
        out.append(dict(x=float(_GX.flat[j]), y=float(_GY.flat[j]), valor=float(g.flat[j]), h=0.0, eles=set()))
    return sorted(out, key=lambda o: -o["valor"])


def analisar(fatias, anterior, alt0):
    n = int(2 * ALC_KM / GRADE_KM)
    zmax = np.full((n, n), np.nan, "f4")
    g_rot, g_ven, g_div = (np.full((n, n), np.nan, "f4") for _ in range(3))
    alto = np.full((n, n), np.nan, "f4")
    for f in fatias:
        acumular(zmax, f, f["dBZ"], f["dBZ"] >= NIVEIS[0])
        acumular(alto, f, f["dBZ"], (f["dBZ"] >= 30) & (f["h"] >= CONV_H[0]) & (f["h"] <= CONV_H[1]))
    rots, vens, divs = [], [], []
    for i, f in enumerate(fatias[:ELEV_BAIXAS]):
        V = np.where(f["dBZ"] >= 10, f["V"], np.nan)
        Vd = dealias(limpar(V, f["vn"]), f["vn"])
        f["Vd"] = Vd
        cis = cis_azimutal(Vd, f["r"], f["vn"])
        m_rot = (cis >= ROT_DV) & (f["dBZ"] >= 35) & (f["h"] <= ROT_HMAX) & (f["r"] <= ROT_RMAX) & (f["r"] >= ROT_RMIN)
        rots += objetos(m_rot, cis, f, zona=True)
        acumular(g_rot, f, cis, (f["dBZ"] >= 35) & (f["h"] <= ROT_HMAX) & (f["r"] <= ROT_RMAX) & (cis > 0))
        m_ven = (np.abs(Vd) >= VEN_V) & (f["dBZ"] >= 20) & (f["h"] <= VEN_HMAX)
        vens += objetos(m_ven, Vd, f, VEN_AREA)
        acumular(g_ven, f, Vd, (f["dBZ"] >= 20) & (f["h"] <= VEN_HMAX))
        if i == 0:
            dv = div_radial(Vd, f["rstep"], f["vn"])
            m_div = (dv >= DIV_DV) & (f["dBZ"] >= 30) & (f["r"] <= DIV_RMAX)
            divs += objetos(m_div, dv, f, 1.0)
            acumular(g_div, f, dv, (f["dBZ"] >= 30) & (f["r"] <= DIV_RMAX) & (dv > 0))
    linear = lambda g: max(g["L"], g["W"]) >= ROT_ISOL
    todos = agrupar(rots)
    rot_g = [g for g in todos if len(g["eles"]) >= ROT_NELEV and not linear(g)]
    descartados = [g for g in todos if len(g["eles"]) >= ROT_NELEV and linear(g)]
    for g in rot_g:
        g["persistente"] = any(np.hypot(g["x"] - p["x"], g["y"] - p["y"]) <= 18 for p in anterior)
        g["detritos"] = 0
        for f in fatias[:2]:
            perto = np.hypot(f["x"] - g["x"], f["y"] - g["y"]) <= 3
            g["detritos"] += int((perto & (f["dBZ"] >= 45) & (f["RhoHV"] < 0.85) & (np.abs(f["ZDR"]) < 1.5)).sum())
    # granizo: MESH na coluna e, perto do solo, HDR > 10 dB com Z >= 55 dBZ (Aydin et al., 1986)
    g_mesh = mesh(fatias, alt0)
    baixo = np.zeros(_GR.shape, bool)
    for f in fatias[:3]:
        hdr = f["dBZ"] - f_zdr(f["ZDR"] - ZDR_VIES)
        baixo |= np.nan_to_num(amostrar(f, ((f["dBZ"] >= 55) & (hdr > 10) & (f["h"] <= GRZ_HMAX)).astype("f4"))) > 0
    baixo = ndimage.maximum_filter(baixo, size=7)
    g_grz = np.where(baixo, g_mesh, np.nan)
    g_chu = amostrar(fatias[0], chuva_taxa(fatias[0]))
    ven_g = agrupar(vens, 5.0)
    div_g = agrupar(divs, 3.0)
    return zmax, dict(rot=g_rot, ven=g_ven, div=g_div, grz=g_grz, mesh=g_mesh, taxa=g_chu, alto=alto), rot_g, ven_g, div_g, descartados


# ---------------------------------------------------------------- figuras
def eixo(fig, pos, lat0, lon0, raio_km):
    import cartopy.crs as ccrs
    import cartopy.feature as cf
    ax = fig.add_axes(pos, projection=ccrs.PlateCarree())
    dla, dlo = raio_km / 111.132, raio_km / (111.32 * np.cos(np.radians(lat0)))
    ax.set_extent([lon0 - dlo, lon0 + dlo, lat0 - dla, lat0 + dla], crs=ccrs.PlateCarree())
    ax.add_feature(cf.STATES.with_scale("10m"), linewidth=0.7, edgecolor="#555")
    ax.add_feature(cf.BORDERS.with_scale("10m"), linewidth=0.9, edgecolor="#333")
    for nome, (la, lo, mapa) in CIDADES.items():
        if mapa and abs(la - lat0) < dla and abs(lo - lon0) < dlo:
            ax.plot(lo, la, "o", ms=3.5, mfc="k", mec="w", transform=ccrs.PlateCarree())
            ax.text(lo + 0.025, la + 0.02, nome, fontsize=9, transform=ccrs.PlateCarree(), zorder=9,
                    path_effects=[__import__("matplotlib.patheffects", fromlist=["x"]).withStroke(linewidth=2.5, foreground="w")])
    for rr in (50, 100, 150, 200):
        t = np.linspace(0, 2 * np.pi, 200)
        ax.plot(lon0 + rr * np.sin(t) / (111.32 * np.cos(np.radians(lat0))), lat0 + rr * np.cos(t) / 111.132,
                ":", color="#999", lw=0.5, transform=ccrs.PlateCarree())
    return ax


def ll(lat0, lon0, x, y):
    return lon0 + np.asarray(x) / (111.32 * np.cos(np.radians(lat0))), lat0 + np.asarray(y) / 111.132


def contorno_vento(ax, lat0, lon0, gven):
    import cartopy.crs as ccrs
    LO, LA = ll(lat0, lon0, _GX, _GY)
    m = ndimage.binary_closing(ndimage.maximum_filter(np.nan_to_num(gven), size=5) >= VEN_V, iterations=3)
    lab, n = ndimage.label(m)
    if n:
        area = ndimage.sum(m, lab, np.arange(1, n + 1)) * GRADE_KM ** 2
        m = np.isin(lab, np.nonzero(area >= 50)[0] + 1)
    c = ndimage.gaussian_filter(m.astype("f4"), 3)
    ax.contourf(LO, LA, c, levels=[0.5, 2], colors=["#1f5fff"], alpha=0.12, transform=ccrs.PlateCarree())
    ax.contour(LO, LA, c, levels=[0.5], colors="#1f5fff", linewidths=1.6, transform=ccrs.PlateCarree())


def areas_chuva_granizo(ax, lat0, lon0, grz, chu1h):
    import cartopy.crs as ccrs
    pc = ccrs.PlateCarree()
    LO, LA = ll(lat0, lon0, _GX, _GY)
    if chu1h is not None:
        c = ndimage.gaussian_filter(np.nan_to_num(chu1h), 1.5)
        ax.contourf(LO, LA, c, levels=[CHU_1H, CHU_FORTE, 1e4], colors=["#8e44ad", "#5b1f78"], alpha=0.30, transform=pc)
        ax.contour(LO, LA, c, levels=[CHU_1H, CHU_FORTE], colors=["#6c2a8c", "#3d1052"], linewidths=[1.3, 2.0], transform=pc)
    if grz is not None:
        c = ndimage.gaussian_filter(np.nan_to_num(grz), 1.0)
        ax.contourf(LO, LA, c, levels=[GRZ_MESH, 1e4], colors="none", hatches=["xxxx"], transform=pc)
        ax.contour(LO, LA, c, levels=[GRZ_MESH, GRZ_GRANDE], colors=["#0b6623", "#0b6623"], linewidths=[1.5, 2.6], transform=pc)


def marcas(ax, lat0, lon0, rot_g, ven_g, div_g):
    import cartopy.crs as ccrs
    pc = ccrs.PlateCarree()
    for g in sorted(div_g, key=lambda g: -g["valor"])[:DIV_NMAX]:
        lo, la = ll(lat0, lon0, g["x"], g["y"])
        ax.plot(lo, la, "X", ms=12, mfc="#ff8c00", mec="k", mew=0.8, transform=pc, zorder=5)
    for g in rot_g:
        lo, la = ll(lat0, lon0, g["x"], g["y"])
        ax.plot(lo, la, "o", ms=20, mfc="none", mec="k", mew=2.2, transform=pc, zorder=6)
        ax.plot(lo, la, "o", ms=20, mfc="none", mec="#e00000" if g["persistente"] else "#ff7070", mew=1.4, ls="", transform=pc, zorder=6)
        if g["detritos"] >= 3:
            ax.plot(lo, la, "^", ms=8, mfc="k", mec="w", transform=pc, zorder=7)


def legenda(fig, extra="", chuva=True):
    from matplotlib.lines import Line2D
    h = [Line2D([], [], ls="", marker="o", ms=13, mfc="none", mec="#e00000", mew=2, label="possível rotação"),
         Line2D([], [], ls="", marker="^", ms=7, mfc="k", mec="w", label="possíveis detritos junto da rotação"),
         __import__("matplotlib.patches", fromlist=["x"]).Patch(fc="#8e44ad", alpha=0.35, ec="#6c2a8c", label=f"chuva ≥ {CHU_1H:.0f} mm na última hora (escuro: ≥ {CHU_FORTE:.0f})"),
         __import__("matplotlib.patches", fromlist=["x"]).Patch(fc="w", hatch="xxxx", ec="#0b6623", label=f"granizo provável no chão (MESH ≥ {GRZ_MESH:.0f} mm)"),
         Line2D([], [], color="k", lw=3, marker=">", ms=7, label="deslocamento em 30 min"),
         Line2D([], [], color="#0050ff", lw=1.6, label=f"vento ≥ {VEN_V:.0f} m/s (≥ {VEN_V*3.6:.0f} km/h) até 1 km do solo"),
         Line2D([], [], ls="", marker="X", ms=9, mfc="#ff8c00", mec="k", label="divergência forte (possível explosão descendente)")]
    if not chuva:
        h = [q for q in h if not q.get_label().startswith("chuva")]
    fig.legend(handles=h, loc="upper left", ncol=1, fontsize=9, frameon=False, bbox_to_anchor=(0.66, 0.86))
    fig.text(0.665, 0.10, "Assinaturas POSSÍVEIS, calculadas automaticamente.\nNão é aviso. Avisos: Defesa Civil de SC.\n"
             + extra + "Dados: Defesa Civil de SC.\nUFSC (TCT nº 007/SDC/2025).", fontsize=8, color="#555", va="top")


def setas(ax, lat0, lon0, sev):
    import cartopy.crs as ccrs
    pc = ccrs.PlateCarree()
    for s_ in sorted((q for q in sev if q["u"] is not None and (q["cidades"] or q["area"] >= 300)), key=lambda q: -q["area"])[:3]:
        x1, y1 = s_["x"] + s_["u"] * 1.8, s_["y"] + s_["v"] * 1.8      # 30 min
        lo0, la0 = ll(lat0, lon0, s_["x"], s_["y"])
        lo1, la1 = ll(lat0, lon0, x1, y1)
        for cor, lw in (("w", 7), ("k", 3.5)):
            ax.annotate("", xy=(lo1, la1), xytext=(lo0, la0), xycoords=pc._as_mpl_transform(ax),
                        arrowprops=dict(arrowstyle="-|>,head_width=0.5,head_length=0.9", color=cor, lw=lw), zorder=8)


def texto_chegadas(sev, t, maximo=7):
    """Uma lista só para todas as áreas severas: cada cidade aparece uma vez, com a chegada mais próxima."""
    com = [q for q in sev if q["u"] is not None and q["cidades"]]
    if not com:
        return []
    extenso = ["norte", "norte-nordeste", "nordeste", "leste-nordeste", "leste", "leste-sudeste", "sudeste", "sul-sudeste",
               "sul", "sul-sudoeste", "sudoeste", "oeste-sudoeste", "oeste", "oeste-noroeste", "noroeste", "norte-noroeste"]
    m = max(com, key=lambda q: q["area"])
    rumo = extenso[int((np.degrees(np.arctan2(m["u"], m["v"])) % 360 + 11.25) // 22.5) % 16]
    linhas = [f"• Área severa maior: para {rumo}, a {np.hypot(m['u'], m['v']) * 3.6:.0f} km/h"]
    cedo = {}
    for q in com:
        for tm, c in q["cidades"]:
            if not c.startswith("Aeroporto"):
                cedo[c] = min(tm, cedo.get(c, tm))
    agora = [c for c, tm in cedo.items() if tm == 0]
    prox = sorted((tm, c) for c, tm in cedo.items() if tm > 0)
    if agora:
        linhas.append("• Área severa agora sobre: " + ", ".join(agora))
    if prox:
        linhas.append("• Chegada prevista, se mantiver velocidade e forma:")
        linhas += [f"   {(t - timedelta(hours=3) + timedelta(minutes=tm)):%H:%M}  {c} (em {tm} min)" for tm, c in prox[:maximo]]
        if len(prox) > maximo:
            linhas.append(f"   e mais {len(prox) - maximo} em até {PREV_MIN} min")
    return linhas


def lista(fig, lat0, lon0, rot_g, div_g, t, grz=None, chu1h=None, incompleta=False, sev=()):
    linhas = []
    for g in sorted(rot_g, key=lambda g: -g["valor"])[:3]:
        lo, la = ll(lat0, lon0, g["x"], g["y"])
        linhas.append(f"• Possível rotação {onde(la, lo)}" + (", com possíveis detritos" if g["detritos"] >= 3 else "")
                      + ("" if g["persistente"] else " (1º volume)"))
    linhas += texto_chegadas(sev, t)
    for o in (obj_grade(grz, GRZ_MESH) if grz is not None else [])[:2]:
        lo, la = ll(lat0, lon0, o["x"], o["y"])
        linhas.append(f"• Granizo provável no chão {onde(la, lo)} (MESH até {o['valor']:.0f} mm)")
    for o in (obj_grade(chu1h, CHU_1H) if chu1h is not None else [])[:2]:
        lo, la = ll(lat0, lon0, o["x"], o["y"])
        linhas.append(f"• Chuva de até {o['valor']:.0f} mm na última hora {onde(la, lo)}" + (" (hora incompleta)" if incompleta else ""))
    for g in sorted(div_g, key=lambda g: -g["valor"])[:2]:
        lo, la = ll(lat0, lon0, g["x"], g["y"])
        linhas.append(f"• Divergência forte {onde(la, lo)}")
    import textwrap
    linhas = linhas or ["• Nenhuma assinatura de tempo severo."]
    texto = "\n".join(textwrap.fill(q, 50, subsequent_indent="   ") for q in linhas).split("\n")
    texto = "\n".join(texto if len(texto) <= LISTA_MAX else texto[:LISTA_MAX - 1] + ["   ..."])
    fig.text(0.665, 0.66, "Neste volume:", fontsize=10, weight="bold", va="top")
    fig.text(0.665, 0.625, texto, fontsize=9, va="top", linespacing=1.4)


def figura(saida, t, lat0, lon0, zmax, gven, rot_g, ven_g, div_g, grz=None, chu1h=None, incompleta=False, sev=()):
    import cartopy.crs as ccrs
    fig = plt.figure(figsize=(12, 7.6), dpi=90)
    tl = t - timedelta(hours=3)
    fig.text(0.665, 0.95, "Radar de Chapecó", fontsize=15, weight="bold", va="top")
    fig.text(0.665, 0.905, f"{tl:%d/%m/%Y  %H:%M} local ({t:%H:%M} UTC)", fontsize=12, va="top")
    ax = eixo(fig, [0.01, 0.10, 0.63, 0.88], lat0, lon0, RAIO_MAPA)
    LO, LA = ll(lat0, lon0, _GX, _GY)
    im = ax.pcolormesh(LO, LA, np.where(zmax >= NIVEIS[0], zmax, np.nan), cmap=CMAP, norm=NORM, transform=ccrs.PlateCarree(), shading="auto")
    ax.plot(lon0, lat0, "k+", ms=10, mew=1.5, transform=ccrs.PlateCarree())
    areas_chuva_granizo(ax, lat0, lon0, grz, chu1h)
    contorno_vento(ax, lat0, lon0, gven)
    marcas(ax, lat0, lon0, rot_g, ven_g, div_g)
    setas(ax, lat0, lon0, sev)
    cb = fig.add_axes([0.04, 0.065, 0.57, 0.015])
    plt.colorbar(im, cax=cb, orientation="horizontal").set_label("refletividade máxima na coluna (dBZ)", fontsize=9, labelpad=1)
    legenda(fig, chuva=chu1h is not None)
    lista(fig, lat0, lon0, rot_g, div_g, t, grz, chu1h, incompleta, sev)
    fig.savefig(saida)
    plt.close(fig)


def figura_rastro(saida, t, lat0, lon0, rastro, hist):
    """Máximo do vento perto do solo na última hora (azul) e todas as assinaturas, com o horário local."""
    import textwrap
    import cartopy.crs as ccrs
    pc = ccrs.PlateCarree()
    fig = plt.figure(figsize=(12, 7.6), dpi=90)
    t0 = hist[0][0] - timedelta(hours=3)
    tl = t - timedelta(hours=3)
    fig.text(0.665, 0.95, "Radar de Chapecó · última hora", fontsize=15, weight="bold", va="top")
    fig.text(0.665, 0.905, f"{t0:%d/%m/%Y  %H:%M} a {tl:%H:%M} local", fontsize=12, va="top")
    ax = eixo(fig, [0.01, 0.10, 0.63, 0.88], lat0, lon0, RAIO_MAPA)
    LO, LA = ll(lat0, lon0, _GX, _GY)
    c = ndimage.gaussian_filter(np.nan_to_num(rastro["ven"]), 1.5)
    im = ax.contourf(LO, LA, c, levels=[20, 25, 30, 35, 40, 60], cmap="Blues", alpha=0.75, transform=pc, extend="neither")
    ax.plot(lon0, lat0, "k+", ms=10, mew=1.5, transform=pc)
    areas_chuva_granizo(ax, lat0, lon0, rastro["grz"], rastro["chu1h"])
    eventos = []
    for o in obj_grade(rastro["grz"], GRZ_MESH)[:3]:
        lo, la = ll(lat0, lon0, o["x"], o["y"])
        eventos.append(f"• Granizo provável no chão {onde(la, lo)} (MESH até {o['valor']:.0f} mm)")
    for o in obj_grade(rastro["chu1h"], CHU_1H)[:3]:
        lo, la = ll(lat0, lon0, o["x"], o["y"])
        eventos.append(f"• Chuva de até {o['valor']:.0f} mm na hora {onde(la, lo)}")
    for tt, (rot_g, ven_g, div_g) in hist:
        hl = (tt - timedelta(hours=3)).strftime("%H:%M")
        marcas(ax, lat0, lon0, rot_g, [], div_g)
        for g in rot_g:
            lo, la = ll(lat0, lon0, g["x"], g["y"])
            ax.text(lo + 0.03, la + 0.03, hl, fontsize=8, weight="bold", transform=pc,
                    path_effects=[__import__("matplotlib.patheffects", fromlist=["x"]).withStroke(linewidth=2.5, foreground="w")])
            eventos.append(f"• {hl} possível rotação {onde(la, lo)}" + (", com possíveis detritos" if g["detritos"] >= 3 else ""))
        for g in sorted(div_g, key=lambda g: -g["valor"])[:1]:
            lo, la = ll(lat0, lon0, g["x"], g["y"])
            eventos.append(f"• {hl} divergência forte {onde(la, lo)}")
    cb = fig.add_axes([0.04, 0.065, 0.57, 0.015])
    plt.colorbar(im, cax=cb, orientation="horizontal").set_label(
        "maior vento ao longo do feixe até 1 km do solo na última hora (m/s; 25 m/s = 90 km/h)", fontsize=9, labelpad=1)
    legenda(fig, "Rastro: máximo de cada ponto na última hora.\n")
    eventos = eventos or ["• Nenhuma rotação ou divergência forte."]
    if len(eventos) > 11:
        eventos = eventos[:11] + [f"• ... e mais {len(eventos) - 11}"]
    fig.text(0.665, 0.66, "Na última hora:", fontsize=10, weight="bold", va="top")
    fig.text(0.665, 0.625, "\n".join(textwrap.fill(q, 50, subsequent_indent="   ") for q in eventos), fontsize=9, va="top", linespacing=1.4)
    fig.savefig(saida)
    plt.close(fig)


# ---------------------------------------------------------------- principal
LISTA_MAX = 20         # linhas que cabem ao lado do mapa
INTERVALO_MAX = 13.0   # min: se o volume anterior é mais antigo que isso, não se calcula deslocamento nem persistência


def quadro(arqs, t, estado=None, png=None):
    """Analisa um volume e, se `png` for dado, desenha o quadro da página: só o que o radar vê agora e a chegada prevista,
    sem acumulados. `estado` é o que esta função devolveu para o volume anterior."""
    if estado and not 0 < (t - estado["t"]).total_seconds() / 60 <= INTERVALO_MAX:
        estado = None
    lat0, lon0, fatias = ler(arqs)
    alt0 = ler_volume_rainbow(arqs["dBZ"])["alt0"] / 1000.0
    zmax, rastro, rot_g, ven_g, div_g, _ = analisar(fatias, estado["rot"] if estado else [], alt0)
    if png is not None:
        lab, n = areas_severas(rastro, rot_g, div_g, zmax)
        dt = (t - estado["t"]).total_seconds() / 60 if estado else None
        sev = chegadas(lab, n, estado["z"] if estado else None, zmax, dt, lat0, lon0)
        figura(png, t, lat0, lon0, zmax, rastro["ven"], rot_g, ven_g, div_g, rastro["grz"], sev=sev)
    return dict(t=t, z=zmax, rot=rot_g)


def main():
    pasta, saida = Path(sys.argv[1]), Path(sys.argv[2])
    saida.mkdir(parents=True, exist_ok=True)
    vols = volumes(pasta)
    if len(sys.argv) > 4:
        a, b = (datetime.strptime(s, "%Y%m%d%H%M") for s in sys.argv[3:5])
        vols = {t: v for t, v in vols.items() if a <= t <= b}
    linhas, hist, rastros, anterior, t_ant, z_ant = [], [], [], [], None, None
    for t, arqs in vols.items():
        lat0, lon0, fatias = ler(arqs)
        alt0 = ler_volume_rainbow(arqs["dBZ"])["alt0"] / 1000.0
        zmax, rastro, rot_g, ven_g, div_g, desc = analisar(fatias, anterior, alt0)
        anterior = rot_g
        dt_h = ((t - t_ant).total_seconds() / 3600.0) if t_ant else 0.1
        lab, nsev = areas_severas(rastro, rot_g, div_g, zmax)
        sev = chegadas(lab, nsev, z_ant, zmax, dt_h * 60, lat0, lon0)
        t_ant, z_ant = t, zmax
        rastro["mm"] = np.nan_to_num(rastro["taxa"]) * min(dt_h, 0.2)
        rastros.append((t, rastro))
        hora = [r for tt, r in rastros if tt > t - JANELA_RASTRO]
        chu1h = np.sum([r["mm"] for r in hora], axis=0)
        incompleta = rastros[0][0] > t - JANELA_RASTRO + timedelta(minutes=7)
        figura(saida / f"bbb_{t:%Y%m%d_%H%M%S}.png", t, lat0, lon0, zmax, rastro["ven"], rot_g, ven_g, div_g,
               rastro["grz"], chu1h, incompleta, sev)
        for s_ in sev:
            if s_["u"] is not None:
                print(f"   área {s_['area']:.0f} km², {np.hypot(s_['u'], s_['v']):.0f} m/s rumo {np.degrees(np.arctan2(s_['u'], s_['v'])) % 360:.0f}°, corr {s_['corr']:.2f}: "
                      + ", ".join(f"{c} {tm} min" for tm, c in s_["cidades"][:8]), flush=True)
        grz_g, chu_g = obj_grade(rastro["grz"], GRZ_MESH), obj_grade(chu1h, CHU_1H)
        iy, ix = int((EST_INMET[1] - lat0) * 111.132 / GRADE_KM + ALC_KM / GRADE_KM), int((EST_INMET[0] - lon0) * 111.32 * np.cos(np.radians(lat0)) / GRADE_KM + ALC_KM / GRADE_KM)
        print(f"   chuva 1 h na estação do INMET: {chu1h[iy-1:iy+2, ix-1:ix+2].mean():.1f} mm; MESH máx {np.nanmax(rastro['mesh']):.0f} mm", flush=True)
        hist.append((t, (rot_g, ven_g, div_g)))
        for tipo, gs in (("ROT", rot_g), ("VEN", ven_g), ("DIV", div_g), ("ROT_LINEAR", desc), ("GRZ", grz_g), ("CHU1H", chu_g)):
            for g in gs:
                lo, la = ll(lat0, lon0, g["x"], g["y"])
                linhas.append([f"{t:%Y-%m-%d %H:%M:%S}", tipo, f"{la:.4f}", f"{lo:.4f}", f"{np.hypot(g['x'], g['y']):.1f}",
                               f"{np.degrees(np.arctan2(g['x'], g['y'])) % 360:.0f}", ";".join(f"{e:.1f}" for e in sorted(g.get("eles", ()))),
                               f"{g['valor']:.1f}", f"{g['h']:.2f}", int(g.get("persistente", False)), g.get("detritos", ""),
                               f"{g.get('L', 0):.2f}", f"{g.get('W', 0):.2f}"])
        print(t, f"ROT {len(rot_g)} (lineares descartadas {len(desc)}) VEN {len(ven_g)} DIV {len(div_g)}", flush=True)
    with open(saida / "assinaturas.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["hora_utc", "tipo", "lat", "lon", "dist_km", "azimute", "elevacoes", "valor (m/s; GRZ: MESH mm; CHU1H: mm)", "altura_km", "persistente", "pontos_detritos", "razao_feixe_antes", "razao_feixe_depois"])
        w.writerows(linhas)
    t_fim = list(vols)[-1]
    rec = [(t, r) for t, r in rastros if t > t_fim - JANELA_RASTRO]
    acum = {k: np.fmax.reduce([r[k] for _, r in rec]) for k in ("rot", "ven", "div", "grz")}
    acum["chu1h"] = np.sum([r["mm"] for _, r in rec], axis=0)
    figura_rastro(saida / f"bbb_rastro_{t_fim:%Y%m%d_%H%M%S}.png", t_fim, lat0, lon0, acum,
                  [h for h in hist if h[0] > t_fim - JANELA_RASTRO])


if __name__ == "__main__":
    main()
