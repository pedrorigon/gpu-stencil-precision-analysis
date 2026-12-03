"""DEC-050: respostas conhecidas, lacunas históricas e contrato por referência."""
import csv
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "analysis" / "numerical"))
import adequacy as A


def comparisons(spatial_sign=1):
    # Estado limite 10. Erro temporal 2, 1, 0.5 e espacial 3, 1, 1/3.
    grid = {
        "t0": 12 + 3 * spatial_sign, "t1": 11 + 3 * spatial_sign, "t2": 10.5 + 3 * spatial_sign,
        "s1": 10.5 + spatial_sign, "s2": 10.5 + spatial_sign / 3,
    }
    return {a + b: {"rmse": abs(grid[a] - grid[b]), "reference_rms": abs(grid[b]), "cells": 8, "nonfinite": 0}
            for a, b in (("t0", "t1"), ("t1", "t2"), ("t0", "t2"), ("t2", "s1"), ("s1", "s2"),
                         ("t2", "s2"), ("t0", "s1"), ("t1", "s1"))}


def workload(spatial_sign=1, space=True):
    return {"application": "hotspot3d", "workload_id": "thermal", "time": [{"states": {"temperature": {"sha256": "a"}}}],
            "time_ratio": 2, "space_ratio": 3 if space else None, "space_scope": "horizontal_fixed_layers" if space else None,
            "fields": {"temperature": comparisons(spatial_sign)}}


@pytest.mark.parametrize("spatial_sign, expected", [(1, 5), (-1, 1)])
def test_richardson_including_coupling(spatial_sign, expected):
    data = workload(spatial_sign)
    r = A.estimate(data, "temperature", data["fields"]["temperature"])
    assert r["time_order"] == pytest.approx(1)
    assert r["space_order"] == pytest.approx(1)
    assert r["time_rmse"] == pytest.approx(2)
    assert r["space_rmse"] == pytest.approx(3)
    assert r["discretization_rmse"] == pytest.approx(expected)
    assert r["status"] == "estimated" and r["reference_sha256"] == "a"


def two_term_series(third_order=0.0, h=0.1):
    """Four FP64 levels u_k = u* + a·h_k + b·h_k² + c·h_k³ with h_k = h/2^k, and their pairwise RMS distances."""
    exact, a, b, c = [1, 2, 3, 4], [1, -1, 0.5, 0.2], [3, 8, -5, 10], [5, -3, 2, 1]
    levels = [[u + ai * hk + bi * hk**2 + third_order * ci * hk**3 for u, ai, bi, ci in zip(exact, a, b, c)]
              for hk in (h / 2**k for k in range(4))]
    rms = lambda v: (sum(x * x for x in v) / len(v)) ** 0.5
    comparisons = {f"t{i}t{j}": {"rmse": rms([x - y for x, y in zip(levels[i], levels[j])]),
                                 "reference_rms": rms(levels[j]), "cells": 4, "nonfinite": 0}
                   for i in range(4) for j in range(i + 1, 4)}
    error = rms([ai * h + bi * h**2 for ai, bi in zip(a, b)])
    data = {"application": "fletcher", "workload_id": "wave", "time_ratio": 2, "space_ratio": None,
            "space_scope": None, "time": [{"states": {"p": {"sha256": "f"}}}] * 4, "fields": {"p": comparisons}}
    return data, error


def test_two_term_temporal_error_is_tested_by_the_fourth_level():
    data, error = two_term_series()
    r = A.estimate(data, "p", data["fields"]["p"])
    assert r["time_model"] == "two_term" and r["time_status"] == "estimated"
    assert r["time_rmse"] == pytest.approx(error, rel=1e-9)
    assert r["time_model_bias"] < 1e-6
    # The first-order term dominates the coarse pair, so the observed order leans to 1 as the levels refine.
    assert 1 < r["time_order_123"] < r["time_order_012"] < 2
    # Without a spatial refinement the Fletcher estimate stays a diagnostic, as before.
    assert r["status"] == "incomplete_refinement" and r["space_status"] == "missing_spatial_refinement"


@pytest.mark.parametrize("third_order, status", [(0.5, "estimated"), (40.0, "two_term_unvalidated")])
def test_a_third_order_term_beyond_the_bias_limit_rejects_the_two_term_model(third_order, status):
    data, error = two_term_series(third_order)
    r = A.estimate(data, "p", data["fields"]["p"])
    assert r["time_status"] == status
    assert (r["time_model_bias"] <= A.MAX_TWO_TERM_BIAS) == (status == "estimated")


def test_two_term_series_must_converge():
    data, _ = two_term_series()
    data["fields"]["p"]["t2t3"]["rmse"] = data["fields"]["p"]["t1t2"]["rmse"] * 1.01
    assert A.estimate(data, "p", data["fields"]["p"])["time_status"] == "nonconvergent"


@pytest.mark.parametrize("key, field, value, status", [
    ("t0t1", "cells", 0, "invalid_comparison_support"),
    ("t1t2", "cells", 7, "invalid_comparison_support"),
    ("t0t2", "nonfinite", 1, "invalid_comparison_support"),
    ("t0t2", "rmse", None, "invalid_difference"),
    ("t0t2", "rmse", -1, "invalid_difference"),
    ("t0t2", "reference_rms", float("inf"), "invalid_difference"),
    ("t1t2", "rmse", 1e-17, "roundoff_floor"),
    ("t1t2", "rmse", 2, "nonconvergent"),
    ("t0t2", "rmse", 0.5, "misaligned_differences"),
    ("t0t2", "rmse", 10, "misaligned_differences"),
])
def test_unusable_comparison(key, field, value, status):
    data = workload()
    m = data["fields"]["temperature"]
    m[key][field] = value
    result = A.estimate(data, "temperature", m)
    assert result["status"] == "incomplete_refinement"
    assert result["time_status"] == status
    assert "discretization_rmse" not in result


def test_missing_spatial_series():
    data = workload(space=False)
    r = A.estimate(data, "temperature", comparisons())
    assert r["time_status"] == "estimated" and r["space_status"] == "missing_spatial_refinement"
    data["time_ratio"] = 1
    assert A.estimate(data, "temperature", comparisons())["time_status"] == "invalid_refinement_ratio"


def test_inconsistent_coupling_and_exact_cancellation():
    data = workload()
    bad = comparisons()
    bad["t0s1"]["rmse"] = 100
    assert A.estimate(data, "temperature", bad)["status"] == "inconsistent_coupling"

    bad = comparisons()
    for k in ("t0t1", "t0t2", "t1t2", "t0s1", "t1s1"):
        bad[k]["cells"] = 10
    assert A.estimate(data, "temperature", bad)["status"] == "invalid_comparison_support"

    values = comparisons(-1)
    temporal = A.richardson(values, ("t0t1", "t1t2", "t0t2"), 2)
    spatial = {"cells": 8, "d01": 2, "rmse": 2}
    with pytest.raises(ValueError, match="unresolved_total_error"):
        A.total_discretization(values, temporal, spatial)


def row(**overrides):
    return dict({"application": "hotspot3d", "workload_id": "thermal", "precision": "fp32", "status": "ok",
                 "accuracy": "1", "acc_rmse": "0.5", "acc_n_compared": "8", "reference_sha256": "a",
                 "acc_criterion_pass": "False"}, **overrides)


@pytest.mark.parametrize("overrides, status, reason", [
    ({}, "adequate", "kappa"),
    ({"acc_rmse": "0.50000001"}, "inadequate", "kappa"),
    ({"status": "timeout"}, "no_state", "run_not_completed"),
    ({"accuracy": "0"}, "no_state", "accuracy_not_requested"),
    ({"acc_nonfinite_reference": "1"}, "indeterminate", "nonfinite_reference"),
    ({"acc_nonfinite_candidate": "1"}, "inadequate", "nonfinite_candidate"),
    ({"acc_rmse": ""}, "indeterminate", "missing_field_metric"),
    ({"acc_rmse": "nan"}, "indeterminate", "missing_field_metric"),
    ({"acc_rmse": "-1"}, "indeterminate", "missing_field_metric"),
    ({"acc_n_compared": "0"}, "indeterminate", "missing_field_metric"),
    ({"acc_error": "failed"}, "indeterminate", "missing_field_metric"),
    ({"acc_n_compared": "6"}, "indeterminate", "invalid_comparison_support"),
    ({"reference_sha256": "b"}, "indeterminate", "missing_matched_refinement"),
])
def test_numerical_decision(overrides, status, reason):
    limits = {("hotspot3d", "thermal", "temperature", "a"): {"discretization_rmse": 5, "cells": 8}}
    result = A.adequate(row(**overrides), "temperature", limits)
    assert (result["status"], result["reason"]) == (status, reason)
    assert result["previous_criterion_pass"] == "False"


def test_fletcher_q_uses_own_reference_and_domain():
    run = row(application="fletcher", acc_q_rmse_interior="0.1", acc_q_n_compared_interior="4", reference_q_sha256="q")
    limit = {("fletcher", "thermal", "q", "q"): {"discretization_rmse": 2, "cells": 4}}
    assert A.adequate(run, "q", limit)["kappa"] == 0.05
    assert A.adequate(run, "p", limit)["reason"] == "missing_field_metric"
    fields = list(A.evaluate_runs([run], limit))
    assert [f["status"] for f in fields] == ["indeterminate", "adequate"]
    assert {f["run_adequacy"] for f in fields} == {"indeterminate"}
    run["acc_q_nonfinite_candidate"] = 1
    assert {f["run_adequacy"] for f in A.evaluate_runs([run], limit)} == {"inadequate"}


def test_metadata_validation_and_cli(tmp_path, monkeypatch):
    evidence = tmp_path / "input.json"
    evidence.write_text(json.dumps({"schema": A.SCHEMA, "workloads": [workload()]}))
    assert len(A.estimates([evidence, evidence])) == 1
    alternative = tmp_path / "other.json"
    alternative.write_text(json.dumps({"schema": A.SCHEMA, "workloads": [workload(-1)]}))
    with pytest.raises(ValueError, match="estimativas diferentes"):
        A.estimates([evidence, alternative])
    alternative.write_text(json.dumps({"schema": "x", "workloads": []}))
    with pytest.raises(ValueError, match="esquema"):
        A.estimates([alternative])

    input_rows = tmp_path / "runs.csv"
    A.write_table(input_rows, [row(acc_rmse="0.4999")])
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["numerical_adequacy.py", "--runs", str(input_rows), "--refinement", str(evidence),
                                     "--output-dir", str(out)])
    assert A.main() == 0
    with (out / "adequacy.csv").open() as stream:
        assert next(csv.DictReader(stream))["status"] == "adequate"
    provenance = json.loads((out / "provenance.json").read_text())
    assert provenance["inputs"][str(evidence)] == A.C.sha256(evidence)
    monkeypatch.setattr(sys, "argv", ["numerical_adequacy.py", "--output-dir", str(out)])
    with pytest.raises(SystemExit):
        A.main()
