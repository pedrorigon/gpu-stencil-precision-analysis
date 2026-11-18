# Verified result publication and workstation diagnostics

## Code and evidence

The stencil validation bundle freezes commit `5a4627df5f4cf8691603fa91c0f4d9712cacac52`. Its Nix input resolves ReproHPC to `7300e4d42942490229c2e058dd1c57a8b1537822`. Each replacement job carries the worker, the source bundle, the four-row plan, the collector and extractor, and the pinned image archive checksum. The existing cluster clone remains the bundle prerequisite at `d285fc3fe33d41ea4aca11e0ce6b91dc5f048e29`.

- Linux framework tests passed 148 cases with the R rendering case skipped in that direct run. The 81-case macOS suite exercised real R rendering. The CI passed the Linux Python and Nix jobs. Changed executable Python lines within `reprohpc/` reached 608 of 635, or 95.7%. [Framework CI](https://github.com/pedrorigon/reprohpc/actions/runs/44349322910)
- The pinned stencil controller passed 194 tests and four subtests. The CUDA image derivations match the preceding recipe on both x86_64 and aarch64.
- The independent reduction study produced eight observations across four paired blocks, with two diagnostic PDFs. A controlled local `USR1` sent to the batch shell committed row 1 with exit code 75. The next session committed rows 2 and 3 under the same plan hash.
- A workstation import of the historical Grace receipt for job 838550 verified 353 files and all four rows. The source archive remained in custody.

## PCAD pilot and correction

All times in this section are BRT on 18 November 2026. Slurm ran job 838591 from 13:30:08 to 13:34:12 on `grace2` using QoS `short`. It staged the aarch64 image, completed CUDA preparation, and ran the first HotSpot3D treatment. The evidence recorded affinity to CPUs 140 through 143, verification and restoration of the CPU frequency, performance governor, boost and automatic NUMA balancing settings, and a 2490 MHz SM clock in 88 loaded calibration samples across two planned treatments. GPU reset was recorded as pending the PCAD epilog.

The collector exited successfully after checking the files. Its enclosing worker incorrectly enforced the loaded GPU clock on the idle postprocessing step. The job exited 1 with zero accepted rows. Its directory receipt independently verified on the workstation. It contains 37,839,836 bytes in 140 files. The recorded shared-storage copy and verification took 5.375 s and 0.746 s. The complete publication took 6.560 s. These timings describe one operational attempt. The I/O policy still needs qualification under representative sizes and shared-storage contention.

The corrected worker runs the file collector without container GPU devices and applies loaded clock checks to measured phases. The failure is covered by a regression test. Both replacement jobs can execute and publish the complete pilot without a persistent controller session.

| Job | Partition | Submitted BRT | State at 13:41:44 BRT | Worker log under the PCAD project |
| --- | --- | --- | --- | --- |
| 838595 | `tupi` | 13:40:50 | Pending resources | `.reprohpc/logs/slurm/slurm-838595.out` |
| 838596 | `grace` | 13:40:50 | Pending resources | `.reprohpc/logs/slurm/slurm-838596.out` |

The scheduler selects any available node in each requested partition. At submission, the live `short` MaxWall was 04:00:00 and the per-user limits were 10 running and 25 submitted jobs. Both replacement requests use that discovered walltime for the two Slurm limits. Each requests four CPUs and one GPU on an exclusive node and releases the allocation at worker exit.

Both jobs publish under `~/gpu-stencil-precision-analysis/experiments-raw-output/pcad-publication-smoke/<allocated-node>/`. The expected directory suffixes are:

| Job | Execution directory |
| --- | --- |
| 838595 | `20261118T164047Z_7300e4d42942_5a4627df5f4c_5fd17358b7ed4b0ba3f86c77b7c4edff` |
| 838596 | `20261118T164047Z_7300e4d42942_5a4627df5f4c_209767d4fe2c40ab88aeb3911d909849` |

Check the allocated node and accounting records. Once a receipt is available, copy the raw execution directory to the workstation and use the frozen extractor to verify and render it. [Workstation procedure](../../docs/reprohpc-integration.md#verify-and-analyze)

```bash
ssh gppd-hpc 'squeue -j 838595,838596'
ssh gppd-hpc 'sacct -X -j 838595,838596 -o JobID,State,NodeList,Start,End,ExitCode'
```

## Cutover and custody

The queued legacy jobs 838538, 838564, 838575, 838589 and 838590 were cancelled at 13:24:44. After Slurm accepted the first two validation jobs, the active legacy job 838574 received a graceful `USR1` at 13:25:28. It remained running after the grace period and Slurm recorded its cancellation at 13:28:45. The superseded validation job 838592 was cancelled before it started. Legacy results and historical reports remain in custody at their previous paths.

End-to-end validation and continuation of the corrected worker still require allocation time. Official scientific intake also requires qualified I/O, the registered full protocol, accepted rows, and a verified independent copy. Grid'5000 remains covered by local contracts.
