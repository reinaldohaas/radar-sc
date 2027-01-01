"""GOES-19 do bucket público da NOAA na AWS: temperatura do topo (ABI canal 13) e raios (GLM), com salto de raios.

Dados lidos sem credencial (s3fs anônimo) e guardados em recortes .npz na pasta de cache do evento.
Requer: s3fs, h5py, pyproj (extras "satelite").
"""
from __future__ import annotations

import io
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

BUCKET = "noaa-goes19"
ELIPSOIDE = dict(a=6378137.0, b=6356752.31414)


def _fs():
    import s3fs
    return s3fs.S3FileSystem(anon=True, default_block_size=2 ** 20)


def _dec(v, s=slice(None)):
    a = v[s]
    if v.attrs.get("_Unsigned", b"") in (b"true", "true"):
        a = a.astype("u2")
    # No GLM, flash_lat/flash_lon já vêm em float, sem _FillValue nem escala: cada atributo é opcional.
    at = v.attrs
    esc = float(np.ravel(at["scale_factor"])[0]) if "scale_factor" in at else 1.0
    desl = float(np.ravel(at["add_offset"])[0]) if "add_offset" in at else 0.0
    r = a * esc + desl
    if "_FillValue" in at:
        f = np.asarray(at["_FillValue"]).astype(a.dtype).ravel()[0]
        r = np.where(a == f, np.nan, r)
    return np.asarray(r, "f4")


def _caminho(produto: str, t: datetime) -> str:
    return f"{BUCKET}/{produto}/{t:%Y}/{t.timetuple().tm_yday:03d}/{t:%H}"


def _hora_arquivo(nome: str) -> datetime:
    s = nome.split("_s")[1][:13]                     # AAAADDDhhmmss
    return datetime.strptime(s[:7], "%Y%j") + timedelta(hours=int(s[7:9]), minutes=int(s[9:11]), seconds=int(s[11:13]))


def recorte_c13(t: datetime, lat: float, lon: float, cache: Path, meia_caixa_graus=1.5) -> dict:
    """Recorte do canal 13 (CMIP, disco inteiro) mais próximo de t. Devolve {'t','lat','lon','tb_c'}."""
    import h5py
    import pyproj
    cache.mkdir(parents=True, exist_ok=True)
    fs = _fs()
    lista = [u for u in fs.ls(_caminho("ABI-L2-CMIPF", t)) + fs.ls(_caminho("ABI-L2-CMIPF", t - timedelta(hours=1))) if "M6C13" in u]
    if not lista:
        raise FileNotFoundError(f"sem canal 13 perto de {t}")
    u = min(lista, key=lambda q: abs((_hora_arquivo(q.rsplit("/", 1)[1]) - t).total_seconds()))
    th = _hora_arquivo(u.rsplit("/", 1)[1])
    arq = cache / f"C13_{th:%Y%m%d_%H%M}_{lat:.2f}_{lon:.2f}.npz"
    if not arq.exists():
        with fs.open(u, "rb", block_size=2 ** 18, cache_type="readahead") as f, h5py.File(f, "r") as h:
            g = h["goes_imager_projection"].attrs
            H = float(np.ravel(g["perspective_point_height"])[0])
            l0 = float(np.ravel(g["longitude_of_projection_origin"])[0])
            p = pyproj.Proj(proj="geos", h=H, lon_0=l0, sweep="x", **ELIPSOIDE)
            X, Y = h["x"], h["y"]
            x = X[:] * X.attrs["scale_factor"][0] + X.attrs["add_offset"][0]
            y = Y[:] * Y.attrs["scale_factor"][0] + Y.attrs["add_offset"][0]
            lo = np.r_[np.linspace(lon - meia_caixa_graus, lon + meia_caixa_graus, 20)]
            la = np.r_[np.linspace(lat - meia_caixa_graus, lat + meia_caixa_graus, 20)]
            LO, LA = np.meshgrid(lo, la)
            px, py = p(LO.ravel(), LA.ravel())
            px, py = np.array(px) / H, np.array(py) / H
            i = np.where((x >= px.min()) & (x <= px.max()))[0]
            j = np.where((y >= py.min()) & (y <= py.max()))[0]
            s = np.s_[j[0]:j[-1] + 1, i[0]:i[-1] + 1]
            tb = _dec(h["CMI"], s)
            XX, YY = np.meshgrid(x[s[1]] * H, y[s[0]] * H)
            glon, glat = p(XX, YY, inverse=True)
        np.savez_compressed(arq, tb=tb, lat=np.asarray(glat, "f4"), lon=np.asarray(glon, "f4"), t=th.isoformat())
    z = np.load(arq)
    return {"t": datetime.fromisoformat(str(z["t"])), "lat": z["lat"], "lon": z["lon"], "tb_c": z["tb"] - 273.15}


def topo_nuvem(t: datetime, lat: float, lon: float, raio_km: float, cache: Path, limiar_overshoot_k=6.0) -> dict:
    """Ponto mais frio a até raio_km de (lat, lon) e a diferença para a bigorna a 10–20 km dele.

    Sem correção de paralaxe: num satélite a 75° W, um topo a 15 km sobre o oeste de SC aparece deslocado cerca de
    10 km para sudeste/leste; a posição vem com esse aviso.
    """
    r = recorte_c13(t, lat, lon, cache)
    kx = 111.32 * math.cos(math.radians(lat))
    X, Y = (r["lon"] - lon) * kx, (r["lat"] - lat) * 111.132
    D = np.hypot(X, Y)
    tb = np.where(np.isfinite(r["tb_c"]) & np.isfinite(D), r["tb_c"], np.nan)
    m = np.where(D <= raio_km, tb, np.inf)
    j, i = np.unravel_index(np.nanargmin(m), m.shape)
    d2 = np.hypot(X - X[j, i], Y - Y[j, i])
    bigorna = tb[(d2 >= 10) & (d2 <= 20) & (tb < -55)]
    dif = float(tb[j, i] - np.nanmean(bigorna)) if bigorna.size else None
    return {"hora_imagem_utc": r["t"].isoformat(), "tb_min_c": round(float(tb[j, i]), 1),
            "posicao_km": [round(float(X[j, i]), 1), round(float(Y[j, i]), 1)],
            "bigorna_media_c": round(float(np.nanmean(bigorna)), 1) if bigorna.size else None,
            "diferenca_k": round(dif, 1) if dif is not None else None,
            "overshoot": bool(dif is not None and dif <= -limiar_overshoot_k),
            "area_abaixo_70c_km2": int(((tb < -70) & (D <= raio_km)).sum() * 4),
            "testes": {"criterio_overshoot": f"ponto mais frio ao menos {limiar_overshoot_k:.0f} K abaixo da bigorna a 10–20 km",
                       "paralaxe": "não corrigida; posição pode estar deslocada ~10 km",
                       "resolucao": "canal 13 a ~2 km no nadir, ~2,5 km no sul do Brasil"},
            "leitura": "overshoot indica corrente ascendente forte, não rotação"}


def raios(t0: datetime, t1: datetime, lat: float, lon: float, raio_km: float, cache: Path) -> dict:
    """Taxa de raios do GLM por minuto a até raio_km e salto de raios (algoritmo 2σ de Schultz et al., 2009)."""
    import h5py
    cache.mkdir(parents=True, exist_ok=True)
    arq = cache / f"GLM_{t0:%Y%m%d_%H%M}_{t1:%H%M}_{lat:.2f}_{lon:.2f}_{raio_km:.0f}.npy"
    if not arq.exists():
        fs = _fs()
        horas = sorted({(t0 + timedelta(hours=k)).replace(minute=0, second=0) for k in range(int((t1 - t0).total_seconds() // 3600) + 2)})
        lista = [u for h in horas for u in fs.ls(_caminho("GLM-L2-LCFA", h))
                 if t0 - timedelta(minutes=12) <= _hora_arquivo(u.rsplit("/", 1)[1]) < t1 + timedelta(minutes=1)]
        if not lista:
            raise FileNotFoundError(f"sem arquivos do GLM entre {t0} e {t1} UTC")
        kx = 111.32 * math.cos(math.radians(lat))

        def um(u):
            for _ in range(3):
                try:
                    b = fs.cat(u)
                    break
                except Exception:
                    b = None
            if b is None:                       # ausência de medida, não ausência de raios
                return None
            with h5py.File(io.BytesIO(b), "r") as h:
                la, lo = _dec(h["flash_lat"]), _dec(h["flash_lon"])
            s = (_hora_arquivo(u.rsplit("/", 1)[1]) - t0).total_seconds()
            k = np.hypot((lo - lon) * kx, (la - lat) * 111.132) <= raio_km
            return np.c_[np.full(k.sum(), s), np.hypot((lo[k] - lon) * kx, (la[k] - lat) * 111.132)]

        with ThreadPoolExecutor(12) as ex:
            partes = list(ex.map(um, lista))
        falhas = sum(p is None for p in partes)
        if falhas:
            raise OSError(f"{falhas} de {len(lista)} arquivos do GLM não lidos: a taxa de raios sairia subestimada; tente de novo")
        G = np.vstack([np.zeros((0, 2))] + partes)
        np.save(arq, G)
    G = np.load(arq)
    minutos = np.arange(-12, int((t1 - t0).total_seconds() // 60) + 1)
    taxa = np.array([((G[:, 0] >= 60 * m) & (G[:, 0] < 60 * (m + 1))).sum() for m in minutos], float)
    saltos = salto_de_raios(minutos, taxa)
    v = minutos >= 0
    return {"inicio_utc": t0.isoformat(), "raio_km": raio_km,
            "flashes_por_minuto": {f"{(t0 + timedelta(minutes=int(m))):%H:%M}": int(q) for m, q in zip(minutos[v], taxa[v])},
            "maximo_por_minuto": int(taxa[v].max()) if v.any() else 0,
            "saltos": [f"{(t0 + timedelta(minutes=int(m))):%H:%M}" for m in saltos],
            "testes": {"salto": "DFRDT (variação da taxa média de 2 min) acima de 2σ das 5 variações anteriores, com taxa ≥ 10/min (Schultz et al., 2009)",
                       "deteccao_glm": "eficiência do GLM menor para raios fracos e sob nuvens muito espessas"},
            "leitura": "salto de raios indica intensificação da corrente ascendente; precede tempo severo de todo tipo, não distingue tornado de vento em linha reta"}


def salto_de_raios(minutos, taxa, limiar_taxa=10.0):
    """Minutos com salto de raios: taxa média em 2 min, DFRDT, e limiar de 2σ das 5 DFRDT anteriores."""
    if len(taxa) < 16:
        return []
    m2 = np.convolve(taxa, np.ones(2) / 2, mode="same")[::2]
    t2 = minutos[::2]
    d = np.diff(m2)
    out = []
    for k in range(6, len(d)):
        sig = np.std(d[k - 5:k])
        if m2[k + 1] >= limiar_taxa and sig > 0 and d[k] > 2 * sig and t2[k + 1] >= 0:
            out.append(int(t2[k + 1]))
    return out
