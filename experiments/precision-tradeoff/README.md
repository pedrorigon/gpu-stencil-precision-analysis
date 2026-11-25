# Precision trade-off (scientific draft)

This experiment measures the performance and numerical fidelity of the reduced-precision strategies of Fletcher and HotSpot3D against FP64. Until 24 November 2026 its directory was `precision-reduced-v3`; the rename removed the version suffix from the name and changed nothing in the design (DEC-065).

The design follows the course workflow (DEC-058 D3): [design/generate.R](design/generate.R) reads the levels and seed from `experiment.json`, randomizes each complete block with the Mersenne-Twister generator, and writes [design/design.csv](design/design.csv). ReproHPC imports that CSV unchanged.

```bash
reprohpc experiment design experiments/precision-tradeoff          # does the generator reproduce the committed CSV?
reprohpc experiment design experiments/precision-tradeoff --write  # regenerate after changing levels or seed
```

Each replicate is a complete randomized block of the 18 treatments, with one paired seed per block, so strategy contrasts compare treatments measured under the same allocation and thermal history. The design therefore sets `"blocks": "atomic"`: ReproHPC accepts a block's rows only when one session completes the whole block, ends a session at a block boundary when the forecast of the next block does not fit, and runs an unfinished block again from its first row. The rows of an unfinished block stay in the raw evidence as attempts that were not accepted.

The levels are placeholders taken from the active catalogs and the E7 performance arm of [docs/11](../../docs/11-plano-execucao-pesquisa.md). Before registering, decide the strategies, workloads, replicates, estimands, smallest effect of interest and acceptance rules, then preregister them in the research logbook. The [preregistration](../../research-logbook/experiments/EXP-20261125-02-precision-tradeoff-prereg.md) records the decisions D1 to D8, approved on 25 November 2026 (DEC-075); registration waits for the R5 pilot, which fixes sessions and blocks per session. Blocks share their session's state, so the analysis models the session × treatment interaction when blocks nest in sessions ([approved amendment](../../docs/09-emenda-blocos-atomicos.md), DEC-073), and the pilot sizes sessions and blocks per session with the `regra_sessoes` table and `reprohpc experiment plan --estimate --from-run`. The GPU clock lock is declared: following DEC-021, DEC-041 and DEC-042, each node calibrates its lock on the largest workload of each application in the design (`fl-tti-c376-a16-t0.5`, `hs3d-1024x1024x8-s5000`) in every strategy, because power draw changes with the strategy. Revisit the filter if the registered workloads change.
