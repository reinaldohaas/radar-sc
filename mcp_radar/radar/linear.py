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


def arco(zmax, gx, gy, mov=None, limiar_dbz=45.0, perto=None, raio_km=30.0, trecho_km=100.0, passo_km=5.0, area_min_km2=100.0):
    """Flecha do eco em arco: quanto a borda dianteira da linha se projeta à frente da corda entre as pontas do trecho.

    O eco medido é o objeto >= limiar mais próximo do ponto, depois de cortar ligações de 1–2 km entre objetos, e não o
    maior da área. A borda dianteira é seguida no sentido do movimento do eco, a cada passo_km, num trecho de até
    trecho_km centrado no ponto; posições no limite do alcance do radar ficam fora.

    Flecha/corda >= 0,1 com corda >= 50 km é tomado como arco. Com trecho menor, falha na borda ou movimento instável,
    forma_de_arco vale None (inconclusivo). A forma descarta a supercélula isolada, mas não separa tornado de QLCS,
    vento em linha reta e gustnado.
    """
    passo = float(gx[0, 1] - gx[0, 0])
    alcance = float(np.max(gx))
    m = ndimage.binary_opening(np.nan_to_num(zmax, nan=-99) >= limiar_dbz, np.ones((3, 3), bool))
    rot, n = ndimage.label(m)
    tam = ndimage.sum(m, rot, range(1, n + 1)) * passo ** 2 if n else []
    grandes = [k for k in range(1, n + 1) if tam[k - 1] >= area_min_km2]
    if not grandes:
        return {"encontrado": False, "motivo": f"sem eco contínuo >= {limiar_dbz:.0f} dBZ com {area_min_km2:.0f} km² ou mais"}
    if perto is None:
        k = max(grandes, key=lambda q: tam[q - 1])
    else:
        d = {q: float(np.hypot(gx[rot == q] - perto[0], gy[rot == q] - perto[1]).min()) for q in grandes}
        k = min(d, key=d.get)
        if d[k] > raio_km:
            return {"encontrado": False, "distancia_km": round(d[k], 1),
                    "motivo": f"a linha mais próxima está a {d[k]:.0f} km do ponto (limite de {raio_km:.0f} km)"}
    obj = rot == k
    xs, ys = gx[obj], gy[obj]
    frente, ao_longo, razao, fonte = _eixos(xs, ys, mov)
    if fonte == "movimento do eco":
        frente = np.array(mov[:2]) / np.hypot(*mov[:2])
        ao_longo = np.array([-frente[1], frente[0]])
    ref = np.array(perto if perto is not None else (xs.mean(), ys.mean()), float)
    s = (xs - ref[0]) * ao_longo[0] + (ys - ref[1]) * ao_longo[1]
    q = (xs - ref[0]) * frente[0] + (ys - ref[1]) * frente[1]
    borda = []
    for a in np.arange(-trecho_km / 2, trecho_km / 2, passo_km):
        c = (s >= a) & (s < a + passo_km)
        if c.sum() < 2:
            continue
        i = np.flatnonzero(c)[np.argmax(q[c])]
        if max(abs(xs[i]), abs(ys[i])) < alcance - 3:
            borda.append((a + passo_km / 2, float(q[i])))
    if len(borda) < 6:
        return {"encontrado": False, "motivo": "trecho curto demais para medir a borda dianteira"}
    B = np.array(borda)
    continuo = bool(np.all(np.diff(B[:, 0]) <= passo_km * 1.01))
    corda = float(B[-1, 0] - B[0, 0])
    linha = B[0, 1] + (B[:, 0] - B[0, 0]) * (B[-1, 1] - B[0, 1]) / corda
    i = int(np.argmax(B[:, 1] - linha))
    flecha = float(B[i, 1] - linha[i])
    ponta = ref + B[i, 0] * ao_longo + B[i, 1] * frente
    estavel = not (mov is not None and len(mov) > 3 and not mov[3].get("estavel", True))
    decide = corda >= 50 and continuo and fonte == "movimento do eco" and estavel
    return {"encontrado": True, "comprimento_km": round(corda, 1), "flecha_km": round(flecha, 1),
            "flecha_sobre_corda": round(flecha / corda, 2), "razao_eixos": round(razao, 1),
            "area_km2": int(obj.sum() * passo ** 2), "ponta_do_arco_km": [round(float(ponta[0]), 1), round(float(ponta[1]), 1)],
            "trecho_continuo": continuo, "forma_de_arco": bool(flecha / corda >= 0.1) if decide else None,
            "testes": {"objeto": f"eco >= {limiar_dbz:.0f} dBZ mais próximo do ponto, após cortar ligações de 1–2 km; não é o maior da área",
                       "criterio": f"corda >= 50 km e flecha/corda >= 0,1 na borda dianteira, trecho de até {trecho_km:.0f} km centrado no ponto",
                       "sentido_da_frente": fonte,
                       "inconclusivo": "forma_de_arco = null se a corda é menor que 50 km, se há falha na borda ou se o movimento "
                                       "do eco é desconhecido ou instável"},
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
    C = cisalhamento(U, r, meia_janela_km, passo_az=c.get("passo_az", 1.0))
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
