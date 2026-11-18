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
