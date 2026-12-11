# -*- coding: utf-8 -*-
"""Figuras do relatório do radar de Chapecó (relatorio/figuras/chp_*.png).

Lê cache_vol/chapeco/chapeco_acumulado.npz, chapeco_acumulado_2.npz (diagnostico_chapeco*.py) e chapeco_pbb.npz
(bloqueio_chapeco.py). Fronteiras: Natural Earth 1:10m (estados e províncias), do cache do cartopy.
"""
import sys
import warnings
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

AQUI = Path(__file__).resolve().parent
REL = AQUI / "relatorio"
CACHE = AQUI / "cache_vol" / "chapeco"
FIG = REL / "figuras"
sys.path.insert(0, str(AQUI))
from diagnostico_chapeco import VOL, ler_volume_rainbow  # noqa: E402

warnings.simplefilter("ignore")
LAT0, LON0 = -27.048790, -52.603740
NE = Path.home() / ".local/share/cartopy/shapefiles/natural_earth/cultural/ne_10m_admin_1_states_provinces.shp"
CIDADES = {"Chapecó": (-27.100, -52.615), "Xanxerê": (-26.877, -52.404), "Concórdia": (-27.234, -52.028),
           "São Miguel do Oeste": (-26.725, -53.518), "Joaçaba": (-27.178, -51.505), "Erechim": (-27.634, -52.274),
           "Pato Branco": (-26.229, -52.671), "Francisco Beltrão": (-26.081, -53.055),
           "Passo Fundo": (-28.262, -52.408), "Caçador": (-26.775, -50.999)}
COLS = "k el az r h Z ZDR KDP RHO V W".split()
plt.rcParams.update({"font.size": 9, "figure.dpi": 110})

_fronteiras = None


def fronteiras():
    global _fronteiras
    if _fronteiras is None:
        _fronteiras = gpd.read_file(NE, bbox=(-56, -30.5, -48, -23.5))
    return _fronteiras


def mapa_base(ax, raio_km, cidades=True):
    dlat = raio_km / 111.132
    dlon = raio_km / (111.320 * np.cos(np.radians(LAT0)))
    fronteiras().boundary.plot(ax=ax, color="k", lw=0.8, zorder=5)
    for nome, (la, lo) in CIDADES.items():
        if cidades and abs(la - LAT0) < dlat * 0.95 and abs(lo - LON0) < dlon * 0.95 and nome != "Chapecó":
            ax.plot(lo, la, "k.", ms=4, zorder=6)
            ax.text(lo + 0.02, la + 0.02, nome, fontsize=7, zorder=6)
    ax.plot(LON0, LAT0, "k+", ms=10, mew=2, zorder=7)
    t = np.linspace(0, 2 * np.pi, 361)
    for rr in np.arange(50, raio_km + 1, 50):
        ax.plot(LON0 + rr / (111.32 * np.cos(np.radians(LAT0))) * np.sin(t), LAT0 + rr / 111.132 * np.cos(t),
                color="0.4", lw=0.5, ls=":", zorder=4)
    ax.set_xlim(LON0 - dlon, LON0 + dlon)
    ax.set_ylim(LAT0 - dlat, LAT0 + dlat)
    ax.set_aspect(1 / np.cos(np.radians(LAT0)))
    ax.set_xlabel("longitude")
    ax.set_ylabel("latitude")


def polar_latlon(az, r):
    a, rr = np.meshgrid(np.radians(az), r, indexing="ij")
    return LAT0 + rr * np.cos(a) / 111.132, LON0 + rr * np.sin(a) / (111.320 * np.cos(np.radians(LAT0)))


def amostras():
    d = np.load(CACHE / "chapeco_acumulado.npz")
    A = d["amostras"]
    return d, {n: A[:, i] for i, n in enumerate(COLS)}


def fig_varredura(d):
    ele = d["ele"]
    stop = [240] * 7 + [187.5] * 2 + [130] * 5
    cor = ["C0"] * 7 + ["C1"] * 2 + ["C2"] * 5
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.axhspan(3.0, 4.3, color="0.85", label="camada de fusão (RhoHV e ZDR, 04/11)")
    for e, s, c in zip(ele, stop, cor):
        r = np.linspace(0, s, 300)
        h = 0.822 + r * np.sin(np.radians(e)) + r ** 2 / (2 * 8495)
        ax.plot(r, h, color=c, lw=1)
        if s == 240 or e in (5.1, 8.0):
            ax.text(min(s, 238) + 1, min(h[-1], 19.5), f"{e}°", fontsize=7, color=c, va="center")
    r = np.linspace(0, 240, 300)
    for de in (-0.5, 0.5):
        ax.plot(r, 0.822 + r * np.sin(np.radians(0.5 + de)) + r ** 2 / (2 * 8495), color="C0", lw=0.5, ls="--")
    ax.plot([], [], "C0", label="0,5–4,0°: dual-PRF 600/400 Hz, Nyquist 31,3 m/s, 240 km")
    ax.plot([], [], "C1", label="5,1–6,4°: PRF 800 Hz, Nyquist 20,8 m/s, 187 km")
    ax.plot([], [], "C2", label="8,0–19,5°: PRF 1150 Hz, Nyquist 30,0 m/s, 130 km")
    ax.set_xlim(0, 250)
    ax.set_ylim(0, 20)
    ax.set_xlabel("distância (km)")
    ax.set_ylabel("altura do centro do feixe (km, nível do mar)")
    ax.set_title("Chapecó: estratégia de varredura (vol_240km_11ele, 14 elevações, 5 min 11 s)")
    ax.legend(loc="upper left", fontsize=7)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "chp_varredura.png")
    plt.close(fig)


def zmin(d, i):
    zc = -31.5 + 0.5 * np.arange(256)
    h = d["hist_z"][i].astype(float)
    k = np.ones(8)
    hs = np.apply_along_axis(lambda x: np.convolve(x, k, "same"), 0, h)
    out = np.full(h.shape[0], np.nan)
    for b in range(h.shape[0]):
        if hs[b].sum() > 500:
            c = np.cumsum(hs[b]) / hs[b].sum()
            out[b] = zc[np.searchsorted(c, 0.001)]
    return out


def fig_sensibilidade(d):
    r = d["r"]
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    for i, c in [(0, "C0"), (4, "C2"), (7, "C1"), (9, "C3")]:
        ax.plot(r, zmin(d, i), color=c, lw=1.2, label=f"medido {d['ele'][i]}° (pulso {'1' if i < 7 else '0'})")
    rr = np.linspace(1, 240, 300)
    ax.plot(rr, -48.31 + 20 * np.log10(rr), "k:", lw=1, label="ruído informado no XML, pulso 1 (−48,3 dBZ a 1 km)")
    ax.plot(rr, -42.98 + 20 * np.log10(rr), "k-.", lw=1, label="ruído informado no XML, pulso 0 (−43,0 dBZ a 1 km)")
    ax.plot(rr, -41.5 + 20 * np.log10(rr), color="C4", lw=1.5, ls="--",
            label="referência banda S (WSR-88D: −7,5 dBZ a 50 km)")
    ax.plot(rr, 8 + 20 * np.log10(rr), color="C5", lw=1.5, ls="--", label="Araranguá medido (+8 dBZ a 1 km)")
    ax.set_xlim(0, 240)
    ax.set_ylim(-35, 60)
    ax.set_xlabel("distância (km)")
    ax.set_ylabel("menor dBZ detectado (percentil 0,1)")
    ax.set_title("Chapecó: sensibilidade, 31 volumes de 04/11/2026")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7, loc="upper left")
    fig.tight_layout()
    fig.savefig(FIG / "chp_sensibilidade.png")
    plt.close(fig)


def fig_bloqueio():
    p = np.load(CACHE / "chapeco_pbb.npz")
    d2 = np.load(CACHE / "chapeco_acumulado_2.npz")
    fig = plt.figure(figsize=(11, 5))
    ax = fig.add_subplot(1, 2, 1)
    la, lo = polar_latlon(np.append(p["az"] - 0.25, 360), np.append(p["r"] - 0.125, 160))
    m = ax.pcolormesh(lo, la, p["terreno"], cmap="terrain", vmin=0, vmax=1400, shading="flat")
    pb = np.ma.masked_less(p["pbb_0.5"], 0.1)
    ax.pcolormesh(lo, la, pb, cmap="Reds", vmin=0, vmax=0.5, shading="flat", alpha=0.8)
    mapa_base(ax, 150)
    plt.colorbar(m, ax=ax, shrink=0.8, label="altitude SRTM (m); em vermelho: bloqueio ≥ 10% a 0,5°")
    ax.set_title("Relevo e bloqueio simulado do feixe de 0,5°")
    ax2 = fig.add_subplot(1, 2, 2)
    i100 = np.searchsorted(p["r"], 100)
    ax2.plot(p["az"], 100 * p["pbb_0.5"][:, i100], "C3", lw=1, label="bloqueio simulado a 100 km, 0,5° (%)")
    ax2.plot(p["az"], 100 * p["pbb_0.9"][:, i100], "C1", lw=1, label="bloqueio simulado a 100 km, 0,9° (%)")
    db = d2["db"]
    c = (db[1:] + db[:-1]) / 2
    hp = d2["hist_par"][0]
    dentro = np.abs(c) <= 10          # média aparada a ±10 dB (a mediana fica presa aos passos de 0,5 dB)
    med = np.array([(h[dentro] * c[dentro]).sum() / h[dentro].sum() if h.sum() > 30 else np.nan for h in hp])
    tot = hp.sum(0)
    geral = (tot[dentro] * c[dentro]).sum() / tot[dentro].sum()
    ax3 = ax2.twinx()
    ax3.plot(np.arange(360) + 0.5, med - geral, "k.", ms=2.5, label="Z(0,5°) − Z(0,9°) em chuva, 20–80 km (média aparada)")
    ax3.set_ylim(-6, 6)
    ax3.axhline(0, color="k", lw=0.5)
    ax3.set_ylabel("Z(0,5°) − Z(0,9°) menos a média geral (dB)")
    ax2.set_ylim(0, 30)
    ax2.set_xlim(0, 360)
    ax2.set_xticks(range(0, 361, 45))
    ax2.set_xlabel("azimute (°)")
    ax2.set_ylabel("bloqueio simulado (%)")
    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax3.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, fontsize=7, loc="upper left")
    ax2.set_title("Bloqueio simulado e observado por azimute")
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "chp_bloqueio.png")
    plt.close(fig)


def fig_clutter(d):
    nc = d["n_clut"][0] / len(d["horas"])
    r = d["r"]
    nb = np.searchsorted(r, 40)
    la, lo = polar_latlon(np.arange(361), np.append(r[:nb] - 0.125, r[nb - 1] + 0.125))
    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    m = ax.pcolormesh(lo, la, np.ma.masked_less(nc[:, :nb], 0.2), cmap="magma_r", vmin=0.2, vmax=1, shading="flat")
    mapa_base(ax, 40)
    plt.colorbar(m, ax=ax, shrink=0.8, label="fração dos 31 volumes com eco de RhoHV < 0,8 a 0,5°")
    ax.set_title("Chapecó: eco não meteorológico persistente (clutter) até 40 km")
    fig.tight_layout()
    fig.savefig(FIG / "chp_clutter.png")
    plt.close(fig)


REF_RYZ = {20: 0.23, 22: 0.27, 24: 0.32, 26: 0.38, 28: 0.46}   # Ryzhkov et al. (2005), chuva, banda S


def fig_zdr(c, d):
    fig, axs = plt.subplots(1, 3, figsize=(13, 4))
    ch = (c["h"] < 2.5) & (c["r"] >= 20) & (c["r"] <= 100) & (c["RHO"] >= 0.98)
    zz = np.arange(10, 54, 2)
    me = [c["ZDR"][ch & (c["Z"] >= z) & (c["Z"] < z + 2)].mean() for z in zz]
    axs[0].plot(zz + 1, me, "o-", ms=3, label="medido (média), chuva abaixo de 2,5 km")
    axs[0].plot(np.array(list(REF_RYZ)) + 1, list(REF_RYZ.values()), "s--", color="C3", ms=4,
                label="esperado, chuva fraca (Ryzhkov et al., 2005)")
    axs[0].set_xlabel("Z (dBZ)")
    axs[0].set_ylabel("ZDR (dB)")
    axs[0].set_title("ZDR × Z em chuva (RhoHV ≥ 0,98, 20–100 km)")
    axs[0].grid(alpha=0.3)
    axs[0].legend(fontsize=7)
    neve = (c["h"] > 6) & (c["h"] < 8) & (c["Z"] >= 15) & (c["Z"] < 30) & (c["RHO"] >= 0.97)
    for e in range(14):
        v = c["ZDR"][neve & (c["el"] == e)]
        if v.size > 1000:
            axs[1].bar(e, v.mean(), color="C0" if e < 7 else "C1")
    axs[1].set_xticks(range(14))
    axs[1].set_xticklabels([f"{x:g}" for x in d["ele"]], rotation=60)
    axs[1].axhspan(0.1, 0.3, color="C2", alpha=0.15, label="esperado em neve seca (0,1–0,3 dB)")
    from matplotlib.patches import Patch
    axs[1].set_xlabel("elevação (°)")
    axs[1].set_ylabel("ZDR médio (dB)")
    axs[1].set_title("ZDR na neve seca, 6–8 km, 15–30 dBZ")
    axs[1].legend(handles=[Patch(color="C2", alpha=0.15, label="esperado em neve seca (0,1–0,3 dB)"),
                           Patch(color="C0", label="pulso 1 (0,5–4,0°)"), Patch(color="C1", label="pulso 0 (5,1–19,5°)")],
                  fontsize=7, loc="upper left")
    axs[1].grid(alpha=0.3, axis="y")
    k = np.arange(31)
    a = [c["ZDR"][neve & (c["k"] == i) & (c["el"] >= 4) & (c["el"] <= 6)].mean() for i in k]
    b = [c["ZDR"][neve & (c["k"] == i) & (c["el"] >= 7) & (c["el"] <= 9)].mean() for i in k]
    hh = [str(x)[8:10] + ":" + str(x)[10:12] for x in d["horas"]]
    axs[2].plot(k, a, "C0o-", ms=3, label="2,4–4,0° (pulso 1)")
    axs[2].plot(k, b, "C1o-", ms=3, label="5,1–8,0° (pulso 0)")
    ax3 = axs[2].twinx()
    ax3.plot(k, d["serie"][:, 1], "k:", lw=1, label="Z médio a 1–5 km do radar")
    ax3.set_ylabel("Z médio a 1–5 km do radar (dBZ)")
    axs[2].set_xticks(k[::5])
    axs[2].set_xticklabels(hh[::5])
    axs[2].set_xlabel("hora (UTC)")
    axs[2].set_ylabel("ZDR médio na neve (dB)")
    axs[2].set_title("ZDR na neve ao longo do tempo")
    h1, l1 = axs[2].get_legend_handles_labels()
    h2, l2 = ax3.get_legend_handles_labels()
    axs[2].legend(h1 + h2, l1 + l2, fontsize=7, loc="upper left")
    axs[2].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "chp_zdr.png")
    plt.close(fig)


def fig_rhohv_kdp(c):
    fig, axs = plt.subplots(1, 3, figsize=(13, 4))
    ch = (c["h"] < 2.5) & (c["r"] >= 15) & (c["r"] <= 120)
    rho = c["RHO"][ch & (c["Z"] >= 25) & (c["Z"] < 50)]
    axs[0].hist(rho, bins=np.arange(0.80, 1.0041, 0.0039), color="C0")
    axs[0].axvline(0.97, color="C3", ls="--", label="limite esperado (0,97)")
    axs[0].set_xlabel("RhoHV")
    axs[0].set_ylabel("pontos")
    axs[0].set_title(f"RhoHV em chuva 25–50 dBZ (mediana {np.median(rho):.3f})")
    axs[0].legend(fontsize=7)
    noise = np.where(c["el"] <= 6, -48.31, -42.98)
    snr = c["Z"] - (noise + 20 * np.log10(c["r"]))
    neve = (c["h"] > 5.5) & (c["h"] < 10) & (c["r"] > 10)
    ss = np.arange(4, 46, 2)
    med = [np.median(c["RHO"][neve & (snr >= s) & (snr < s + 2)]) for s in ss]
    p25 = [np.percentile(c["RHO"][neve & (snr >= s) & (snr < s + 2)], 25) for s in ss]
    axs[1].plot(ss + 1, med, "o-", ms=3, label="mediana")
    axs[1].plot(ss + 1, p25, "o--", ms=3, label="percentil 25")
    axs[1].set_xlabel("SNR estimado (dB)")
    axs[1].set_ylabel("RhoHV")
    axs[1].set_ylim(0.75, 1.0)
    axs[1].set_title("RhoHV × SNR na neve (5,5–10 km)")
    axs[1].grid(alpha=0.3)
    axs[1].legend(fontsize=7)
    m = ch & (c["RHO"] >= 0.98) & np.isfinite(c["KDP"])
    zz = np.arange(10, 56, 2)
    q = np.array([np.percentile(c["KDP"][m & (c["Z"] >= z) & (c["Z"] < z + 2)], [16, 50, 84]) for z in zz])
    zdr = np.array([c["ZDR"][m & (c["Z"] >= z) & (c["Z"] < z + 2)].mean() for z in zz])
    kexp = 10 ** ((zz + 1) / 10) * 1e-5 * (3.696 - 1.963 * zdr + 0.504 * zdr ** 2 - 0.051 * zdr ** 3)
    axs[2].fill_between(zz + 1, q[:, 0], q[:, 2], alpha=0.3, label="KDP medido, percentis 16–84")
    axs[2].plot(zz + 1, q[:, 1], "C0o-", ms=3, label="KDP medido, mediana")
    axs[2].plot(zz + 1, kexp, "C3--", label="KDP esperado de Z e ZDR (autoconsistência)")
    axs[2].set_xlabel("Z (dBZ)")
    axs[2].set_ylabel("KDP (°/km)")
    axs[2].set_title("KDP × Z em chuva (abaixo de 2,5 km)")
    axs[2].grid(alpha=0.3)
    axs[2].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(FIG / "chp_rhohv_kdp.png")
    plt.close(fig)


def fig_velocidade(c, d):
    fig, axs = plt.subplots(1, 2, figsize=(12, 4))
    grupos = [((0, 6), "0,5–4,0° (600/400 Hz)", "C0"), ((7, 8), "5,1–6,4° (800 Hz)", "C1"),
              ((9, 13), "8,0–19,5° (1150 Hz)", "C2")]
    for (a, b), nome, cor in grupos:
        m = (c["el"] >= a) & (c["el"] <= b) & (c["RHO"] >= 0.9) & (c["Z"] >= 10) & np.isfinite(c["V"])
        v = c["V"][m]
        u, n = np.unique(np.round(v, 3), return_counts=True)
        s = np.abs(u) < 6
        ref = np.median(n[(np.abs(u) > 4) & (np.abs(u) < 6)])
        axs[0].plot(u[s], n[s] / ref, "-", color=cor, lw=1, drawstyle="steps-mid", label=nome)
    axs[0].axhline(1, color="k", lw=0.5)
    axs[0].set_xlabel("velocidade radial (m/s)")
    axs[0].set_ylabel("pontos de chuva por nível (relativo a 4–6 m/s)")
    axs[0].set_title("Entalhe do filtro de clutter FFT perto de V = 0")
    axs[0].legend(fontsize=7)
    axs[0].grid(alpha=0.3)
    bins = d["dv_bins"]
    cen = (bins[1:] + bins[:-1]) / 2
    for g, (nome, cor) in enumerate([("0,5–4,0° (600/400 Hz)", "C0"), ("5,1–6,4° (800 Hz)", "C1"),
                                     ("8,0–19,5° (1150 Hz)", "C2")]):
        h = d["hist_dv"][g]
        axs[1].semilogy(cen, h / h.sum(), color=cor, lw=1, label=nome)
    for x in (20.83, 31.25):
        for sgn in (-1, 1):
            axs[1].axvline(sgn * x, color="0.5", ls=":", lw=1)
    axs[1].text(20.8, 0.2, " 2·Va(400 Hz)", fontsize=7)
    axs[1].text(31.3, 0.05, " 2·Va(600 Hz)", fontsize=7)
    axs[1].set_xlabel("V − mediana dos 8 vizinhos (m/s)")
    axs[1].set_ylabel("fração dos pontos de chuva")
    axs[1].set_title("Saltos de velocidade (erros de dual-PRF e dobramento)")
    axs[1].legend(fontsize=7, loc="lower center")
    axs[1].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "chp_velocidade.png")
    plt.close(fig)


def fig_ppi(hora="2026110414000400", i=1, raio=150):
    import matplotlib.colors as mc
    nomes = [("dBZ", "Z (dBZ)", "turbo", -10, 65), ("V", "V (m/s)", "RdBu_r", -31, 31),
             ("ZDR", "ZDR (dB)", "viridis", -1, 4), ("RhoHV", "RhoHV", "magma", 0.8, 1.0)]
    fig, axs = plt.subplots(2, 2, figsize=(11, 10))
    for ax, (v, rot, cm, a, b) in zip(axs.flat, nomes):
        s = ler_volume_rainbow(VOL / f"{hora}{v}.vol")["slices"][i]
        az = s["azimuths"]
        nb = np.searchsorted(s["ranges_km"], raio)
        ae = np.append(az, az[-1] + 1.0)
        re = np.append(s["ranges_km"][:nb] - s["rstep_km"] / 2, s["ranges_km"][nb - 1] + s["rstep_km"] / 2)
        la, lo = polar_latlon(ae, re)
        m = ax.pcolormesh(lo, la, np.ma.masked_invalid(s["data"][:, :nb]), cmap=cm, vmin=a, vmax=b,
                          shading="flat")
        mapa_base(ax, raio)
        plt.colorbar(m, ax=ax, shrink=0.8, label=rot)
        ax.set_title(f"{rot} – {s['ele_deg']}°, 04/11/2026 {s['time'][:5]} UTC")
    fig.tight_layout()
    fig.savefig(FIG / "chp_ppi_1400.png")
    plt.close(fig)


def main():
    FIG.mkdir(exist_ok=True)
    d, c = amostras()
    fig_varredura(d)
    fig_sensibilidade(d)
    fig_bloqueio()
    fig_clutter(d)
    fig_zdr(c, d)
    fig_rhohv_kdp(c)
    fig_velocidade(c, d)
    fig_ppi()
    print("ok")


if __name__ == "__main__":
    main()
