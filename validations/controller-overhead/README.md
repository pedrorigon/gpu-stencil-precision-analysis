# Controller overhead: direct execution × ReproHPC (proposal, pilot pending)

Question: does running a workload through ReproHPC change its measured time or variability by a practically relevant amount, compared with launching the same binary directly? This instruments the proposal in the [scientific audit](../../docs/reprohpc-scientific-audit.md#proposta-direct-execution-and-reprohpc-overhead) (DEC-069). DEC-063 already bounded the effect of GPU telemetry on stencil kernels; this protocol adds the worker, checkpoints and container launch for other workload classes. **[PROPOSTA]** Nothing here is collected yet: the pilot runs after the consolidated PCAD validation (DEC-072), in its own allocations.

- **Arms.**
  - D: direct launch, with the same binaries, image, CPUs, thread count and container mode.
  - R0: ReproHPC without telemetry or periodic checkpoints.
  - R1: ReproHPC with telemetry every 0.5 s and checkpoints every 900 s.
  - R2: ReproHPC with telemetry every 0.1 s and checkpoints every 30 s.
- **Classes.** [workloads/](workloads/) holds one program per class, each timing a fixed amount of work with the monotonic clock; the GPU classes also time their device work with CUDA events.
  - `gpu-long`: launches of one long compute kernel.
  - `gpu-launch`: batches of 10,000 tiny kernels.
  - `h2d`: 256 MiB copies from pageable host memory.
  - `cpu`: one-thread dependent floating-point chain.
  - `triad`: STREAM-style triad on the pinned CPUs.
  - `files`: write and remove 1,000 files of 4 KiB in node-local scratch.
- **Durations.** 0.5, 5 and 60 s of measured work. Each allocation first calibrates, on its node, the units of work that last each target duration, and records them in `units.json`.
- **Design.** [overhead.py](overhead.py) `design` freezes the blocks from a seed.
  - Blocks rotate R0, R1 and R2, and each block compares D with one of them in four sessions: ABBA, or BAAB on that arm's next block.
  - Both arms of a block run every class and duration once, in the same seeded order.
  - The proposal starts from 20 blocks per arm and class, across at least three allocations and two nodes per PCAD family.
- **Execution.** `overhead.py allocation --design DESIGN --site pcad/tupi --cpus LIST --image REF --image-id ID` runs inside an exclusive allocation.
  - It builds the workloads in the image and calibrates the units.
  - It then runs each session: D through `podman run` per row, the ReproHPC arms through `reprohpc run --mode allocation` with the binaries staged, so both arms run the same bytes. ReproHPC records each launch in its receipts.
  - The comparison is unlocked: every arm only observes hardware state. A locked comparison needs a common lock verification for D and R0 and stays pending.
- **Outcomes.** The primary outcome is the application timer (CUDA events for the GPU classes, the monotonic region for the CPU classes). The outer wall time is secondary. Each ReproHPC session report also gives the worker's own CPU time (`worker_cpu_s`), which bounds the controller's CPU use beside the workload. `results.csv` also keeps the session position and whether a row followed a checkpoint commit.
- **Analysis.** [analyze.py](../../validations/controller-overhead/analyze.py) computes the block log ratio of each ReproHPC arm against D and resamples allocations, then blocks.
  - Equivalence holds when the 90% interval of the ratio stays within ±1% for GPU kernel time and within ±2% for CPU and total time.
  - The upper bound of the robust CV ratio must stay at or below 1.10, and the p99 ratio at or below 1.03.
  - The dose-response slope over 0, 2 and 10 Hz must be compatible with zero.
  - Every interval, including dispersion, dose-response and post-checkpoint, resamples allocations and then blocks or rows within them.
  - Rows right after a checkpoint must stay within ±1%.

**[PENDENTE]** Before collection, the pilot measures the cost of preparation, of each row and of publication against the four-hour `short` allocation. Then freeze the number of blocks per allocation, the units per class and family, and the seed in the research logbook. Failed and ineligible rows stay in `results.csv` with their status.
