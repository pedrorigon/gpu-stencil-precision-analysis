# Experiments

Each directory is one versioned experiment (`reprohpc.experiment/2`, DEC-058). It selects applications from [applications/](../applications/README.md), their levels, metrics from [metrics/catalog.json](../metrics/catalog.json), a design, PCAD or Grid'5000 targets and analyses. Shared scripts, catalogs and analysis code stay outside the experiment, so a new experiment is configuration only.

| Experiment | Status | Use | Design | Purpose |
|---|---|---|---|---|
| [publication-smoke](publication-smoke/experiment.json) | operational | automation validation | planner, 4 rows | Build, controls, publication and diagnostics on Tupi or Grace, with the treatments of the EXP-20261118-02 pilot |
| [grid5000-smoke](grid5000-smoke/README.md) | draft | automation validation | planner, 4 rows | The publication-smoke treatments on a Kadeploy-deployed Grid'5000 `chuc` node, with provisioning and helper-based controls (D12, not run) |
| [telemetry-overhead](telemetry-overhead/README.md) | registered (EXP-20261118-05) | exploratory | planner, 40 rows per arm | A/B effect of framework telemetry on kernel time before choosing its cadence (D11); decided by DEC-063 |
| [precision-tradeoff](precision-tradeoff/README.md) | draft | scientific | R generator, 270 rows, atomic blocks | Performance and fidelity of reduced-precision strategies; awaits preregistration |
| [controller-overhead](controller-overhead/README.md) | proposal | exploratory | blocks D × R0, R1, R2 in ABBA/BAAB | Direct execution against ReproHPC for six workload classes and three durations (DEC-069, DEC-072); pilot pending |
| [_archive](_archive/README.md) | historical | | | Exact generators of the archived DEC-028 to DEC-047 designs |

## Workflow

```bash
nix develop .#controller
deployment=sites/deployment/pcad.json                                        # user paths: images, interpreters, results
reprohpc experiment validate experiments/publication-smoke --deployment $deployment   # schemas, catalogs, design, revision
reprohpc experiment plan experiments/publication-smoke --target tupi --deployment $deployment --estimate
reprohpc experiment run experiments/publication-smoke --target tupi --deployment $deployment \
  --scheduler-host "$PCAD_SSH_ALIAS" --embed-worker --state results/tmp/publication-smoke --dry-run
reprohpc experiment status experiments/publication-smoke                     # executions with their paths
reprohpc experiment analyze experiments/publication-smoke --run <path from status> --analysis diagnostics-v1 --require-clean
```

Commit before running: ReproHPC reads the staged scripts and every definition file (experiment, manifests, catalogs, CSV design and generator, I/O profile, preregistration, target bases) from the project revision and rejects working-tree changes. Targets share their pinned image and interpreter checksums through `extends` (`sites/targets/`), and the deployment profile adds the paths that differ per user. A draft experiment can be validated, planned and previewed; executing it needs a registered protocol or `--allow-draft`. Raw data goes to `experiments-raw-output/<experiment>/<node>/<execution-id>/` (outside Git) and each analysis to `experiments-results/<experiment>/<node>/<execution-id>/<analysis-id>/` (versioned).

## Add an experiment

1. Create `experiments/<id>/experiment.json` with the same `id`. Reference application manifests and levels from their catalogs.
2. Choose `design.source`: `planner` for a seeded randomized factorial (combinations that are invalid by design go in `exclusions`, with a reason), or `csv` with a generator under `design/` that writes `design.csv` into the directory it receives. `reprohpc experiment design experiments/<id>` exits with status 1 if the generator does not reproduce the committed CSV; `nix flake check` runs it for every generated design.
3. Write the preregistration in the research logbook (hypotheses, estimand, eligibility, analysis), commit it, name it in `protocol.preregistration` and set `protocol.status` to `registered`. ReproHPC records its SHA-256 with each execution, so record amendments and results in later entries.
