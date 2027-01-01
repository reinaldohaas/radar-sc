# Servidor MCP do radar-sc (mcp_radar, copiado do roteiro-vento em 23/12/2026)

O servidor expõe o roteiro de diagnóstico de dano por vento a um modelo de linguagem pelo protocolo MCP.
As ferramentas **só medem**: cada valor sai acompanhado do teste que passou (emenda da dobra, filtro de terreno,
cone de silêncio, alcance de validade do MESH, persistência). A interpretação fica com o prompt
`diagnostico_tempestade`, que obriga o modelo a citar esses testes e a usar a contagem da matriz.

## Instalação

O SDK do MCP é uma dependência opcional (não está no `pyproject.toml`):

```powershell
pip install "mcp>=2" s3fs h5py pyproj
```

`s3fs`, `h5py` e `pyproj` só são necessários para as ferramentas do GOES-19 (bucket público `noaa-goes19`, sem credencial).

## Uso

```powershell
python -m mcp_radar --listar
```

```powershell
python -m mcp_radar
```

O primeiro lista as ferramentas e o prompt; o segundo atende um cliente MCP por stdio. Para o Claude Desktop ou
o Claude Code, registre o comando acima como servidor stdio (por exemplo `claude mcp add mcp-radar -- python -m mcp_radar`).

Toda ferramenta recebe o caminho do arquivo TOML do evento (há um modelo comentado em `mcp_radar/evento.py`). Os volumes de radar
pertencem à Defesa Civil de SC: ficam na pasta indicada em `[radar] pasta` e **nunca** são copiados, enviados ou
versionados. Os recortes do GOES vão para `<saida>/cache_goes`.

## Ferramentas

| Ferramenta | Mede | Testes devolvidos |
| --- | --- | --- |
| `volumes_disponiveis` | horários e variáveis dos volumes | — |
| `refletividade_e_topos` | Zmax, topos de 18, 30 e 50 dBZ | cone de silêncio (topo subestimado) |
| `cisalhamento_azimutal` | cisalhamento ciclônico por elevação e em 0–2 e 3–6 km | emenda da dobra (com e sem os gates; **inconclusivo** se o teste retira mais de 50% dos gates a até 1 km do máximo), camada amostrada |
| `colunas_de_giro` | candidatos, colunas e persistência | emenda, alongamento radial, persistência, teto do radar |
| `bwer` | cavidades de eco fraco entre 2 e 6 km | filtro de terreno (|V| ≈ 0, dBuZ) |
| `granizo` | MESH, ZDR e ρhv no núcleo, TBSS | alcance mínimo do MESH, atenuação de ZDR, estreiteza da TBSS |
| `estruturas_lineares` | flecha do arco, jato traseiro, frente de rajada | sentido do movimento, feixes paralelos, frente quase radial |
| `topo_nuvem_goes` | temperatura mínima do canal 13 e overshoot | critério de overshoot, paralaxe não corrigida |
| `raios_glm` | flashes por minuto e saltos de raios | algoritmo 2σ, eficiência do GLM |
| `chegada_prevista` | minutos e hora local até a chuva forte (≥ 40 dBZ) e o núcleo (≥ 50 dBZ) chegarem a um ponto ou aos municípios | movimento estável, faixa pelos pares de volumes, extrapolação linear |
| `rastro_area_atingida` | rastro do vento radial no feixe mais baixo e do núcleo, locais atingidos, PNG/GeoJSON/KML | interpolação por advecção, verificação com a faixa de dano, geometria do feixe, dobra |
| `matriz_hipoteses` | contagem T/S/L/G | diagnosticidade, só descarta supercélula, fora da contagem, L ⊃ G, sobreposição |

## Limitações conhecidas

- **Medida do arco (`estruturas_lineares`): não use ainda.** A ferramenta escolhe o maior eco ≥ 40 dBZ a até 60 km do ponto,
  que pode não ser o eco que passou sobre ele. O comprimento, a flecha e o campo `forma_de_arco` podem, então, descrever outra
  tempestade. A correção ainda não foi aplicada.
- `colunas_de_giro` ainda descarta candidatos pela emenda da dobra sem a regra do "inconclusivo".
