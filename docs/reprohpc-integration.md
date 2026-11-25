# ReproHPC execution for the stencil study

ReproHPC owns site and node detection, site admission policies, Slurm and OAR submissions, controls, clock calibration, plan generation, row checkpoints, publication and the base diagnostics. This repository supplies the CUDA applications, their manifests and catalogs, the metric catalog and extractor, the experiments and the domain analysis. [Architecture decisions](06-decisoes-e-pendencias.md#dec-064--políticas-de-site-e-capacidades-dos-schedulers) · [Scientific audit](reprohpc-scientific-audit.md)

ReproHPC is the `external/reprohpc` Git submodule. The flake builds the controller and worker from it, and the shell exports `REPROHPC_REVISION` only when the submodule checkout is clean and equals the committed gitlink. Publish the framework commit before updating the gitlink here. Consumer code imports only `reprohpc.api`.

```text
applications/<name>/application.json   entrypoint, preparation, artifacts, parameter domains, metrics
catalogs/, metrics/, sites/io/         strategy catalogs, metric catalog and extractor, PCAD publication rates
experiments/<id>/experiment.json       applications and levels, design, metrics, PCAD targets, analyses
experiments-raw-output/<id>/<node>/<execution-id>/                 raw evidence, outside Git
experiments-results/<id>/<node>/<execution-id>/<analysis-id>/      versioned scientific analyses
validations/<id>/experiment.json                                  technical validation definitions
validations-raw-output/ and validations-results/                   local raw and selected derived validation evidence
```

## Run an experiment

**Nix is required for this study** (DEC-072). The controller, the worker, the worker's Python and the images come from the pinned flake; the PCAD nodes, which have no Nix, receive those artifacts. `nix develop .#controller` exports `REPROHPC_WORKER`, `REPROHPC_WORKER_PYTHON_X86_64` and `REPROHPC_WORKER_PYTHON_AARCH64`, and sets `REPROHPC_REVISION` only for a clean submodule at the committed gitlink.

Operational paths live in [sites/deployment/pcad.json](../sites/deployment/pcad.json), [sites/deployment/pcad-validation.json](../sites/deployment/pcad-validation.json) and [sites/deployment/grid5000.json](../sites/deployment/grid5000.json), outside the scientific fingerprint: the remote checkout and bundle base, the image and interpreter archives, and the result and log directories. Without its profile a target fails to compile. Each target pins the SHA-256 of its image archive and of its worker interpreter, archive and binary. Stage the interpreters once beside the images, and check their SHA-256 on PCAD against the experiments:

```bash
# A Nix store path starts with its hash, so name each copy as the profile expects.
for python in "$REPROHPC_WORKER_PYTHON_X86_64" "$REPROHPC_WORKER_PYTHON_AARCH64"; do
  rsync -a "$python" "$PCAD_SSH_ALIAS:gpu-stencil-images/${python#/nix/store/*-}"
done
ssh "$PCAD_SSH_ALIAS" 'sha256sum gpu-stencil-images/cpython-*'
```

Open the pinned shell with `nix develop .#controller` and set `PCAD_SSH_ALIAS` to your login alias. Commit before running: ReproHPC reads the template, dispatcher, collector and extractor, and also every definition file (experiment, manifests, catalogs, CSV design and its generator, I/O profile, preregistration and the target bases in `sites/targets/`), from the project revision and rejects working-tree changes. The pinned image and interpreter checksums of each architecture live once in `sites/targets/stencil-<arch>.json`, which the targets `extends`. Each PCAD target stages a Git bundle from `runtime.bundle_base` (the commit already present in the cluster checkout) to `HEAD`.

```bash
nix develop .#controller
reprohpc experiment validate validations/publication-smoke --deployment sites/deployment/pcad-validation.json
reprohpc experiment command validations/publication-smoke --target tupi --deployment sites/deployment/pcad-validation.json
reprohpc experiment run validations/publication-smoke --target tupi --deployment sites/deployment/pcad-validation.json \
  --scheduler-host "$PCAD_SSH_ALIAS" --worker "$REPROHPC_WORKER" --embed-worker \
  --state results/tmp/publication-smoke-tupi --plan-csv results/tmp/publication-smoke-tupi.csv --dry-run
```

Field execution awaits explicit authorization (DEC-076). The `grace` target uses the aarch64 image archive. `publication-smoke` reproduces the treatments, seed and order of the EXP-20261118-02 pilot byte for byte (plan CSV `64e56289`). For PCAD `short`, the controller queries `sacctmgr` and requests the reported `MaxWall` as both Slurm `--time` and `--time-min`; the dry run performs the same read-only query. Before each session it reads the per-user execution and submission limits of the QoS, shared across partitions; `--chain` waits for capacity. `reprohpc status --state STATE` shows a deferral. [Slurm time limit and backfill floor](https://slurm.schedmd.com/sbatch.html#OPT_time-min) · [Slurm per-user QoS limits](https://slurm.schedmd.com/sacctmgr.html)

Select GPU control through `controls` in the experiment: `"calibrate_clock": true` with a `calibration_filter` verifies a stable lock under the planned loads, and `settings` can fix a graphics clock or clock pair. Check `nvidia-smi` readings and the verified receipt before using measurements. [PCAD control tools](https://gppd-hpc.inf.ufrgs.br/#orgd6f0ec9)

After a verified publication the worker marks the session `published` with its receipt hash, deletes the node-local scratch (`execution.scratch_retention: keep` preserves it) and makes the published directory read-only. Source checkout, container load, compilation, CTest and workloads run inside the verified allocation. Use `reprohpc image build --flake . --attribute container --output IMAGE.tar.gz` on a workstation or allocated compute node to package the pinned CUDA 12.9 recipe. The application's build identity includes template design, image identity, toolkit version and compiled binary hashes.

Since DEC-071, a personal deployment profile can supply the PCAD alias, account and paths without editing the experiment, and `reprohpc experiment doctor experiments/<id> --target T --deployment FILE` checks the frontend without submitting. `reprohpc results RUN --inventory` lists every started session, including unpublished ones. `reprohpc restore --journal FILE` inspects an interrupted control transaction from a new exclusive allocation on the same node, and `--apply` restores it with readback. The `publication-smoke` targets sample NVIDIA telemetry through NVML and record RAPL host energy as observational evidence. [Operations, recovery and provenance](../external/reprohpc/docs/contract.md#operations-recovery-and-provenance)

## Plan factors and recover rows

The executor's `plan.csv` is the authoritative order, seed and replicate map. The dispatcher translates each row into the native stencil schema to collect FP64 reference comparisons, CUDA timings and numerical evidence. It checks that every workload belongs to its application, the selected strategy is active, and the requested implementation belongs to its canonical strategy. Experiments select `precision` (historical identifiers) or `strategy_id` levels per application; ReproHPC checks them against the catalogs before planning. Workload records describing meshes, time steps and numerical inputs live in `applications/<name>/workloads/`. [Applications](../applications/README.md)

`execution.arguments` passes `--protocol=smoke`, `validation`, `acceptance`, `full` or `custom` to the dispatcher. These select native measurement and eligibility rules; the number of replicates belongs to the experiment design. Choose suitable treatment levels, a sentinel if the protocol requires one, and scientifically justified calibration workloads. A reordered and newly seeded design is a new collection protocol: keep it separate from the historical DEC-041/047 campaigns until paired equivalence has been measured.

For a short simulation with a longer measurement window, add `--region-seconds=2` and `--max-repetitions=100000` to the arguments. The native design records the cap. Each repetition restarts from the same state and contributes to the kernel region using the existing CUDA events. Validity still requires the planned region, and the simulation repeat count remains distinct from the scientific replicate and the Slurm session.

Since DEC-072, `publication-smoke`, `precision-tradeoff` and `grid5000-smoke` apply DEC-041 through the framework:
- `domain_unsupported` and `resource_unavailable` close a row as results;
- a second treatment failure returns `censored` or `failed_final`, and an invalid measurement in the two sessions DEC-041 allows returns `invalid_terminal`; these typed rows are collected, tabulated and exported with their status;
- a new failure still stops the session, and the next one repeats the row with its earlier attempts;
- an infrastructure failure gets one retry in the same session;
- the native runner repeats an invalid measurement up to three times;
- the calibrated experiments keep the first verified GPU lock for every execution, and `gpu_lock_mhz` enters the tables as a covariate.

`reprohpc experiment fetch DIR --target T --deployment PROFILE --from "$PCAD_SSH_ALIAS"` copies executions with verification, and `reprohpc experiment status DIR` summarizes them.

`reprohpc run --resume --state STATE` verifies previous receipts and continues from the first uncommitted row; `--chain MAX_SESSIONS` follows sequential scheduler sessions. Each `short` session requests the QoS `MaxWall` read at submission. Under the default pinned placement, every later session of an execution requests the node where its first session started, and the worker refuses any other node before writing. With `--chain` the controller submits each successor after the previous job ends, so it must stay connected or be resumed. `--node HOST --chain N --dependency-chain` instead queues the N sessions at once on the selected node, and a successor measures only after verifying that its predecessor published resumable progress. A failed row stops the collection (DEC-058 D8). On resume with automatic calibration, ReproHPC checks the same GPU, driver, power limit and prepared workload identity, then verifies the previous clock under load before accepting new rows. The application manifests declare the prepared artifacts (build products, native design and build identity), so later allocations restore them from a verified receipt instead of rebuilding. Under a forced termination, recover unpublished evidence from the original compute node in a new authorized allocation.

Since DEC-065, each verified checkpoint seals its rows, and a later failure in the same session revokes only the rows after it. A session that ended without a final publication blocks `--resume`. Either recover it on its node to keep every row that passed its checks, or resume with `--close-stranded` to accept only its verified checkpoints. A recovery after a later session publishes `evidence-SESSION/`, which never changes accepted rows. Each execution stays on the node where its first session ran (`placement: pinned`): the controller resubmits to that node, and the worker refuses another node, so a partition target such as `pcad/tupi` keeps one campaign per node. `precision-tradeoff` sets `"blocks": "atomic"`: a session accepts a replicate block only when it completes the whole block, and it ends at a block boundary when the next block does not fit the allocation. After preparation, the worker runs outside the workload cores and their SMT threads; `controller_placement` in each report records the CPUs. [Accepted progress](../external/reprohpc/docs/contract.md#accepted-progress-and-stranded-sessions) · [Resuming a chain](../external/reprohpc/docs/contract.md#resuming-a-chain)

## Verify and analyze

Fetch a finished validation with its deployment profile and run its declared analyses on the workstation.

```bash
RUN="validations-raw-output/publication-smoke/$NODE/$EXECUTION_ID"
reprohpc results "$RUN"
reprohpc experiment analyze validations/publication-smoke --run "$RUN" --analysis diagnostics-v1
reprohpc experiment analyze validations/publication-smoke --run "$RUN" --analysis factorial-input
```

Each analysis lands in the definition's results layout and refuses an existing destination. The builtin diagnostics (`diagnostics-v1` in the executed experiments, `diagnostics` in `precision-tradeoff`) verify the raw receipts, run the frozen extractor and render, per configuration, the sequence plot, histogram and normal Q-Q plot of each diagnostic metric the experiment selects. They keep invalid or missing observations in the tables and never exclude outliers automatically. `factorial-input` matches accepted rows to the plan and exports the native tables. Its `analysis.json` (schema 3) records the declared command, its project-relative arguments, the project revision, the input receipt hashes, the platform, the declared Python environment (`environment.txt`) and the SHA-256 of every output; records written before DEC-065 still carry the workstation's absolute paths. Run analyses meant for the record with `--require-clean`. The builtin tables also carry `attempt_id`, `treatment_id`, `gpu_uuid`, a `reason` for each invalid or missing value, and `reconciliation.csv` with the state of every planned row (columns in ReproHPC's `schemas/tables-1.json`). The sequence plot shows chronological observations and session boundaries; histograms describe the marginal distribution; normal Q-Q plots flag departures from that reference distribution. The current factorial model expects one campaign per node. Audit exact artifact hashes and eligibility before quantitative comparisons. [Factorial analysis](../analysis/factorial/run_analysis.R)

## Publication limits and official results

PCAD workers collect on node scratch and publish immutable directories under the shared project path. ReproHPC adjusts the walltime reserve from the bytes and files observed, per-treatment forecasts and verified publication phase timings. The PCAD profile (`sites/io/pcad-home.json`) starts at 4 MiB/s for each shared-storage phase and 20 MiB/s for source hashing. It caps in-allocation publication at 300 s and uncommitted work at 1800 s, and publishes a verified checkpoint every 900 s between trials (DEC-061), so a session keeps measuring until its walltime instead of ending at the cap. `sites/io/pcad-home-smoke.json` commits every 5 s so the smoke exercises checkpoints. The 50% volume and 20% time margins are floors. These settings require I/O qualification under representative concurrent load before scientific use. For qualification, vary files and bytes for light and heavy workloads, measure local hash, durable write and verification on both families, and record reserve overruns, unpublished exposure, queue churn and GPU time spent closing. Compare the fixed floor and adaptive admission on the same frozen plans across multiple time windows. Retain the measured profile and logs with each run.

The integrated scientific cohort starts with explicitly registered `full` campaigns under a frozen experimental plan. Require the two published commits, the driver and image identity, verified controls and receipts, and the 15 approved replicate blocks for that protocol. Retain the planned and actual order, input digests, numerical reference metadata, all required accuracy fields and raw timing/telemetry. Promoting a campaign also requires independent custody, a checksum-verified raw copy on the workstation, and a reviewed eligibility record. Smoke and qualification runs remain operational evidence. Archived reports and raw data keep their original classification.

Only the new shared raw root and project-local log path are used for new PCAD executions. Keep the existing image cache and legacy output in place during cutover. Inventory legacy path ownership and consumers, verify that its jobs and dependency chains are terminal, then verify a copy against its original manifests before archiving project-owned legacy paths. Keep external resources such as `RTM-NVIDIA` outside the migration. The cluster checkout can continue developing because each experiment stages its own frozen source, and the legacy commit remains available for reproducing its protocol.

## Historical evidence and validation boundaries

The former PCAD orchestration, experiment definitions and tests are reproducible from the previous contract revision `c216ebc`. Use a detached worktree for a historical protocol. Archived designs and sidecars keep their original bytes and can be read without a historical checkout. Earlier receipts remain readable by the analysis adapter. [Archived designs](../research-logbook/artifacts/designs/README.md) · [Earlier PCAD validation record](../research-logbook/experiments/EXP-20261117-02-reprohpc-migration.md)

Grid'5000 support (OAR job staging and walltime warning, the `grid5000` control backend, Kadeploy provisioning and deployed-node runs) is covered by local tests only (DEC-062). Live validation stays PCAD-only until it is authorized. The deployment smoke targets a `chuc` node, with a provisioning script adapted from a colleague's Kadeploy postinstall. Scheduler acceptance establishes admission. The worker verifies the actual allocation, and hardware controls and resume require eligible measurements from that node. [Deployment smoke](../validations/grid5000-smoke/README.md) · [Grid'5000 guide](grid5000-operational-and-experimental-guide.md)

## Verification record

The phase 0 ReproHPC pin passed Linux and Nix CI, and the stencil controller passed 217 tests and four subtests with that pin. Two `publication-smoke` runs on `tupi4` accepted phase 0 in the field by publishing verified receipts and releasing scratch. They also verified three checkpoints sharing files through hard links on the PCAD home and a calibrated graphics lock. An independent reduction study verified four paired blocks and its diagnostic PDFs. A controlled local warning preserved the checkpoint and the original plan across sessions. The publication field record includes the first Grace result, the resulting correction and the accepted replacement jobs. [Phase 0 acceptance](../research-logbook/experiments/EXP-20261118-04-reprohpc-phase0-acceptance.md) · [Publication validation](../research-logbook/experiments/EXP-20261118-03-reprohpc-publication.md)

The CPU numeric comparison and third-party integrity checks passed. The CUDA OCI derivations matched the baseline for both x86_64 and aarch64. The x86_64 image built, passed the ReproHPC archive check and imported the portable worker at `/opt/reprohpc`. Checkpoint continuation now preserves the verified build outputs across allocations. [Initial runtime evidence](../research-logbook/experiments/EXP-20261118-01-reprohpc-runtime.md)

The earlier follow-up verified the live short limits, CUDA preparation, CPU controls and loaded GPU graphics clock on Tupi. The second allocation restored the first build, reverified the clock and completed the original four-row plan. The subsequent Grace job 838550 completed with four verified rows, and its archive was imported on the workstation. [Earlier Tupi checkpoint record](../research-logbook/experiments/EXP-20261118-02-reprohpc-field-followup.md#published-preparation-snapshots)
