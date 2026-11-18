# EXP-20261117-02 — ReproHPC migration validation

**Preregistered** 2026-11-17, America/Sao_Paulo.

## Before execution

**Purpose.** Verify that a standalone ReproHPC worker can collect native stencil evidence through Slurm in a fresh sandbox, with the expected CUDA 12.9 software and hardware. This is an engineering experiment. Its primary outcome is protocol integrity.

**Hypothesis.** At each PCAD target, a small randomized two-block validation crosses application (Fletcher and HotSpot3D) and precision (FP32 and FP64). Each outer trial selects native replicate 1 so the native runner retains its accuracy phase. Both outer blocks use the same deterministic stencil input and a fresh process. Every valid trial should have the declared affinity, one accepted native row and the raw evidence needed to verify identity, correctness and native CUDA timing. The requested CPU governor must pass per-policy readback and restoration. Process NUMA binding is optional and its measured status is reported.

**Controls and criteria.** Submit one exclusive single-node job per family in short QoS, request one GPU and two logical CPUs, and avoid the existing tupi6 and grace2 campaigns. Use the operational image appropriate to the actual compute architecture. Build and tests run in the allocated node. Store native CSV, campaign metadata, native artifact checksums and ReproHPC receipt. Reject job aborts, unverified essential controls, missing artifacts and invalid stencil rows. Count eligibility and checksum consistency across both blocks. Report positive and negative evidence by node. An optional control is a measured condition rather than a default claim.

**Analysis.** Verify the receipt and every declared output. Check design order, coverage, seeds, scheduler identity and complete blocks. Summarize native kernel time per treatment and relative dispersion when two values exist. These two blocks share one allocation and cannot estimate cross-job variance, causal migration effects or speedup with inferential uncertainty. A second independent campaign with equivalent old/new protocols is needed for those conclusions.

Sources. [Scientific audit](../../docs/reprohpc-scientific-audit.md) · [Native analysis protocol](../../docs/09-plano-de-analise.md)

## After execution

### Local verification

The ReproHPC suite passed 52 tests, including complete shell batch worker simulations for Slurm and OAR. Its installed wheel passed 339 consumer runner and analysis tests. The host comparator passed 26 checks. The standalone local example completed four counterbalanced blocks, eight trials and a verified archive with 102 files. These are software and synthetic scheduler checks.

### PCAD submission and resource blocker

Slurm 23.02.6 reported exclusive partitions with a 24-hour maximum and a four-hour maximum for short QoS. It accepted a 15-minute validation request in each family, with one GPU and two CPUs. The first validation submissions, 838474 and 838475, were replaced while still pending after the local contract check found two native rows per treatment. The corrected adapter selects the one native row with accuracy enabled. Both replaced jobs show CANCELLED and zero elapsed time. The pre-existing campaigns use their original checkout at d285fc3.

This pair used stencil commit `e148bdf549be362b39537afccbe89cabb31ecb7b` and ReproHPC commit `3b130b0fb84c4a83dc908e7961e2c962237bbf2e`. The worker SHA-256 was `6a7f98028d7fd31a563e90a0ffa0dfd0cfe66e84d0f7ddee6732a0c1ee83d72a`.

| Family | Slurm job | Observed at 20:52 BRT on 2026-11-17 | Evidence still needed |
|---|---|---|---|
| Tupi | `838476` | PENDING (Resources), zero elapsed, no assigned node or start estimate | Full native validation and controls |
| Grace | `838477` | PENDING (Resources), zero elapsed, no assigned node. Provisional Slurm estimate 21:51 BRT | Full native validation and controls |

The workstation keeps the submission receipts under `results/tmp/reprohpc-pcad/`. The controller state directories are named `tupi-state` and `grace-state`. On successful collection the worker publishes one archive, checksum and receipt under the configured durable results directory. The source sandbox and intermediate storage are on the allocated node.

### Worker failure and corrected submission on 2026-11-17

Slurm recorded job 838476 on tupi2 as FAILED, exit `2:0`, after 1 second. Job 838477 on grace1 failed with exit `2:0` after 15 seconds. Both batch logs contain `Slurm allocation has an unexpected partition`. In captured Slurm output, `AllocNode:Sid` follows `Partition`. The original key parser added the colon-bearing field to the preceding partition value. The corrected parser recognizes `AllocNode:Sid` and related Slurm fields. The local regression checked the captured record and the automated Slurm contract covered the same field shape. Both failed allocations produced zero stencil trials.

The replacements use stencil revision `c0e6ca0` and ReproHPC revision `6233902a079812932ca3a621087aee602c99ae82`. Their embedded worker SHA-256 is `e7e31c93a188902433868b69f29dc69589f49be26370e8d5d704a8a0302d4e73`. Both came from the new stencil entry point. The workload and preregistered treatment design are identical to the previous attempts. The submission ledgers for those two revisions are in the directory identified by `results/tmp/reprohpc-pcad/corrected-validation-path` on the workstation.

| Family | Slurm job | Observed at 21:18 BRT | Compute evidence |
|---|---|---|---|
| Tupi | `838482` | PENDING (Resources), zero elapsed, no assigned node | Awaiting allocation |
| Grace | `838481` | PENDING (Resources), zero elapsed, grace1 requested | Awaiting allocation |

### Grace allocation, build correction and publication recovery

Job 838481 ran on grace1 for 25 seconds and exited `1:0`. The verified archive SHA-256 was
`3dfb9799f81d1ae83e1fc14212d701ef09489e2709f6f65382834ee7ae24be5d`. The allocated host and partition
were verified. The CUDA 12.9.86 compiler and `stencil_compare` were available. The build stopped at
the nonexistent CMake target `fletcher_fp32`. No measurement trial launched. The correct CMake target
for the FP32 executable is `fletcher`. The adapter regression now checks its smoke targets against
the project configuration.

The next pair used consumer `ee2cb3f60c520b209110722902c751cc2971adda` and the same `6233902` worker.
Job 838485 ran on grace1 for 4 minutes 32 seconds and then failed with exit `2:0`. It reached the
publication step, where the previous worker rejected a directory alias at
`trials/b0001-c0001-r001/stencil/references/fl-tti-unified-smoke/a1/states`. The node-local workspace
contains reference artifacts. The durable destination had `started.json` and lacked a final receipt
when checked. Trial coverage, measured values and control restoration await receipt verification.

The `96a617a` artifact publisher records safe relative aliases alongside their canonical regular files.
A local test reproduces the accepted directory layout and rejects aliases into the excluded workspace.
Grace recovery job `838489` requests ten minutes on grace1 without a GPU request. It publishes the
original session from scratch and leaves the old report and run identity in place. The recovery uses
the exact original experiment configuration and preserves its recorded treatments.

| Family | Slurm job | Meaning |
|---|---|---|
| Grace | `838489` | Read and publish the retained artifacts from job 838485 in a fresh allocation |
| Tupi | `838482` | Older queued revision. It includes the Slurm fix and precedes the CMake correction |
| Tupi | `838486` | Queued CMake correction. Its embedded worker precedes the alias fix |

The workstation records the source ledgers under `results/tmp/reprohpc-pcad/build-validation-path`
and `results/tmp/reprohpc-pcad/recovery-validation-path`. If recovery succeeds, verify and summarize
the original session, including any invalid or incomplete trials. Terminal failure in Slurm remains
part of the original job record even if its retained measurements are recovered.

At 21:41 BRT, jobs 838482, 838486 and 838489 remained pending with zero elapsed time. The latest
local revisions passed 57 framework tests and 346 consumer runner and analysis tests using the
rebuilt wheel. The full controlled preview mapped 15,360 native rows to 120 consecutive blocks.
The preview and downloaded failed-build receipt provide no estimate of performance or parity.

### Recovered Grace evidence

Slurm recorded job 838489 as COMPLETED on grace1, exit `0:0`, after 16 seconds. The recovered
archive for job 838485 has SHA-256 `8fac57f189ca1d3a7f41e5bc8845019b337afc2dc4e252c871a9681aaf871c65`.
The 1,073 manifest entries and trial artifact hashes were verified locally. The receipt contains eight
attempted trials and zero complete blocks. Each trial's native
runner finished with exit code 0 and recorded one `ok`, `valid=True` row. The worker classified all
eight as protocol-invalid because telemetry reported foreign GPU compute processes. The scheduler
granted an exclusive node. The receipt verifies governor application and restoration, and reports
successful child CPU affinity and process NUMA placement. The previous worker version could miss its
own Slurm cgroup marker. A later regression covers the corrected pattern. This archive alone cannot
identify the reported processes, so the eight timings remain excluded and the protocol must be retested.

### Interpretation and next evidence

Scheduler discovery, admission, CUDA workload execution and one verified recovery were observed directly. Eligibility still depends on validating the corrected GPU exclusivity check and collecting complete blocks in both partitions. Inter-allocation repeatability and a paired legacy/new comparison need independent allocations and a separate protocol. [Integration report and artifact checks](../../docs/reprohpc-integration.md)
