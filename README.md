# radar-sc

Weather-radar diagnostics for Santa Catarina, southern Brazil. The repository has two parts:

1. **`mcp_radar`**, a Python package and [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server with 12 tools that measure severe-storm signatures in polarimetric radar volumes and GOES-19 data. This README is about it.
2. Scripts, figures and technical reports (in Portuguese) on the radars of the state civil defence agency. They are not part of the package.

## Why

After a damaging windstorm, people ask whether it was a tornado. A single Doppler radar measures only the wind component along the beam, so the answer is never in one number. Folded velocities imitate rotation, clutter filters carve false weak-echo regions, and close to the radar the upper part of the storm is not seen at all. A language model that looks at a radar image, or at a bare number, has no way to know this.

`mcp_radar` separates the two jobs. The **tools measure**, and return each value with the quality test that it passed, failed or could not decide. The **language model interprets**, following a prompt that requires it to quote those tests, to keep "not observed" apart from "absent", and to weigh competing hypotheses (supercell tornado, QLCS tornado, straight-line wind, straight-line wind with a gustnado) without presenting counts as probabilities.

It is meant for radar meteorologists, severe-storm researchers and weather services. It supports decisions; it does not issue warnings.

## Install

Python 3.11 or later.

```
git clone https://github.com/reinaldohaas/radar-sc
cd radar-sc
python -m pip install .
```

For the GOES-19 tools, which read NOAA's public bucket without credentials: `python -m pip install ".[satellite]"`.

## Try it without radar data

The radar volumes used in the project belong to the state civil defence agency and are not distributed. The example writes synthetic volumes and runs the tools on them:

```
python examples/synthetic_case.py
```

It builds three cases with a known answer (a deep vortex that lasts, a folded uniform wind, and a storm too close to the radar) and prints what the tools conclude, including "not sampled".

## Use it with your data

Describe the event in a TOML file; `mcp_radar/evento.py` has a commented template. Then register the server in your MCP client, for example:

```
claude mcp add radar-sc -- radar-sc-mcp
```

`radar-sc-mcp --listar` lists the tools. They can also be called from Python:

```python
from mcp_radar import ferramentas as tools
tools.cisalhamento_azimutal("event.toml", "13:30", x_km=-6, y_km=-9, raio_km=3)
```

All 12 tools, with arguments, returned fields and tests, are in [docs/mcp/TOOLS.md](docs/mcp/TOOLS.md). A Portuguese description is in [docs/mcp/README.md](docs/mcp/README.md).

## Known limits

- **Input:** Rainbow5 volumes (`.vol`, one file per variable) only.
- **Hemisphere:** cyclonic shear is positive for the Southern Hemisphere. For northern radars the sign must be reversed in the code.
- **One radar:** rotation and linear shear along a near-radial gust front give the same signal. The tools flag this; they cannot solve it.
- **Broad mesocyclones:** `colunas_de_giro` looks for intense, compact shear (20 × 10⁻³ s⁻¹ over 2 km). A vortex of 20 m/s with a 2.5 km radius gives 8 × 10⁻³ s⁻¹ and is *not* listed there. Read `cisalhamento_azimutal` before saying that there is no mesocyclone.
- **Echo motion** comes from correlation of reflectivity. In widespread rain that fills the radar range, the fixed edge of the coverage can pull the motion towards zero.
- **Thresholds** were set with few events from one S-band radar.

## Contribute, get help, cite

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CITATION.cff](CITATION.cff). Licence: [MIT](LICENSE).

Developed at the Federal University of Santa Catarina (UFSC) under Technical Cooperation Agreement 007/SDC/2025 with the State Secretariat for Civil Protection and Defence of Santa Catarina.
