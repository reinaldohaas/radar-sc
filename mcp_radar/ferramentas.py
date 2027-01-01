"""Funções das ferramentas do servidor MCP. Cada uma devolve só valores medidos e os testes que cada valor passou.

Os dados vêm do arquivo TOML do evento ([radar] pasta, [granizo] h0_km/h20_km, [area]). Os volumes de radar
pertencem à SDC/SC: são lidos da pasta local e nunca copiados, enviados ou gravados fora dela.
"""
from __future__ import annotations

import math
import warnings
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np

from .evento import latlon_para_xy, ler_evento, xy_para_latlon
from .radar import granizo as G
from .radar import linear as LIN
from .radar import modo as M
from .radar import polarimetria as POL
from .radar.leitor import listar_volumes, volume
from .radar.movimento import MUNICIPIOS_PADRAO, combinar, deslocamento
from .radar import rastro as RAS
from .radar.velocidade import DV_MAX, FRACAO_MAX_RETIRADA, FUNDO_FRENTE, VMAX_FISICO, campos_volume, perfil_area
from . import matriz as MAT

warnings.simplefilter("ignore", RuntimeWarning)
NIVEIS = np.arange(1.0, 17.0, 0.5)
TOLERANCIA_MIN = 4.0


# ------------------------------------------------------------------ utilidades
def _limpo(o):
    """Converte numpy e datetime em tipos de JSON; NaN vira None."""
    if isinstance(o, dict):
        return {str(k): _limpo(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_limpo(v) for v in o]
    if isinstance(o, np.ndarray):
        return _limpo(o.tolist())
    if isinstance(o, np.generic):
        o = o.item()
    if isinstance(o, float):
        return None if not math.isfinite(o) else round(o, 4)
    if isinstance(o, datetime):
        return o.isoformat()
    if isinstance(o, Path):
        return str(o)
    return o


@lru_cache(maxsize=8)
def _evento(caminho: str):
    return ler_evento(caminho)


def _indice(caminho: str):
    """Volumes da pasta; relê quando a pasta muda, para que um volume novo apareça em tempo quase real."""
    ev = _evento(caminho)
    pasta = ev.caminho(ev.secao("radar")["pasta"])
    return _indice_em(str(pasta), pasta.stat().st_mtime_ns)


@lru_cache(maxsize=8)
def _indice_em(pasta: str, _mudanca: int):
    return listar_volumes(pasta)


def _hora(ev, texto: str) -> datetime:
    texto = texto.strip().replace("Z", "")
    if len(texto) <= 5:                                   # "13:24": usa a data do evento
        d = ev.janela_utc()[0]
        h, m = map(int, texto.split(":"))
        return d.replace(hour=h, minute=m, second=0)
    return datetime.fromisoformat(texto).replace(tzinfo=None)


def _volume_mais_proximo(caminho: str, hora: str, deslocar=0):
    ev = _evento(caminho)
    idx = _indice(caminho)
    if not idx:
        raise FileNotFoundError("nenhum volume na pasta do radar do evento")
    tempos = sorted(idx)
    t = _hora(ev, hora)
    i = int(np.argmin([abs((q - t).total_seconds()) for q in tempos])) + deslocar
    if not 0 <= i < len(tempos):
        return None, None
    if deslocar == 0 and abs((tempos[i] - t).total_seconds()) > TOLERANCIA_MIN * 60:
        raise FileNotFoundError(f"sem volume a menos de {TOLERANCIA_MIN:.0f} min de {t:%Y-%m-%d %H:%M} UTC")
    return tempos[i], idx[tempos[i]]


def _ponto(caminho, x_km, y_km, lat, lon, raio_km):
    ev = _evento(caminho)
    if lat is not None and lon is not None:
        x, y = latlon_para_xy(lat, lon, ev.radar["lat"], ev.radar["lon"])
        fonte = "lat/lon informados"
    elif x_km is not None and y_km is not None:
        x, y, fonte = x_km, y_km, "x/y informados"
    else:
        x, y, r = ev.area()
        return x, y, raio_km or r, "área do arquivo do evento"
    return float(x), float(y), float(raio_km or 10.0), fonte


def _refletividade(caminho: str, t: datetime, alcance: float):
    return _refletividade_de(caminho, t, alcance, tuple(sorted(_indice(caminho)[t].items())))


@lru_cache(maxsize=48)
def _refletividade_de(caminho: str, t: datetime, alcance: float, arquivos: tuple):
    ev = _evento(caminho)
    vol = volume(dict(arquivos), ("dBZ", "V", "RhoHV", "ZDR", "dBuZ"))
    fz = vol["fatias"]["dBZ"]
    gx, gy = G.grade(alcance, 1.0)
    C, amostrado = G.cappi(fz, NIVEIS, gx, gy)
    zmax = np.nanmax(np.where(amostrado, C, np.nan), axis=0)
    alt0 = (vol["alt_m"] if np.isfinite(vol["alt_m"]) else ev.radar["alt_m"]) / 1000.0
    return vol, gx, gy, C, amostrado, zmax, alt0


def _campos(caminho: str, t: datetime, nelev: int, alcance: float):
    return _campos_de(caminho, t, nelev, alcance, tuple(sorted(_indice(caminho)[t].items())))


@lru_cache(maxsize=6)
def _campos_de(caminho: str, t: datetime, nelev: int, alcance: float, _arquivos: tuple):
    vol = _refletividade(caminho, t, alcance)[0]
    return campos_volume(vol["fatias"]["V"], vol["fatias"]["dBZ"], nelev=nelev, rmax=alcance)


def _movimento(caminho, t, alcance, cx=None, cy=None, n_pares=3):
    """Movimento do eco (m/s): mediana da correlação do Zmax em até n_pares pares de volumes consecutivos até t.

    Devolve ((u, v, corr, qc), t0), com t0 o volume imediatamente anterior; (None, t0) se nenhum par passar nos testes.
    """
    if cx is None or cy is None:
        cx, cy, _ = _evento(caminho).area()
    tempos = sorted(_indice(caminho))
    if t not in tempos:
        return None, None
    k = tempos.index(t)
    t0 = tempos[k - 1] if k >= 1 and (t - tempos[k - 1]).total_seconds() <= 13 * 60 else None
    if t0 is None:
        return None, None
    pares = []
    for d in range(n_pares):
        if k - d - 1 < 0:
            break
        tb, ta = tempos[k - d], tempos[k - d - 1]
        dt = (tb - ta).total_seconds() / 60
        if dt > 13:
            break
        _, gx, gy, _, _, zb, _ = _refletividade(caminho, tb, alcance)
        za = _refletividade(caminho, ta, alcance)[5]
        pares.append(deslocamento(np.nan_to_num(za), np.nan_to_num(zb), gx, gy, dt, cx, cy))
    return combinar(pares), t0


def _mov_json(mov, t0=None):
    if mov is None:
        return None
    d = {"u": mov[0], "v": mov[1], "velocidade": math.hypot(mov[0], mov[1]),
         "para_onde_graus": (math.degrees(math.atan2(mov[0], mov[1])) + 360) % 360, "corr": mov[2], "qc": mov[3]}
    if t0 is not None:
        d["volume_anterior"] = t0
    if not mov[3]["estavel"]:
        d["aviso"] = "movimento instável entre pares de volumes: sentido dianteiro, arco e jato traseiro são incertos"
    return d


def _cabecalho(caminho, t, x, y, raio, fonte):
    ev = _evento(caminho)
    la, lo = xy_para_latlon(x, y, ev.radar["lat"], ev.radar["lon"])
    return {"evento": ev.nome, "volume_utc": t.isoformat(), "hora_local": ev.local(t).isoformat(),
            "area": {"x_km": round(x, 1), "y_km": round(y, 1), "lat": round(la, 4), "lon": round(lo, 4), "raio_km": raio,
                     "origem": fonte, "distancia_ao_radar_km": round(math.hypot(x, y), 1)}}


# ------------------------------------------------------------------ ferramentas
def volumes_disponiveis(evento: str) -> dict:
    ev = _evento(evento)
    tempos = sorted(_indice(evento))
    variaveis = sorted({v for q in _indice(evento).values() for v in q})
    return _limpo({"evento": ev.nome, "n_volumes": len(tempos), "primeiro_utc": tempos[0] if tempos else None,
                   "ultimo_utc": tempos[-1] if tempos else None, "horas_utc": [f"{q:%H:%M}" for q in tempos],
                   "variaveis": variaveis, "fuso_horas": ev.fuso_h,
                   "aviso": "volumes da SDC/SC: uso local, não redistribuir"})


def refletividade_e_topos(evento: str, hora_utc: str, x_km=None, y_km=None, lat=None, lon=None, raio_km=None,
                          alcance_km=100.0) -> dict:
    t, _ = _volume_mais_proximo(evento, hora_utc)
    x, y, raio, fonte = _ponto(evento, x_km, y_km, lat, lon, raio_km)
    vol, gx, gy, C, amostrado, zmax, alt0 = _refletividade(evento, t, alcance_km)
    k = np.hypot(gx - x, gy - y) <= raio
    out = _cabecalho(evento, t, x, y, raio, fonte)
    if not np.isfinite(zmax[k]).any():
        out["zmax_dbz"] = None
        out["leitura"] = "sem eco na área"
        return _limpo(out)
    i = np.unravel_index(np.nanargmax(np.where(k, zmax, np.nan)), zmax.shape)
    topos = {f"{lim}_dbz_km_msl": float(G.topo_eco(C, NIVEIS, lim)[i] + alt0) for lim in (18, 30, 50)}
    ele_max = max(f.ele for f in vol["fatias"]["dBZ"])
    r = float(np.hypot(gx[i], gy[i]))
    from .evento import altura_feixe_km
    teto = float(altura_feixe_km(r, ele_max)) + alt0
    out.update({"zmax_dbz": float(zmax[i]), "posicao_zmax_km": [float(gx[i]), float(gy[i])], "topos": topos,
                "teto_do_volume_km_msl": round(teto, 1),
                "testes": {"cone_de_silencio": f"a {r:.0f} km do radar a elevação mais alta ({ele_max}°) chega a {teto:.1f} km; "
                                               "topos acima disso não são medidos" + (" — TOPO SUBESTIMADO" if any(
                                                   v >= teto - 0.5 for v in topos.values() if np.isfinite(v)) else ""),
                           "grade": "CAPPI de 1 a 16,5 km a cada 0,5 km, 1 km na horizontal"},
                "leitura": "Zmax e topos medem a intensidade da corrente ascendente, não o tipo de vento"})
    return _limpo(out)


def cisalhamento_azimutal(evento: str, hora_utc: str, x_km=None, y_km=None, lat=None, lon=None, raio_km=None,
                          meia_janela_km=1.0, elevacoes=14, alcance_km=100.0) -> dict:
    """Maior cisalhamento ciclônico na área por elevação, com e sem os gates das emendas da dobra; camadas 0–2 e 3–6 km."""
    t, _ = _volume_mais_proximo(evento, hora_utc)
    x, y, raio, fonte = _ponto(evento, x_km, y_km, lat, lon, raio_km)
    campos = _campos(evento, t, int(elevacoes), alcance_km)
    com = perfil_area(campos, x, y, raio, meia_janela_km)
    sem = perfil_area(campos, x, y, raio, meia_janela_km, sem_emendas=True)
    limiar = 2 * FUNDO_FRENTE
    por_elev = []
    for c, (e, h, v, xx, yy), (_, h2, v2, _, _) in zip(campos, com, sem):
        cai = bool(np.isfinite(v) and v >= limiar and not (np.isfinite(v2) and v2 >= 0.75 * limiar))
        # Se o teste retira a maior parte dos gates junto do máximo, apaga também um sinal real: não decide nada.
        perto = np.hypot(c["x"] - xx, c["y"] - yy) < 1.0 if np.isfinite(xx) else np.zeros_like(c["x"], bool)
        retirada = float(c["emendas"][perto].mean()) if perto.any() else np.nan
        inconclusivo = bool(cai and retirada > FRACAO_MAX_RETIRADA)
        artefato = bool(cai and not inconclusivo)
        por_elev.append({"elevacao": e, "altura_km": h, "cisalhamento_s": v, "sem_emendas_s": v2, "posicao_km": [xx, yy],
                         "acima_do_limiar": bool(np.isfinite(v) and v >= limiar),
                         "sobrevive_ao_teste_da_emenda": bool(np.isfinite(v2) and v2 >= 0.75 * limiar),
                         "artefato_da_dobra": artefato, "teste_da_emenda_inconclusivo": inconclusivo,
                         "fracao_retirada_junto_do_maximo": retirada})

    def camada(a, b):
        q = [p for p in por_elev if p["altura_km"] is not None and np.isfinite(p["altura_km"] or np.nan) and a <= p["altura_km"] < b]
        if not q:
            return {"amostrada": False, "motivo": f"nenhuma elevação amostra {a}–{b} km nesta distância"}
        mx = max(q, key=lambda p: np.nan_to_num(p["cisalhamento_s"], nan=-1))
        ms = max(q, key=lambda p: np.nan_to_num(p["sem_emendas_s"], nan=-1))
        return {"amostrada": True, "max_s": mx["cisalhamento_s"], "max_sem_emendas_s": ms["sem_emendas_s"],
                "elevacoes": [p["elevacao"] for p in q], "acima_do_limiar_apos_teste": bool(np.nan_to_num(ms["sem_emendas_s"]) >= limiar)}

    vn = campos[0]["vn"] if campos else None
    out = _cabecalho(evento, t, x, y, raio, fonte)
    out.update({"meia_janela_km": meia_janela_km, "limiar_s": limiar, "fundo_frente_de_rajada_s": FUNDO_FRENTE,
                "nyquist_m_s": vn, "camada_0_2_km": camada(0, 2), "camada_3_6_km": camada(3, 6), "por_elevacao": por_elev,
                "testes": {"emenda": "valor recalculado sem os gates onde a velocidade salta mais que a Nyquist entre radiais "
                                     "vizinhos (dilatados 4 gates); se cai abaixo de 0,75 × limiar, é artefato da dobra, salvo se "
                                     f"mais de {FRACAO_MAX_RETIRADA:.0%} dos gates a até 1 km do máximo foram retirados: aí é INCONCLUSIVO "
                                     "(não prova rotação nem a ausência dela); veja os volumes e as elevações vizinhas",
                           "fisico": f"gates com |V| > {VMAX_FISICO:.0f} m/s e pares com |ΔV| > {DV_MAX:.0f} m/s descartados "
                                     "antes de derivar (restos de dobra mal corrigida, não vento)",
                           "alturas": "acima do radar (feixe 4/3); o radar está a ~0,8 km de altitude",
                           "limiar": f"{limiar*1e3:.0f}e-3 s-1 = 2 × o fundo típico de uma frente de rajada; "
                                     f"com meia janela de {meia_janela_km} km equivale a ΔV de {limiar*2000*meia_janela_km:.0f} m/s"},
                "leitura": "cisalhamento acima do limiar em uma elevação e um volume não demonstra vórtice"})
    return _limpo(out)


def colunas_de_giro(evento: str, hora_utc: str, x_km=None, y_km=None, lat=None, lon=None, raio_km=None,
                    elevacoes=14, alcance_km=100.0) -> dict:
    """Candidatos a meso/mesovórtice: objetos de cisalhamento por elevação, colunas e persistência no volume anterior."""
    t, _ = _volume_mais_proximo(evento, hora_utc)
    x, y, raio, fonte = _ponto(evento, x_km, y_km, lat, lon, raio_km)
    ev = _evento(evento)
    ele_max = max(f.ele for f in _refletividade(evento, t, alcance_km)[0]["fatias"]["dBZ"])
    alt0 = _refletividade(evento, t, alcance_km)[6]

    def cols_de(tt):
        gs = [M.giros_elevacao(c) for c in _campos(evento, tt, int(elevacoes), alcance_km)]
        cs, desc = M.colunas(gs, ele_max=ele_max, alt_radar_km=alt0)
        return gs, cs, desc

    giros, cols, desc = cols_de(t)
    mov, t0 = _movimento(evento, t, alcance_km, x, y)
    anteriores = cols_de(t0)[1] if t0 is not None else None
    cols = M.persistencia(cols, anteriores, (t - t0).total_seconds() / 60 if t0 else 6.0, mov)
    perto = [c for c in cols if math.hypot(c["x"] - x, c["y"] - y) <= raio]
    for c in perto:
        c["leitura"] = M.leitura_giro(c)
    candidatos = [g for gs in giros for g in gs if math.hypot(g["x"] - x, g["y"] - y) <= raio]
    out = _cabecalho(evento, t, x, y, raio, fonte)
    out.update({"volume_anterior_utc": t0, "movimento_eco_m_s": _mov_json(mov),
                "colunas": perto, "candidatos_por_elevacao": candidatos,
                "descartados_pela_emenda": sum(1 for g in candidatos if g["emenda"]),
                "inconclusivos_pela_emenda": sum(1 for g in candidatos if g["emenda_inconclusiva"]),
                "testes": {"limiar": f"{M.LIMIAR_GIRO*1e3:.0f}e-3 s-1, Z >= {M.ZMIN_GIRO:.0f} dBZ, até {M.HMAX_GIRO} km acima do radar, "
                                     f"{M.RMIN:.0f}–{M.RMAX:.0f} km do radar",
                           "emenda": "candidato descartado se o cisalhamento sem os gates da emenda cai abaixo de 0,75 × limiar; "
                                     f"se mais de {FRACAO_MAX_RETIRADA:.0%} dos gates a até 1 km do máximo foram retirados, é INCONCLUSIVO: "
                                     "não forma coluna, e a falta de coluna ali não é evidência contra rotação",
                           "fisico": f"gates com |V| > {VMAX_FISICO:.0f} m/s e pares com |ΔV| > {DV_MAX:.0f} m/s descartados antes de derivar",
                           "coluna": "candidatos em elevações vizinhas a até 2 km entre si",
                           "persistencia": "coluna (>= 2 elevações) a até 6 km da posição prevista no volume anterior",
                           "alongamento": "objeto com razão de eixos > 2 e eixo a < 30° do feixe: pode ser cisalhamento linear",
                           "cone_de_silencio": "teto_radar_km = altura do feixe mais alto sobre a coluna"},
                "leitura": "só uma coluna persistente em >= 2 volumes é evidência de rotação; um volume não é persistência"})
    return _limpo(out)


def bwer(evento: str, hora_utc: str, x_km=None, y_km=None, lat=None, lon=None, raio_km=None, alcance_km=100.0) -> dict:
    t, _ = _volume_mais_proximo(evento, hora_utc)
    x, y, raio, fonte = _ponto(evento, x_km, y_km, lat, lon, raio_km)
    vol, gx, gy, C, amostrado, zmax, alt0 = _refletividade(evento, t, alcance_km)
    f = vol["fatias"]
    todas = M.bwers(C, amostrado, NIVEIS, gx, gy, f.get("V"), f.get("dBuZ"), f.get("dBZ"))
    perto = [b for b in todas if math.hypot(b["x"] - x, b["y"] - y) <= raio]
    validas = [b for b in perto if not b["suspeita"]]
    out = _cabecalho(evento, t, x, y, raio, fonte)
    out.update({"cavidades": perto, "bwer_validas": len(validas), "suspeitas_de_filtro": len(perto) - len(validas),
                "dbuz_disponivel": "dBuZ" in f,
                "testes": {"forma": "Z < 30 dBZ, 1–100 km², 2–6 km, anel >= 40 dBZ em >= 90%, coberta por >= 45 dBZ",
                           "filtro": "suspeita se > 50% dos gates têm |V| < 2 m/s (o filtro de terreno apaga eco de V ~ 0)"
                                     + (" ou se a refletividade sem filtro (dBuZ) preenche a cavidade" if "dBuZ" in f
                                        else "; sem dBuZ neste volume, o teste do filtro é só pela velocidade"),
                           "ausencia": "ausência de BWER é evidência contra supercélula só onde 2–6 km são amostrados"},
                "leitura": "BWER válida indica corrente ascendente forte e organizada (supercélula); não indica tornado sozinha"})
    return _limpo(out)


def granizo(evento: str, hora_utc: str, x_km=None, y_km=None, lat=None, lon=None, raio_km=None, alcance_km=100.0) -> dict:
    t, _ = _volume_mais_proximo(evento, hora_utc)
    x, y, raio, fonte = _ponto(evento, x_km, y_km, lat, lon, raio_km)
    ev = _evento(evento)
    vol, gx, gy, C, amostrado, zmax, alt0 = _refletividade(evento, t, alcance_km)
    f = vol["fatias"]
    gr = ev.secao("granizo")
    h0, h20 = float(gr.get("h0_km", 4.9)), float(gr.get("h20_km", 7.4))
    ms = G.mesh(C, NIVEIS, alt0, h0, h20)
    rmin = G.alcance_minimo_mesh(max(q.ele for q in f["dBZ"]), alt0, h20)
    R = np.hypot(gx, gy)
    k = np.hypot(gx - x, gy - y) <= raio
    valido = k & (R >= rmin)
    out = _cabecalho(evento, t, x, y, raio, fonte)
    out.update({"mesh_max_mm": float(np.nanmax(np.where(valido, ms, np.nan))) if valido.any() else None,
                "mesh_alcance_minimo_km": round(rmin, 1),
                "fracao_da_area_com_mesh_valido": round(float(valido.sum() / max(k.sum(), 1)), 2),
                "dualpol": POL.nucleo_dualpol(f["dBZ"], f.get("ZDR"), f.get("RhoHV"), x, y, raio),
                "tbss": POL.tbss(f["dBZ"], f.get("RhoHV")),
                "testes": {"mesh": f"Witt et al. (1998), h0 = {h0} km e h20 = {h20} km; inválido a menos de {rmin:.0f} km do radar, "
                                   "onde a elevação mais alta não alcança h20 (cone de silêncio)",
                           "ausencia": "MESH inválido não é 'sem granizo': é ausência de medida"},
                "leitura": "granizo grande é marca de supercélula ou de corrente ascendente intensa; não distingue o tipo de vento"})
    return _limpo(out)


def estruturas_lineares(evento: str, hora_utc: str, x_km=None, y_km=None, lat=None, lon=None, raio_km=None,
                        alcance_km=100.0) -> dict:
    t, _ = _volume_mais_proximo(evento, hora_utc)
    x, y, raio, fonte = _ponto(evento, x_km, y_km, lat, lon, raio_km)
    vol, gx, gy, C, amostrado, zmax, alt0 = _refletividade(evento, t, alcance_km)
    mov, t0 = _movimento(evento, t, alcance_km, x, y)
    a = LIN.arco(zmax, gx, gy, mov, perto=(x, y))
    campos = _campos(evento, t, 14, alcance_km)
    frente = a.get("ponta_do_arco_km") or [x, y]
    j = LIN.jato_traseiro(campos, mov, frente)
    fr = LIN.frente_rajada(campos[0], mov)
    fr["linhas"] = [l for l in fr["linhas"] if math.hypot(l["centro_km"][0] - x, l["centro_km"][1] - y) <= max(raio, 30)]
    out = _cabecalho(evento, t, x, y, raio, fonte)
    out.update({"movimento_eco_m_s": _mov_json(mov, t0),
                "arco": a, "jato_traseiro": j, "frente_de_rajada": fr})
    return _limpo(out)


def topo_nuvem_goes(evento: str, hora_utc: str, lat=None, lon=None, raio_km=30.0) -> dict:
    from . import goes
    ev = _evento(evento)
    if lat is None or lon is None:
        x, y, _ = ev.area()
        lat, lon = xy_para_latlon(x, y, ev.radar["lat"], ev.radar["lon"])
    r = goes.topo_nuvem(_hora(ev, hora_utc), lat, lon, raio_km, ev.saida / "cache_goes")
    r["fonte"] = "GOES-19 ABI L2 CMIPF canal 13, bucket público noaa-goes19 (AWS)"
    return _limpo(r)


def raios_glm(evento: str, inicio_utc: str, fim_utc: str, lat=None, lon=None, raio_km=30.0) -> dict:
    from . import goes
    ev = _evento(evento)
    if lat is None or lon is None:
        x, y, _ = ev.area()
        lat, lon = xy_para_latlon(x, y, ev.radar["lat"], ev.radar["lon"])
    r = goes.raios(_hora(ev, inicio_utc), _hora(ev, fim_utc), lat, lon, raio_km, ev.saida / "cache_goes")
    r["fonte"] = "GOES-19 GLM L2 LCFA, bucket público noaa-goes19 (AWS)"
    return _limpo(r)


def _pontos_alvo(ev, lat, lon, nome, alcance):
    """Ponto pedido, ou os [locais] do TOML mais as sedes de municípios a até o alcance do radar."""
    r0 = ev.radar
    if lat is not None and lon is not None:
        return {nome or "ponto": latlon_para_xy(lat, lon, r0["lat"], r0["lon"])}
    pts = dict(ev.locais_xy())
    for n, (la, lo) in MUNICIPIOS_PADRAO.items():
        x, y = latlon_para_xy(la, lo, r0["lat"], r0["lon"])
        if math.hypot(x, y) <= alcance:
            pts.setdefault(n, (x, y))
    return pts


def _de_onde(u, v):
    rumo = (math.degrees(math.atan2(-u, -v)) + 360) % 360
    nomes = ["norte", "nordeste", "leste", "sudeste", "sul", "sudoeste", "oeste", "noroeste"]
    return nomes[int((rumo + 22.5) // 45) % 8]


def chegada_prevista(evento: str, hora_utc: str, lat=None, lon=None, nome=None, limiares_dbz=(40.0, 50.0),
                     horizonte_min=60, alcance_km=100.0) -> dict:
    """Minutos até a chuva forte (>= 40 dBZ) e o núcleo (>= 50 dBZ) chegarem a um ponto ou aos locais conhecidos."""
    ev = _evento(evento)
    t, _ = _volume_mais_proximo(evento, hora_utc)
    pts = _pontos_alvo(ev, lat, lon, nome, alcance_km)
    if len(pts) == 1:
        cx, cy = next(iter(pts.values()))
    else:
        cx, cy, _ = ev.area()
    mov, _t0 = _movimento(evento, t, alcance_km, cx, cy)
    if mov is None:
        raise ValueError("sem movimento do eco confiável neste volume: a chegada não pode ser extrapolada")
    _, gx, gy, _, _, zmax, _ = _refletividade(evento, t, alcance_km)
    vetores = [(mov[0], mov[1])] + [tuple(q) for q in mov[3]["vetores_por_par_m_s"]]
    res = {}
    for lim in limiares_dbz:
        ch = RAS.chegada(zmax, gx, gy, vetores, pts, lim, int(horizonte_min))
        for n, c in ch.items():
            m0, outros = c["minutos"][0], [q for q in c["minutos"][1:] if q is not None]
            item = {"ja_sobre_o_local": c["ja_sobre"], "distancia_atual_km": c["distancia_km"]}
            if c["ja_sobre"]:
                item["leitura"] = "já está sobre o local neste volume"
            elif m0 is None:
                item["leitura"] = f"não chega em {horizonte_min} min mantido o movimento atual"
            else:
                tc = t + timedelta(minutes=m0)
                item.update({"minutos": m0, "faixa_minutos": [min(outros + [m0]), max(outros + [m0])],
                             "hora_utc": f"{tc:%H:%M}", "hora_local": f"{ev.local(tc):%H:%M}"})
            res.setdefault(n, {})[f"{lim:.0f}_dbz"] = item
    chegam = {n: r for n, r in res.items() if any(("minutos" in q) or q["ja_sobre_o_local"] for q in r.values())}
    la, lo = xy_para_latlon(cx, cy, ev.radar["lat"], ev.radar["lon"])
    out = {"evento": ev.nome, "volume_utc": t.isoformat(), "hora_local": ev.local(t).isoformat(),
           "movimento_eco_m_s": _mov_json(mov), "vem_de": _de_onde(mov[0], mov[1]),
           "locais": chegam if len(pts) > 1 else res,
           "locais_fora_do_horizonte": sorted(set(res) - set(chegam)) if len(pts) > 1 else [],
           "testes": {"metodo": "a área de Zmax acima do limiar é deslocada com o movimento do eco, minuto a minuto, até "
                                "cobrir o ponto (folga de 1 km); a faixa usa os vetores de cada par de volumes",
                      "limites": "extrapolação linear: não prevê crescimento, enfraquecimento nem novas células; "
                                 "confiável por 30 a 60 min se o movimento estiver estável",
                      "vento": "a frente de rajada costuma chegar alguns km antes do núcleo de 50 dBZ: o vento forte "
                               "pode começar minutos antes do horário do núcleo"},
           "leitura": "horários previstos para o operador; conferir a cada novo volume (6 min)"}
    if not mov[3]["estavel"]:
        out["aviso"] = "movimento instável entre pares de volumes: horários incertos"
    return _limpo(out)


def rastro_area_atingida(evento: str, inicio_utc: str, fim_utc: str, limiar_dbz=55.0, vento_m_s=35.0,
                         alcance_km=100.0, alcance_vento_km=60.0) -> dict:
    """Rastro do núcleo (Zmax acumulado) e do vento radial forte no feixe mais baixo, com mapa, GeoJSON e KML."""
    ev = _evento(evento)
    t0, t1 = _hora(ev, inicio_utc), _hora(ev, fim_utc)
    tempos = [q for q in sorted(_indice(evento)) if t0 - timedelta(minutes=3) <= q <= t1 + timedelta(minutes=3)]
    if len(tempos) < 2:
        raise ValueError("menos de dois volumes no intervalo pedido")
    cx, cy, _ = ev.area()
    Z, Vr, gx, gy, h_vento = [], [], None, None, None
    for t in tempos:
        vol, gx, gy, _, _, zmax, _ = _refletividade(evento, t, alcance_km)
        Z.append(zmax)
        c = campos_volume(vol["fatias"]["V"], vol["fatias"]["dBZ"], nelev=1, rmax=alcance_vento_km)[0]
        U = np.where(np.abs(c["U"]) <= VMAX_FISICO, np.abs(c["U"]), np.nan)
        if c["Z"] is not None:
            U = np.where(np.nan_to_num(c["Z"], nan=-99) >= 20, U, np.nan)
        Vr.append(RAS.grade_polar_max(c["x"], c["y"], U, gx, gy))
        h_vento = (c["ele"], float(np.nanmax(c["h"])))
    pares = [deslocamento(np.nan_to_num(Z[k]), np.nan_to_num(Z[k + 1]), gx, gy,
                          (tempos[k + 1] - tempos[k]).total_seconds() / 60, cx, cy) for k in range(len(Z) - 1)]
    movs = []
    for k in range(len(pares)):
        viz = combinar(pares[max(0, k - 1):k + 2])
        movs.append(None if viz is None else (viz[0], viz[1]))
    zac, quando = RAS.acumular(Z, tempos, movs, gx, gy)
    vac, quando_v = RAS.acumular(Vr, tempos, movs, gx, gy)
    mz = np.nan_to_num(zac, nan=-99) >= limiar_dbz
    mv = np.nan_to_num(vac, nan=-99) >= vento_m_s
    r0 = ev.radar

    def passagem(x, y):
        passo = float(gx[0, 1] - gx[0, 0])
        i, j = int(round((y - gy[0, 0]) / passo)), int(round((x - gx[0, 0]) / passo))
        if not (0 <= i < gx.shape[0] and 0 <= j < gx.shape[1]):
            return None
        d = {"zmax_dbz": float(zac[i, j]), "vento_radial_max_m_s": float(vac[i, j])}
        if np.isfinite(quando[i, j]):
            d["hora_local_do_zmax"] = f"{ev.local(tempos[0] + timedelta(minutes=float(quando[i, j]))):%H:%M}"
        if np.isfinite(quando_v[i, j]) and np.isfinite(vac[i, j]):
            d["hora_local_do_vento_max"] = f"{ev.local(tempos[0] + timedelta(minutes=float(quando_v[i, j]))):%H:%M}"
        return d

    pts = _pontos_alvo(ev, None, None, None, alcance_km)
    atingidos = {}
    for n, (x, y) in pts.items():
        d = passagem(x, y)
        if d and (d["zmax_dbz"] or -99) >= limiar_dbz or d and (d["vento_radial_max_m_s"] or 0) >= vento_m_s:
            atingidos[n] = d
    verif = None
    lin = ev.secao("faixa").get("linha")
    if True:
        if lin:
            (la1, lo1), (la2, lo2) = lin[0], lin[-1]
            xs = np.linspace(*[latlon_para_xy(la1, lo1, r0["lat"], r0["lon"])[0], latlon_para_xy(la2, lo2, r0["lat"], r0["lon"])[0]], 40)
            ys = np.linspace(*[latlon_para_xy(la1, lo1, r0["lat"], r0["lon"])[1], latlon_para_xy(la2, lo2, r0["lat"], r0["lon"])[1]], 40)
            pp = [passagem(a, b) for a, b in zip(xs, ys)]
            pp = [q for q in pp if q]
            verif = {"fracao_da_faixa_de_dano_no_rastro_do_nucleo": round(sum(q["zmax_dbz"] >= limiar_dbz for q in pp if q["zmax_dbz"] is not None) / max(len(pp), 1), 2),
                     "fracao_no_rastro_do_vento": round(sum((q["vento_radial_max_m_s"] or 0) >= vento_m_s for q in pp) / max(len(pp), 1), 2),
                     "vento_radial_max_na_faixa_m_s": max((q["vento_radial_max_m_s"] or 0) for q in pp) if pp else None}
    # arquivos
    nome = f"rastro_{t0:%Y%m%d_%H%M}_{t1:%H%M}"
    ev.saida.mkdir(parents=True, exist_ok=True)
    polz = RAS.contornos_latlon(zac, gx, gy, limiar_dbz, xy_para_latlon, r0["lat"], r0["lon"])
    polv = RAS.contornos_latlon(vac, gx, gy, vento_m_s, xy_para_latlon, r0["lat"], r0["lon"])
    import json
    feats = [{"type": "Feature", "properties": {"tipo": f"nucleo >= {limiar_dbz:.0f} dBZ"}, "geometry": {"type": "Polygon", "coordinates": [p]}} for p in polz]
    feats += [{"type": "Feature", "properties": {"tipo": f"vento radial >= {vento_m_s:.0f} m/s"}, "geometry": {"type": "Polygon", "coordinates": [p]}} for p in polv]
    for n, d in atingidos.items():
        la, lo = xy_para_latlon(*pts[n], r0["lat"], r0["lon"])
        feats.append({"type": "Feature", "properties": {"local": n, **{k: v for k, v in d.items()}},
                      "geometry": {"type": "Point", "coordinates": [round(lo, 5), round(la, 5)]}})
    arq_geo = ev.saida / f"{nome}.geojson"
    arq_geo.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False), encoding="utf-8")
    arq_kml = ev.saida / f"{nome}.kml"
    arq_kml.write_text(_kml(polz, polv, atingidos, pts, r0, limiar_dbz, vento_m_s, ev.nome), encoding="utf-8")
    arq_png = ev.saida / f"{nome}.png"
    _mapa_rastro(arq_png, gx, gy, zac, vac, limiar_dbz, vento_m_s, pts, atingidos, ev, tempos, cx, cy, lin)
    out = {"evento": ev.nome, "inicio_utc": tempos[0].isoformat(), "fim_utc": tempos[-1].isoformat(),
           "volumes": len(tempos), "hora_local": [f"{ev.local(tempos[0]):%H:%M}", f"{ev.local(tempos[-1]):%H:%M}"],
           "nucleo": {"limiar_dbz": limiar_dbz, "area_total_km2": int(mz.sum()),
                      "mancha_na_area": RAS.forma(RAS.mancha_perto(mz, gx, gy, cx, cy), gx, gy)},
           "vento_radial": {"limiar_m_s": vento_m_s, "elevacao": h_vento[0], "altura_max_do_feixe_km": round(h_vento[1], 1),
                            "alcance_km": alcance_vento_km, "area_total_km2": int(mv.sum()),
                            "mancha_na_area": RAS.forma(RAS.mancha_perto(mv, gx, gy, cx, cy), gx, gy),
                            "maximo_na_area_m_s": float(np.nanmax(np.where(np.hypot(gx - cx, gy - cy) <= ev.area()[2], vac, np.nan)))},
           "locais_atingidos": atingidos, "verificacao_com_a_faixa_de_dano": verif,
           "arquivos": {"mapa_png": arq_png, "geojson": arq_geo, "kml": arq_kml},
           "movimento_por_intervalo_m_s": [None if m is None else [round(m[0], 1), round(m[1], 1)] for m in movs],
           "testes": {"interpolacao": "entre volumes, o campo é deslocado minuto a minuto com o movimento do eco (mediana do "
                                      "intervalo e dos vizinhos) e o máximo é acumulado",
                      "nucleo": f"Zmax (máximo da coluna) >= {limiar_dbz:.0f} dBZ: onde passou o núcleo da tempestade",
                      "vento": f"|velocidade radial| desdobrada na elevação mais baixa ({h_vento[0]}°), até {alcance_vento_km:.0f} km, "
                               f"com Z >= 20 dBZ e |V| <= {VMAX_FISICO:.0f} m/s; mede só a componente ao longo do feixe, "
                               "por isso subestima o vento real onde o vento cruza o feixe e realça onde o vento é paralelo "
                               "ao feixe (com vento de oeste, mais forte a leste e a oeste do radar do que ao norte e ao sul)",
                      "dobra": "valores acima de 2 × Nyquist podem ser dobra mal corrigida; conferir no volume",
                      "listras": "listras na direção do movimento são efeito da interpolação entre volumes, não do vento"},
           "leitura": "o rastro indica onde procurar dano; o dano em si só se confirma em campo"}
    return _limpo(out)


def _kml(polz, polv, atingidos, pts, r0, lz, lv, titulo):
    def anel(p):
        return " ".join(f"{a},{b},0" for a, b in p)
    pl = []
    for p in polz:
        pl.append(f"<Placemark><name>núcleo ≥ {lz:.0f} dBZ</name><styleUrl>#z</styleUrl><Polygon><outerBoundaryIs><LinearRing>"
                  f"<coordinates>{anel(p)}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>")
    for p in polv:
        pl.append(f"<Placemark><name>vento radial ≥ {lv:.0f} m/s</name><styleUrl>#v</styleUrl><Polygon><outerBoundaryIs><LinearRing>"
                  f"<coordinates>{anel(p)}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>")
    for n, d in atingidos.items():
        la, lo = xy_para_latlon(*pts[n], r0["lat"], r0["lon"])
        desc = ", ".join(f"{k}: {v:.0f}" if isinstance(v, float) else f"{k}: {v}" for k, v in d.items())
        pl.append(f"<Placemark><name>{n}</name><description>{desc}</description><Point><coordinates>{lo:.5f},{la:.5f},0</coordinates></Point></Placemark>")
    return ('<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f"<name>Rastro: {titulo}</name>"
            '<Style id="z"><LineStyle><color>ff0000ff</color><width>2</width></LineStyle><PolyStyle><color>400000ff</color></PolyStyle></Style>'
            '<Style id="v"><LineStyle><color>ffff7f00</color><width>2</width></LineStyle><PolyStyle><color>40ff7f00</color></PolyStyle></Style>'
            + "".join(pl) + "</Document></kml>")


def _mapa_rastro(arq, gx, gy, zac, vac, lz, lv, pts, atingidos, ev, tempos, cx, cy, lin=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 7))
    im = ax.pcolormesh(gx, gy, np.ma.masked_invalid(vac), cmap="YlOrRd", vmin=10, vmax=50, shading="auto")
    fig.colorbar(im, ax=ax, label="vento radial máximo no feixe mais baixo (m/s)", shrink=0.8)
    ax.contour(gx, gy, np.nan_to_num(vac, nan=-99), levels=[lv], colors="darkred", linewidths=1.2)
    ax.contour(gx, gy, np.nan_to_num(zac, nan=-99), levels=[lz], colors="k", linewidths=0.8, linestyles=":")
    ax.plot([], [], "-", color="darkred", label=f"vento radial ≥ {lv:.0f} m/s")
    ax.plot([], [], "k:", label=f"núcleo ≥ {lz:.0f} dBZ")
    if lin:
        r0 = ev.radar
        xy = np.array([latlon_para_xy(a, b, r0["lat"], r0["lon"]) for a, b in lin])
        ax.plot(xy[:, 0], xy[:, 1], "b-", lw=3, alpha=0.7, label="faixa de dano registrada")
    for n, (x, y) in pts.items():
        if abs(x - cx) < 45 and abs(y - cy) < 45:
            ax.plot(x, y, "o", ms=4, color="w" if n not in atingidos else "r", mec="k")
            ax.annotate(n, (x, y), (3, 3), textcoords="offset points", fontsize=7)
    ax.plot(0, 0, "k^", ms=8)
    ax.set_xlim(cx - 45, cx + 45); ax.set_ylim(cy - 45, cy + 45); ax.set_aspect("equal")
    ax.set_xlabel("km a leste do radar"); ax.set_ylabel("km ao norte do radar")
    ax.set_title(f"Rastro {ev.local(tempos[0]):%H:%M}–{ev.local(tempos[-1]):%H:%M} (hora local), {ev.nome}")
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout(); fig.savefig(arq, dpi=120); plt.close(fig)


def matriz_hipoteses(arquivo_csv: str | None = None, aspectos: list[dict] | None = None) -> dict:
    if aspectos is None:
        if not arquivo_csv:
            raise ValueError("informe arquivo_csv ou a lista aspectos")
        aspectos = MAT.ler_csv(arquivo_csv)
    return _limpo(MAT.contar(aspectos))
