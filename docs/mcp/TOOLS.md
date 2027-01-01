# The 12 tools

Names and returned fields are in Portuguese. `evento` is always the path of the event TOML file. Unless noted, tools take `hora_utc` (`"HH:MM"` on the event date, or ISO; the volume must be within 4 minutes) and a place: `x_km`/`y_km` (km east/north of the radar) or `lat`/`lon`, with `raio_km`. Without a place they use `[area]` of the TOML. Every answer has `testes` (the quality tests) and `leitura` (what the value does and does not say). A value that cannot be measured is `null`, or the call returns an error; it is never zero.

| Tool | Measures | Main returned fields | Tests and limits returned |
|---|---|---|---|
| `volumes_disponiveis(evento)` | available volumes | `n_volumes`, `horas_utc`, `variaveis` | — |
| `refletividade_e_topos` | maximum reflectivity and echo tops | `zmax_dbz`, `topos` (18, 30, 50 dBZ), `teto_do_volume_km_msl` | cone of silence: tops near the ceiling are marked as underestimated |
| `cisalhamento_azimutal(…, meia_janela_km=1.0)` | cyclonic azimuthal shear by elevation | `camada_0_2_km`, `camada_3_6_km`, `por_elevacao` | recomputed without folding seams: survives, artefact or inconclusive; layers not sampled are reported as such |
| `colunas_de_giro` | compact rotation in neighbouring elevations | `colunas`, `candidatos_por_elevacao`, `inconclusivos_pela_emenda` | folding seam, elongation along the beam, persistence in the previous volume, radar ceiling |
| `bwer` | bounded weak-echo regions, 2–6 km | `cavidades`, `bwer_validas`, `suspeitas_de_filtro` | clutter-filter test: near-zero velocity, or unfiltered reflectivity filling the cavity |
| `granizo` | MESH, ZDR/ρhv in the core, three-body scatter spike | `mesh_max_mm`, `mesh_alcance_minimo_km`, `dualpol`, `tbss` | MESH is `null` where the highest beam does not reach −20 °C |
| `estruturas_lineares` | bow-echo sagitta, rear inflow, gust front | `arco`, `jato_traseiro`, `frente_de_rajada` | `forma_de_arco` is `null` when undecided; gust front near-radial to the beam is flagged |
| `topo_nuvem_goes(evento, hora_utc, lat, lon, raio_km)` | GOES-19 channel 13 minimum and overshooting top | `tb_min_c`, `diferenca_k`, `overshoot` | parallax not corrected (about 10 km) |
| `raios_glm(evento, inicio_utc, fim_utc, …)` | GLM flash rate and lightning jumps | `flashes_por_minuto`, `saltos` | 2σ test; missing files raise an error |
| `chegada_prevista(…, nome, horizonte_min=60)` | arrival time of 40 and 50 dBZ echo | `locais` → `minutos`, `faixa_minutos`, `hora_local` | linear extrapolation; stability of the motion between volumes |
| `rastro_area_atingida(evento, inicio_utc, fim_utc, limiar_dbz=55, vento_m_s=35)` | swath of radial wind and core | `nucleo`, `vento_radial`, `locais_atingidos`, PNG/GeoJSON/KML files | radial component only; values above twice the Nyquist velocity need checking |
| `matriz_hipoteses(arquivo_csv or aspectos)` | tally of evidence for and against T, S, L, G | `resumo`, `ordem_heuer`, `sobreposicao_L_G` | reports and base rates excluded; non-diagnostic items neutral; counts are not probabilities |

The prompt `diagnostico_tempestade` gives the model the order of investigation and the rules for using these tests.

## Example

```python
from mcp_radar import ferramentas as tools
r = tools.cisalhamento_azimutal("event.toml", "12:12", x_km=-19.6, y_km=20, raio_km=4)
r["camada_0_2_km"]
# {'amostrada': True, 'max_s': ..., 'max_sem_emendas_s': ..., 'acima_do_limiar_apos_teste': ...}
```

## Adding a radar format

`mcp_radar.radar.leitor.volume` returns, for each variable, a list of `Fatia` (elevation, sorted azimuths, gate-centre ranges, data with NaN for no echo, time, Nyquist velocity). A reader for another format only has to build these objects.
