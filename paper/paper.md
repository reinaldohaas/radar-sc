---
title: 'Radar-SC: A Physics-Guided Python and Model Context Protocol Toolkit for AI-Assisted Severe Convective Storm Diagnostics'
tags:
  - Python
  - meteorology
  - weather radar
  - severe convective storms
  - Model Context Protocol
authors:
  - name: Reinaldo Haas
    orcid: 0000-0002-3435-0477
    affiliation: 1
affiliations:
  - name: Departamento de Física, Universidade Federal de Santa Catarina, Florianópolis, Brazil
    index: 1
date: 1 January 2027
bibliography: paper.bib
---

# Summary

After a damaging windstorm, forecasters and emergency managers need to know whether the wind was rotating or blowing in a straight line, where it passed, and how early it could have been seen. `Radar-SC` is a Python package that measures the relevant signatures in polarimetric Doppler radar volumes and in public data from the GOES-19 satellite. Its 12 tools cover echo tops, azimuthal shear, rotation columns, bounded weak-echo regions, hail, bow echoes, gust fronts, cloud-top temperature, lightning, arrival time, the swath of strong wind, and a table of evidence for and against competing hypotheses. They can be called from Python or by a language model through the Model Context Protocol (MCP) [@mcp].

Each tool returns the measured value together with the quality tests that it passed, failed or could not decide. The tools do not return a diagnosis.

# Statement of need

A single Doppler radar measures only the wind component along its beam. Recovering the full wind, and deciding what caused the damage, is an underdetermined problem. The measurements also contain features that resemble storm signatures. Velocities above the Nyquist limit are folded, and the edge of a folded region can imitate a vortex. Clutter filters can carve cavities that resemble weak-echo regions. Near the radar, the upper part of the storm lies inside the cone of silence, so a missing mesocyclone may simply not have been sampled.

Experts know these traps. Language models, which are now being connected to weather data, receive only what the tools return. Benchmarks report a large gap between multimodal models and human forecasters in reasoning about severe weather [@weatherqa], and frequent hallucination in tornado forecasting [@agentcaster]. A tool that returns a bare maximum of azimuthal shear invites the same mistake.

`Radar-SC` is intended for radar meteorologists, severe-storm researchers and weather services that want to use a language model as an assistant without hiding the limits of the instrument from it. It supports post-event analysis and short-term guidance. It does not issue warnings.

# State of the field

Py-ART [@pyart] and wradlib [@wradlib] provide reading, correction, gridding and display of radar data, and xradar [@xradar] brings many radar formats into a common data model. TITAN [@titan] and tobac [@tobac] identify and track storms, and pysteps [@pysteps] provides precipitation nowcasting. The linear least squares derivative method [@mahalik2019] is an established way to estimate azimuthal shear. These packages supply processing steps and products. They leave the judgement of whether a given maximum is an artefact to the analyst.

Several open-source MCP servers already give language models access to weather data. Among them, `nexrad-mcp` [@nexradmcp] decodes NEXRAD Level II data and derived products with Py-ART and MetPy. `Radar-SC` has a different focus: the tests that decide whether a signature can be trusted, and explicit "inconclusive" and "not sampled" outcomes.

This layer was built as a separate package, and not as a contribution to an existing library, because its output is a structured argument for a reader that cannot inspect the image, rather than a processed field. The numerical core depends only on NumPy, SciPy and Matplotlib. Its reader accepts the Rainbow5 files of the radar for which it was built. Reading through xradar would extend the package to other formats; it is a natural next step, and the reader is isolated for that purpose.

# Software design

The package has three layers. The first computes physical quantities from sweeps and does not know about MCP. The second defines the 12 tools, selects the volume and the area, and attaches the tests. The third is a thin MCP server that exposes the tools and a diagnostic prompt. The same tools can therefore be tested, or used in a script, without a language model.

Three decisions shape the design.

**Tests travel with values.** Azimuthal shear is computed twice, with and without the gates next to folding seams. If the signal disappears, it is reported as an artefact. If the test removes more than half of the gates around the maximum, it is reported as inconclusive, and it counts neither for nor against rotation.

**Not observed is not absent.** When no beam samples a layer, the tool says so. The hail size estimate [@witt1998] is withheld where the radar cannot see the cold part of the storm. A failed satellite download raises an error instead of returning zero lightning flashes. Lightning jumps follow the two-sigma approach [@schultz2009].

**Evidence is counted, not converted into probability.** Following the analysis of competing hypotheses [@heuer1999], each observation is marked for, against or neutral with respect to a supercell tornado, a tornado in a quasi-linear system, straight-line wind, and straight-line wind with a gustnado. Observations that do not discriminate between hypotheses are neutral. The prompt forbids presenting the counts as probabilities.

The trade-off is verbosity: answers are longer than a single number. Fixed thresholds also favour transparency over detection skill. \autoref{fig:synthetic} shows the consequence. For a Rankine vortex 28 km from the radar in a folded flow, measured shear follows the exact value for wide vortices and is reduced for those close to the 2 km measuring window. Broad vortices stay below the threshold used for intense rotation columns, a limit that the documentation states.

![Synthetic test with a known answer. (a) Radial velocity as recorded, with a uniform westerly wind of 40 m s$^{-1}$ folded at 31.25 m s$^{-1}$ and a vortex inside the circle. (b) Measured and exact azimuthal shear for vortices of different radius and peak wind. The figure is reproduced by `paper/make_figure.py`.\label{fig:synthetic}](figures/synthetic.png)

The test suite writes complete synthetic volumes in the radar's own format and runs the tools on them, including the MCP interface. Besides vortices, folded uniform wind, bow echoes and moving cells, it contains cases in which the correct answer is that the tool cannot decide. No restricted data are needed.

# Research impact statement

`Radar-SC` was developed at the Federal University of Santa Catarina under a technical cooperation agreement with the state civil protection agency. The author has used it to analyse two severe windstorms that struck Chapecó, southern Brazil, on 4 and 20 November 2026, and to prepare technical reports for the agency. Those radar volumes belong to the agency and cannot be redistributed, so no result from them is presented here. The package has not yet been evaluated in routine operation, and its thresholds have been exercised on few events from one S-band radar.

# AI usage disclosure

Claude (Anthropic; models Opus 5.5 and Opus 5.6, through Claude Code) was used to write and refactor code, tests and documentation, and to draft this paper. The author defined the scientific problem, the competing hypotheses, the physical criteria and the rule that tools measure and do not diagnose, and reviewed the results against manual analyses of the two events. Correctness was checked with the synthetic test suite, in which the expected values are known independently of the code.

# Acknowledgements

This work was carried out under Technical Cooperation Agreement 007/SDC/2025 between the Federal University of Santa Catarina and the State Secretariat for Civil Protection and Defence of Santa Catarina. The author declares no financial conflict of interest.

# References
