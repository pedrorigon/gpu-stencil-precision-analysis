# Telemetry overhead A/B on tupi4 (D11, registered)

Registered on 18 November 2026, before any A/B measurement. The user delegated the open protocol choices to this analysis. Code: [telemetry_overhead.py](../../analysis/telemetry/telemetry_overhead.py); experiment: [telemetry-overhead](../../experiments/telemetry-overhead/README.md).

## Question

Does the framework's GPU telemetry, an `nvidia-smi` query every 0.5 s during each measured trial, change stencil kernel time enough to matter? DEC-058 D11 defers the cadence of the scientific cohort to this comparison.

## Design

- **Arms.** Target `tupi4-sampled` (`monitor_interval_s` 0.5) and target `tupi4-unsampled` (0), both on `tupi4`, with the same image, frozen plan and `pcad` CPU policy. Neither arm locks the GPU clock: ReproHPC requires telemetry to verify a lock, so locking only the sampled arm would confound the contrast.
- **Plan.** Both applications, one realistic workload each (`fl-tti-c184-a16-t0.5`, `hs3d-512x512x8-s5000`), FP32 and FP64, seed 20261205, paired seeds, shuffled within block. 20 blocks are registered (80 rows per arm); stage 1 runs blocks 1 to 10.
- **Sessions.** 20 rows per session. Stage 1 runs A, B, B, A, so the sessions of each arm have the same mean position and a linear drift cancels across pairs. A draw with `random.Random(20261205)` (0.0145 < 0.5) put the sampled arm first. A stage 2, if needed, runs B, A, A, B over blocks 11 to 20.
- **Pairing.** Each `trial_id` gives one log-ratio sampled/unsampled. Trials missing, invalid or non-positive in either arm are listed and left out of the pairs; nothing else is removed.

## Outcomes and margin

- **Primary:** `kernel_time_per_sim_s`. **Secondary, descriptive:** `time_total_s` and `energy_region_mj` (energy stays descriptive, docs/09 section 6).
- **Estimands:** the overall geometric-mean ratio (GMR) sampled/unsampled, and for each application the ratio of the FP32 GMR to the FP64 GMR, the form in which a telemetry bias would enter a strategy contrast.
- **Margin: ±1%.** docs/09 sets the smallest effect of interest at 5% for strategy contrasts. A telemetry bias up to a fifth of it cannot create or hide such an effect. A uniform bias cancels in strategy ratios; a differential bias enters them directly, hence the two contrasts.

## Planning evidence

Replicated `tupi6` measurements of these four configurations in campaign `d285fc3` (RTX 4090, lock 2325 MHz) show a tight core with rare excursions ([data](../../analysis/telemetry/tupi6-d285fc3-replicates.csv), from the campaign job logs):

| Workload | Precision | n | Median time_total_s | CV | Robust SD (1.4826 MAD) | Largest deviation |
| --- | --- | --- | --- | --- | --- | --- |
| `fl-tti-c184-a16-t0.5` | fp32 | 9 | 0.594251 | 0.40% | 0.066% | +1.19% |
| `fl-tti-c184-a16-t0.5` | fp64 | 8 | 7.026457 | 0.08% | 0.015% | +0.21% |
| `hs3d-512x512x8-s5000` | fp32 | 9 | 0.045261 | 0.84% | 0.086% | +2.43% |
| `hs3d-512x512x8-s5000` | fp64 | 8 | 0.213587 | 0.04% | 0.022% | -0.09% |

Resampling these deviations with no telemetry effect gives the half-width of each estimator's central 94% range ([plan](../../analysis/telemetry/plan/plan.csv), 20,000 simulations, seed 20261205). An unlocked GPU clock may add variance, so a threefold noise scale is shown as well:

| Blocks | Noise | Overall | Fletcher FP32/FP64 | HotSpot3D FP32/FP64 |
| --- | --- | --- | --- | --- |
| 10 | as measured | ±0.18% | ±0.34% | ±0.69% |
| 10 | 3× | ±0.56% | ±0.99% | ±2.09% |
| 20 | as measured | ±0.13% | ±0.23% | ±0.47% |
| 20 | 3× | ±0.39% | ±0.68% | ±1.42% |

Ten blocks resolve the margin at the measured noise. With much larger noise the HotSpot3D contrast can stay inconclusive, which the rule handles with one extension and a conservative fallback.

## Inference and decision rule

Intervals are percentile intervals from a block bootstrap of the paired log-ratios, with 10,000 resamples and seed 20261111 (docs/09). Each look uses 94% intervals: two looks at a nominal one-sided α of 0.03 (Pocock type) keep the overall error of an equivalence claim near 0.05. Each look applies:

1. All three intervals within ±1%: telemetry is equivalent; keep 0.5 s.
2. Any interval entirely outside ±1%: the overhead is material. Adopt 1.0 s if the worst bound, scaled by the halved sampling rate, stays within 1%; otherwise escalate to the user, because 2 s would leave fewer than two loaded samples in a 2 s region.
3. Otherwise, stage 1 runs blocks 11 to 20 and looks again; at stage 2 adopt 1.0 s as the conservative choice.

There are no other looks. A failed session is resumed on the same plan (D8), and every exclusion is reported.

## Limitations

The clock is unlocked in both arms, so the result describes the sampling cost under default boost; locking removes boost variance but not CPU or driver interference. Each arm builds its own binaries, which earlier differed only by per-translation-unit seeds (EXP-20261118-02); the build identities of both arms are recorded. The result applies to `tupi4` and these workloads.

## Procedure

```bash
nix develop .#controller
reprohpc experiment run experiments/telemetry-overhead --target tupi4-sampled \
  --scheduler-host gppd --embed-worker --state results/tmp/telemetry-sampled      # session A1
reprohpc experiment run experiments/telemetry-overhead --target tupi4-unsampled \
  --scheduler-host gppd --embed-worker --state results/tmp/telemetry-unsampled    # session B1
reprohpc run --resume --state results/tmp/telemetry-unsampled                     # session B2
reprohpc run --resume --state results/tmp/telemetry-sampled                       # session A2
# after copying both executions and running factorial-input on each:
python3 analysis/telemetry/telemetry_overhead.py decide --stage 1 --into experiments-results/telemetry-overhead/tupi4/ab-stage1 \
  --sampled <sampled factorial-input>/runs_all.csv --unsampled <unsampled factorial-input>/runs_all.csv
```

## Results

**Attempt 1, no measurement.** Session A1 (job 838726, run `bc6fbaa0`) started at 18:24 BRT on `tupi4` and failed at 18:39:17 in preparation: the `custom` protocol builds every target and runs the full CTest suite (29 tests), and the 900 s preparation limit expired during CTest. The failure is published (receipt `80edc37c...`, zero rows). The container removal also exceeded its 10 s limit, so the scratch release raced with the still-running container and failed (`release_failed: Directory not empty`); ReproHPC is being fixed for that. The preparation limit rises to 1800 s, as in the scientific draft; resumed sessions reuse the published build and skip preparation. The registered protocol is unchanged and the A/B restarts with new runs for both arms.

**Attempt 2 on `tupi4`.** Sessions A1 (job 838727) and B1 (job 838732) completed rows 1 to 20 of each arm by 19:25:44. A 47 min gap followed: background SSH stopped authenticating on the workstation, so B2 was submitted only at 20:12, by which time another user's job (838733, limit 1 day) held `tupi4`. B2 (838740) and A2 (838741) stay queued there; rows 1 to 20 were not inspected.

**Amendment before any further data (22:30 BRT, at the user's request to use the first `tupi` node to free).** Attempt 3 runs both arms on `tupi5`, whose current job ends by 23:38. Its sessions are A1 (sampled, rows 1 to 20), B (unsampled, rows 1 to 40 in one session) and A2 (sampled, rows 21 to 40), submitted so that Slurm runs them back to back on one node without depending on the workstation; a stage 2 would follow the same shape over rows 41 to 80. The trial list is byte-identical to the registered plan (only the session metadata differs), and the margin, intervals, decision rule and extension are unchanged. Whichever attempt first completes stage 1 is analysed; the other attempt's queued sessions are cancelled before they measure.
