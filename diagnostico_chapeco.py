# -*- coding: utf-8 -*-
"""Diagnóstico do radar de Chapecó (217BRS, Rainbow5, banda S): passa pelos 31 volumes de 04/11/2026
(12:00–15:00 UTC) uma vez e guarda estatísticas acumuladas em cache_vol/chapeco/chapeco_acumulado.npz.

Dados: echo_em_arco/radar/dados_chp_vol (dBZ, V, W, ZDR, KDP, RhoHV). Sem dBuZ e sem PhiDP/uPhiDP.
As figuras e tabelas saem de figuras_relatorio_chapeco.py.
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
VOL = AQUI.parent / "echo_em_arco" / "radar" / "dados_chp_vol"
sys.path.insert(0, str(VOL.parent))
from leitor_vol_chapeco import ler_volume_rainbow  # noqa: E402

SAIDA = AQUI / "cache_vol" / "chapeco" / "chapeco_acumulado.npz"
VARS = ["dBZ", "ZDR", "KDP", "RhoHV", "V", "W"]
NEL = 14
NB = 960
R_EF = 8495.0
rng = np.random.default_rng(0)


def metadados(arq):
    raw = arq.read_bytes()
    x = raw[:raw.find(b"<!-- END XML -->")].decode("utf-8", "replace")
    root = ET.fromstring(x)
    chaves = ["posangle", "highprf", "lowprf", "stagger", "antspeed", "pw_index", "stoprange", "noise_power_dbz",
              "noise_power_dbz_dpv", "rspradconst", "rspdphradconst", "rspdpvradconst"]
    cur, out = {}, []
    for s in root.findall(".//slice"):
        for k in chaves:
            v = s.findtext(k)
            if v is not None:
                cur[k] = v.strip()
        d = dict(cur)
        d["vny"] = float(s.find("dynv").attrib["max"]) if s.find("dynv") is not None else np.nan
        sd = s.find("slicedata")
        d["time"] = sd.attrib["time"]
        d["bins"] = int(sd.find("rawdata").attrib["bins"])
        out.append(d)
    return out


def grade(sl, nb=NB):
    """Matriz 360 × nb indexada por azimute inteiro (raios na ordem do arquivo)."""
    m = np.full((360, nb), np.nan, np.float32)
    a = np.floor(sl["azimuths"]).astype(int) % 360
    n = min(nb, sl["data"].shape[1])
    m[a, :n] = sl["data"][:, :n]
    return m


def mediana3x3(v):
    p = np.pad(v, ((1, 1), (1, 1)), mode="wrap")[:, :]
    p[:, 0] = np.nan
    p[:, -1] = np.nan
    pilha = np.stack([p[1 + i:1 + i + v.shape[0], 1 + j:1 + j + v.shape[1]]
                      for i in (-1, 0, 1) for j in (-1, 0, 1) if (i, j) != (0, 0)])
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return np.nanmedian(pilha, axis=0), np.sum(np.isfinite(pilha), axis=0)


def main():
    horas = sorted({f.name[:16] for f in VOL.glob("*dBZ.vol")})
    print(len(horas), "volumes")
    meta = metadados(VOL / f"{horas[0]}V.vol")
    r = (np.arange(NB) + 0.5) * 0.25
    ele = np.array([float(m["posangle"]) for m in meta])

    # acumuladores
    hist_z = np.zeros((NEL, NB, 256), np.int32)          # dBZ por alcance (passo 0,5 dB a partir de -31,5)
    n_eco = np.zeros((5, 360, NB), np.int32)              # eco válido por azimute e alcance, 5 elevações baixas
    n_eco20 = np.zeros((5, 360, NB), np.int32)            # eco ≥ 20 dBZ
    n_clut = np.zeros((5, 360, NB), np.int32)             # eco com RhoHV < 0,8 (não meteorológico)
    soma_z = np.zeros((5, 360, NB), np.float32)
    dv_bins = np.arange(-45, 45.25, 0.5)
    hist_dv = np.zeros((3, len(dv_bins) - 1), np.int64)  # 0: dual-PRF 600/400, 1: 800 Hz, 2: 1150 Hz
    v_bins = np.arange(-32, 32.25, 0.5)
    hist_v = np.zeros((3, len(v_bins) - 1), np.int64)
    w_bins = np.arange(0, 16.25, 0.25)
    hist_w = np.zeros((3, len(w_bins) - 1), np.int64)
    serie = []                                            # por volume
    amostras = []

    for k, h in enumerate(horas):
        vols = {v: ler_volume_rainbow(VOL / f"{h}{v}.vol") for v in VARS}
        tot_out = 0
        n_out = 0
        perto = []
        for i in range(NEL):
            g = {v: grade(vols[v]["slices"][i]) for v in VARS}
            z = g["dBZ"]
            ok = np.isfinite(z)
            idx = np.clip(np.round((z[ok] + 31.5) / 0.5).astype(int), 0, 255)
            ib = np.broadcast_to(np.arange(NB), z.shape)[ok]
            np.add.at(hist_z[i], (ib, idx), 1)
            if i < 5:
                n_eco[i] += ok
                n_eco20[i] += ok & (z >= 20)
                n_clut[i] += ok & (g["RhoHV"] < 0.8)
                soma_z[i] += np.where(ok, z, 0)
            if i == 0:
                perto.append(np.nanmean(np.where(ok[:, 4:20], z[:, 4:20], np.nan)))  # 1–5 km
            # velocidade: desvio em relação à mediana dos 8 vizinhos, só em eco meteorológico
            grp = 0 if i < 7 else (1 if i < 9 else 2)
            met = ok & (g["RhoHV"] >= 0.9) & (z >= 10) & np.isfinite(g["V"])
            med, nv = mediana3x3(g["V"])
            sel = met & (nv >= 5) & np.isfinite(med)
            dv = (g["V"] - med)[sel]
            hist_dv[grp] += np.histogram(dv, dv_bins)[0]
            hist_v[grp] += np.histogram(g["V"][met], v_bins)[0]
            hist_w[grp] += np.histogram(g["W"][met & np.isfinite(g["W"])], w_bins)[0]
            if grp == 0:
                tot_out += np.sum(np.abs(dv) > 15)
                n_out += dv.size
            # amostra para a polarimetria: 15% dos pontos com eco e as 7 variáveis válidas
            todos = ok & np.isfinite(g["RhoHV"]) & np.isfinite(g["ZDR"])
            ai, bi = np.nonzero(todos)
            if ai.size:
                pick = rng.random(ai.size) < 0.15
                ai, bi = ai[pick], bi[pick]
                rr = r[bi]
                hmsl = 822.0 / 1000 + rr * np.sin(np.radians(ele[i])) + rr ** 2 / (2 * R_EF)
                amostras.append(np.column_stack([
                    np.full(ai.size, k), np.full(ai.size, i), ai, rr, hmsl,
                    z[ai, bi], g["ZDR"][ai, bi], g["KDP"][ai, bi], g["RhoHV"][ai, bi],
                    g["V"][ai, bi], g["W"][ai, bi]]).astype(np.float32))
        serie.append([k, perto[0], n_out, tot_out])
        print(h, f"Z perto={perto[0]:.1f}", f"saltos dual-PRF {tot_out}/{n_out}")

    amostras = np.concatenate(amostras)
    np.savez_compressed(
        SAIDA, horas=np.array(horas), ele=ele, r=r, hist_z=hist_z, n_eco=n_eco, n_eco20=n_eco20, n_clut=n_clut,
        soma_z=soma_z, dv_bins=dv_bins, hist_dv=hist_dv, v_bins=v_bins, hist_v=hist_v, w_bins=w_bins,
        hist_w=hist_w, serie=np.array(serie), amostras=amostras,
        meta=np.array([str(m) for m in meta]))
    print("amostras", amostras.shape, "->", SAIDA)


if __name__ == "__main__":
    main()
