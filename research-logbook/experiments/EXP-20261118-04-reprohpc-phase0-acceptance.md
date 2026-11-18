# Phase 0 acceptance of the reworked ReproHPC on tupi4

## Code and evidence

The user authorized validation on whichever `tupi` node became free first. Both runs used the declarative `publication-smoke` experiment (`reprohpc.experiment/2`), its four-row plan `64e56289` and the pinned image archive. The controller embedded the Nix-built worker `f40fab2b2198d412e4e037000b69263ada01f8f6a5730a73d023d693d4ebf89e`. ReproHPC `4fd5c80` and `756a217` produce that same worker; `756a217` only moves the study template to `reprohpc.api`.

- ReproHPC passed 303 tests with 1 skipped, plus Linux (Python 3.10 and 3.13) and Nix CI on both commits. The stencil project passed 217 tests and 4 subtests.
- Outside the framework, the project imports only `reprohpc.api`.
- With a staged script modified in the working tree, `reprohpc experiment plan` exited 2: "Staged file .../run.sh differs from revision a8a6a7c...; commit it or pass --allow-unrevisioned-stage". The file was restored.

## Run 1: job 838710 (stencil `a8a6a7c`, ReproHPC `4fd5c80`)

Slurm started the job at 17:16:04 BRT on `tupi4`, the only idle `tupi` node, and recorded `COMPLETED 0:0` at 17:20:56 (4 min 52 s). The request used the live `short` MaxWall of 04:00:00 for both time limits, 4 CPUs, 1 GPU, an exclusive node and a USR1 warning 300 s before the end.

- Rows 1 to 4 were accepted, each treatment in 5.4 to 5.6 s; preparation took most of the allocation.
- The marker records `publication_state: published`, receipt `c31156a09cece568a8589b01cd00827ae158c0076f3f81389d37ab83b4eaf35b` and `scratch_state: released`. Publication took 6.877 s. The workstation verified all 255 files.
- The control record verified the performance governor, 3200000 kHz on every CPUFreq policy and disabled boost, then verified their restoration, through the PCAD wrappers that the Grid'5000 work refactored. Placement used CPUs 9, 11, 13 and 15.
- Each trial holds 1.7 to 2.3 MiB in 50 to 65 files, with no `binaries/` or `sources.tar.gz`; the tupi4 pilot held 3.0 to 11.9 MiB per trial (DEC-060). The build artifacts, 10 MiB, are published once per session.
- `diagnostics-v1` rendered 24 observations (4 rows, 6 metrics, the HotSpot3D rows without the running-plane error) and their PDFs; `factorial-input` consolidated the 4 rows, all valid. Both record project `b870edd` without local changes and ReproHPC `756a217`.

Two deviations (DIFF-58 and DIFF-59):

- The declarative smoke did not calibrate the GPU clock, although the EXP-20261118-02 pilot it reproduces did so under FP32. Commit `96183b2` restores `calibrate_clock` with an FP32 filter.
- No checkpoint was published. The commit clock starts when measurement starts, and the last check, before the fourth treatment, came about 16.5 s later, below the profile's 20 s. Commit `96183b2` sets the smoke profile to 5 s.

## Run 2: job 838717 (stencil `96183b2`, ReproHPC `756a217`)

Slurm ran the job from 17:26:08 to 17:31:58 BRT on `tupi4` (5 min 50 s) and recorded `COMPLETED 0:0`. The marker records `published`, receipt `218dcc2040f942394aac0f2ed93d73555db3aedf4abccf4f62dc29ccbebefa41` and `released` scratch.

- **Commit points (DEC-061).** The session published three checkpoints before the final attempt. The workstation verified each one and the attempt, 300 files.

  | Publication | Rows | Files linked from the previous commit | Bytes copied / total |
  | --- | --- | --- | --- |
  | checkpoint-0001 | 1 | 0 | 28,474,141 / 28,474,141 |
  | checkpoint-0002 | 1, 2 | 118 | 2,228,246 / 30,688,477 |
  | checkpoint-0003 | 1, 2, 3 | 183 | 1,694,991 / 32,369,378 |
  | attempt-0001 | 1 to 4 | 233 | 2,159,505 / 34,514,683 |

- **Hard links on the PCAD home.** A trial file common to the four publications has one inode (199850567) with four links on `/home`, and `rsync -aH` kept the links on the workstation.
- **Clock calibration.** The scout observed a minimum of 2655 MHz under load on both FP32 rows. The PCAD wrapper rejected the paired request with memory at 10501 MHz ("mem_clock fora do sanity range 100..4000 MHz"), as in EXP-20261118-02. A graphics-only lock at 2625 MHz then verified on rows 1 and 2, and every measured row met it. The GPU reset is recorded as `epilog_pending`. EXP-20261118-02 locked 2505 MHz on the same node; the lock follows each session's scout, so a lock from another session needs verification before reuse.
- **CPU controls.** As in run 1, the governor, base frequency and boost were verified and restored.
- **Analyses.** `diagnostics-v1` rendered 24 observations and 12 PDFs. The 2 non-valid observations are `max_abs_error_rel_running_plane_max_interior` for the two HotSpot3D rows, which HotSpot3D runs do not record, as in run 1. `factorial-input` consolidated the 4 rows, all valid. Both record project `96183b2` without local changes and ReproHPC `756a217`.

## Acceptance

Phase 0 is accepted on PCAD: the four-row smoke shows the `published` marker and the released scratch, the project imports only `reprohpc.api`, and a dirty staged file blocks the plan. Run 2 also validates commit points with hard links on the shared home (DEC-061) and the calibrated graphics lock under the declarative experiment. The raw executions are on the workstation under `experiments-raw-output/publication-smoke/tupi4/` (outside Git), and the analyses under `experiments-results/publication-smoke/tupi4/`. Both runs are operational evidence only.
