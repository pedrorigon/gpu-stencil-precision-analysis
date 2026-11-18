# Stencil precision study

This experiment selects Fletcher and HotSpot3D designs and tests them on the declared PCAD hardware.
Its settings, design, workload adapter and analysis live in this directory. ReproHPC owns the controller
and compute worker. The stencil kernels, application catalogs and plotting theme serve multiple studies.
The former design, platform and factorial analysis paths are compatibility links to the files here.

| File | Responsibility |
|---|---|
| [`reprohpc.json`](reprohpc.json) | Registers the experiment directory with the generic CLI. |
| [`study.json`](study.json) | Identifies the designs, shared ReproHPC site targets, requested resources and migration-smoke factors. |
| [`configure.py`](configure.py) and [`batch_plan.py`](batch_plan.py) | Verify the committed design and map native rows to ordered batches. |
| [`design/`](design/) and [`platforms/`](platforms/) | R design generator, frozen CSVs and sidecars, and the native Tupi and Grace measurement profiles. |
| [`stencil_workload.py`](stencil_workload.py) | Stages source revision, verifies CUDA 12.9, builds, tests and invokes the native instrumentation. |
| [`migration-smoke-controls.json`](migration-smoke-controls.json) and [`pcad-cpu-controls.json`](pcad-cpu-controls.json) | Describe the smoke and the explicit CPU control protocol. |
| [`analysis/`](analysis/) | Verifies the study's receipts and holds the R analysis and reporting pipeline. |

From the project root, open `nix develop .#controller`. The shell provides the locked CLI, worker and
site profiles through `REPROHPC_PROFILES`. Selecting `--partition` chooses the framework's site profile.
The study adds its native CUDA settings and explicit control policy. The frozen configuration records
both profile checksums. Preview the preregistered migration smoke before submitting.

```bash
study=experiments/stencil-precision
reprohpc run "$study" --scheduler-host "$PCAD_SSH_ALIAS" --embed-worker \
  --controls "$study/migration-smoke-controls.json" --state results/tmp/stencil-smoke --dry-run \
  -- --set migration-smoke --partition tupi --walltime-s 900
```

Omit `--dry-run` to submit the reviewed configuration. Use `reprohpc status --state STATE` and
`reprohpc run --resume --state STATE` for the original controller state. For a full or validation design,
pass the chosen node and a suitable walltime. The experiment source must contain the committed study
definition and be available on the selected compute node or supplied as a Git bundle.
[Nix setup, frozen JSON and PCAD evidence](../../docs/reprohpc-integration.md)
