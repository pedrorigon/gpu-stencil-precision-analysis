#!/usr/bin/env python3
"""Quantis do erro por ponto, |p - p_FP64|, nas amostras do volume do Fletcher (DEC-029) — Fase 2.

Lê as amostras gravadas pelo solver e grava uma linha por estratégia e instante: frações de pontos idênticos e não finitos, e os
quantis 1, 25, 50, 75 e 99% e o máximo. O caderno da Etapa 2 usa esta tabela nos boxplots, sem precisar dos 31 GB de amostras.

Uso: analysis/pointwise_error_quantiles.py <campanha de propagação> <saída.csv>
"""
import csv
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_propagation as R  # noqa: E402


def main():
    camp, out = sys.argv[1], sys.argv[2]
    with open(os.path.join(camp, "runs.csv")) as f:
        strategies = [r["precision"] for r in csv.DictReader(f) if r["status"] == "ok"]
    ref = R.Samples(os.path.join(camp, "fp64"))
    instants = [s for s in ref.steps if s in (100, 200, 300, 400, 500)]
    rows = []
    for p in strategies:
        s = R.Samples(os.path.join(camp, p))
        for step in instants:
            a = s.read(step)["vol"].astype(np.float64).ravel()
            b = ref.read(step)["vol"].astype(np.float64).ravel()
            finite = np.isfinite(a)
            d = np.abs(a[finite] - b[finite])
            q = np.percentile(d, [1, 25, 50, 75, 99]) if d.size else [np.nan] * 5
            rows.append({"precision": p, "step": step, "t_s": step * ref.m["dt"], "points": a.size, "exact_fraction": float(np.mean(d == 0)) if d.size else 0.0,
                         "nonfinite": int((~finite).sum()), "p01": q[0], "p25": q[1], "p50": q[2], "p75": q[3], "p99": q[4], "max": float(d.max()) if d.size else np.nan,
                         "reference_max_abs": float(np.abs(b).max())})
        print(p, flush=True)
    with open(out, "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    print(f"-> {out}: {len(rows)} linhas")


if __name__ == "__main__":
    main()
