# Experiments

Each directory is one versioned experiment (`reprohpc.experiment/2`, DEC-058). It selects applications from [applications/](../applications/README.md), their levels, metrics from [metrics/catalog.json](../metrics/catalog.json), a design, PCAD or Grid'5000 targets and analyses. Shared scripts, catalogs and analysis code stay outside the experiment, so a new experiment is configuration only.

| Experiment | Status | Use | Design | Purpose |
|---|---|---|---|---|
| [publication-smoke](publication-smoke/experiment.json) | operational | automation validation | planner, 4 rows | Build, controls, publication and diagnostics on Tupi or Grace, with the treatments of the EXP-20261118-02 pilot |
| [grid5000-smoke](grid5000-smoke/README.md) | draft | automation validation | planner, 4 rows | The publication-smoke treatments on a Kadeploy-deployed Grid'5000 `chuc` node, with provisioning and helper-based controls (D12, not run) |
| [telemetry-overhead](telemetry-overhead/README.md) | draft | exploratory | planner, 40 rows per arm | A/B effect of framework telemetry on kernel time before choosing its cadence (D11) |
| [precision-tradeoff](precision-tradeoff/README.md) | draft | scientific | R generator, 270 rows, atomic blocks | Performance and fidelity of reduced-precision strategies; awaits preregistration |
| [controller-overhead](controller-overhead/README.md) | proposal | exploratory | blocks D × R0, R1, R2 in ABBA/BAAB | Direct execution against ReproHPC for six workload classes and three durations (DEC-069, DEC-072); pilot pending |
| [_archive](_archive/README.md) | historical | | | Exact generators of the archived DEC-028 to DEC-047 designs |

## Workflow

```bash
nix develop .#controller
reprohpc experiment validate experiments/publication-smoke                  # schemas, catalogs, metrics, design
reprohpc experiment command experiments/publication-smoke --target tupi     # equivalent reprohpc run flags
reprohpc experiment run experiments/publication-smoke --target tupi \
  --scheduler-host "$PCAD_SSH_ALIAS" --embed-worker --state results/tmp/publication-smoke --dry-run
reprohpc experiment analyze experiments/publication-smoke --run experiments-raw-output/publication-smoke/<node>/<execution-id> \
  --analysis diagnostics-v1
```

Commit every staged script before running: ReproHPC reads them from the project revision and rejects working-tree changes. A draft experiment can be validated, planned and previewed; executing it needs a registered protocol or `--allow-draft`. Raw data goes to `experiments-raw-output/<experiment>/<node>/<execution-id>/` (outside Git) and each analysis to `experiments-results/<experiment>/<node>/<execution-id>/<analysis-id>/` (versioned).

## Add an experiment

1. Create `experiments/<id>/experiment.json` with the same `id`. Reference application manifests and levels from their catalogs.
2. Choose `design.source`: `planner` for a seeded randomized factorial, or `csv` with a generator under `design/` that writes `design.csv` into the directory it receives. Check it with `reprohpc experiment design experiments/<id>`.
3. Record the hypothesis, estimand and eligibility in the research logbook, then set `protocol.status` to `registered`.
