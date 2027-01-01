# Contributing

Contributions in English or Portuguese are welcome.

- **Report a problem or ask for help:** open an [issue](https://github.com/reinaldohaas/radar-sc/issues). Say which tool you called, with which arguments, and what you expected. Never attach radar volumes that you are not allowed to redistribute: reproduce the problem with `mcp_radar.sintetico` if you can.
- **Propose a change:** open a pull request against `main`. Run the tests first:

  ```
  python -m pip install -e ".[test]"
  python -m pytest
  ```

- **New or changed tools** must follow the design rule of the project: a tool returns a measured value *and* the test that the value passed, failed or could not decide. It never returns a diagnosis. Add a synthetic case with a known answer, and a case in which the tool has to say that it cannot decide.
- **Thresholds:** state the source (paper or event) in the code.

Support is best effort by the maintainer, Reinaldo Haas (UFSC).
