"""Leitura do arquivo do evento (TOML) e utilidades de geometria comuns aos passos."""
from __future__ import annotations

import json
import math
import tomllib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

R_EFETIVO_KM = 8495.0  # raio da Terra 4/3, para a altura do feixe


@dataclass
class Evento:
    arquivo: Path
    dados: dict
    saida: Path = field(init=False)

    def __post_init__(self):
        base = self.arquivo.parent
        self.saida = (base / self.dados.get("saida", {}).get("pasta", "saida")).resolve()
        self.saida.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ acesso
    def secao(self, nome: str) -> dict:
        return self.dados.get(nome, {})

    def caminho(self, texto: str) -> Path:
        p = Path(texto)
        return p if p.is_absolute() else (self.arquivo.parent / p).resolve()

    @property
    def nome(self) -> str:
        return self.secao("evento").get("nome", self.arquivo.stem)

    @property
    def fuso_h(self) -> float:
        return float(self.secao("evento").get("fuso_horas", -3))

    def janela_utc(self) -> tuple[datetime, datetime]:
        e = self.secao("evento")
        return _hora(e["inicio_utc"]), _hora(e["fim_utc"])

    def local(self, t_utc: datetime) -> datetime:
        return t_utc + timedelta(hours=self.fuso_h)

    @property
    def radar(self) -> dict:
        r = self.secao("radar")
        return {"lat": float(r.get("lat", -27.04879)), "lon": float(r.get("lon", -52.60374)), "alt_m": float(r.get("alt_m", 822.0))}

    def locais_xy(self) -> dict[str, tuple[float, float]]:
        """Pontos de referência em km a leste e ao norte do radar."""
        return {n: latlon_para_xy(la, lo, self.radar["lat"], self.radar["lon"]) for n, (la, lo) in self.secao("locais").items()}

    def area(self) -> tuple[float, float, float]:
        """Centro (x, y em km a partir do radar) e raio da área de interesse dos passos de radar."""
        a = self.secao("area")
        x, y = latlon_para_xy(*a["centro"], self.radar["lat"], self.radar["lon"])
        return x, y, float(a.get("raio_km", 10.0))

    # ------------------------------------------------------------- resultados
    def gravar(self, passo: str, resultado: dict) -> None:
        arq = self.saida / "resultados.json"
        todos = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
        todos[passo] = resultado
        arq.write_text(json.dumps(todos, ensure_ascii=False, indent=2, default=_json), encoding="utf-8")

    def resultados(self) -> dict:
        arq = self.saida / "resultados.json"
        return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def ler_evento(caminho: str | Path) -> Evento:
    p = Path(caminho).resolve()
    with open(p, "rb") as f:
        return Evento(p, tomllib.load(f))


def _hora(t) -> datetime:
    if isinstance(t, datetime):
        return t.replace(tzinfo=None)
    return datetime.fromisoformat(str(t)).replace(tzinfo=None)


def _json(o):
    if isinstance(o, datetime):
        return o.isoformat()
    try:
        import numpy as np
        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, np.ndarray):
            return o.tolist()
    except ImportError:
        pass
    return str(o)


def latlon_para_xy(lat: float, lon: float, lat0: float, lon0: float) -> tuple[float, float]:
    return (lon - lon0) * 111.320 * math.cos(math.radians(lat0)), (lat - lat0) * 111.132


def xy_para_latlon(x, y, lat0: float, lon0: float):
    return lat0 + y / 111.132, lon0 + x / (111.320 * math.cos(math.radians(lat0)))


def altura_feixe_km(r_km, ele_deg):
    """Altura do centro do feixe acima do radar (Terra 4/3)."""
    import numpy as np
    return r_km * np.sin(np.radians(ele_deg)) + r_km ** 2 / (2 * R_EFETIVO_KM)


MODELO = '''# Arquivo de um evento para o roteiro-vento. Caminhos relativos partem desta pasta.
# Horários em UTC; o relatório converte para a hora local com fuso_horas.

[evento]
nome = "Chapecó, 4/11/2026"
inicio_utc = "2026-11-04T13:00:00"
fim_utc = "2026-11-04T14:00:00"
fuso_horas = -3

[radar]
pasta = "dados_radar"          # volumes Rainbow5: AAAAMMDDhhmmss00VAR.vol (dBZ, V, RhoHV, ZDR, dBuZ...)
lat = -27.04879
lon = -52.60374
alt_m = 822

[locais]                        # pontos de referência [lat, lon]; aparecem nos mapas
aeroporto = [-27.1338, -52.6496]
centro = [-27.1003, -52.6152]

[area]                          # onde procurar giro, BWER e granizo
centro = [-27.130, -52.660]
raio_km = 8

[faixa]                         # linha aproximada da faixa de dano [lat, lon], de oeste para leste
linha = [[-27.128, -52.760], [-27.130, -52.540]]

[satelite]
bbox = [-52.95, -27.30, -52.35, -26.90]     # oeste, sul, leste, norte
antes = ["2026-10-20"]
depois = ["2026-11-09", "2026-11-12"]
arvores = ["2026-08-01", "2026-09-08", "2026-10-20"]   # datas para a máscara de árvores perenes
limiar = 0.15
resolucao_m = 20

[granizo]
h0_km = 4.9                     # isoterma de 0 °C (km de altitude)
h20_km = 7.4                    # isoterma de -20 °C (km de altitude)

[estacoes]
arquivos = []                   # CSV do INMET (portal de dados históricos)

[fotos]
pasta = ""                      # fotos com GPS gravado (EXIF)

[aspectos]
arquivo = "aspectos.csv"        # matriz de hipóteses (passo 8)

[saida]
pasta = "saida"
'''
