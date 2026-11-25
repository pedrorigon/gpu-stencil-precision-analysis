# Telemetry overhead (D11, decided)

Question: does the framework's GPU telemetry, an `nvidia-smi` query every 0.5 s during each measured trial, change stencil kernel time enough to matter? DEC-058 D11 defers the choice of the telemetry cadence to this A/B comparison. The protocol is registered in [EXP-20261118-05](../../research-logbook/experiments/EXP-20261118-05-telemetry-overhead.md) (DEC-063).

- Arms: target `tupi4-sampled` (`monitor_interval_s` 0.5) and target `tupi4-unsampled` (0), on the same node, image, frozen plan and `pcad` CPU policy. Neither arm locks the GPU clock, because ReproHPC verifies a lock only with telemetry.
- Plan: both applications, one realistic workload each, FP32 and FP64, seed 20261205, 20 registered blocks of which stage 1 runs blocks 1 to 10, 20 rows per session.
- Order: sessions A, B, B, A over blocks 1 to 10 (a seeded draw put the sampled arm first); only if stage 1 is inconclusive, B, A, A, B over blocks 11 to 20.
- Decision: [telemetry_overhead.py](../../analysis/telemetry/telemetry_overhead.py) pairs trials by `trial_id` and computes 94% block-bootstrap intervals for the overall ratio and the FP32/FP64 contrast of each application. All within ±1% keeps 0.5 s; a material overhead moves to 1.0 s or escalates; an inconclusive stage 1 extends once, and an inconclusive stage 2 adopts 1.0 s.
- The unsampled arm records no sensor coverage, so loaded GPU clocks cannot be verified there; report that separately.

**Result (19 Nov 2026, attempt 3 on `tupi5`):** equivalent within ±1% (overall kernel-time ratio 0.99942, 94% interval 0.99906 to 0.99980); the cohort keeps 0.5 s. Details, deviations and secondary outcomes are in EXP-20261118-05.
