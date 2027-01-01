"""Estruturas lineares: eco em arco (flecha), jato de entrada traseiro e frente de rajada.

Cada função devolve valores medidos e os testes aplicados. Nenhuma delas classifica o dano: um arco, um jato traseiro
e uma frente de rajada são compatíveis com vento em linha reta e também com mesovórtices de QLCS.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from .velocidade import cisalhamento


def _eixos(xs, ys, mov=None):
    """Vetor unitário do movimento (frente) e vetor ao longo da linha. Sem movimento, a normal ao eixo maior."""
    P = np.cov(np.vstack([xs - xs.mean(), ys - ys.mean()]))
    w, v = np.linalg.eigh(P)
    ao_longo = v[:, 1]
    normal = np.array([-ao_longo[1], ao_longo[0]])
    if mov is not None and np.hypot(*mov[:2]) > 1:
        m = np.array(mov[:2]) / np.hypot(*mov[:2])
        frente = normal if normal @ m >= 0 else -normal
        fonte = "movimento do eco"
    else:
        frente, fonte = normal, "normal ao eixo maior, sentido não determinado"
    return frente, ao_longo, float(np.sqrt(w[1] / max(w[0], 1e-9))), fonte


def arco(zmax, gx, gy, mov=None, limiar_dbz=40.0, perto=None, raio_km=60.0):
    """Flecha do eco em arco: quanto a borda dianteira do objeto >= limiar se projeta para frente da corda entre as pontas.

    Flecha/corda >= 0,1 com comprimento >= 50 km é tomado como arco (forma de bow echo). A forma descarta a supercélula
    isolada, mas não separa tornado de QLCS, vento em linha reta e gustnado.
    """
    m = np.nan_to_num(zmax, nan=-99) >= limiar_dbz
    rot, n = ndimage.label(m)
    if n == 0:
        return {"encontrado": False, "motivo": f"sem eco >= {limiar_dbz:.0f} dBZ"}
    tam = ndimage.sum(m, rot, range(1, n + 1))
    if perto is not None:
        d = [np.hypot(gx[rot == k] - perto[0], gy[rot == k] - perto[1]).min() for k in range(1, n + 1)]
        cand = [k for k in range(1, n + 1) if d[k - 1] <= raio_km]
        if not cand:
            return {"encontrado": False, "motivo": f"nenhum eco >= {limiar_dbz:.0f} dBZ a até {raio_km:.0f} km do ponto"}
        k = max(cand, key=lambda q: tam[q - 1])
    else:
        k = int(np.argmax(tam)) + 1
    obj = rot == k
    xs, ys = gx[obj], gy[obj]
    frente, ao_longo, razao, fonte = _eixos(xs, ys, mov)
    s = (xs - xs.mean()) * ao_longo[0] + (ys - ys.mean()) * ao_longo[1]
    q = (xs - xs.mean()) * frente[0] + (ys - ys.mean()) * frente[1]
    s0, s1 = np.percentile(s, [5, 95])
    caixas = np.linspace(s0, s1, 21)
    borda = []
    for a, b in zip(caixas[:-1], caixas[1:]):
        k2 = (s >= a) & (s < b)
        if k2.sum() >= 2:
            borda.append(((a + b) / 2, float(q[k2].max())))
    if len(borda) < 6:
        return {"encontrado": False, "motivo": "objeto curto demais para medir a borda dianteira"}
    B = np.array(borda)
    corda = float(B[-1, 0] - B[0, 0])
    linha = B[0, 1] + (B[:, 0] - B[0, 0]) * (B[-1, 1] - B[0, 1]) / max(corda, 1e-6)
    flecha = float((B[:, 1] - linha).max())
    i = int(np.argmax(B[:, 1] - linha))
    ponta = (xs.mean() + B[i, 0] * ao_longo[0] + B[i, 1] * frente[0], ys.mean() + B[i, 0] * ao_longo[1] + B[i, 1] * frente[1])
    e_arco = bool(corda >= 50 and flecha / corda >= 0.1 and fonte == "movimento do eco")
    return {"encontrado": True, "comprimento_km": round(corda, 1), "flecha_km": round(flecha, 1),
            "flecha_sobre_corda": round(flecha / max(corda, 1e-6), 2), "razao_eixos": round(razao, 1),
            "area_km2": int(obj.sum()), "ponta_do_arco_km": [round(float(ponta[0]), 1), round(float(ponta[1]), 1)],
            "forma_de_arco": e_arco,
            "testes": {"criterio": "corda >= 50 km e flecha/corda >= 0,1 na borda dianteira do eco >= %.0f dBZ" % limiar_dbz,
                       "sentido_da_frente": fonte,
                       "observacao": "sem o movimento do eco não se sabe qual borda é a dianteira; a forma não é afirmada"},
            "leitura": "forma de arco descarta a supercélula isolada; é neutra entre QLCS, vento em linha reta e gustnado"}


def jato_traseiro(campos, mov, frente_km, lateral_km=25.0, atras_km=(5.0, 40.0), camadas_km=(0, 1, 2, 3, 4, 5, 6)):
    """Componente da velocidade radial no sentido do movimento, atrás da borda dianteira, por camada de altura.

    Usa só os feixes quase paralelos ao movimento (|cos| >= 0,8), onde a velocidade radial mede o vento no sentido
    do movimento. Vento atrás da linha que aumenta com a altura até 2–4 km e se aproxima do solo perto da borda é o
    padrão do jato traseiro.
    """
    if mov is None or np.hypot(*mov[:2]) < 1:
        return {"encontrado": False, "motivo": "sem movimento do eco: o sentido 'atrás da linha' não é definido"}
    m = np.array(mov[:2]) / np.hypot(*mov[:2])
    lat = np.array([-m[1], m[0]])
    por_camada = {f"{a}-{b} km": [] for a, b in zip(camadas_km[:-1], camadas_km[1:])}
    for c in campos:
        x, y, h, U = c["x"], c["y"], c["h"], c["U"]
        R = np.hypot(x, y)
        cosb = (x * m[0] + y * m[1]) / np.maximum(R, 1e-6)
        s = (x - frente_km[0]) * m[0] + (y - frente_km[1]) * m[1]
        n = (x - frente_km[0]) * lat[0] + (y - frente_km[1]) * lat[1]
        k = (np.abs(cosb) >= 0.8) & (s <= -atras_km[0]) & (s >= -atras_km[1]) & (np.abs(n) <= lateral_km) & np.isfinite(U)
        if c["Z"] is not None:
            k &= np.nan_to_num(c["Z"], nan=-99) >= 10
        k &= ~c["emendas"]
        comp = U[k] / cosb[k]
        for a, b in zip(camadas_km[:-1], camadas_km[1:]):
            kk = (h[k] >= a) & (h[k] < b)
            por_camada[f"{a}-{b} km"].extend(comp[kk].tolist())
    perfil = {c: (round(float(np.median(v)), 1) if len(v) >= 30 else None) for c, v in por_camada.items()}
    n_por = {c: len(v) for c, v in por_camada.items()}
    val = [(c, v) for c, v in perfil.items() if v is not None]
    if len(val) < 2:
        return {"encontrado": False, "motivo": "poucos gates atrás da linha com feixe paralelo ao movimento", "gates": n_por}
    cres = val[-1][1] > val[0][1] + 3
    vmax = max(val, key=lambda t: t[1])
    return {"encontrado": True, "vento_no_sentido_do_movimento_m_s": perfil, "gates_por_camada": n_por,
            "maximo": {"camada": vmax[0], "m_s": vmax[1]}, "aumenta_com_a_altura": bool(cres),
            "velocidade_do_eco_m_s": round(float(np.hypot(*mov[:2])), 1),
            "testes": {"feixes": "só feixes a menos de ~37° do movimento (|cos| >= 0,8)",
                       "emendas": "gates nas emendas da dobra excluídos", "minimo": "camada com < 30 gates fica sem valor"},
            "leitura": "jato traseiro é parte do vento em linha reta do sistema; não indica rotação"}


def frente_rajada(c, mov=None, limiar_conv=4e-3, meia_janela_km=1.0, comprimento_min_km=10.0):
    """Frente de rajada na elevação mais baixa: linha de convergência radial (dU/dr <= -limiar) e sua orientação ao feixe.

    Se a linha é quase radial (eixo a menos de 30° do feixe), o cisalhamento azimutal sobre ela é o próprio
    cisalhamento linear da frente: nesse trecho o radar não separa rotação de cisalhamento linear.
    """
    U, r, x, y = c["U"], c["r"], c["x"], c["y"]
    dr = float(np.median(np.diff(r)))
    k = max(1, int(round(meia_janela_km / dr)))
    conv = np.full(U.shape, np.nan)
    conv[:, k:-k] = (U[:, 2 * k:] - U[:, :-2 * k]) / (2 * k * dr * 1e3)
    conv = ndimage.median_filter(np.nan_to_num(conv, nan=0), (3, 3))
    ok = (conv <= -limiar_conv) & ~c["emendas"] & (np.hypot(x, y) >= 5)
    if c["Z"] is not None:
        ok &= np.isfinite(c["Z"])
    rot, n = ndimage.label(ok)
    linhas = []
    C = cisalhamento(U, r, meia_janela_km)
    for j in range(1, n + 1):
        mm = rot == j
        xs, ys = x[mm], y[mm]
        if len(xs) < 10:
            continue
        P = np.cov(np.vstack([xs - xs.mean(), ys - ys.mean()]))
        w, v = np.linalg.eigh(P)
        comp = float(4 * np.sqrt(max(w[1], 0)))
        if comp < comprimento_min_km:
            continue
        eixo = v[:, 1]
        radial = np.array([xs.mean(), ys.mean()]) / max(np.hypot(xs.mean(), ys.mean()), 1e-6)
        ang = float(np.degrees(np.arccos(min(1.0, abs(eixo @ radial)))))
        linhas.append({"centro_km": [round(float(xs.mean()), 1), round(float(ys.mean()), 1)], "comprimento_km": round(comp, 1),
                       "convergencia_max_s": round(float(-conv[mm].min()), 4), "angulo_ao_feixe_graus": round(ang),
                       "quase_radial": bool(ang < 30), "cisalhamento_azimutal_max_s": round(float(C[mm].max()), 4)})
    linhas.sort(key=lambda d: -d["comprimento_km"])
    return {"elevacao": c["ele"], "linhas": linhas[:5],
            "testes": {"criterio": f"convergência radial >= {limiar_conv*1e3:.0f}e-3 s-1 (base de {2*meia_janela_km:.0f} km), "
                                   f"objeto com >= {comprimento_min_km:.0f} km, fora das emendas da dobra",
                       "orientacao": "linha a menos de 30° do feixe = quase radial: cisalhamento azimutal ali é ambíguo"},
            "leitura": "frente de rajada é vento em linha reta na borda do ar frio; gustnados nascem nela, mas não aparecem no radar"}
