# Reduced-precision strategies (scientific draft)

The design follows the course workflow (DEC-058 D3): [design/generate.R](design/generate.R) reads the levels and seed from `experiment.json`, randomizes each complete block with the Mersenne-Twister generator, and writes [design/design.csv](design/design.csv). ReproHPC imports that CSV unchanged.

```bash
reprohpc experiment design experiments/precision-reduced-v3          # does the generator reproduce the committed CSV?
reprohpc experiment design experiments/precision-reduced-v3 --write  # regenerate after changing levels or seed
```

The levels are placeholders taken from the active catalogs and the E7 performance arm of [docs/11](../../docs/11-plano-execucao-pesquisa.md). Before registering, decide the strategies, workloads, replicates, estimands, smallest effect of interest and acceptance rules, then preregister them in the research logbook. The GPU clock lock is declared: following DEC-021, DEC-041 and DEC-042, each node calibrates its lock on the largest workload of each application in the design (`fl-tti-c376-a16-t0.5`, `hs3d-1024x1024x8-s5000`) in every strategy, because power draw changes with the strategy. Revisit the filter if the registered workloads change.
