# Applications

Each application declares in `application.json` (`reprohpc.application/1`) how ReproHPC prepares, runs and measures it, and which parameter levels it accepts. Experiments in [experiments/](../experiments/README.md) select levels from these domains; ReproHPC rejects any level outside them and records the hash of every catalog it consulted.

```text
applications/
  fletcher/application.json, workloads/*.csv    Fletcher TTI wave propagation (src/fletcher)
  hotspot3d/application.json, workloads/*.csv   Rodinia HotSpot3D thermal diffusion (src/hotspot3d)
  shared/stencil/                               execution template, dispatcher and native measurement runner
  shared/stencil/tools/                         generators of the cubic and chip workload catalogs
catalogs/strategies.json, strategy-catalog.json precision strategy catalogs shared by both applications
metrics/catalog.json                            reusable metric definitions and units
metrics/collectors/, metrics/extractors/        per-trial evidence check and metric extraction
sites/io/                                       site publication rates for the adaptive reserve
```

`shared/stencil/run.sh` is the ReproHPC template and `dispatch.py` translates each planned row into the native protocol: it builds the CUDA targets during preparation, runs the selected row through `run_experiment.py` and, for clock calibration, sustains the selected load. Parameters are `workload_id` (from each application's workload CSVs) and either `precision` (legacy identifiers in `catalogs/strategies.json`) or `strategy_id` (canonical identifiers in `catalogs/strategy-catalog.json`). The extractor emits every catalogued metric; each experiment keeps the ones it declares. [Experiment workflow](../docs/reprohpc-integration.md)
