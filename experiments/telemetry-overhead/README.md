# Telemetry overhead (D11, draft)

Question: does the framework's GPU telemetry, an `nvidia-smi` query every 0.5 s during each measured trial, change stencil kernel time? DEC-058 D11 defers the choice of the telemetry cadence to this A/B comparison.

- Arms: target `tupi4-sampled` (`monitor_interval_s` 0.5) and target `tupi4-unsampled` (0), on the same node and plan.
- Plan: both applications, one realistic workload each, FP32 and FP64, 10 paired blocks (40 rows per arm), seed 20261205.
- Order: alternate whole sessions A, B, A, B on the same node, so time drift does not align with one arm. Every session uses the same frozen plan, image and controls.
- Primary contrast: per `trial_id`, the ratio of `kernel_time_per_sim_s` between arms, with a block bootstrap interval. Report the sensor coverage of the unsampled arm separately: without samples, loaded GPU clocks cannot be verified by ReproHPC.

Before registration, fix the smallest overhead that would change the cadence decision and the stopping rule, and add the protocol to the research logbook. Until then the experiment stays `draft`.
