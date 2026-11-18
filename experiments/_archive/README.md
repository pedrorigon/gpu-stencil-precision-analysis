# Historical design generators

Each file is the exact generator that produced one archived design, identified by the first 12 hex digits of the `generator_sha256` recorded in its metadata. The designs and metadata stay byte for byte in [research-logbook/artifacts/designs](../../research-logbook/artifacts/designs/README.md). The generators expect the repository layout of their recorded commit, so read them as evidence and run them only from a detached checkout of that commit.

| Design | Generator | Commit |
|---|---|---|
| `hotspot3d_pilot` | [hotspot3d_pilot-0718a6c11ec6.R](generators/hotspot3d_pilot-0718a6c11ec6.R) | `47de4daf8738` |
| `hotspot3d_pilot_v2` | [hotspot3d_pilot_v2-0e75d11219a1.R](generators/hotspot3d_pilot_v2-0e75d11219a1.R) | `47de4daf8738` |
| `precision_cubic_24564mib` | [precision_cubic-f138d193ece7.R](generators/precision_cubic-f138d193ece7.R) | `76d18239bccc` |
| `precision_cubic_fletcher_ext_24564mib` | [precision_cubic-4331b76d1cf1.R](generators/precision_cubic-4331b76d1cf1.R) | `71ffff4a20f9` |
| `precision_factorial` (DEC-041 and DEC-047 cohort) | [precision_factorial-3dfdfcd2f1dc.R](generators/precision_factorial-3dfdfcd2f1dc.R) | `e46a6c610c08` |
| `precision_factorial_smoke` | [precision_factorial-3dfdfcd2f1dc.R](generators/precision_factorial-3dfdfcd2f1dc.R) | `e46a6c610c08` |
| `precision_factorial_acceptance` | [precision_factorial-3a4a1878fa8e.R](generators/precision_factorial-3a4a1878fa8e.R) | `ac83f22faf54` |
| `precision_factorial_validation` | [precision_factorial-4b38a694dff6.R](generators/precision_factorial-4b38a694dff6.R) | `e6b0bbd4ca8d` |
| `precision_histogram_c248` | [precision_histogram-35230ab4f07c.R](generators/precision_histogram-35230ab4f07c.R) | `42edf7d5cd76` |
| `precision_study` | [precision_study-87e1db4b5207.R](generators/precision_study-87e1db4b5207.R) | `627eeb1a9621` |

The historical cohorts keep their own protocol and runner (`c216ebc`). New experiments live in sibling directories and never mix rows with these designs.
