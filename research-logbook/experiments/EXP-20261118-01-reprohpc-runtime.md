# EXP-20261118-01 — Flag-driven execution and runtime validation

The revised controller owns the PCAD backend, image identity, randomized design and row checkpoints. The study tests checkout, CUDA image preparation, controls under load and continuation after a published partial session. This protocol checks operational readiness and is excluded from the scientific performance evidence.

## Preregistered protocol

- Run on one exclusive Tupi or Grace compute node per campaign, using one GPU and the short QoS. Use the pinned CUDA 12.9 image for the selected architecture. Record the branch revision, worker hash and OCI configuration ID.
- Use the ReproHPC-generated plan with two small workload cases, Fletcher and HotSpot3D, and FP32 and FP64 treatments. Fix the design seed and allocation settings before submission. Use the same plan SHA-256 and proven artifact identity during continuation. PCAD controls use the published wrappers and the selected node policy.
- Hold the calibrated graphics clock across the selected representative loads. Record the supported pair, candidate commands, loaded samples, clock and power/thermal event reasons, rejection or fallback, and restoration evidence. A memory fallback is a different recorded control condition.
- Test row progress by limiting the number of accepted rows in a session. A subsequent allocated session must begin at the first pending row, use the same source, verified runtime and plan, and recheck the same clock before measurement. Keep partial, failed and invalid attempts in the logbook.
- Accept only verified receipts whose eligible rows match the generated plan and whose native numerical checks and essential controls passed. Compare repeatable output hashes for matching deterministic inputs when present. A scheduler admission or queued job records operational state.

## Evidence and status

Field evidence will be recorded here as scheduler states and verified result archives become available. [Execution guide](../../docs/reprohpc-integration.md)
