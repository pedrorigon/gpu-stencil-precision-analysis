# Technical validations

| Definition | Evidence |
|---|---|
| [Publication smoke](publication-smoke/experiment.json) | Pinned runtime, controls, checkpoint, same-node resume, verified publication and diagnostics on Tupi or Grace |
| [Native stencil smoke](native-stencil-smoke/experiment.json) | A full atomic block of 18 treatments, FP64 reference evaluations, typed outcomes and native metrics |
| [Grid’5000 smoke](grid5000-smoke/README.md) | OAR and Kadeploy preparation on `chuc`, awaiting field authorization |
| [Telemetry overhead](telemetry-overhead/README.md) | Registered A/B check that informed the monitoring cadence in DEC-063 |
| [Controller overhead](controller-overhead/README.md) | Direct execution and ReproHPC overhead protocol, with the pilot pending |

For new validation runs use the [PCAD validation profile](../sites/deployment/pcad-validation.json) or the [Grid’5000 profile](../sites/deployment/grid5000.json). Raw copies go under `validations-raw-output/` and operational logs stay off Git. `validations-results/` preserves selected derived records in ordinary Git, including the transferred historical results with their original checksums. Historical copies in the earlier layout retain their original paths.

The [integrated field protocol](../research-logbook/experiments/EXP-20261125-01-reprohpc-field-validation.md) records which steps fit one allocation and requires explicit authorization before execution.
