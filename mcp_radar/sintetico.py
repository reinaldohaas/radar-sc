"""Volumes Rainbow5 sintéticos, para reproduzir os exemplos e os testes sem dados institucionais.

Synthetic Rainbow5 volumes, so that examples and tests run without any institutional radar data.

Cada volume é gravado no mesmo formato lido por `radar.leitor.ler_rainbow`, com a velocidade dobrada no intervalo de
Nyquist. Os campos são idealizados (vento uniforme, vórtice de Rankine, linha em arco, núcleo): servem para conferir se
as ferramentas recuperam um valor conhecido, não para imitar uma tempestade real.
"""
from __future__ import annotations

import zlib
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from .evento import altura_feixe_km
from .radar.velocidade import dobra, vortice_rankine

LAT0, LON0, ALT0 = -27.0, -52.0, 800.0                       # radar fictício
ELEVACOES = (0.5, 0.9, 1.3, 1.8, 2.4, 3.1, 4.0, 5.1, 6.4, 8.0, 10.0, 12.5, 15.6, 19.5)
LIMITES = {"dBZ": (-31.5, 95.5), "V": None, "RhoHV": (0.0, 1.05), "ZDR": (-8.0, 12.0), "dBuZ": (-31.5, 95.5)}


def escrever_rainbow(caminho, fatias, variavel, t, vn=31.25, passo_r=0.5, lat=LAT0, lon=LON0, alt=ALT0):
    """Grava um volume de uma variável. fatias: lista de (elevação, matriz [raios, gates]) em unidades físicas."""
    vmin, vmax = LIMITES[variavel] or (-vn, vn)
    xml, blobs = [], []
    for i, (ele, dado) in enumerate(fatias):
        nr, nb = dado.shape
        az = np.round(np.arange(nr) * 65536.0 / nr).astype(">u2")
        cod = np.zeros(dado.shape, ">u2")
        ok = np.isfinite(dado)
        cod[ok] = np.round(1 + (np.clip(dado[ok], vmin, vmax) - vmin) / (vmax - vmin) * 65534).astype(int)
        ts = t + timedelta(seconds=20 * i)
        xml.append(f'<slice refid="{i}"><posangle>{ele}</posangle><rangestep>{passo_r}</rangestep>'
                   f'<dynv min="{-vn}" max="{vn}"/>'
                   f'<slicedata time="{ts:%H:%M:%S}" date="{ts:%Y-%m-%d}">'
                   f'<rayinfo refid="startangle" blobid="{2 * i}" rays="{nr}" depth="16"/>'
                   f'<rawdata blobid="{2 * i + 1}" rays="{nr}" bins="{nb}" min="{vmin}" max="{vmax}" depth="16"/>'
                   f'</slicedata></slice>')
        blobs += [az.tobytes(), cod.tobytes()]
    cab = (f'<volume version="5.0"><sensorinfo><lon>{lon}</lon><lat>{lat}</lat><alt>{alt}</alt></sensorinfo>'
           f'<scan>{"".join(xml)}</scan></volume>\n<!-- END XML -->').encode()
    corpo = b""
    for k, b in enumerate(blobs):
        z = len(b).to_bytes(4, "big") + zlib.compress(b)
        corpo += f'\n<BLOB blobid="{k}" size="{len(z)}" compression="qt">\n'.encode() + z + b"\n</BLOB>"
    Path(caminho).write_bytes(cab + corpo)


def geometria(ele, nb=160, passo_r=0.5, nr=360):
    """x, y (km) e altura acima do radar (km) dos gates de uma elevação."""
    az = np.radians(np.arange(nr) * 360.0 / nr)[:, None]
    r = (np.arange(nb) + 0.5)[None, :] * passo_r
    s = r * np.cos(np.radians(ele))
    return s * np.sin(az), s * np.cos(az), altura_feixe_km(r, ele) * np.ones((nr, 1))


def velocidade_radial(x, y, u, v):
    return (u * x + v * y) / np.maximum(np.hypot(x, y), 1e-6)


def gravar_cenario(pasta, z_de, v_de, n_volumes=3, inicio=datetime(2026, 1, 1, 12, 0), passo_min=6.0, vn=31.25,
                   nb=160, passo_r=0.5, elevacoes=ELEVACOES, nr=360, extras=None):
    """Grava n_volumes de dBZ e V (e as variáveis de extras).

    z_de(x, y, h, minutos) devolve dBZ (NaN sem eco); v_de(x, y, h, minutos) a velocidade radial verdadeira, que é
    dobrada aqui. extras: {"RhoHV": função, "ZDR": função, ...} com a mesma assinatura.
    """
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    for k in range(n_volumes):
        t = inicio + timedelta(minutes=passo_min * k)
        campos = {"dBZ": [], "V": [], **{q: [] for q in (extras or {})}}
        for ele in elevacoes:
            x, y, h = geometria(ele, nb, passo_r, nr)
            z = z_de(x, y, h, passo_min * k)
            campos["dBZ"].append((ele, z))
            campos["V"].append((ele, np.where(np.isfinite(z), dobra(v_de(x, y, h, passo_min * k), vn), np.nan)))
            for q, f in (extras or {}).items():
                campos[q].append((ele, np.where(np.isfinite(z), f(x, y, h, passo_min * k), np.nan)))
        for q, fs in campos.items():
            escrever_rainbow(pasta / f"{t:%Y%m%d%H%M%S}00{q}.vol", fs, q, t, vn, passo_r)
    return pasta


def arquivo_evento(pasta, centro_xy=(0.0, 0.0), raio_km=10.0, inicio="2026-01-01T12:00:00", fim="2026-01-01T13:00:00"):
    """Escreve evento.toml ao lado da pasta 'vol' e devolve o caminho como texto."""
    from .evento import xy_para_latlon
    la, lo = xy_para_latlon(*centro_xy, LAT0, LON0)
    p = Path(pasta) / "evento.toml"
    p.write_text(f'''[evento]
nome = "Caso sintético"
inicio_utc = "{inicio}"
fim_utc = "{fim}"
fuso_horas = -3
[radar]
pasta = "vol"
lat = {LAT0}
lon = {LON0}
alt_m = {ALT0}
[area]
centro = [{la}, {lo}]
raio_km = {raio_km}
[locais]
alvo = [{la}, {lo}]
[granizo]
h0_km = 4.5
h20_km = 7.5
[saida]
pasta = "saida"
''', encoding="utf-8")
    return str(p)


# ------------------------------------------------------------------ cenários prontos
def chuva_com_celula(x0, y0, u=20.0, v=0.0, pico=58.0, raio=6.0, fundo=38.0, topo_km=12.0):
    """Chuva de fundo com textura e uma célula que se move com (u, v) m/s."""
    def z(x, y, h, t):
        cx, cy = x0 + u * t * 0.06, y0 + v * t * 0.06
        d2 = (x - cx) ** 2 + (y - cy) ** 2
        return np.where(h < topo_km, fundo + (pico - fundo) * np.exp(-d2 / (2 * raio ** 2)), np.nan)
    return z


def vento_com_vortice(u, v, vmax=0.0, raio_km=1.5, x0=0.0, y0=0.0, um=20.0, vm=0.0, hmax=99.0, so_no_minuto=None):
    """Vento uniforme mais um vórtice de Rankine que se move com (um, vm) e só existe abaixo de hmax."""
    def vr(x, y, h, t):
        base = velocidade_radial(x, y, u, v)
        if vmax <= 0 or (so_no_minuto is not None and abs(t - so_no_minuto) > 0.1):
            return base
        g = vortice_rankine(x, y, x0 + um * t * 0.06, y0 + vm * t * 0.06, vmax, raio_km)
        return base + np.where(h <= hmax, g, 0.0)
    return vr


def linha_em_arco(x_frente, y_centro=0.0, flecha=20.0, corda=100.0, u=20.0, largura=12.0, pico=52.0, outro=None):
    """Linha em arco parabólico que avança para leste; outro=(x, y, raio) acrescenta um eco maior e mais distante."""
    def z(x, y, h, t):
        s = y - y_centro
        borda = x_frente + u * t * 0.06 - flecha * (2 * s / corda) ** 2
        m = (np.abs(s) <= corda / 2) & (x <= borda) & (x >= borda - largura)
        if outro is not None:
            m |= np.hypot(x - outro[0] - u * t * 0.06, y - outro[1]) <= outro[2]
        return np.where((h < 10) & m, pico, np.where(h < 10, 15.0, np.nan))
    return z
