#!/usr/bin/env python3
"""DEC-050: estima a discretização e reavalia a adequação a partir dos dados gravados."""
import argparse
from collections import Counter
import csv
from itertools import combinations
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "applications" / "integration"))
import common as C  # noqa: E402
from collect_refinement import FIELDS, SCHEMA  # noqa: E402
from rowstate import number, truth  # noqa: E402

PROTOCOL = "stencil_numerical_adequacy/1"
KAPPA_LIMIT = 0.1
MIN_ALIGNMENT = 0.95
ROUND_OFF_FACTOR = 32 * sys.float_info.epsilon
# DEC-082: no Fletcher, a fonte entra um passo à frente e soma um termo de primeira ordem ao de segunda do leapfrog.
# Com u_k = u* + a·h_k + b·h_k² e h_k = h/2^k, (2/3)(u0 + 3u1 − 4u2) estima u0 − u*. A combinação
# u0 − 7u1 + 14u2 − 8u3 anula u*, a e b e deixa 0,328·c·h³ de um termo de terceira ordem, que enviesaria a estimativa
# em 0,875·c·h³. As normas saem das distâncias entre pares, porque os coeficientes de cada combinação somam zero.
TWO_TERM_ESTIMATE = (2 / 3, 2, -8 / 3, 0)
TWO_TERM_RESIDUAL = (1, -7, 14, -8)
TWO_TERM_BIAS_PER_RESIDUAL = 0.875 / 0.328125
MAX_TWO_TERM_BIAS = 0.1


def rms_values(comparisons, keys):
    """Distâncias no mesmo conjunto de pontos, com todos os valores finitos."""
    samples = [comparisons[k] for k in keys]
    cells = samples[0]["cells"]
    if cells <= 0 or any(m["nonfinite"] or m["cells"] != cells for m in samples):
        raise ValueError("invalid_comparison_support")
    values = [m["rmse"] for m in samples] + [m["reference_rms"] for m in samples]
    if any(v is None or not math.isfinite(v) or v < 0 for v in values):
        raise ValueError("invalid_difference")
    n = len(keys)
    return values[:n], cells, ROUND_OFF_FACTOR * max(values[n:])


def cosine(a, b, c):
    """Cosseno entre diferenças consecutivas com normas a, b e norma da soma c."""
    scale = max(a, b, c)
    a, b, c = a / scale, b / scale, c / scale
    return math.fsum([c*c, -a*a, -b*b]) / (2*a*b)


def richardson(comparisons, keys, ratio):
    """Extrapolação no nível grosso, com decaimento acima do piso e direções alinhadas."""
    if not math.isfinite(ratio) or ratio <= 1:
        raise ValueError("invalid_refinement_ratio")
    (d01, d12, d02), cells, floor = rms_values(comparisons, keys)
    if min(d01, d12) <= floor:
        raise ValueError("roundoff_floor")
    if d01 <= d12:
        raise ValueError("nonconvergent")
    alignment = cosine(d01, d12, d02)
    if not MIN_ALIGNMENT <= alignment <= 1 + 1e-10:
        raise ValueError("misaligned_differences")
    order = (math.log(d01) - math.log(d12)) / math.log(ratio)
    correction = 1 / (-math.expm1(-order * math.log(ratio)))
    return {"order": order, "alignment": alignment, "rmse": correction * d01,
            "factor": correction, "d01": d01, "cells": cells}


def combination_square(distances, coefficients):
    """Quadrado médio de sum c_k u_k, com sum c_k = 0, pelas distâncias RMS entre pares no mesmo suporte."""
    terms = [-coefficients[i] * coefficients[j] * distances[(i, j)]**2
             for i, j in combinations(range(len(coefficients)), 2)]
    return math.fsum(terms), math.fsum(abs(term) for term in terms)


def two_term(comparisons):
    """Erro temporal do nível grosso pelo modelo de primeira e segunda ordem, testado pelo quarto nível."""
    pairs = list(combinations(range(4), 2))
    values, cells, floor = rms_values(comparisons, [f"t{i}t{j}" for i, j in pairs])
    distances = dict(zip(pairs, values))
    d01, d12, d23 = distances[(0, 1)], distances[(1, 2)], distances[(2, 3)]
    if min(d01, d12, d23) <= floor:
        raise ValueError("roundoff_floor")
    if not d01 > d12 > d23:
        raise ValueError("nonconvergent")
    estimate, estimate_scale = combination_square(distances, TWO_TERM_ESTIMATE)
    residual, residual_scale = combination_square(distances, TWO_TERM_RESIDUAL)
    resolution = 1e3 * sys.float_info.epsilon
    if estimate <= resolution * estimate_scale or residual < -resolution * residual_scale:
        raise ValueError("inconsistent_two_term")
    rmse = math.sqrt(estimate)
    bias = TWO_TERM_BIAS_PER_RESIDUAL * math.sqrt(max(residual, 0.0)) / rmse
    return {"rmse": rmse, "model_bias": bias, "cells": cells, "d01": d01,
            "order_012": math.log2(d01 / d12), "order_123": math.log2(d12 / d23),
            "alignment_012": cosine(d01, d12, distances[(0, 2)]), "alignment_123": cosine(d12, d23, distances[(1, 3)])}


def total_discretization(comparisons, temporal, spatial):
    """Norma da soma das correções no mesmo suporte, incluindo sua covariância."""
    (t0s1, t1t2, t0t2, t1s1), cells, floor = rms_values(comparisons, ("t0s1", "t1t2", "t0t2", "t1s1"))
    if cells != temporal["cells"] or cells != spatial["cells"]:
        raise ValueError("invalid_comparison_support")
    a, b = temporal["d01"], spatial["d01"]
    scale = max(a, b, t0s1, t1t2, t0t2, t1s1)
    dot = math.fsum(sign * (d / scale)**2
                    for sign, d in ((1, t0s1), (1, t1t2), (-1, t0t2), (-1, t1s1))) / 2
    denom = (a / scale) * (b / scale)
    if denom == 0 or abs(dot) > denom * (1 + 1e-10):
        raise ValueError("inconsistent_coupling")
    alignment = max(-1.0, min(1.0, dot / denom))
    t, s = temporal["rmse"], spatial["rmse"]
    scale = max(t, s)
    t_scaled, s_scaled = t / scale, s / scale
    combined = scale * math.sqrt((t_scaled - s_scaled)**2 + 2 * (1 + alignment) * t_scaled * s_scaled)
    if not math.isfinite(combined) or combined <= max(floor, scale * math.sqrt(ROUND_OFF_FACTOR)):
        raise ValueError("unresolved_total_error")
    return combined


def estimate(workload, field, comparisons):
    base = workload["time"][0]["states"][field]
    record = {
        "application": workload["application"], "workload_id": workload["workload_id"], "field": field,
        "reference_sha256": base["sha256"], "space_scope": workload["space_scope"],
    }
    axes = {}
    two_terms = workload["application"] == "fletcher" and len(workload["time"]) == 4
    for axis, keys in (("time", ("t0t1", "t1t2", "t0t2")), ("space", ("t2s1", "s1s2", "t2s2"))):
        ratio = workload[f"{axis}_ratio"]
        if ratio is None:
            record[f"{axis}_status"] = "missing_spatial_refinement"
            continue
        if axis == "time" and two_terms:
            record["time_model"] = "two_term"
            try:
                result = two_term(comparisons)
            except ValueError as error:
                record["time_status"] = str(error)
                continue
            record.update({f"time_{key}": value for key, value in result.items() if key not in ("cells", "d01")})
            if result["model_bias"] > MAX_TWO_TERM_BIAS:
                record["time_status"] = "two_term_unvalidated"
                continue
            axes[axis] = result
            record["time_status"] = "estimated"
            continue
        try:
            axes[axis] = richardson(comparisons, keys, ratio)
        except ValueError as error:
            record[f"{axis}_status"] = str(error)
        else:
            record.update({f"{axis}_{key}": axes[axis][key] for key in ("order", "alignment", "rmse")})
            record[f"{axis}_status"] = "estimated"
    if len(axes) == 2 and two_terms:
        # A covariância com o refinamento espacial supõe a correção na direção de u0 − u1, o que o modelo de dois
        # termos não garante.
        record["status"] = "two_term_coupling_unsupported"
    elif len(axes) == 2:
        try:
            record["discretization_rmse"] = total_discretization(comparisons, axes["time"], axes["space"])
        except ValueError as error:
            record["status"] = str(error)
        else:
            record.update(status="estimated", cells=axes["time"]["cells"])
    else:
        record["status"] = "incomplete_refinement"
    return record


def estimates(paths):
    found = {}
    for path in paths:
        data = C.load_json(path)
        if data["schema"] != SCHEMA:
            raise ValueError(f"{path}: esquema de coleta incompatível")
        for workload in data["workloads"]:
            for field, comparisons in workload["fields"].items():
                row = estimate(workload, field, comparisons)
                key = tuple(row[k] for k in ("application", "workload_id", "field", "reference_sha256"))
                if key in found and row != found[key]:
                    raise ValueError(f"estimativas diferentes para a mesma referência: {key}")
                found[key] = row
    return found


def adequate(row, field, by_reference):
    """Resultado por campo. Uma lacuna de dados deixa o resultado indeterminado."""
    app = row["application"]
    prefix = "acc_q_" if field == "q" else "acc_"
    suffix = "_interior" if app == "fletcher" else ""
    checksum_key = "reference_q_sha256" if field == "q" else "reference_sha256"
    reference = row.get(checksum_key)
    error = number(row.get(f"{prefix}rmse{suffix}"))
    estimate_row = by_reference.get((app, row["workload_id"], field, reference), {})
    e0 = estimate_row.get("discretization_rmse")
    output = {
        "application": app, "workload_id": row["workload_id"], "field": field, "precision": row["precision"],
        "node": row.get("node"), "campaign": row.get("campaign"), "trial_id": row.get("trial_id"),
        "strategy_id": row.get("strategy_id"), "implementation_id": row.get("implementation_id"),
        "reference_sha256": reference, "run_status": row.get("status"), "timing_valid": row.get("valid"),
        "previous_criterion_pass": row.get("acc_criterion_pass"),
        "rmse": error, "discretization_rmse": e0, "kappa": None,
    }
    if row.get("status") != "ok":
        return dict(output, status="no_state", reason="run_not_completed")
    if not truth(row.get("accuracy")):
        return dict(output, status="no_state", reason="accuracy_not_requested")
    if number(row.get(prefix + "nonfinite_reference")):
        return dict(output, status="indeterminate", reason="nonfinite_reference")
    if number(row.get(prefix + "nonfinite_candidate")):
        return dict(output, status="inadequate", reason="nonfinite_candidate")
    count = number(row.get(f"{prefix}n_compared{suffix}"))
    if row.get(prefix + "error") or error is None or not math.isfinite(error) or error < 0 or not count:
        return dict(output, status="indeterminate", reason="missing_field_metric")
    if not reference or e0 is None:
        return dict(output, status="indeterminate", reason=estimate_row.get("status", "missing_matched_refinement"))
    if count != estimate_row["cells"]:
        return dict(output, status="indeterminate", reason="invalid_comparison_support")
    kappa = error / e0
    return dict(output, status="adequate" if kappa <= KAPPA_LIMIT else "inadequate",
                reason="kappa", kappa=kappa)


def write_table(path, rows):
    if rows:
        columns = list(dict.fromkeys(k for row in rows for k in row))
        with path.open("x", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)


def evaluate_runs(runs, by_reference):
    for run in runs:
        fields = [adequate(run, field, by_reference) for field in FIELDS[run["application"]]]
        dispositions = {field["status"] for field in fields}
        outcome = "inadequate" if "inadequate" in dispositions else (
            next(iter(dispositions)) if len(dispositions) == 1 else "indeterminate"
        )
        for field in fields:
            yield dict(field, run_adequacy=outcome)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, help="CSV de tentativas com métricas de campos")
    parser.add_argument("--refinement", type=Path, action="append", default=[], help="refinement.json (repetível)")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if not args.runs and not args.refinement:
        parser.error("indique --runs ou --refinement")
    by_reference = estimates(args.refinement)
    rows = list(evaluate_runs(C.read_csv(args.runs), by_reference)) if args.runs else []
    args.output_dir.mkdir(parents=True)
    write_table(args.output_dir / "discretization.csv", list(by_reference.values()))
    write_table(args.output_dir / "adequacy.csv", rows)
    counts = Counter((r["application"], r["status"], r["reason"]) for r in rows)
    C.write_json(args.output_dir / "provenance.json", {
        "protocol": PROTOCOL, "kappa_limit": KAPPA_LIMIT, "minimum_alignment": MIN_ALIGNMENT,
        "roundoff_factor": ROUND_OFF_FACTOR, "two_term_max_bias": MAX_TWO_TERM_BIAS, "git": C.git_state(), "analysis_sha256": C.sha256(__file__),
        "inputs": {str(path): C.sha256(path) for path in [args.runs, *args.refinement] if path},
        "counts": [{"application": a, "status": s, "reason": r, "fields": n}
                   for (a, s, r), n in sorted(counts.items())],
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
