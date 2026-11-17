# EXP-20261117-02 — ReproHPC migration validation

**Preregistered** 2026-11-17, America/Sao_Paulo.

## Before execution

**Purpose.** Verify that a standalone ReproHPC worker can collect native stencil evidence through Slurm in a fresh sandbox, with the expected CUDA 12.9 software and hardware. This is an engineering experiment. Its primary outcome is protocol integrity.

**Hypothesis.** At each PCAD target, a small randomized two-block validation crosses application (Fletcher and HotSpot3D) and precision (FP32 and FP64). Each outer trial selects native replicate 1 so the native runner retains its accuracy phase. Both outer blocks use the same deterministic stencil input and a fresh process. Every valid trial should have the declared affinity, one accepted native row and the raw evidence needed to verify identity, correctness and native CUDA timing. The requested CPU governor must pass per-policy readback and restoration. Process NUMA binding is optional and its measured status is reported.

**Controls and criteria.** Submit one exclusive single-node job per family in short QoS, request one GPU and two logical CPUs, and avoid the existing tupi6 and grace2 campaigns. Use the operational image appropriate to the actual compute architecture. Build and tests run in the allocated node. Store native CSV, campaign metadata, native artifact checksums and ReproHPC receipt. Reject job aborts, unverified essential controls, missing artifacts and invalid stencil rows. Count eligibility and checksum consistency across both blocks. Report positive and negative evidence by node. An optional control is a measured condition rather than a default claim.

**Analysis.** Verify the receipt and every declared output. Check design order, coverage, seeds, scheduler identity and complete blocks. Summarize native kernel time per treatment and relative dispersion when two values exist. These two blocks share one allocation and cannot estimate cross-job variance, causal migration effects or speedup with inferential uncertainty. A second independent campaign with equivalent old/new protocols is needed for those conclusions.

Sources. [Scientific audit](../../docs/reprohpc-scientific-audit.md) · [Native analysis protocol](../../docs/09-plano-de-analise.md)

## After execution

Record scheduler ID and observed state, the tested hashes, results and remaining evidence after the attempts end or a resource blocker is established.
