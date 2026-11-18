# EXP-20261118-01 — Flag-driven execution and runtime validation

The revised controller owns the PCAD backend, image identity, randomized design and row checkpoints. The study tests checkout, CUDA image preparation, controls under load and continuation after a published partial session. This protocol checks operational readiness and is excluded from the scientific performance evidence.

## Preregistered protocol

- Run on one exclusive Tupi or Grace compute node per campaign, using one GPU and the short QoS. Use the pinned CUDA 12.9 image for the selected architecture. Record the branch revision, worker hash and OCI configuration ID.
- Use the ReproHPC-generated plan with two small workload cases, Fletcher and HotSpot3D, and FP32 and FP64 treatments. Fix the design seed and allocation settings before submission. Use the same plan SHA-256 and proven artifact identity during continuation. PCAD controls use the published wrappers and the selected node policy.
- Hold the calibrated graphics clock across the selected representative loads. Record the supported pair, candidate commands, loaded samples, clock and power/thermal event reasons, rejection or fallback, and restoration evidence. A memory fallback is a different recorded control condition.
- Test row progress by limiting the number of accepted rows in a session. A subsequent allocated session must begin at the first pending row, use the same source, verified runtime and plan, and recheck the same clock before measurement. Keep partial, failed and invalid attempts in the logbook.
- Accept only verified receipts whose eligible rows match the generated plan and whose native numerical checks and essential controls passed. Compare repeatable output hashes for matching deterministic inputs when present. A scheduler admission or queued job records operational state.

## Local readiness evidence

The ReproHPC-built x86_64 image has configuration ID `sha256:f26c310d704cd30cac6f5f5c2b1842c1ce97f0fe306e1b22c7b7d8634f30c2a3`. Two independent checkouts of `1219a56`, mounted at `/work` as in the PCAD runtime, built the same SM 89 binaries in that image. Both builds used CUDA 12.9 and produced these SHA-256 digests.

| Executable | SHA-256 |
|---|---|
| `stencil_compare` | `813ee0e1a127140b481ed4bce14055e6b93707b8a5813349bab47b662f2522ea` |
| `fletcher` | `216ba4e47a494b83948a4444bfa7dd4c9bab9ba4bb38e06b4a2ec20600dfb595` |
| `fletcher_fp64` | `0b47bde429f0859a68e5f0692293c9c0bb2beeaa120b5cfff074e1bc957701a6` |
| `hotspot3d` | `b5d40481d0ece296424984ee75a60c0cb063cf8a01d16b02668242b76bad775b` |

## PCAD evidence and status

The controller submitted both jobs on 18 November 2026 at 01:04:35 `America/Sao_Paulo`. The scheduler reported `PENDING (Resources)` for both. The check established admission. Image loading, host control, clock calibration and measurement eligibility await allocation.

| Job | Selection | QoS | Requested walltime | Slurm output |
|---|---|---|---|---|
| 838510 | `tupi4`, Tupi, one GPU, four CPUs, exclusive | `short` | 15 min | `~/slurm-838510.out` |
| 838509 | `grace2`, Grace, one GPU, four CPUs, exclusive | `short` | 20 min | `~/slurm-838509.out` |

Both jobs stage stencil revision `1219a56e08fad12c6b2496958f802d95a086e63c` and the portable worker from ReproHPC `4d0e2fee20162c3a22f9b423dae0787968ce1ff5`. The worker SHA-256 is `2fe87cfaa36a119b01e360385d491baa13ad4c37c3caa7b0d219a2dac1ff7c4a`. The current Nix pin `b0bf225cd57c0107156af4ed0ad80feb80a4a82b` reproduces the same worker bytes. The controller resolved identical treatment CSVs with four treatments and seed `20261118`. Their SHA-256 is `64e56289d0e02bf002605a5fdce82d6da088bd5b5d93d8480dec294ac22d0285`. The clock scout uses the FP32 row from each application. Every native measurement requests a 2 s kernel region and 500 ms warm-up.

- Tupi caps its first successful session at two rows. The workstation's tmux session `reprohpc-pcad-gvTrRd` runs a bounded two-session controller. It submits a successor only after Slurm records a resumable exit. The successor rechecks the published prefix and recalibrated clock identity before continuing.
- Grace runs all four rows in one self-contained job with the aarch64 image archive and the Grace NUMA policy.
- Controller state lives in `results/tmp/reprohpc-pcad-20261118.gvTrRd/{tupi,grace}-state/`. Each directory has the frozen plan and submission ledger. The durable PCAD result directories are `~/reprohpc-results/runtime-validation-20261118/94b7ec81fcae44f88ac9b0741dcee2d6/` for Tupi and `~/reprohpc-results/runtime-validation-20261118/6c8ed8716ffb42038cb5eec350866ecc/` for Grace.

Run `squeue --me -j 838510,838509` through the PCAD frontend to see current state. From the workstation in the pinned controller shell, use `reprohpc status --state STATE_DIRECTORY` for the recorded job and any successors. Verify each published archive before analyzing it. [Execution guide](../../docs/reprohpc-integration.md)

## Terminal evidence

Slurm recorded both jobs as `FAILED` with exit `1:0`. Job 838510 ran on tupi4 from 01:48:44 to 01:48:45 BRT and stopped before preparation because `policy0` had no reversible range for `base`. Job 838509 ran on grace2 from 05:06:45 to 05:11:47 BRT. It verified the aarch64 OCI identity, the CPU controls and 2490 MHz graphics under both scout workloads. The memory/graphics pair was rejected by the PCAD wrapper. The HotSpot3D FP32 measurement reached the 10,000-repeat cap at 0.879673 seconds of kernel time, and the native validator rejected it with `region_short`. Both published receipts verified against the archived plan and contained zero accepted rows. [Follow-up protocol](EXP-20261118-02-reprohpc-field-followup.md)
