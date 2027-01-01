# Changelog

## 0.1.0 (unreleased)

First packaged version of the MCP server.

### Fixed
- `estruturas_lineares`: the bow-echo measurement now follows the echo nearest to the point, not the largest echo within 60 km, and returns `null` when the shape cannot be decided. The rear-inflow profile, which is measured behind the arc apex, changes accordingly.
- `colunas_de_giro`: same "inconclusive" rule for folding seams already used by `cisalhamento_azimutal`. An inconclusive candidate is neither discarded as an artefact nor used to build a column.
- `raios_glm`: a failed download raises an error. It used to be counted, and cached, as zero flashes.
- `raios_glm`: the lightning-jump threshold uses the five variations immediately before the one tested.
- New volumes are seen without restarting the server.
- Reflectivity and velocity sweeps are paired by elevation angle, not by position in the file.
- Azimuthal shear uses the azimuth spacing of the volume instead of assuming 1 degree.

### Added
- Synthetic Rainbow5 volumes (`mcp_radar.sintetico`), automated tests, continuous integration, packaging metadata, licence and contribution guide.
