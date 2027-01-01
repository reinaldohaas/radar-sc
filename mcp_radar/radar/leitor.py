"""Leitura de volumes Rainbow5 (.vol, Leonardo/Gematronik), um arquivo por variável e por volume.

Nome esperado: AAAAMMDDhhmmss00VAR.vol, por exemplo 2026110413300400V.vol.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np

_PADRAO = re.compile(r"(\d{14})\d{2}([A-Za-z]+)\.vol$")


@dataclass
class Fatia:
    ele: float          # elevação (graus)
    az: np.ndarray      # azimutes em ordem crescente (graus)
    r: np.ndarray       # alcance do centro de cada gate (km)
    dado: np.ndarray    # (raios, gates), unidades físicas, NaN sem eco
    tempo: datetime | None
    vn: float | None    # velocidade de Nyquist (m/s), só para V


def ler_rainbow(caminho: str | Path) -> dict:
    """Devolve {'lat','lon','alt_m','fatias': [Fatia,...]} em ordem crescente de elevação."""
    raw = Path(caminho).read_bytes()
    fim = raw.find(b"<!-- END XML -->")
    if fim < 0:
        raise ValueError(f"{caminho}: não parece um volume Rainbow5")
    raiz = ET.fromstring(raw[:fim].decode("utf-8", errors="replace"))
    binario = raw[fim + len(b"<!-- END XML -->"):]
    blobs = {}
    for m in re.finditer(rb'<BLOB\s+blobid="(\d+)"\s+size="(\d+)"\s+compression="(\w+)"\s*>', binario):
        ini = m.end()
        ini += 2 if binario[ini:ini + 2] == b"\r\n" else (1 if binario[ini:ini + 1] == b"\n" else 0)
        bloco = binario[ini:ini + int(m.group(2))]
        blobs[int(m.group(1))] = zlib.decompress(bloco[4:]) if m.group(3) == b"qt" else bloco

    sensor = raiz.find("sensorinfo")
    lat = float(sensor.findtext("lat")) if sensor is not None else np.nan
    lon = float(sensor.findtext("lon")) if sensor is not None else np.nan
    alt = float(sensor.findtext("alt")) if sensor is not None else np.nan
    passo_r, ele_ant, fatias = 0.25, 0.5, []
    for s in raiz.findall(".//slice"):
        ele = float(s.findtext("posangle") or ele_ant)
        ele_ant = ele
        passo_r = float(s.findtext("rangestep") or passo_r)
        sd = s.find("slicedata")
        if sd is None or sd.find("rayinfo") is None or sd.find("rawdata") is None:
            continue
        ri, rd = sd.find("rayinfo"), sd.find("rawdata")
        prof = int(ri.attrib["depth"])
        ang = np.frombuffer(blobs[int(ri.attrib["blobid"])], dtype=">u2" if prof == 16 else np.uint8).astype(float)
        az = ang * 360.0 / (65536.0 if prof == 16 else 256.0)
        prof = int(rd.attrib["depth"])
        nr, nb = int(rd.attrib["rays"]), int(rd.attrib["bins"])
        bruto = np.frombuffer(blobs[int(rd.attrib["blobid"])], dtype=">u2" if prof == 16 else np.uint8).reshape(nr, nb)
        vmin, vmax = float(rd.attrib["min"]), float(rd.attrib["max"])
        imax = 65535.0 if prof == 16 else 255.0
        fis = np.full((nr, nb), np.nan, np.float32)
        ok = bruto > 0
        fis[ok] = vmin + (bruto[ok].astype(np.float32) - 1.0) * (vmax - vmin) / (imax - 1.0)
        ordem = np.argsort(az)
        dv = s.find(".//dynv")
        vn = float(dv.attrib["max"]) if dv is not None and "max" in dv.attrib else None
        t = None
        if sd.attrib.get("date") and sd.attrib.get("time"):
            try:
                t = datetime.fromisoformat(f"{sd.attrib['date']}T{sd.attrib['time']}")
            except ValueError:
                t = None
        fatias.append(Fatia(ele, az[ordem], (np.arange(nb) + 0.5) * passo_r, fis[ordem], t, vn))
    fatias.sort(key=lambda f: f.ele)
    return {"lat": lat, "lon": lon, "alt_m": alt, "fatias": fatias}


def listar_volumes(pasta: str | Path, inicio: datetime | None = None, fim: datetime | None = None) -> dict[datetime, dict[str, Path]]:
    """Agrupa os arquivos por hora do volume: {hora: {'dBZ': caminho, 'V': caminho, ...}}."""
    vols: dict[datetime, dict[str, Path]] = {}
    for p in sorted(Path(pasta).glob("*.vol")):
        m = _PADRAO.search(p.name)
        if not m:
            continue
        t = datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
        if (inicio and t < inicio) or (fim and t > fim):
            continue
        vols.setdefault(t, {})[m.group(2)] = p
    return dict(sorted(vols.items()))


@lru_cache(maxsize=64)
def _ler_cache(caminho: str) -> dict:
    return ler_rainbow(caminho)


def volume(arquivos: dict[str, Path], variaveis=("dBZ", "V", "RhoHV")) -> dict:
    """Lê as variáveis pedidas de um volume. Devolve {'fatias': {var: [Fatia]}, 'lat','lon','alt_m'}."""
    out, meta = {}, None
    for v in variaveis:
        if v in arquivos:
            d = _ler_cache(str(arquivos[v]))
            out[v] = d["fatias"]
            meta = meta or d
    if meta is None:
        raise FileNotFoundError(f"nenhuma das variáveis {variaveis} no volume")
    return {"fatias": out, "lat": meta["lat"], "lon": meta["lon"], "alt_m": meta["alt_m"]}


def xy_polar(f: Fatia, rmax: float | None = None):
    """Coordenadas (km a leste, km ao norte) e alcance no solo de cada gate da fatia."""
    nb = len(f.r) if rmax is None else int(np.searchsorted(f.r, rmax))
    az = np.radians(f.az)[:, None]
    rs = f.r[None, :nb] * np.cos(np.radians(f.ele))
    return rs * np.sin(az), rs * np.cos(az), nb
