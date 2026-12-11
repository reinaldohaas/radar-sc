# -*- coding: utf-8 -*-
r"""Avisos automáticos do radar de Chapecó por trechos de 30 km da linha (protótipo, junto do produto BBB).

Princípio: o aviso usa só o que o radar mede diretamente, com município e hora prevista de chegada. O tipo de vento não é
afirmado: um único radar não separa rotação de cisalhamento linear, e o vento em linha reta é de 10 a 15 vezes mais comum
que o tornado nos sistemas quase lineares (Ashley et al., 2019).
  Aviso de vento forte  área >= AV_VEN_KM2 com velocidade radial >= 25 m/s (90 km/h) até 1 km acima do radar no trecho.
  Aviso de granizo      MESH >= AV_MESH mm no trecho; "em crescimento" se o eco de 50 dBZ passa da isoterma de -20 °C.
  Possibilidade de tornado (não é aviso)  cisalhamento ciclônico >= 40 m/s em >= 3 elevações até 3 km (BBB), persistente
                        em dois volumes seguidos; sempre com "vento em linha reta mais provável". Serve para orientar o
                        levantamento de danos, não para avisar o público.
  Chegada               deslocamento do eco (correlação entre volumes) aplicado à borda dianteira do trecho; municípios a até
                        ETA_LARG km da trajetória e a até ETA_MAX min.
Camada técnica (no CSV, fora dos avisos): forma (linha, arco, ápice), BWER, mesociclone, rotação fraca ciclônica e o controle
anticiclônico, gancho grosseiro, CC baixo com Z alto (Ryzhkov et al., 2005), perfil VAD (Browning e Wexler, 1968) e os três
ingredientes de mesovórtices (Schaumann e Przybylinski, 2012). Esses indicadores descrevem a tempestade e o ambiente e não
mudam o aviso.
Uso: python diagnostico_tempestades.py PASTA_VOL PASTA_SAIDA AAAAMMDDHHMM_inicio AAAAMMDDHHMM_fim
"""
import csv
import sys
import warnings
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from scipy import ndimage

import produto_bbb as B

warnings.simplefilter("ignore", RuntimeWarning)

NIVEIS_BWER = (2.0, 3.0, 4.0, 5.0, 6.0)
TMP_AREA, TMP_RMAX = 30.0, 150.0
LIN_L, LIN_RAZAO, ARCO_FLECHA = 60.0, 3.0, 8.0
FRACA_DV, FRACA_NELEV = 25.0, 2
MESO_DV, MESO_NELEV, MESO_ESP, MESO_H, MESO_R = 30.0, 3, 3.0, (1.5, 8.0), (20.0, 150.0)   # como em busca_mesociclone.py
PERSIST = 2            # volumes seguidos para chamar uma rotação de persistente (busca do artigo: 3 para mesociclone)
PX = B.GRADE_KM
AV_VEN_KM2 = 50.0      # km² com vento radial >= 25 m/s até 1 km no trecho, para o aviso de vento forte
AV_MESH = 15.0         # mm, para o aviso de granizo (granizo provável no chão, como no produto BBB)
ISO20_MSL = B.H20_MSL                    # isoterma de -20 °C (km de altitude), a mesma do MESH
ETA_MAX, ETA_LARG = 60.0, 15.0           # horizonte (min) e meia largura (km) da previsão de chegada
POSSIB = "possibilidade de tornado (vento em linha reta mais provável)"


def topo50(fatias, alt0):
    """Altura máxima (km de altitude) do eco de 50 dBZ em cada célula da grade."""
    t = np.full(B._GR.shape, np.nan, "f4")
    for f in fatias:
        z = B.amostrar(f, f["dBZ"])
        r = B._GR / np.cos(np.radians(f["ele"]))
        h = r * np.sin(np.radians(f["ele"])) + r ** 2 / (2 * 8495) + alt0
        t = np.where(np.nan_to_num(z, nan=-99) >= 50, np.fmax(t, h), t)
    return t


def chegadas(cx, cy, u, v, lat0, lon0, hora):
    """Municípios à frente do ponto (cx, cy) em km, na trajetória do deslocamento (u, v) em m/s, com a hora prevista."""
    if u is None or np.hypot(u, v) < 3:
        return ""
    s = np.hypot(u, v) * 0.06                      # km/min
    e = np.array([u, v]) / np.hypot(u, v)
    out = []
    for nome, (la, lo, _) in B.CIDADES.items():
        x = (lo - lon0) * 111.32 * np.cos(np.radians(lat0)) - cx
        y = (la - lat0) * 111.132 - cy
        al, cr = x * e[0] + y * e[1], abs(x * e[1] - y * e[0])
        if al > 0 and cr <= ETA_LARG and al / s <= ETA_MAX:
            out.append((al / s, nome))
    return "; ".join(f"{n} {(hora + timedelta(minutes=m)):%H:%M} ({m:.0f} min)" for m, n in sorted(out))


def avisos(ven_km2, mesh, crescimento, possib):
    a = []
    if ven_km2 >= AV_VEN_KM2:
        a.append("vento forte")
    if mesh >= AV_MESH:
        a.append("granizo" + (" em crescimento" if crescimento else ""))
    if possib:
        a.append(POSSIB)
    return "; ".join(a) or "-"


def km2(m):
    return m.sum() * PX ** 2


def cappis(fatias):
    out = []
    for L in NIVEIS_BWER:
        cap = np.full(B._GR.shape, np.nan, "f4")
        cob = np.zeros(B._GR.shape, bool)
        acima = np.full(B._GR.shape, np.nan, "f4")
        for f in fatias:
            banda = np.abs(f["h"] - L) <= 0.6
            np.fmax(cap, B.amostrar(f, f["dBZ"], banda), out=cap)
            cob |= np.isfinite(B.amostrar(f, np.ones_like(f["dBZ"]), banda))
            np.fmax(acima, B.amostrar(f, f["dBZ"], f["h"] >= L + 0.5), out=acima)
        out.append((L, cap, cob, acima))
    return out


def bwers(caps):
    achados = []
    for L, cap, cob, acima in caps:
        nucleo = np.nan_to_num(cap, nan=-99) >= 40
        buraco = ndimage.binary_fill_holes(nucleo) & ~nucleo & cob & (np.nan_to_num(cap, nan=-99) < 30) & (B._GR <= TMP_RMAX)
        lab, n = ndimage.label(buraco)
        for k in range(1, n + 1):
            m = lab == k
            a = km2(m)
            if not 1.0 <= a <= 100.0:
                continue
            anel = ndimage.binary_dilation(m, iterations=2) & ~m
            if nucleo[anel].mean() < 0.9 or np.nanmedian(acima[m]) < 45:
                continue
            achados.append(dict(nivel=L, x=float(B._GX[m].mean()), y=float(B._GY[m].mean()), area=a, zacima=float(np.nanmedian(acima[m]))))
    return achados


def rotacoes(fatias, dv, nelev, hfaixa, rfaixa, indices, sinal=1, espessura=0.0):
    """Rotação ciclônica (sinal=1) ou anticiclônica (sinal=-1, controle: no Hemisfério Sul a rotação de tempestade é
    ciclônica; se o anticiclônico aparece tanto quanto o ciclônico, o sinal é cisalhamento da linha ou ruído)."""
    objs = []
    for i in indices:
        f = fatias[i]
        if "Vd" not in f:
            V = np.where(f["dBZ"] >= 10, f["V"], np.nan)
            f["Vd"] = B.dealias(B.limpar(V, f["vn"]), f["vn"])
        cis = B.cis_azimutal(sinal * f["Vd"], f["r"], f["vn"])
        m = (cis >= dv) & (f["dBZ"] >= 30) & (f["h"] >= hfaixa[0]) & (f["h"] <= hfaixa[1]) & (f["r"] >= rfaixa[0]) & (f["r"] <= rfaixa[1])
        objs += B.objetos(m, cis, f, zona=True)
    grupos = []
    for o in sorted(objs, key=lambda o: -abs(o["valor"])):
        for g in grupos:
            if np.hypot(g["x"] - o["x"], g["y"] - o["y"]) <= 4.0:
                g["eles"].add(o["ele"]); g["hs"].append(o["h"])
                break
        else:
            grupos.append(dict(x=o["x"], y=o["y"], valor=o["valor"], h=o["h"], hs=[o["h"]], eles={o["ele"]}, L=o["L"], W=o["W"]))
    return [g for g in grupos if len(g["eles"]) >= nelev and max(g["L"], g["W"]) < B.ROT_ISOL
            and max(g["hs"]) - min(g["hs"]) >= espessura]


def seguir(novos, antigos, z0, z1, dt_min, raio=6.0):
    """Quantos volumes seguidos cada rotação já tem: a do volume anterior é levada pelo deslocamento do eco naquele
    ponto (correlação da refletividade) e precisa estar a até `raio` km. Sem esse transporte, numa linha que anda
    13 km a cada volume, qualquer par de rotações a 18 km parecia a mesma."""
    for p in antigos:
        mv = B.deslocamento(z0, z1, p["x"], p["y"], dt_min) if z0 is not None else None
        u, v = (mv[0], mv[1]) if mv and mv[2] >= B.MOV_CORR else (0.0, 0.0)
        p["xp"], p["yp"] = p["x"] + u * dt_min * 0.06, p["y"] + v * dt_min * 0.06
    for g in novos:
        g["n"] = 1 + max([p["n"] for p in antigos if np.hypot(g["x"] - p["xp"], g["y"] - p["yp"]) <= raio], default=0)
        g["persist"] = g["n"] >= PERSIST


def detritos(fatias, x, y):
    n = 0
    for f in fatias[:2]:
        perto = np.hypot(f["x"] - x, f["y"] - y) <= 3
        n += int((perto & (f["dBZ"] >= 45) & (f["RhoHV"] < 0.85) & (np.abs(f["ZDR"]) < 1.5)).sum())
    return n


def tds(fatias, x, y):
    """Pontos com assinatura de detritos (TDS, Ryzhkov et al., 2005): Z >= 45 dBZ, ρhv < 0,80 e ZDR < 0,5 dB (ZDR corrigido
    do viés), nas duas elevações mais baixas, a até 3 km da rotação."""
    n = 0
    for f in fatias[:2]:
        perto = np.hypot(f["x"] - x, f["y"] - y) <= 3
        n += int((perto & (f["dBZ"] >= 45) & (f["RhoHV"] < 0.80) & (f["ZDR"] - B.ZDR_VIES < 0.5)).sum())
    return n


TDS_MIN = 5


def gancho(z0, x, y):
    d = np.hypot(B._GX - x, B._GY - y)
    anel = (d >= 2) & (d <= 5)
    z = np.nan_to_num(z0[anel], nan=0.0)
    f40, f30 = (z >= 40).mean(), (z < 30).mean()
    return bool(0.3 <= f40 <= 0.8 and f30 >= 0.1), f40, f30


def forma(m, u, v):
    xs, ys = B._GX[m], B._GY[m]
    c = np.cov(np.vstack([xs, ys]))
    ev, evec = np.linalg.eigh(c)
    L, W = 4 * np.sqrt(max(ev[1], 0)), 4 * np.sqrt(max(ev[0], 0))
    flecha = np.nan
    if u is not None and np.hypot(u, v) > 3:
        d = np.array([u, v]) / np.hypot(u, v)
        e1 = evec[:, 1]
        s, p = xs * e1[0] + ys * e1[1], xs * d[0] + ys * d[1]
        a, b = np.percentile(s, [5, 95])
        bins = np.arange(a, b + 2, 2.0)
        frente = np.array([p[(s >= q) & (s < q + 2)].max() if ((s >= q) & (s < q + 2)).any() else np.nan for q in bins[:-1]])
        ok = np.isfinite(frente)
        if ok.sum() >= 5:
            q = bins[:-1][ok]
            fr = frente[ok]
            corda = fr[0] + (fr[-1] - fr[0]) * (q - q[0]) / (q[-1] - q[0])
            flecha = float(np.max(fr - corda))
    return L, W, flecha


TRECHO_KM = 30.0
KT30 = 15.4                       # 30 kt
VAD_R, VAD_ZMAX, VAD_COB, VAD_RMS = (3.0, 40.0), 35.0, 0.5, 4.0


def vad(fatias, rmax=None):
    """Perfil de vento pelo VAD (Browning e Wexler, 1968) nas fatias já corrigidas do dobramento: em anéis de 1 km de 5 a
    40 km, ajusta Vr = a0 + a·sen(az) + b·cos(az), com u = a/cos(e) e v = b/cos(e). Só usa pontos com Z < 35 dBZ (fora da
    linha), exige cobertura >= 50% dos azimutes, nenhuma lacuna > 60° e resíduo < 4 m/s. Devolve (altura acima do radar, u, v)
    em camadas de 250 m (mediana). Usa também o eco fraco (ar claro, Z < 10 dBZ), com correção de dobramento própria, e
    só anéis até `rmax` km (para não entrar na linha)."""
    pts = []
    rlim = VAD_R[1] if rmax is None else min(VAD_R[1], rmax)
    for f in fatias[:13]:
        if "Vvad" not in f:
            V = np.where(np.isfinite(f["dBZ"]) & (f["dBZ"] < VAD_ZMAX), f["V"], np.nan)
            f["Vvad"] = B.dealias(B.limpar(V, f["vn"]), f["vn"])
        az = np.radians(f["az_graus"])
        r = f["r"][0]
        ce = np.cos(np.radians(f["ele"]))
        for r0 in np.arange(VAD_R[0], rlim, 1.0):
            j = (r >= r0) & (r < r0 + 1.0)
            if not j.any():
                continue
            Vr = f["Vvad"][:, j]
            Vr = np.nanmedian(Vr, axis=1)
            ok = np.isfinite(Vr)
            if ok.mean() < VAD_COB:
                continue
            a_ok = np.sort(np.degrees(az[ok]))
            if np.max(np.diff(np.r_[a_ok, a_ok[0] + 360])) > 60:
                continue
            A = np.c_[np.ones(ok.sum()), np.sin(az[ok]), np.cos(az[ok])]
            coef, *_ = np.linalg.lstsq(A, Vr[ok], rcond=None)
            if np.sqrt(np.mean((A @ coef - Vr[ok]) ** 2)) > VAD_RMS:
                continue
            pts.append((float(np.mean(f["h"][0, j])), coef[1] / ce, coef[2] / ce))
    if not pts:
        return []
    pts = np.array(pts)
    perfil = []
    for h0 in np.arange(0.0, 4.0, 0.25):
        q = (pts[:, 0] >= h0) & (pts[:, 0] < h0 + 0.25)
        if q.sum() >= 2:
            perfil.append((h0 + 0.125, float(np.median(pts[q, 1])), float(np.median(pts[q, 2]))))
    return perfil


def distancia_linha(zmax):
    """Distância do radar à maior tempestade (Z máx >= 45 dBZ): os anéis do VAD ficam 5 km aquém dela."""
    lab, n = ndimage.label(ndimage.binary_closing(np.nan_to_num(zmax) >= 45, iterations=2))
    if not n:
        return 999.0
    k = 1 + int(np.argmax(ndimage.sum(np.ones_like(zmax), lab, np.arange(1, n + 1))))
    return float(B._GR[lab == k].min())


def cisalhamento(perfil):
    """Vento médio de 0 a 1 km e vetor de cisalhamento de 0 a 3 km (do nível mais baixo, até 0,6 km, ao nível de 2,75 a 3,25 km)."""
    if not perfil:
        return None
    P = np.array(perfil)
    baixo, alto = P[P[:, 0] <= 0.6], P[(P[:, 0] >= 2.75) & (P[:, 0] <= 3.25)]
    if not len(baixo) or not len(alto):
        return None
    u1 = P[P[:, 0] <= 1.0, 1:].mean(axis=0)
    return dict(sh=alto[:, 1:].mean(axis=0) - baixo[0, 1:], u01=u1, hbaixo=baixo[0, 0])


def tres_ingredientes(t, normal, mov, amb):
    """Método dos três ingredientes (3IM; Schaumann e Przybylinski, 2012), por trecho:
    1) cisalhamento de 0–3 km normal ao trecho >= 30 kt (15,4 m/s), pelo VAD do ambiente à frente da linha;
    2) piscina fria e cisalhamento equilibrados ou com leve domínio do cisalhamento: C/ΔU <= 1,2, com C estimado pela
       velocidade do trecho na direção normal menos o vento médio de 0–1 km nessa direção (velocidade da frente de rajada
       em relação ao ar à frente);
    3) surto ou arco no trecho (jato de entrada traseiro): borda dianteira >= 5 km à frente da corda da linha."""
    if amb is None:
        t.update(cis_normal_ms=None, C_ms=None, C_dU=None, i1=None, i2=None, i3=t["avanco_km"] is not None and t["avanco_km"] >= 5, tres_im=None)
        return
    dU = float(amb["sh"] @ normal)
    C = None if mov is None else float(np.asarray(mov) @ normal - amb["u01"] @ normal)
    t.update(cis_normal_ms=round(dU, 1), C_ms=None if C is None else round(C, 1),
             C_dU=None if (C is None or dU <= 0) else round(C / dU, 2))
    t["i1"] = dU >= KT30
    t["i2"] = t["C_dU"] is not None and t["C_dU"] <= 1.2
    t["i3"] = t["avanco_km"] is not None and t["avanco_km"] >= 5
    t["tres_im"] = bool(t["i1"] and t["i2"] and t["i3"])


def trechos(m, u, v, amb, rot_g, baixas, anti, z0, fatias, rastro, lat0, lon0, topo, hora):
    """Divide uma linha em trechos de TRECHO_KM ao longo do eixo maior (numerados de sul para norte) e calcula os
    indicadores em cada um (com 5 km de margem). O avanço é quanto a borda dianteira do trecho está à frente da corda
    da linha toda; o trecho de maior avanço é o ápice do arco."""
    xs, ys = B._GX[m], B._GY[m]
    ev, evec = np.linalg.eigh(np.cov(np.vstack([xs, ys])))
    e1 = evec[:, 1] if evec[1, 1] >= 0 else -evec[:, 1]                      # eixo maior, apontando para o norte
    if u is not None and np.hypot(u, v) > 3:
        d = np.array([u, v]) / np.hypot(u, v)
    else:
        d = np.array([e1[1], -e1[0]])                                          # sem deslocamento: normal ao eixo, para leste
        d = d if d[0] >= 0 else -d
    S = B._GX * e1[0] + B._GY * e1[1]
    P = B._GX * d[0] + B._GY * d[1]
    s_m = S[m]
    a, b = np.percentile(s_m, [1, 99])
    n = max(1, int(np.ceil((b - a) / TRECHO_KM)))
    a = (a + b) / 2 - n * TRECHO_KM / 2
    larga = ndimage.binary_dilation(m, iterations=10)
    frentes = []
    for i in range(n):
        q = m & (S >= a + i * TRECHO_KM) & (S < a + (i + 1) * TRECHO_KM)
        frentes.append((a + (i + 0.5) * TRECHO_KM, P[q].max() if q.any() else np.nan))
    ok = [(c, f) for c, f in frentes if np.isfinite(f)]
    corda = (lambda c: ok[0][1] + (ok[-1][1] - ok[0][1]) * (c - ok[0][0]) / (ok[-1][0] - ok[0][0])) if len(ok) >= 2 else (lambda c: frentes[0][1])
    pos = lambda g: (g["x"] * e1[0] + g["y"] * e1[1])
    no = lambda g, i: larga[int((g["y"] + B.ALC_KM) / PX), int((g["x"] + B.ALC_KM) / PX)] and a + i * TRECHO_KM <= pos(g) < a + (i + 1) * TRECHO_KM
    out, mascaras = [], []
    for i in range(n):
        q = m & (S >= a + i * TRECHO_KM) & (S < a + (i + 1) * TRECHO_KM)
        if km2(q) < 20:
            continue
        qq = larga & (S >= a + i * TRECHO_KM) & (S < a + (i + 1) * TRECHO_KM)
        rf = [g for g in rot_g if no(g, i)]
        rw = [g for g in baixas if no(g, i) and g not in rot_g]
        an = [g for g in anti if no(g, i)]
        det = max([detritos(fatias, g["x"], g["y"]) for g in rf + rw], default=0)
        tdsn = max([tds(fatias, g["x"], g["y"]) for g in rf + rw], default=0)
        gan = sum(gancho(z0, g["x"], g["y"])[0] for g in rf + rw)
        ven = round(km2(qq & (np.nan_to_num(rastro["ven"]) >= B.VEN_V)))
        msh = np.where(q, rastro["mesh"], np.nan)
        cx, cy = float(B._GX[q].mean()), float(B._GY[q].mean())
        lo, la = B.ll(lat0, lon0, cx, cy)
        t = dict(trecho=i + 1, lugar=B.onde(la, lo), lat=round(float(la), 3), lon=round(float(lo), 3),
                 avanco_km=round(float(frentes[i][1] - corda(frentes[i][0])), 1) if np.isfinite(frentes[i][1]) else None,
                 rot_forte=len(rf), rot_forte_persist=sum(g["persist"] for g in rf), rot_fraca_cic=len(rw),
                 rot_fraca_cic_persist=sum(g["persist"] for g in rw), rot_anticic=len(an), gancho=int(gan), cc_baixo=det, tds=tdsn,
                 ven_km2=ven, mesh_max=round(float(np.nanmax(msh))) if np.isfinite(msh).any() else 0,
                 rot_desc="; ".join(f"{g['valor']:.0f} m/s {len(g['eles'])} el. {g['n']} vol. ({B.onde(*B.ll(lat0, lon0, g['x'], g['y'])[::-1])})" for g in rf + rw))
        tp = np.where(q, topo, np.nan)
        t["topo50_km"] = round(float(np.nanmax(tp)), 1) if np.isfinite(tp).any() else None
        t["crescimento"] = bool(t["topo50_km"] is not None and t["topo50_km"] >= ISO20_MSL)
        fr = float(P[q].max() - (cx * d[0] + cy * d[1]))             # da posição média até a borda dianteira do trecho
        t["chegada"] = chegadas(cx + fr * d[0], cy + fr * d[1], u, v, lat0, lon0, hora)
        t["_rots"] = [(g["x"], g["y"], g in rf, g["persist"]) for g in rf + rw]
        t["_anti"] = [(g["x"], g["y"]) for g in an]
        # normal local ao trecho: reta pela borda dianteira dele e dos vizinhos
        viz = [(c, f) for c, f in frentes[max(i - 1, 0):i + 2] if np.isfinite(f)]
        incl = np.polyfit([c for c, _ in viz], [f for _, f in viz], 1)[0] if len(viz) >= 2 else 0.0
        nrm = d - incl * e1
        nrm = nrm / np.hypot(*nrm)
        tres_ingredientes(t, nrm, None if u is None else (u, v), amb)
        out.append(t)
        mascaras.append(q)
    if out:
        av = [t["avanco_km"] if t["avanco_km"] is not None else -99 for t in out]
        iap = int(np.argmax(av))
        for j, t in enumerate(out):
            t["posicao"] = "ápice" if j == iap else ("ao sul do ápice" if j < iap else "ao norte do ápice")
            t["avisos"] = avisos(t["ven_km2"], t["mesh_max"], t["crescimento"], t["rot_forte_persist"] > 0)
    return out, mascaras


def main():
    pasta, saida = Path(sys.argv[1]), Path(sys.argv[2])
    saida.mkdir(parents=True, exist_ok=True)
    a, b = (datetime.strptime(s, "%Y%m%d%H%M") for s in sys.argv[3:5])
    vols = {t: v for t, v in B.volumes(pasta).items() if a <= t <= b}
    linhas, ant_rot, ant_meso, ant_low, z_ant, t_ant = [], [], [], [], None, None
    tr_linhas, mapas, perfis, amb, amb_hora = [], {}, {}, None, None
    for t, arqs in vols.items():
        lat0, lon0, fatias = B.ler(arqs)
        alt0 = B.ler_volume_rainbow(arqs["dBZ"])["alt0"] / 1000.0
        zmax, rastro, rot_g, ven_g, div_g, _ = B.analisar(fatias, ant_rot, alt0)
        fracas = rotacoes(fatias, FRACA_DV, FRACA_NELEV, (0.0, B.ROT_HMAX), (B.ROT_RMIN, B.ROT_RMAX), range(B.ELEV_BAIXAS))
        anti_b = rotacoes(fatias, FRACA_DV, FRACA_NELEV, (0.0, B.ROT_HMAX), (B.ROT_RMIN, B.ROT_RMAX), range(B.ELEV_BAIXAS), sinal=-1)
        mesos = rotacoes(fatias, MESO_DV, MESO_NELEV, MESO_H, MESO_R, range(min(10, len(fatias))), espessura=MESO_ESP)
        anti_m = rotacoes(fatias, MESO_DV, MESO_NELEV, MESO_H, MESO_R, range(min(10, len(fatias))), sinal=-1, espessura=MESO_ESP)
        dt_min = (t - t_ant).total_seconds() / 60 if t_ant else 6.0
        seguir(mesos, ant_meso, z_ant, zmax, dt_min)
        for g in mesos:
            g["persist"] = g["n"] >= 3
        baixas = rot_g + [g for g in fracas if all(np.hypot(g["x"] - s["x"], g["y"] - s["y"]) > 3 for s in rot_g)]
        seguir(baixas, ant_low, z_ant, zmax, dt_min)
        print(f"== {t - timedelta(hours=3):%H:%M} local: rotação baixa ciclônica {len(fracas)} / anticiclônica {len(anti_b)}; "
              f"mesociclone ciclônico {len(mesos)} / anticiclônico {len(anti_m)}", flush=True)
        bw = bwers(cappis(fatias))
        perto_radar = B._GR <= 30
        dmin = distancia_linha(zmax)
        pf = vad(fatias, rmax=dmin - 5.0)
        limpo = (np.nan_to_num(zmax[perto_radar]) >= 40).mean() < 0.15
        if limpo:
            amb_novo = cisalhamento(pf)
            if amb_novo is not None:
                amb, amb_hora = amb_novo, f"{t - timedelta(hours=3):%H:%M}"
        if amb is not None:
            print(f"   VAD ({amb_hora}): vento 0–1 km {amb['u01'][0]:.1f}, {amb['u01'][1]:.1f} m/s; cisalhamento 0–3 km "
                  f"{np.hypot(*amb['sh']):.1f} m/s para {np.degrees(np.arctan2(*amb['sh'])) % 360:.0f}°", flush=True)
        perfis[f"{t - timedelta(hours=3):%H:%M}"] = (pf, limpo)
        z0 = B.amostrar(fatias[0], fatias[0]["dBZ"])
        topo = topo50(fatias, alt0)
        hl = t - timedelta(hours=3)
        nucleo = ndimage.binary_closing(np.nan_to_num(zmax) >= 45, iterations=2)
        lab, n = ndimage.label(nucleo)
        for k in range(1, n + 1):
            m = lab == k
            area = km2(m)
            cx, cy = float(B._GX[m].mean()), float(B._GY[m].mean())
            if area < TMP_AREA or np.hypot(cx, cy) > TMP_RMAX:
                continue
            mv = B.deslocamento(z_ant, zmax, cx, cy, dt_min) if z_ant is not None else None
            u, v = (mv[0], mv[1]) if mv and mv[2] >= B.MOV_CORR else (None, None)
            L, W, flecha = forma(m, u, v)
            perto = ndimage.binary_dilation(m, iterations=10)        # até 5 km da tempestade
            dentro = lambda g: perto[int((g["y"] + B.ALC_KM) / PX), int((g["x"] + B.ALC_KM) / PX)]
            rf = [g for g in rot_g if dentro(g)]
            rw = [g for g in baixas if dentro(g) and g not in rot_g]
            ms = [g for g in mesos if dentro(g)]
            bws = [g for g in bw if dentro(g)]
            ganchos, det = [], 0
            for g in rf + rw:
                h, f40, f30 = gancho(z0, g["x"], g["y"])
                if h:
                    ganchos.append(g)
                det = max(det, detritos(fatias, g["x"], g["y"]))
            lo, la = B.ll(lat0, lon0, cx, cy)
            r = dict(hora_utc=f"{t:%H:%M}", hora_local=f"{t - timedelta(hours=3):%H:%M}", lugar=B.onde(la, lo),
                     lat=round(float(la), 3), lon=round(float(lo), 3), area_km2=round(area), L_km=round(L), W_km=round(W),
                     flecha_km=None if np.isnan(flecha) else round(flecha, 1),
                     linha=bool(L >= LIN_L and L / max(W, 1) >= LIN_RAZAO), arco=bool(np.isfinite(flecha) and flecha >= ARCO_FLECHA and L >= 30),
                     vel_ms=None if u is None else round(float(np.hypot(u, v)), 1),
                     bwer=len(bws), bwer_desc="; ".join(f"{g['nivel']:.0f} km {g['area']:.1f} km² ({B.onde(*B.ll(lat0, lon0, g['x'], g['y'])[::-1])})" for g in bws),
                     meso=len(ms), meso_persist=sum(g["persist"] for g in ms),
                     meso_desc="; ".join(f"{g['valor']:.0f} m/s {g['h']:.1f} km {len(g['eles'])} el. ({B.onde(*B.ll(lat0, lon0, g['x'], g['y'])[::-1])})" for g in ms),
                     rot_forte=len(rf), rot_fraca=len(rw), rot_persist=sum(g["persist"] for g in rf + rw), rot_forte_persist=sum(g["persist"] for g in rf),
                     ciclonicas_vol=len(fracas), anticiclonicas_vol=len(anti_b),
                     rot_desc="; ".join(f"{g['valor']:.0f} m/s {len(g['eles'])} el. {g['n']} vol. ({B.onde(*B.ll(lat0, lon0, g['x'], g['y'])[::-1])})" for g in rf + rw),
                     gancho=len(ganchos), detritos=det,
                     ven_max=round(float(np.nanpercentile(np.where(perto, rastro["ven"], np.nan), 99)), 1) if np.isfinite(np.where(perto, rastro["ven"], np.nan)).any() else 0.0,
                     ven_km2=round(km2(perto & (np.nan_to_num(rastro["ven"]) >= B.VEN_V))),
                     div=sum(bool(dentro(g)) for g in div_g),
                     mesh_max=round(float(np.nanmax(np.where(m, rastro["mesh"], np.nan))), 0) if np.isfinite(np.where(m, rastro["mesh"], np.nan)).any() else 0.0)
            tq = np.where(m, topo, np.nan)
            r["topo50_km"] = round(float(np.nanmax(tq)), 1) if np.isfinite(tq).any() else None
            r["avisos"] = avisos(r["ven_km2"], r["mesh_max"], r["topo50_km"] is not None and r["topo50_km"] >= ISO20_MSL, r["rot_forte_persist"] > 0)
            r["chegada"] = chegadas(cx, cy, u, v, lat0, lon0, hl)
            linhas.append(r)
            if r["linha"] or (r["arco"] and L >= LIN_L):
                trs, masc = trechos(m, u, v, amb, rot_g, baixas, anti_b, z0, fatias, rastro, lat0, lon0, topo, hl)
                mp = mapas.setdefault(r["hora_local"], dict(zmax=zmax, lat0=lat0, lon0=lon0, trechos=[], amb=amb, amb_hora=amb_hora))
                for t_, q in zip(trs, masc):
                    mp["trechos"].append((q, t_))
                    tr_linhas.append(dict(hora_local=r["hora_local"], linha_lugar=r["lugar"],
                                          **{k: v_ for k, v_ in t_.items() if not k.startswith("_")}))
                    print(f"   trecho {t_['trecho']:2d} {t_['lugar'][:34]:34s} {t_['posicao']:17s} av {t_['avanco_km']} rotF {t_['rot_forte']}({t_['rot_forte_persist']}) "
                          f"cic {t_['rot_fraca_cic']}({t_['rot_fraca_cic_persist']}) anti {t_['rot_anticic']} cc {t_['cc_baixo']} tds {t_['tds']} gan {t_['gancho']} "
                          f"ven {t_['ven_km2']} MESH {t_['mesh_max']} topo50 {t_['topo50_km']} 3IM {t_.get('tres_im')} -> {t_['avisos']} | {t_['chegada']}", flush=True)
            print(f"{r['hora_local']} {r['lugar'][:38]:38s} {area:6.0f} km² L{L:4.0f} W{W:3.0f} fl {r['flecha_km']} "
                  f"lin {int(r['linha'])} arco {int(r['arco'])} BWER {r['bwer']} meso {r['meso']}/{r['meso_persist']} "
                  f"rot {r['rot_forte']}+{r['rot_fraca']} (pers {r['rot_persist']}) gancho {r['gancho']} det {det} "
                  f"ven {r['ven_max']} div {r['div']} MESH {r['mesh_max']} -> {r['avisos']}", flush=True)
        ant_rot, ant_meso, ant_low, z_ant, t_ant = rot_g, mesos, baixas, zmax, t
    with open(saida / "diagnostico_tempestades.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(linhas[0]), delimiter=";")
        w.writeheader()
        w.writerows(linhas)
    figura(linhas, saida / "diagnostico_linha_tempo.png")
    with open(saida / "diagnostico_trechos.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(tr_linhas[0]), delimiter=";")
        w.writeheader()
        w.writerows(tr_linhas)
    figura_trechos(mapas, saida / "diagnostico_trechos.png")
    figura_vad(perfis, saida / "diagnostico_vad.png")


def figura_vad(perfis, arq):
    """Hodógrafas do VAD nos volumes com o radar à frente da linha (Z >= 40 dBZ em menos de 15% do círculo de 30 km)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13, 6))
    validos = [(h, pf) for h, (pf, limpo) in perfis.items() if limpo and pf]
    cm = plt.get_cmap("viridis")
    for k, (h, pf) in enumerate(validos):
        P = np.array(pf)
        cor = cm(k / max(len(validos) - 1, 1))
        ax.plot(P[:, 1], P[:, 2], "-", color=cor, lw=1.5, label=h)
        q = np.argmin(np.abs(P[:, 0] - 3.0))
        ax.plot(P[0, 1], P[0, 2], "o", color=cor, ms=4)
        ax.plot(P[q, 1], P[q, 2], "s", color=cor, ms=5)
        ax2.plot(np.hypot(P[:, 1], P[:, 2]), P[:, 0], "-", color=cor, lw=1.5)
    for rr in (10, 20, 30):
        tt = np.linspace(0, 2 * np.pi, 100)
        ax.plot(rr * np.cos(tt), rr * np.sin(tt), ":", color="#aaa", lw=0.7)
    ax.axhline(0, color="#aaa", lw=0.6); ax.axvline(0, color="#aaa", lw=0.6)
    ax.set_aspect("equal"); ax.set_xlabel("u (m/s)"); ax.set_ylabel("v (m/s)")
    ax.set_title("Hodógrafa do VAD (círculo: nível mais baixo; quadrado: 3 km)", fontsize=10)
    ax.legend(fontsize=7, ncol=2, title="hora local", title_fontsize=8)
    ax2.set_xlabel("velocidade (m/s)"); ax2.set_ylabel("altura acima do radar (km)"); ax2.grid(alpha=0.3)
    ax2.set_title("Perfil de velocidade do VAD", fontsize=10)
    fig.suptitle("Radar de Chapecó, 04/11/2026: perfil VAD com o radar à frente da linha", fontsize=12, weight="bold")
    fig.savefig(arq, dpi=120)
    plt.close(fig)


def figura_trechos(mapas, arq, horas=("10:00", "10:12", "10:24", "10:30", "10:42", "10:48")):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import cartopy.crs as ccrs
    pc = ccrs.PlateCarree()
    def cor_de(c):
        v, g = "vento" in c, "granizo" in c
        return "#6a3d9a" if v and g else ("#3b7dd8" if v else ("#2ca02c" if g else "#cccccc"))
    horas = [h for h in horas if h in mapas]
    fig = plt.figure(figsize=(16, 10.5))
    for k, h in enumerate(horas):
        mp = mapas[h]
        lat0, lon0 = mp["lat0"], mp["lon0"]
        col, lin = k % 3, k // 3
        ax = B.eixo(fig, [0.01 + col * 0.33, 0.515 - lin * 0.45, 0.31, 0.395], lat0, lon0, 110)
        LO, LA = B.ll(lat0, lon0, B._GX, B._GY)
        ax.contourf(LO, LA, np.nan_to_num(mp["zmax"]), levels=[45, 55, 80], colors=["#d9d9d9", "#9a9a9a"], transform=pc)
        for q, t in mp["trechos"]:
            c = cor_de(t["avisos"])
            ax.contourf(LO, LA, q.astype(float), levels=[0.5, 1.5], colors=[c], alpha=0.55, transform=pc)
            if "granizo em crescimento" in t["avisos"]:
                ax.contourf(LO, LA, q.astype(float), levels=[0.5, 1.5], colors="none", hatches=["...."], transform=pc)
            pos = POSSIB in t["avisos"]
            ax.contour(LO, LA, q.astype(float), levels=[0.5], colors="#c2185b" if pos else "k", linewidths=2.4 if pos else 0.4,
                       linestyles="--" if pos else "-", transform=pc)
            lo, la = t["lon"], t["lat"]
            ax.text(lo, la, ("★" if t["posicao"] == "ápice" else "") + str(t["trecho"]), fontsize=8, ha="center", va="center",
                    weight="bold", transform=pc, path_effects=[__import__("matplotlib.patheffects", fromlist=["x"]).withStroke(linewidth=2, foreground="w")])
        cheg = []
        for q, t in mp["trechos"]:
            if t["avisos"] == "-" or not t["chegada"]:
                continue
            tipo = "+".join(k for k in ("vento", "granizo") if k in t["avisos"]) or "possib."
            for item in t["chegada"].split("; "):
                if any(n in item for n in ("Chapecó", "Palmitos", "São Carlos", "Pinhalzinho", "Xanxerê", "Concórdia")):
                    cheg.append(f"{tipo}: {item}")
        if cheg:
            vistos = list(dict.fromkeys(cheg))[:6]
            ax.text(0.01, 0.01, "\n".join(vistos), transform=ax.transAxes, fontsize=7, va="bottom",
                    bbox=dict(fc="white", ec="#999", alpha=0.85, pad=2))
        amb = mp.get("amb")
        sub = "" if amb is None else (f"  |  VAD {mp['amb_hora']}: cisalh. 0–3 km {np.hypot(*amb['sh']):.0f} m/s "
                                      f"de {(np.degrees(np.arctan2(*amb['sh'])) + 180) % 360:.0f}°")
        ax.set_title(f"{h} local{sub}", fontsize=10)
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    fig.legend(handles=[Patch(fc="#3b7dd8", alpha=0.6, label="aviso de vento forte (vento radial ≥ 25 m/s até 1 km)"),
                        Patch(fc="#2ca02c", alpha=0.6, label=f"aviso de granizo (MESH ≥ {AV_MESH:.0f} mm)"),
                        Patch(fc="#6a3d9a", alpha=0.6, label="vento forte e granizo"),
                        Patch(fc="w", ec="k", hatch="....", label="granizo em crescimento (50 dBZ acima de −20 °C)"),
                        Line2D([], [], color="#c2185b", ls="--", lw=2.4, label="possibilidade de tornado, sem aviso (vento reto mais provável)"),
                        Patch(fc="#cccccc", alpha=0.6, label="sem aviso"), Patch(fc="#d9d9d9", label="Z máx ≥ 45 dBZ (escuro ≥ 55)")],
               loc="lower center", ncol=4, fontsize=9, frameon=False)
    fig.suptitle("Radar de Chapecó, 04/11/2026: avisos por trechos de 30 km da linha, com hora prevista de chegada", fontsize=12, weight="bold", y=0.985)
    fig.text(0.5, 0.962, "Os avisos usam só o que o radar mede. A possibilidade de tornado não é aviso: um radar só não separa rotação de "
             "cisalhamento linear, e o vento em linha reta é de 10 a 15 vezes mais comum.", ha="center", fontsize=9.5, style="italic")
    fig.savefig(arq, dpi=120)
    plt.close(fig)


def figura(linhas, arq):
    """Linha do tempo da maior tempestade de cada volume (a linha) e controle ciclônico x anticiclônico."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    horas = sorted({r["hora_local"] for r in linhas})
    mai = {h: max((r for r in linhas if r["hora_local"] == h), key=lambda r: r["area_km2"]) for h in horas}
    itens = [("Linha (L ≥ 60 km, L/W ≥ 3)", lambda r: r["linha"], lambda r: f"{r['L_km']}×{r['W_km']}"),
             ("Arco (flecha ≥ 8 km)", lambda r: r["arco"], lambda r: "" if r["flecha_km"] is None else f"{r['flecha_km']:.0f}"),
             ("Vento ≥ 25 m/s até 1 km (km²)", lambda r: r["ven_km2"] >= 50, lambda r: f"{r['ven_km2']}"),
             ("BWER (2–6 km)", lambda r: r["bwer"] > 0, lambda r: f"{r['bwer']}"),
             ("Mesociclone persistente (≥ 3 vol.)", lambda r: r["meso_persist"] > 0, lambda r: f"{r['meso']}/{r['meso_persist']}"),
             ("Rotação forte ≥ 40 m/s (persist.)", lambda r: r["rot_forte"] > 0, lambda r: f"{r['rot_forte']} ({r['rot_forte_persist']})"),
             ("Rotação fraca ≥ 25 m/s", lambda r: r["rot_fraca"] > 0, lambda r: f"{r['rot_fraca']}"),
             ("Gancho (indicador grosseiro)", lambda r: r["gancho"] > 0, lambda r: f"{r['gancho']}"),
             ("CC baixo junto da rotação (pontos)", lambda r: r["detritos"] >= 20, lambda r: f"{r['detritos']}"),
             ("MESH máx (mm)", lambda r: r["mesh_max"] >= 25, lambda r: f"{r['mesh_max']:.0f}")]
    fig = plt.figure(figsize=(15, 8.6))
    ax = fig.add_axes([0.22, 0.30, 0.74, 0.47])
    for j, (nome, cond, txt) in enumerate(itens):
        for i, h in enumerate(horas):
            r = mai[h]
            ax.add_patch(plt.Rectangle((i, j), 1, 1, fc="#f2b134" if cond(r) else "#eeeeee", ec="w", lw=2))
            ax.text(i + 0.5, j + 0.5, txt(r), ha="center", va="center", fontsize=7.5)
    for i, h in enumerate(horas):
        c = mai[h]["avisos"]
        cor = "#c2185b" if "possibilidade" in c else ("#3b7dd8" if "vento" in c else ("#2ca02c" if "granizo" in c else "#777777"))
        ax.text(i + 0.3, -0.15, {"-": ""}.get(c, c.replace(POSSIB, "possib. tornado")),
                rotation=50, ha="left", va="bottom", fontsize=8.5, color=cor, rotation_mode="anchor")
    ax.set_xlim(0, len(horas)); ax.set_ylim(len(itens), 0)
    ax.set_xticks(np.arange(len(horas)) + 0.5, horas, fontsize=8)
    ax.set_yticks(np.arange(len(itens)) + 0.5, [n for n, _, _ in itens], fontsize=9)
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.axvline(horas.index("10:30") + 0.5 if "10:30" in horas else 0, color="k", lw=1.5, ls="--")
    fig.text(0.22, 0.975, "Radar de Chapecó, 04/11/2026: indicadores na maior tempestade de cada volume (hora local)", fontsize=12, weight="bold")
    fig.text(0.22, 0.945, "Laranja: indicador presente. Linha tracejada: passagem por Chapecó (≈ 10:30). Avisos no topo de cada coluna (azul: vento forte; verde: granizo; magenta: possibilidade de tornado, sem aviso).", fontsize=9)
    ax2 = fig.add_axes([0.22, 0.06, 0.74, 0.17])
    cic = [max(r["ciclonicas_vol"] for r in linhas if r["hora_local"] == h) for h in horas]
    ant = [max(r["anticiclonicas_vol"] for r in linhas if r["hora_local"] == h) for h in horas]
    xx = np.arange(len(horas)) + 0.5
    ax2.plot(xx, cic, "o-", color="#d62728", label="rotação ciclônica fraca (≥ 25 m/s, ≥ 2 el.)")
    ax2.plot(xx, ant, "s--", color="#555555", label="controle: anticiclônica, mesmos critérios")
    ax2.set_xlim(0, len(horas)); ax2.set_xticks(xx, horas, fontsize=8); ax2.set_ylabel("nº no volume", fontsize=9)
    ax2.legend(fontsize=8, loc="upper left", frameon=False); ax2.grid(alpha=0.3)
    fig.savefig(arq, dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    main()
