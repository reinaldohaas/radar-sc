"""Servidor MCP do roteiro-vento: ferramentas que devolvem valores medidos com os testes que cada valor passou.

Rodar:  python -m mcp_radar            (stdio, para um cliente MCP)
        python -m mcp_radar --listar   (lista as ferramentas e sai)
Requer o SDK oficial: pip install "mcp>=2"
"""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from . import ferramentas as F
from .prompt import PROMPT

servidor = MCPServer(
    "roteiro-vento",
    instructions="Diagnóstico de dano por vento com um radar polarimétrico e o GOES-19. "
                 "As ferramentas só medem; cada valor vem com o teste que passou. Use o prompt diagnostico_tempestade.",
)

PONTO = ("Área: x_km/y_km (km a leste/norte do radar) ou lat/lon, com raio_km; sem nada, usa [area] do TOML. "
         "hora_utc: 'HH:MM' (data do evento) ou ISO; usa o volume a menos de 4 min.")


@servidor.tool(description="Horários e variáveis dos volumes de radar do evento. " )
def volumes_disponiveis(evento: str) -> dict[str, Any]:
    return F.volumes_disponiveis(evento)


@servidor.tool(description="Zmax e topos de eco (18, 30, 50 dBZ) na área, com o teste do cone de silêncio. " + PONTO)
def refletividade_e_topos(evento: str, hora_utc: str, x_km: float | None = None, y_km: float | None = None,
                          lat: float | None = None, lon: float | None = None, raio_km: float | None = None) -> dict[str, Any]:
    return F.refletividade_e_topos(evento, hora_utc, x_km, y_km, lat, lon, raio_km)


@servidor.tool(description="Cisalhamento azimutal ciclônico por elevação e nas camadas 0–2 e 3–6 km, com e sem os gates "
                           "das emendas da dobra (teste do artefato). meia_janela_km 1,0 para mesovórtice, 0,4 para gustnado. " + PONTO)
def cisalhamento_azimutal(evento: str, hora_utc: str, x_km: float | None = None, y_km: float | None = None,
                          lat: float | None = None, lon: float | None = None, raio_km: float | None = None,
                          meia_janela_km: float = 1.0) -> dict[str, Any]:
    return F.cisalhamento_azimutal(evento, hora_utc, x_km, y_km, lat, lon, raio_km, meia_janela_km)


@servidor.tool(description="Colunas de giro (meso/mesovórtice): candidatos por elevação com os testes da emenda e do "
                           "alongamento radial, colunas em elevações vizinhas e persistência no volume anterior. " + PONTO)
def colunas_de_giro(evento: str, hora_utc: str, x_km: float | None = None, y_km: float | None = None,
                    lat: float | None = None, lon: float | None = None, raio_km: float | None = None) -> dict[str, Any]:
    return F.colunas_de_giro(evento, hora_utc, x_km, y_km, lat, lon, raio_km)


@servidor.tool(description="BWER (região de eco fraco limitada) entre 2 e 6 km, com o teste do filtro de terreno "
                           "(|V| ≈ 0 e dBuZ). " + PONTO)
def bwer(evento: str, hora_utc: str, x_km: float | None = None, y_km: float | None = None,
         lat: float | None = None, lon: float | None = None, raio_km: float | None = None) -> dict[str, Any]:
    return F.bwer(evento, hora_utc, x_km, y_km, lat, lon, raio_km)


@servidor.tool(description="Granizo: MESH com o alcance mínimo de validade, ZDR e ρhv no núcleo perto do solo e TBSS. " + PONTO)
def granizo(evento: str, hora_utc: str, x_km: float | None = None, y_km: float | None = None,
            lat: float | None = None, lon: float | None = None, raio_km: float | None = None) -> dict[str, Any]:
    return F.granizo(evento, hora_utc, x_km, y_km, lat, lon, raio_km)


@servidor.tool(description="Estruturas lineares: flecha do eco em arco, jato de entrada traseiro (velocidade radial no "
                           "sentido do movimento, por camada) e frente de rajada (convergência, ângulo ao feixe). " + PONTO)
def estruturas_lineares(evento: str, hora_utc: str, x_km: float | None = None, y_km: float | None = None,
                        lat: float | None = None, lon: float | None = None, raio_km: float | None = None) -> dict[str, Any]:
    return F.estruturas_lineares(evento, hora_utc, x_km, y_km, lat, lon, raio_km)


@servidor.tool(description="GOES-19 canal 13: temperatura mínima do topo a até raio_km e overshoot (diferença para a "
                           "bigorna). Bucket público da NOAA; sem lat/lon usa a área do TOML.")
def topo_nuvem_goes(evento: str, hora_utc: str, lat: float | None = None, lon: float | None = None,
                    raio_km: float = 30.0) -> dict[str, Any]:
    return F.topo_nuvem_goes(evento, hora_utc, lat, lon, raio_km)


@servidor.tool(description="GOES-19 GLM: flashes por minuto a até raio_km e saltos de raios (2σ, Schultz et al. 2009).")
def raios_glm(evento: str, inicio_utc: str, fim_utc: str, lat: float | None = None, lon: float | None = None,
              raio_km: float = 30.0) -> dict[str, Any]:
    return F.raios_glm(evento, inicio_utc, fim_utc, lat, lon, raio_km)


@servidor.tool(description="Horário previsto de chegada da chuva forte (>= 40 dBZ) e do núcleo (>= 50 dBZ) a um ponto "
                           "(lat/lon, com nome opcional) ou, sem ponto, aos locais do TOML e às sedes de municípios no alcance. "
                           "Extrapola o eco com o movimento medido; devolve minutos, faixa de incerteza e hora local. "
                           "hora_utc: 'HH:MM' (data do evento) ou ISO.")
def chegada_prevista(evento: str, hora_utc: str, lat: float | None = None, lon: float | None = None,
                     nome: str | None = None, horizonte_min: int = 60) -> dict[str, Any]:
    return F.chegada_prevista(evento, hora_utc, lat, lon, nome, horizonte_min=horizonte_min)


@servidor.tool(description="Rastro da área atingida entre inicio_utc e fim_utc: vento radial máximo no feixe mais baixo e "
                           "núcleo (Zmax acumulado), interpolados entre volumes pelo movimento do eco. Devolve área, locais "
                           "atingidos com horários, verificação com a faixa de dano do TOML e arquivos PNG, GeoJSON e KML.")
def rastro_area_atingida(evento: str, inicio_utc: str, fim_utc: str, limiar_dbz: float = 55.0,
                         vento_m_s: float = 35.0) -> dict[str, Any]:
    return F.rastro_area_atingida(evento, inicio_utc, fim_utc, limiar_dbz, vento_m_s)


@servidor.tool(description="Matriz de hipóteses (Heuer) para T, S, L, G: aplica diagnosticidade, 'só descarta a "
                           "supercélula', relatos fora da contagem, aninhamento L ⊃ G e a regra de sobreposição. "
                           "Recebe um CSV (aspecto, fonte, T, S, L, G, tipo, so_descarta_supercelula) ou a lista 'aspectos'.")
def matriz_hipoteses(arquivo_csv: str | None = None, aspectos: list[dict[str, str]] | None = None) -> dict[str, Any]:
    return F.matriz_hipoteses(arquivo_csv, aspectos)


@servidor.prompt(name="diagnostico_tempestade", description="Prompt de sistema do diagnóstico T/S/L/G com as armadilhas do roteiro")
def diagnostico_tempestade(evento: str = "") -> str:
    extra = f"\n\nArquivo do evento: {evento}" if evento else ""
    return PROMPT + extra
