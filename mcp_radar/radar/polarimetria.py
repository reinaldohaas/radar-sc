"""Granizo pela polarimetria (ZDR e ρhv no núcleo perto do solo) e espícula de três corpos (TBSS).

Complementa o MESH de granizo.py. Valores medidos e testes; a leitura é sempre sobre o granizo, nunca sobre o vento.
"""
from __future__ import annotations

import numpy as np

from ..evento import altura_feixe_km


def nucleo_dualpol(fz, fzdr, frho, x0=None, y0=None, raio_km=30.0, zmin=55.0, hmax_km=2.5):
    """ZDR e ρhv nos gates com Z >= zmin abaixo de hmax_km. Granizo: ZDR perto de 0 (ou negativo) com ρhv < 0,95.

    Chuva intensa sem granizo tem ZDR de 2–5 dB e ρhv >= 0,97. Atenuação e desalinhamento de ZDR (calibração) limitam
    o teste: o ZDR do radar de Chapecó tem diferença de ~0,2 dB entre larguras de pulso.
    """
    zs, zd, rh = [], [], []
    for a, b, c in zip(fz, fzdr or [None] * len(fz), frho or [None] * len(fz)):
        if b is None or c is None or a.dado.shape != b.dado.shape or a.dado.shape != c.dado.shape:
            continue
        az = np.radians(a.az)[:, None]
        rs = a.r[None, :] * np.cos(np.radians(a.ele))
        x, y = rs * np.sin(az), rs * np.cos(az)
        h = altura_feixe_km(a.r, a.ele)[None, :] * np.ones_like(a.dado)
        k = (np.nan_to_num(a.dado, nan=-99) >= zmin) & (h <= hmax_km) & np.isfinite(b.dado) & np.isfinite(c.dado)
        if x0 is not None:
            k &= np.hypot(x - x0, y - y0) <= raio_km
        zs += a.dado[k].tolist(); zd += b.dado[k].tolist(); rh += c.dado[k].tolist()
    if len(zs) < 10:
        return {"gates": len(zs), "motivo": f"menos de 10 gates com Z >= {zmin:.0f} dBZ abaixo de {hmax_km} km"}
    zd, rh = np.array(zd), np.array(rh)
    frac = float(np.mean((zd <= 1.0) & (rh < 0.95)))
    return {"gates": len(zs), "z_max_dbz": round(float(np.max(zs)), 1), "zdr_mediana_db": round(float(np.median(zd)), 2),
            "zdr_p10_db": round(float(np.percentile(zd, 10)), 2), "rhohv_mediana": round(float(np.median(rh)), 3),
            "rhohv_p10": round(float(np.percentile(rh, 10)), 3), "fracao_assinatura_granizo": round(frac, 2),
            "granizo_indicado": bool(frac >= 0.2),
            "testes": {"assinatura": "ZDR <= 1 dB com ρhv < 0,95 em >= 20% dos gates do núcleo",
                       "limites": "atenuação de ZDR atrás de núcleos fortes e erro de calibração de ~0,2 dB"},
            "leitura": "granizo (ou chuva com gelo) no núcleo; não informa vento nem rotação"}


def tbss(fz, frho=None, zcore=55.0, comprimento_min_km=8.0, elev_min=1.0):
    """Espícula de três corpos: eco fraco (0–25 dBZ) prolongando o raio além de um núcleo >= zcore, com ρhv baixo.

    É sinal de granizo grande (espalhamento núcleo–solo–núcleo). Teste: o prolongamento existe no raio do núcleo e
    não nos raios a ±4° (é estreito), e ρhv < 0,8 nele quando houver ρhv.
    """
    achados = []
    for i, a in enumerate(fz):
        if a.ele < elev_min:
            continue
        rho = frho[i] if frho and i < len(frho) and frho[i].dado.shape == a.dado.shape else None
        dr = float(np.median(np.diff(a.r)))
        nmin = int(comprimento_min_km / dr)
        D = np.nan_to_num(a.dado, nan=-99)
        for j in np.nonzero(D.max(axis=1) >= zcore)[0]:
            g = int(np.nonzero(D[j] >= zcore)[0].max())
            cauda = D[j, g + 1:g + 1 + nmin * 2]
            fraco = (cauda >= 0) & (cauda <= 25)
            corrida = int(np.argmin(np.r_[fraco, False])) if fraco.size else 0
            if corrida < nmin:
                continue
            lados = [D[(j + d) % D.shape[0], g + 1:g + 1 + corrida] for d in (-4, 4)]
            if any(np.mean((q >= 0)) > 0.6 for q in lados):
                continue
            rr = float(np.nanmedian(rho.dado[j, g + 1:g + 1 + corrida])) if rho is not None else None
            if rr is not None and rr >= 0.8:
                continue
            achados.append({"elevacao": a.ele, "azimute": round(float(a.az[j]), 1), "alcance_nucleo_km": round(float(a.r[g]), 1),
                            "comprimento_km": round(corrida * dr, 1), "rhohv_mediana": None if rr is None else round(rr, 2)})
    return {"candidatos": len(achados), "exemplos": achados[:5],
            "testes": {"criterio": f"eco 0–25 dBZ por >= {comprimento_min_km:.0f} km além de núcleo >= {zcore:.0f} dBZ, ausente a ±4°, ρhv < 0,8",
                       "ausencia": "ausência de TBSS só é evidência quando há núcleo >= 60 dBZ bem amostrado"},
            "leitura": "TBSS indica granizo grande; não indica tornado"}
