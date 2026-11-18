# EXP-20261118-02 ReproHPC PCAD follow-up

## Objective and hypothesis

Verify the two fixes against the actual PCAD CPUFreq interfaces and short CUDA workloads. The Tupi worker should apply and restore an ordinary CPU frequency after recognizing the ACPI boost marker. Increasing the recorded simulation repetition cap should let each measured kernel region reach the existing minimum. The separate Slurm sessions should complete a single immutable plan in order.

## Preregistered protocol

- Use one exclusive node from each family, one assigned GPU, four logical CPUs, the `short` QoS, and the existing checksummed CUDA 12.9 OCI archives for each architecture. Use an exact source bundle and the worker from the published Nix pin.
- Reuse the four treatments and seed `20261118` from EXP-20261118-01. The ordered CSV retains both applications, FP32 and FP64, and one paired replicate. Each measurement still requires a nominal 2 s kernel region and requests a 500 ms warm-up. The cap is 100,000 simulations of the same initial state per treatment. These are operational validation data.
- Calibrate graphics and memory under FP32 from both applications. Record every rejected setting and any graphics-only fallback. Verify calibration under load with the selected node policy. Retain the actual driver, image, build identities, restored controls and observed GPU clocks.
- Tupi stops after two accepted rows to exercise a planned interruption. Continue on a second allocation on the same node with the same run ID, worker, plan, image, build and calibrated clock. The four rows must be accepted exactly once. Grace uses one self-contained batch job. If that job awaits resources, record the accepted submission and durable output location.
- Require valid native numerical and measurement status, verified receipts and a row-for-row comparison to the frozen CSV. A short region, required-control failure or incomplete artifact set remains an unsuccessful attempt. Retain all receipts and raw artifacts with their provenance.

## Diagnostic evidence

Job `838537` queried CPUFreq on tupi4 on 18 November 2026 from 08:18:51 to 08:18:52 BRT. It recorded `acpi-cpufreq`, boost enabled, an upper limit of 3201000 kHz and an ordinary 3200000 kHz state. Its log is `~/slurm-838537.out`. The job only read capabilities.

## Local verification

ReproHPC passed 99 tests on Linux, including a failed publication and its idempotent recovery. Branch-aware coverage collected on Linux hit 152 of 159 changed executable Python lines. The published revision passed the Linux Python 3.10 and 3.13 jobs and the Linux Nix check. The macOS Nix check and a live scheduler discovery using the portable OpenSSH transport passed. The independent Linux starter produced and verified eight rows in four paired blocks. An offline OAR deployment preview accepted the explicit resource and job-type flags. [ReproHPC CI](https://github.com/pedrorigon/reprohpc/actions/runs/44295946523)

The stencil controller passed 190 tests and four subtests using the published Nix lock. The Python suite hit all 17 changed executable Python lines. This includes the regular and clean synthetic R cases and GIF rendering through the pinned font. The CPU parser and numerical comparator passed 3 and 26 assertions, respectively. The repetition accumulator check passed with GCC on aarch64 Linux. The CUDA OCI derivations on both Linux architectures match those verified before the fixes.

## Published inputs and scheduler admission

- Stencil source `75c49c3adeae1fd3fc2ed27bae411fdaa8f109c2` and ReproHPC Nix pin `98e7697a818f0068f3ac65383c20856e4d352a93`.
- Worker SHA-256 `6d03bd6f450777dd6384f586e6880440d2362635a3eb96c1b7157bc6602e63a8`.
- Bundle SHA-256 `100cf346f2c47fc6083cc6b73319624e3e51298e73e4b7517135b147e3fe0c49`. Prerequisite `d285fc3fe33d41ea4aca11e0ce6b91dc5f048e29` was verified in the PCAD source checkout by job 838537.
- Common plan CSV SHA-256 `64e56289d0e02bf002605a5fdce82d6da088bd5b5d93d8480dec294ac22d0285`, identical to EXP-20261118-01.

Slurm accepted both jobs at 08:40:13 BRT on 18 November 2026. Each has its own embedded worker and source delta. The Grace allocation can execute and publish independently of the submitting workstation.

| Job | Selection | QoS | Walltime | Run ID | Slurm log |
|---|---|---|---|---|---|
| 838539 | `tupi4` | `short` | 15 min | `f17c0e8d372e4e5f85bcff7e8ad8bb49` | `~/slurm-838539.out` |
| 838541 | `tupi4` | `short` | 15 min | `f17c0e8d372e4e5f85bcff7e8ad8bb49` | `~/slurm-838541.out` |
| 838540 | `grace2` | `short` | 20 min | `5e213b39ebda4e0383c909656f13e9ab` | `~/slurm-838540.out` |

Durable sessions are under `~/reprohpc-results/runtime-followup-20261118/<run-id>/session-<number>/`. The workstation stores the submitted configurations, frozen plans and ledgers under `results/tmp/reprohpc-pcad-followup.ttpfIE/{tupi,grace}-state/`. Use `sacct -X -j 838539,838541,838540 -o JobID,State,ExitCode,Start,End,NodeList` on the frontend and `reprohpc status --state STATE_DIRECTORY` on the workstation.

## Tupi session 0001

Job 838539 ran from 08:40:13 to 08:46:07 BRT. The verified receipt reports `incomplete`, `session_limit` and committed rows 1 and 2. Slurm displays `FAILED 75:0` for this documented continuation exit. The controller submitted job 838541 at 08:46:26 and Slurm started it at 08:46:27 BRT.

Podman used the verified cached amd64 image `sha256:f26c310d704cd30cac6f5f5c2b1842c1ce97f0fe306e1b22c7b7d8634f30c2a3`. The native preparation built Fletcher FP32, Fletcher FP64, HotSpot3D and the state comparator with CUDA 12.9. The worker verified 3200000 kHz at every reported CPUFreq policy and restored the previous 800000 to 3201000 kHz ranges. It verified placement, governor and boost, and confirmed governor and boost restoration. The PCAD GPU wrapper rejected the proposed memory setting of 10501 MHz. Graphics-only calibration verified 2505 MHz under both workloads. The GPU reset remains recorded as `epilog_pending`.

HotSpot3D FP32 reached 2.000035 seconds of kernel time in 23,964 simulations. Fletcher FP32 reached 2.001055 seconds in 1,454 simulations. Both native rows are valid and match the corresponding prepared plan rows. The configured cap kept the previous two-second criterion intact.

## Tupi session 0002

Job 838541 exited `FAILED 1:0` at 08:50:52 BRT. The source revision, image, plan and CPU comparator matched session 0001. The three CUDA executable hashes differed after an independent build. The ReproHPC prepared-identity check rejected the second session before it could measure new rows. The original two eligible operational rows remain in the session 0001 receipt.

## Updated submission and build policy

The PCAD short QoS policy uses the live maximum from `sacctmgr -nP show qos short format=Name,MaxWall` for both Slurm limits. The scheduler returned `short|04:00:00` on 18 November 2026. Completion releases the allocation immediately after publication. The next Tupi attempt uses the same treatment CSV in a separate run and keeps the prepared-identity check. The CUDA compiler launcher assigns deterministic NVCC seeds by translation unit. [CUDA compiler options](https://docs.nvidia.com/cuda/archive/12.9.1/cuda-compiler-driver-nvcc/index.html#frandom-seed-frandom-seed)

The updated ReproHPC revision `7bf0c4a3b32e9df6a2ea728b185edf1e0ba9da5c` passed 109 Linux tests and the Linux and macOS Nix checks. Coverage exercised 199 of 205 changed executable Python lines relative to `b0bf225`. Scheduler contract fixtures used different reported limits and rejected absent or unbounded values. The updated stencil pin and NVCC launcher tests passed in the 192-test controller suite, with four subtests. [Published ReproHPC CI](https://github.com/pedrorigon/reprohpc/actions/runs/44300295684)

The second set of jobs stages stencil revision `d441134c479502a5dd336257dcc9211df8d3dee2` and worker SHA-256 `79fe3be21104618e06b94a0fcef311118442e781c6da2618caca0a9e070dece8`. The source bundle SHA-256 is `bd594f507291e43d643f47dd1e2082ac4ef62ae0e0902fef63b0c483c3193fed`. Both previews produced the same plan CSV hash as the first set.

| Job | Selection | QoS | Time limit and backfill floor | Run ID | Slurm log |
|---|---|---|---|---|---|
| 838543 | `tupi4` | `short` | `04:00:00` | `8f77b144fc4047d7843c33076202e5e7` | `~/slurm-838543.out` |
| 838545 | `tupi4` | `short` | `04:00:00` | `8f77b144fc4047d7843c33076202e5e7` | `~/slurm-838545.out` |
| 838544 | `grace2` | `short` | `04:00:00` | `14071bf9bef94f739c57d4bbf0d18cf6` | `~/slurm-838544.out` |

Slurm accepted jobs 838543 and 838544 at 09:07:01 BRT. It exposed `TimeLimit=04:00:00` and `TimeMin=04:00:00` for both. Job 838543 started at 09:07:02 BRT. After the replacement admission, the controller cancelled the original Grace validation job 838540 while it was still pending. The new state directories are `results/tmp/reprohpc-pcad-maxwall.hJb47R/{tupi,grace}-state/`. The same durable PCAD results root holds the new run IDs in the table.

Tupi job 838543 stopped at the planned checkpoint at 09:12:30 BRT, after 5 min 28 s of allocation use. Its verified archive `c62de6bafcf71beeccc741c714abca93eeef80a817cb48b1bf4f0efb91bfffae` contains eligible rows 1 and 2. The controller checked the live QoS again, submitted 838545 at 09:12:44 BRT and the successor started at 09:12:45. Slurm reported the same `TimeLimit` and `TimeMin` on the successor.

Job 838545 ended at 09:17:09 BRT with `FAILED 1:0`. CUDA binaries still differed with the per-translation-unit seed. Source, OCI identity, plan, CPU comparator and hardware fingerprints matched. The prepared-identity guard rejected the continuation before any new measurement. The next run restores the declared preparation files from the verified receipt, including the executable bits, design and build identity. The same artifact, source, runtime and calibration checks remain prerequisites for new rows.

## Published preparation snapshots

ReproHPC `f2a6731c9c280196a5b8ec935f72d09dc41948c8` passed 113 Linux tests and the Linux and macOS Nix checks. A regression test deleted the original scratch before resume and verified the executable bytes, permissions, native preparation evidence and nonduplicated row progress. Changed-line Python coverage from `b0bf225` was 276 of 282 lines. The stencil controller passed 190 tests and four subtests with this pin. [ReproHPC CI](https://github.com/pedrorigon/reprohpc/actions/runs/44303735100)

The third set of jobs stages stencil `d3dd3bc21c66cdc0408ae78fedf0732abd7178c6`, worker SHA-256 `b19b8f7f3d3e723101059e4c63473f54a624caed23dfd58b36275fd1a2b5c6f0` and source bundle SHA-256 `866fb7c04363562adab8262c0bb5c5c3f1353fbb472c69f0df8ec7a60f6828f9`. The regenerated CSV again matches the original plan SHA-256. The controller saves the source snapshot selection and Slurm evidence in `results/tmp/reprohpc-pcad-prepared.nRzCak/{tupi,grace}-state/`.

| Job | Selection | QoS | Time limit and backfill floor | Run ID | Slurm log |
|---|---|---|---|---|---|
| 838549 | `tupi4` | `short` | `04:00:00` | `5d7a1a18040d421383631ee5d2e9f8a6` | `~/slurm-838549.out` |
| 838553 | `tupi4` | `short` | `04:00:00` | `5d7a1a18040d421383631ee5d2e9f8a6` | `~/slurm-838553.out` |
| 838550 | `grace2` | `short` | `04:00:00` | `3ea3a788c2e54a8780acbf008cf6431a` | `~/slurm-838550.out` |

Slurm accepted both jobs at 09:27:30 BRT and confirmed both limits. The Tupi job started immediately. The earlier Grace job 838544 was cancelled while pending at 09:27:51 BRT, after the substitute job was accepted. Job 838550 embeds the worker and Git bundle and can finish without the submitting workstation. Its durable root is `~/reprohpc-results/runtime-followup-20261118/3ea3a788c2e54a8780acbf008cf6431a/`.

**[VALIDADO] Tupi preparation, controls and first checkpoint.** Job 838549 ended at 09:33:01 BRT, after 5 min 31 s of allocation use. Slurm displays the planned `FAILED 75:0` continuation exit. The verified archive has SHA-256 `9c4ae9a716741d8bbde392498eaa84899ac1176758bc969fb8c1cf9a1a817432`. It contains the two accepted FP32 rows and ten checksummed preparation files, totaling 10,456,994 bytes. The worker verified 3200000 kHz on all 32 CPUFreq policies, restored their previous bounds and verified placement on CPUs 9, 11, 13 and 15. It calibrated graphics to 2505 MHz on both workloads after the paired memory request was rejected. Governor and boost restoration were verified. The GPU receipt records `epilog_pending`. HotSpot3D and Fletcher both met the two-second kernel region requirement. Receipt consolidation matched the two eligible rows to the frozen plan.

The controller rechecked the live QoS and submitted job 838553 at 09:33:13 BRT with both limits intact. Tupi4 acquired another allocation at 09:33:03 BRT. At 09:34 BRT all Tupi and Grace nodes were allocated. Job 838553 waited for resources with no start estimate. The local controller stopped after confirming acceptance. The Tupi durable root is `~/reprohpc-results/runtime-followup-20261118/5d7a1a18040d421383631ee5d2e9f8a6/`.

**[VALIDADO] Tupi continuation.** Job 838553 started at 09:37:23 and completed at 09:38:39 BRT with `COMPLETED 0:0`, using 1 min 16 s of its four-hour allocation. It independently restored all ten files from session 0001. The receipt records `preparation_reused_from=0001`, matching prepared identity, matching worker, source, image and plan, and `reverified=true` at 2505 MHz under the same two loads. It accepted only rows 3 and 4. HotSpot3D FP64 reached 2.000124 s of kernel time and Fletcher FP64 reached 2.007130 s. Both verified archives consolidated into exactly four accepted rows in the planned order. The second archive SHA-256 is `0483d08c629695c9d9d99d075032c0616e7e8ce415356cbebd1212b4f37f5f13`.

**[PENDENTE] Grace run.** Job 838550 was `PENDING (Resources)` at 09:39 BRT with a provisional Slurm estimate of 13:16:21 BRT. It runs independently after allocation. The current Tupi results are operational evidence for the migration smoke.

```bash
ssh gppd-hpc 'sacct -X -j 838549,838553,838550 -o JobID,State,ExitCode,Timelimit,Start,End,NodeList'
```

Use `reprohpc results RUN_DIRECTORY` after downloading the published session receipts and archives. Grid'5000 remains limited to offline previews and contract tests in this work.
