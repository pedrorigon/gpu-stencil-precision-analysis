# Reduced-precision strategies (scientific draft)

The design follows the course workflow (DEC-058 D3): [design/generate.R](design/generate.R) reads the levels and seed from `experiment.json`, randomizes each complete block with the Mersenne-Twister generator, and writes [design/design.csv](design/design.csv). ReproHPC imports that CSV unchanged.

```bash
reprohpc experiment design experiments/precision-reduced-v3          # does the generator reproduce the committed CSV?
reprohpc experiment design experiments/precision-reduced-v3 --write  # regenerate after changing levels or seed
```

The levels are placeholders taken from the active catalogs and the E7 performance arm of [docs/11](../../docs/11-plano-execucao-pesquisa.md). Before registering, decide the strategies, workloads, replicates, estimands, smallest effect of interest and acceptance rules, then preregister them in the research logbook. Declare the GPU clock lock as well: the measurement rules (DEC-041, DEC-042) calibrate a lock per node on the design's loads, so set `controls.calibrate_clock` with a `calibration_filter` for those loads.
