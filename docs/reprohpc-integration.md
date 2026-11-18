# ReproHPC execution for the stencil study

The pinned Nix controller and portable worker run the experiment from command-line flags. ReproHPC owns site and node detection, Slurm submissions, controls, clock calibration, ordered CSV generation, row checkpoints and publication. This repository supplies CUDA applications, approved scientific workload and strategy catalogs, the execution template, and analysis. [Scientific audit](reprohpc-scientific-audit.md)

ReproHPC is the `external/reprohpc` submodule. The flake builds the controller and worker from it, and the shell exports `REPROHPC_REVISION` only when the submodule checkout is clean and equals the committed gitlink. Commit framework changes in the submodule first, then record the new gitlink here. Consumer code imports only `reprohpc.api`.

## Run a PCAD pilot

Start from the repository root on an authorized workstation. Open the pinned Nix shell with `nix develop .#controller`. Set `PCAD_SSH_ALIAS` to your configured login alias. The following command generates a plan and a Slurm preview for Tupi. It chooses two compatible workload cases, two precision levels and two replicate blocks.

```bash
nix develop .#controller
mkdir -p results/tmp
reprohpc run --name stencil-publication-pilot --site pcad --node tupi4 --mode batch --scheduler-host "$PCAD_SSH_ALIAS" --embed-worker \
  --qos short --gpus 1 --cpus 4 --exclusive --controls pcad \
  --template workloads/stencil.sh --stage workloads/stencil_dispatch.py \
  --stage workloads/stencil-collect.sh --stage workloads/stencil_extract.py \
  --result-contract workloads/stencil-results.json --io-profile workloads/pcad-io-pilot.json \
  --signal-before-s 300 --flush-margin-s 90 \
  --prepare --prepare-timeout-s 600 --prepared-identity stencil-build.json --timeout-s 180 \
  --source '~/gpu-stencil-precision-analysis' --revision "$(git rev-parse HEAD)" \
  --image gpu-stencil-env:nixpkgs-6f06d20 \
  --image-archive '~/gpu-stencil-images/gpu-stencil-env-nixpkgs-6f06d20.tar.gz' \
  --arg=--protocol=smoke --arg=--region-seconds=2 --arg=--max-repetitions=100000 \
  --factor 'precision=["fp32","fp64"]' --seeds paired --seed 20261118 --replicates 2 \
  --case '{"application":"fletcher","workload_id":"fl-tti-unified-smoke"}' \
  --case '{"application":"hotspot3d","workload_id":"hs3d-unified-smoke"}' \
  --artifact stencil/runs.csv --artifact stencil/campaign.json --artifact stencil/MANIFEST.sha256 \
  --results-dir '~/gpu-stencil-precision-analysis/experiments-raw-output' \
  --log-dir '~/gpu-stencil-precision-analysis/.reprohpc/logs/slurm' \
  --plan-csv results/tmp/stencil-smoke.csv --state results/tmp/stencil-smoke --dry-run
```

Omit `--dry-run` after review. For Grace choose `--node grace1` or `--node grace2` and the aarch64 image archive. Select a named GPU policy with `--controls pcad`. Add `--calibrate-clock` to verify a stable lock under planned workloads. Choose representative levels using `--calibration-filter` for large designs and allow time for the calibration. Choose a common fixed graphics clock or clock pair with `--control 'gpu_clock_mhz={"value":1800,"baseline":"default"}'` and optionally `gpu_memory_mhz` when that exact clock pair is part of the protocol. Check `nvidia-smi` readings and the verified receipt before using measurements. [PCAD control tools](https://gppd-hpc.inf.ufrgs.br/#orgd6f0ec9)

For PCAD `short`, the controller queries `sacctmgr` and requests the reported `MaxWall` as both Slurm `--time` and `--time-min`. The dry run performs the same read-only query. The batch job releases its allocation after publishing the final receipt and exiting. [Slurm time limit and backfill floor](https://slurm.schedmd.com/sbatch.html#OPT_time-min)

For each PCAD batch session with a selected QoS, ReproHPC reads the current per-user execution and submission limits. Jobs in the same QoS share the user's quota across Tupi, Grace and other partitions. Slurm controls when queued jobs start. If all submission slots are in use, `--chain` waits for capacity and rechecks the live limits. Use `reprohpc status --state STATE` to see the deferral. Without a running chain, use `reprohpc run --resume --state STATE` to retry. The wait preserves the checkpoint and planned rows. [Slurm per-user QoS limits](https://slurm.schedmd.com/sacctmgr.html)

Stage the templates and extractor from a clean checkout at the intended stencil SHA. With `--revision`, ReproHPC rejects any staged file that differs from that commit and records the staged provenance. `--allow-unrevisioned-stage` exists for exploratory work only. After a verified publication the worker marks the session `published` with its receipt hash, deletes the node-local scratch (`--scratch-retention keep` preserves it) and makes the published directory read-only. The Nix shell records the ReproHPC revision. The source revision must be accessible from the allocated node. Supply an incremental Git bundle with `--stage source.bundle --source-bundle source.bundle` after verifying that the node's source has the prerequisite commit. For larger bundles use authorized shared storage and set its path with `--source-bundle`. Source checkout, container load, compilation, CTest and workloads run inside the verified allocation. Use `reprohpc image build --flake . --attribute container --output IMAGE.tar.gz` on a workstation or allocated compute node to package the pinned CUDA 12.9 recipe. The application's build identity includes template design, image identity, toolkit version and compiled binary hashes.

## Plan factors and recover rows

The executor's `plan.csv` is the authoritative order, seed and replicate map. The template translates the plan into the native stencil schema to collect FP64 reference comparisons, CUDA timings and numerical evidence. It checks that every workload belongs to its application, the selected strategy is active, and the requested implementation belongs to its canonical strategy. Use `--factor strategy_id=...` or the historical `precision` identifiers. Use `--case` for separate compatible factor levels for each application. Workload records describe meshes, time steps and numerical inputs in [workloads](../workloads/README.md).

The template accepts `--arg=--protocol=smoke`, `validation`, `acceptance`, `full` and `custom`. These flags select native measurement and eligibility rules. The `full` protocol checks the approved 15 replicates. Choose suitable treatment levels, a sentinel if the protocol requires one, and scientifically justified calibration workloads. The reordered and newly seeded design constitutes a new collection protocol. Keep it separate from historical DEC-041/047 campaigns until paired equivalence has been measured.

For a short simulation with a longer measurement window, set `--arg=--region-seconds=2 --arg=--max-repetitions=100000`. The native design records the cap. Each repetition restarts from the same state and contributes to the kernel region using the existing CUDA events. Validity still requires the planned region, and the simulation repeat count remains distinct from the scientific replicate and the Slurm session.

`reprohpc status --state STATE` checks the recorded attempt. `reprohpc run --resume --state STATE` verifies previous receipts and continues from the first uncommitted row. Use `--chain MAX_SESSIONS` for sequential scheduler continuation, and `--rows-per-session` when a protocol needs an explicit row limit. On resume with automatic calibration, ReproHPC checks the same GPU, driver, power limit and prepared workload identity, then verifies the previous clock under load before accepting new rows. Under a forced termination, recover unpublished evidence from the original compute node in a new authorized allocation.

For continuation, append the following options to the pilot command. The framework publishes the build products and native design on the first allocation. Subsequent allocations restore them from a verified receipt, generate a fresh runtime checkout and verify the same prepared identity before measuring.

```bash
--prepared-artifact stencil-build.json --prepared-artifact 'stencil-layout/*' \
--prepared-artifact 'source/build/*/fletcher*/fletcher_CUDA' \
--prepared-artifact 'source/build/*/hotspot3d' --prepared-artifact 'source/build/*/stencil_compare' \
--prepared-artifact 'source/build/*/CMakeCache.txt' --prepared-artifact 'source/build/*/tested-binaries.sha256' \
--prepared-artifact 'source/build/*/generated/git_info.hpp'
```

## Verify and analyze

Copy a finished execution directory from the PCAD project to the workstation with the approved transfer path. Keep the relative experiment, node and execution ID in both roots: raw data in `experiments-raw-output/<experiment>/<node>/<execution-id>/` and each analysis in `experiments-results/<experiment>/<node>/<execution-id>/<analysis-id>/` (DEC-058 D4). Processed results of new experiments are versioned in Git; raw data stays outside Git. Workstation ingestion verifies raw receipts and runs the frozen stencil extractor. The stencil result contract selects `kernel_time_per_sim_s`, the kernel execution time per simulation in seconds, as its sole diagnostic metric. ReproHPC generates the sequence plot, histogram and normal Q-Q plot for that metric in each configuration. It retains invalid or missing observations in the tables and never excludes outliers automatically. Run scientific consolidation separately using the study's native accuracy and performance data. [Stencil result contract](../workloads/stencil-results.json)

```bash
RUN_DIRECTORY="experiments-raw-output/$EXPERIMENT/$NODE/$EXECUTION_ID"
RESULT_DIRECTORY="experiments-results/$EXPERIMENT/$NODE/$EXECUTION_ID"
reprohpc results "$RUN_DIRECTORY"
reprohpc ingest "$RUN_DIRECTORY" --into "$RESULT_DIRECTORY/diagnostics-v1" --extractor workloads/stencil_extract.py
python3 analysis/factorial/consolidate_reprohpc.py "$RUN_DIRECTORY" --into "$RESULT_DIRECTORY/factorial-input"
```

The sequence plot shows chronological observations and visible session boundaries. Histograms describe the marginal distribution, and normal Q-Q plots flag departures from that reference distribution. Use the index to inspect missing or small groups before interpreting either shape. Consolidation matches accepted rows to the generated plan and publishes the native CSV and its metadata with the analysis tables. It retains failed or unpublished attempts in the provenance. Use `--include-validation` to export smoke or acceptance measurements to a separate destination. The current factorial model expects one campaign per node. Keep independent campaigns separate until the model explicitly represents them. Audit exact artifact hashes and eligibility before quantitative comparisons. [Factorial analysis](../analysis/factorial/run_analysis.R)

## Publication limits and official results

PCAD workers collect on node scratch and publish immutable directories under the shared project path. ReproHPC adjusts the walltime reserve from the bytes and files observed, per-treatment forecasts and verified publication phase timings. The pilot profile starts at 4 MiB/s for each shared-storage phase and 20 MiB/s for source hashing. It caps in-allocation publication at 300 s and the measurement window including reserved publication at 1800 s. The 50% volume and 20% time margins are floors. These settings require I/O qualification under representative concurrent load before scientific use. For qualification, vary files and bytes for light and heavy workloads, measure local hash, durable write and verification on both families, and record reserve overruns, unpublished exposure, queue churn and GPU time spent closing. Compare the fixed floor and adaptive admission on the same frozen plans across multiple time windows. Retain the measured profile and logs with each run.

The integrated scientific cohort starts with explicitly registered `full` campaigns under a frozen experimental plan. Require the two published commits, the driver and image identity, verified controls and receipts, and the 15 approved replicate blocks for that protocol. Retain the planned and actual order, input digests, numerical reference metadata, all required accuracy fields and raw timing/telemetry. Promoting a campaign also requires independent custody, a checksum-verified raw copy on the workstation, and a reviewed eligibility record. Smoke and qualification runs remain operational evidence. Archived reports and raw data keep their original classification.

Only the new shared raw root and project-local log path are used for new PCAD executions. Keep the existing image cache and legacy output in place during cutover. Inventory legacy path ownership and consumers, verify that its jobs and dependency chains are terminal, then verify a copy against its original manifests before archiving project-owned legacy paths. Keep external resources such as `RTM-NVIDIA` outside the migration. The cluster checkout can continue developing because each experiment stages its own frozen source, and the legacy commit remains available for reproducing its protocol.

## Historical evidence and validation boundaries

The former PCAD orchestration, experiment definitions and tests are reproducible from the previous contract revision `c216ebc`. Use a detached worktree for a historical protocol. Archived designs and sidecars keep their original bytes and can be read without a historical checkout. Earlier receipts remain readable by the analysis adapter. [Archived designs](../research-logbook/artifacts/designs/README.md) · [Earlier PCAD validation record](../research-logbook/experiments/EXP-20261117-02-reprohpc-migration.md)

Grid'5000 remains covered by local scheduler contracts. Live validation is PCAD-only. A site-capability check or accepted job establishes admission. Hardware controls and resume require eligible measurements from the allocated node. [Grid'5000 guide](grid5000-operational-and-experimental-guide.md)

## Verification record

The current ReproHPC pin passed Linux and Nix CI, and the stencil controller passed 194 tests and four subtests with the published pin. An independent reduction study verified four paired blocks and its diagnostic PDFs. A controlled local warning preserved the checkpoint and the original plan across sessions. The publication field record includes the first Grace result, the resulting correction and the accepted replacement jobs. [Publication validation](../research-logbook/experiments/EXP-20261118-03-reprohpc-publication.md)

The CPU numeric comparison and third-party integrity checks passed. The CUDA OCI derivations matched the baseline for both x86_64 and aarch64. The x86_64 image built, passed the ReproHPC archive check and imported the portable worker at `/opt/reprohpc`. Checkpoint continuation now preserves the verified build outputs across allocations. [Initial runtime evidence](../research-logbook/experiments/EXP-20261118-01-reprohpc-runtime.md)

The earlier follow-up verified the live short limits, CUDA preparation, CPU controls and loaded GPU graphics clock on Tupi. The second allocation restored the first build, reverified the clock and completed the original four-row plan. The subsequent Grace job 838550 completed with four verified rows, and its archive was imported on the workstation. [Earlier Tupi checkpoint record](../research-logbook/experiments/EXP-20261118-02-reprohpc-field-followup.md#published-preparation-snapshots)
