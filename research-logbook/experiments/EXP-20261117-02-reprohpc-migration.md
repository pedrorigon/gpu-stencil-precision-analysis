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

The current validation targets use stencil commit `e148bdf549be362b39537afccbe89cabb31ecb7b` and ReproHPC commit `3b130b0fb84c4a83dc908e7961e2c962237bbf2e`. The worker SHA-256 is `6a7f98028d7fd31a563e90a0ffa0dfd0cfe66e84d0f7ddee6732a0c1ee83d72a`.

| Family | Slurm job | Observed at 20:52 BRT on 2026-11-17 | Evidence still needed |
|---|---|---|---|
| Tupi | `838476` | PENDING (Resources), zero elapsed, no assigned node or start estimate | Full native validation and controls |
| Grace | `838477` | PENDING (Resources), zero elapsed, no assigned node. Provisional Slurm estimate 21:51 BRT | Full native validation and controls |

The workstation keeps the two submission receipts under `results/tmp/reprohpc-pcad/`. The controller state directories are named tupi-state and grace-state under the active path. On successful collection the worker publishes one archive, checksum and receipt under the configured durable results directory. The source sandbox and intermediate storage are on the allocated node.

### Interpretation and next evidence

Scheduler discovery and admission were observed directly. Zero GPU trials were observed in this audit window. Build, driver behavior, process placement, governor application and restoration, native accuracy, deterministic hash agreement and timing dispersion consequently await compute evidence. The prepared summary checks the archived native data without extracting the workspace. Inter-allocation repeatability and a paired legacy/new comparison need additional allocations and a separate protocol. [Integration report and artifact checks](../../docs/reprohpc-integration.md)
