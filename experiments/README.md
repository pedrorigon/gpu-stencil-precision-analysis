# Experiments

Each directory is one versioned experiment (`reprohpc.experiment/2`, DEC-058). It selects applications from [applications/](../applications/README.md), their levels, metrics from [metrics/catalog.json](../metrics/catalog.json), a design, PCAD or Grid'5000 targets and analyses. Shared scripts, catalogs and analysis code stay outside the experiment, so a new experiment is configuration only.

| Experiment | Status | Use | Design | Purpose |
|---|---|---|---|---|
| [precision-tradeoff](precision-tradeoff/README.md) | draft | scientific | R generator, 270 rows, atomic blocks | Performance and fidelity of reduced-precision strategies; awaits preregistration |
| [precision-replication-pilot](precision-replication-pilot/README.md) | draft | exploratory | 108 rows in 6 atomic blocks | Estimate session-by-treatment and residual variance for D4 |
| [_archive](_archive/README.md) | historical | | | Exact generators of the archived DEC-028 to DEC-047 designs |

ReproHPC smokes and instrumentation checks are in [validations/](../validations/README.md).

## Workflow

```bash
nix develop .#controller
deployment=sites/deployment/pcad.json
experiment=experiments/precision-tradeoff
reprohpc experiment validate "$experiment" --deployment "$deployment"
reprohpc experiment plan "$experiment" --target tupi --deployment "$deployment" --estimate
reprohpc experiment run "$experiment" --target tupi --deployment "$deployment" \
  --scheduler-host "$PCAD_SSH_ALIAS" --embed-worker --dry-run
reprohpc experiment status "$experiment"
```

Commit before running: ReproHPC reads the staged scripts and every definition file (experiment, manifests, catalogs, CSV design and generator, I/O profile, preregistration, target bases) from the project revision and rejects working-tree changes. Targets share their pinned image and interpreter checksums through `extends` (`sites/targets/`), and the deployment profile adds the paths that differ per user. A draft experiment can be validated, planned and previewed; executing it needs a registered protocol or `--allow-draft`. Raw data goes to `experiments-raw-output/<experiment>/<node>/<execution-id>/` (outside Git) and each analysis to `experiments-results/<experiment>/<node>/<execution-id>/<analysis-id>/` (versioned).

See the [custody policy](../docs/campanhas.md) for publication of verified registered scientific runs via Git LFS.

## Add an experiment

1. Create `experiments/<id>/experiment.json` with the same `id`. Reference application manifests and levels from their catalogs.
2. Choose `design.source`: `planner` for a seeded randomized factorial (combinations that are invalid by design go in `exclusions`, with a reason), or `csv` with a generator under `design/` that writes `design.csv` into the directory it receives. `reprohpc experiment design experiments/<id>` exits with status 1 if the generator does not reproduce the committed CSV; `nix flake check` runs it for every generated design.
3. Write the preregistration in the research logbook (hypotheses, estimand, eligibility, analysis), commit it, name it in `protocol.preregistration` and set `protocol.status` to `registered`. ReproHPC records its SHA-256 with each execution, so record amendments and results in later entries.
