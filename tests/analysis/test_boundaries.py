"""X1 (precision boundaries): H4 slopes and H3 quadrature on a synthetic E/M grid whose answers are known (G5)."""

import csv
import json
import math
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[2]
COLUMNS = ("node", "trial_id", "application", "workload_id", "strategy_id", "component", "e", "m", "coefficients_e",
           "coefficients_m", "specials", "dt2", "rounding", "rounding_seed", "error", "l2_p", "l2_q",
           "update_lost_fraction", "increment_zeroed_fraction", "out_of_range_stores", "nonfinite_stores",
           "saturated_final", "increment_out_of_range")
PLAN = {
    "schema": "stencil-boundaries-plan/1",
    "workloads": {"confirmatory": {"fletcher": "fl-ret", "hotspot3d": "hs-ret"},
                  "descriptive": {"fletcher": "fl-anc", "hotspot3d": "hs-anc"}},
    "h4": {"band": [-1.2, -0.8], "confidence": 0.95, "minimum_points": 4, "minimum_seeds": 3,
           "series": [{"application": "fletcher", "component": "state", "e": 8, "rounding": "RN", "m": [6, 12]},
                      {"application": "hotspot3d", "component": "state", "e": 5, "rounding": "SR", "m": [1, 10]},
                      {"application": "hotspot3d", "component": "increment", "e": 5, "rounding": "SR", "m": [1, 7]},
                      {"application": "hotspot3d", "component": "increment", "e": 5, "rounding": "RN", "m": [6, 10]}],
           "exclusions": {"nonfinite": True, "saturation": True, "stagnation_rn_fraction": 0.5, "floor_factor": 2}},
    "h3": {"application": "fletcher", "e": 8, "state_m": [7, 11], "coefficients_m": [5, 9], "fields": ["l2_p", "l2_q"],
           "band_log2": 0.25, "majority": 0.5, "trend_span_log2": 0.5, "minimum_cells": 10},
}


def row(application, workload, component, e, m, error, rounding="RN", seed="1", coefficients_m="", l2=None, **extra):
    if component == "cross":
        strategy = f"logical-state-e{e}m{m}-coefficients-e{e}m{coefficients_m}"
    else:
        strategy = f"logical-{component}-e{e}m{m}" + ("-sr" if rounding == "SR" else "")
    values = {"node": "fixture", "application": application, "workload_id": workload, "strategy_id": strategy,
              "component": component, "e": e, "m": m, "coefficients_e": e if component == "cross" else "",
              "coefficients_m": coefficients_m, "specials": "IEEE", "dt2": "FALSE", "rounding": rounding,
              "rounding_seed": seed, "error": error, "l2_p": "" if l2 is None else l2, "l2_q": "" if l2 is None else l2,
              "update_lost_fraction": 0, "increment_zeroed_fraction": "", "out_of_range_stores": 0,
              "nonfinite_stores": 0, "saturated_final": "", "increment_out_of_range": ""}
    values.update(extra)
    return values


def synthetic_grid():
    rows = []
    # Fletcher state RN: retained halves per bit (H4 holds) up to a point on the FP32 floor; the anchor loses half a
    # bit per bit (H4 contradicted).
    # The same state rows give the single-component L2 error of H3 (2^-M).
    for workload, slope in (("fl-ret", -1.0), ("fl-anc", -0.5)):
        rows.append(row("fletcher", workload, "state", 8, 23, 1e-9))
        for m in range(6, 13):
            error = 3 * 2.0 ** (slope * m) * (1 + 0.01 * math.sin(m))
            rows.append(row("fletcher", workload, "state", 8, m, 1.5e-9 if workload == "fl-ret" and m == 12 else error,
                            l2=2.0 ** -m))
    # HotSpot3D state SR, five seeds around -1 (H4 holds).
    rows.append(row("hotspot3d", "hs-ret", "state", 8, 23, 1e-9))
    for seed, wiggle in zip("12345", (-0.02, 0.01, 0.0, 0.02, -0.01)):
        for m in range(1, 11):
            rows.append(row("hotspot3d", "hs-ret", "state", 5, m, 2.0 ** ((-1 + wiggle) * m), "SR", seed))
    # HotSpot3D increment SR: seeds disagree (-1.3 to -0.7), the interval straddles the band (inconclusive).
    for seed, slope in zip("12345", (-1.3, -0.7, -1.0, -1.2, -0.8)):
        for m in range(1, 8):
            rows.append(row("hotspot3d", "hs-ret", "increment", 5, m, 2.0 ** (slope * m), "SR", seed))
    # HotSpot3D increment RN: stagnation at M = 6 and saturation at M = 7 leave three points (undetermined).
    for m in range(6, 11):
        extra = {"increment_zeroed_fraction": 0.7} if m == 6 else {"increment_out_of_range": 5} if m == 7 else {}
        rows.append(row("hotspot3d", "hs-ret", "increment", 5, m, 2.0 ** -m, **extra))
    # H3: single-component errors and the cross. Retained: exact quadrature. Anchor: linear sum (mostly outside).
    for workload in ("fl-ret", "fl-anc"):
        for c in range(5, 10):
            rows.append(row("fletcher", workload, "coefficients", 8, c, 0.5 * 2.0 ** -c, l2=0.5 * 2.0 ** -c))
        for s in range(7, 12):
            for c in range(5, 10):
                a, b = 2.0 ** -s, 0.5 * 2.0 ** -c
                observed = math.hypot(a, b) if workload == "fl-ret" else a + b
                rows.append(row("fletcher", workload, "cross", 8, s, observed, coefficients_m=c, l2=observed))
    assert len({(r["workload_id"], r["strategy_id"], r["rounding_seed"]) for r in rows}) == len(rows)
    for index, item in enumerate(rows, 1):
        item["trial_id"] = f"b0001-c{index:04d}-r001"
    # Determinism controls in block 2: an identical repeat of an RN cell (counted once) and a diverging one (flagged).
    rows.append({**next(r for r in rows if r["workload_id"] == "fl-ret" and r["strategy_id"] == "logical-state-e8m9"),
                 "trial_id": "b0002-c0001-r001", "rounding_seed": "2"})
    diverging = next(r for r in rows if r["workload_id"] == "hs-ret" and r["strategy_id"] == "logical-increment-e5m8")
    rows.append({**diverging, "trial_id": "b0002-c0002-r001", "rounding_seed": "2", "error": 2 * diverging["error"]})
    return rows


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="requires the analysis environment")
def test_h4_and_h3_verdicts_on_a_synthetic_grid(tmp_path):
    grid = tmp_path / "grade_em.csv"
    with grid.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(synthetic_grid())
    plan = tmp_path / "analysis-plan.json"
    plan.write_text(json.dumps(PLAN))
    out = tmp_path / "boundaries"
    result = subprocess.run(["Rscript", "analysis/numerical/boundaries.R", str(grid), str(plan), str(out)],
                            cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr

    with (out / "tables/h4_inclinacoes.csv").open(newline="") as stream:
        slopes = {(r["application"], r["component"], r["rounding"], r["workload_id"]): r for r in csv.DictReader(stream)}
    retained = slopes["fletcher", "state", "RN", "fl-ret"]
    assert (retained["role"], retained["verdict"], retained["points"]) == ("confirmatória", "confirma", "6")
    assert abs(float(retained["slope"]) + 1) < 0.02
    anchor = slopes["fletcher", "state", "RN", "fl-anc"]
    assert (anchor["role"], anchor["verdict"]) == ("descritiva", "contraria") and abs(float(anchor["slope"]) + 0.5) < 0.02
    state_sr = slopes["hotspot3d", "state", "SR", "hs-ret"]
    assert (state_sr["verdict"], state_sr["seeds"], state_sr["points"]) == ("confirma", "5", "50")
    assert slopes["hotspot3d", "increment", "SR", "hs-ret"]["verdict"] == "inconclusiva"
    increment_rn = slopes["hotspot3d", "increment", "RN", "hs-ret"]
    assert (increment_rn["verdict"], increment_rn["points"]) == ("indeterminada", "3")

    with (out / "tables/determinismo.csv").open(newline="") as stream:
        repeats = {(r["workload_id"], r["strategy_id"]): r for r in csv.DictReader(stream)}
    assert set(repeats) == {("fl-ret", "logical-state-e8m9"), ("hs-ret", "logical-increment-e5m8")}
    assert (repeats["fl-ret", "logical-state-e8m9"]["identical"], repeats["fl-ret", "logical-state-e8m9"]["repetitions"]) == \
        ("TRUE", "2")
    assert repeats["hs-ret", "logical-increment-e5m8"]["identical"] == "FALSE"

    with (out / "tables/h4_pontos.csv").open(newline="") as stream:
        reasons = {(r["workload_id"], r["component"], r["rounding"], r["m"]): r["exclusion"] for r in csv.DictReader(stream)}
    assert reasons["fl-ret", "state", "RN", "12"] == "piso do FP32"
    assert reasons["hs-ret", "increment", "RN", "6"] == "estagnação"
    assert reasons["hs-ret", "increment", "RN", "7"] == "saturação"
    assert reasons["fl-ret", "state", "RN", "9"] == "NA"

    with (out / "tables/h3_resumo.csv").open(newline="") as stream:
        h3 = {(r["workload_id"], r["field"]): r for r in csv.DictReader(stream)}
    for field in ("l2_p", "l2_q"):
        exact = h3["fl-ret", field]
        assert (exact["verdict"], exact["cells"], float(exact["outside_fraction"])) == ("confirma", "25", 0.0)
        assert abs(float(exact["median_log2"])) < 1e-9
        linear = h3["fl-anc", field]
        assert linear["verdict"] == "contraria" and float(linear["outside_fraction"]) == 18 / 25
    assert (h3["fl-ret", "p e q"]["verdict"], h3["fl-anc", "p e q"]["verdict"]) == ("confirma", "contraria")
    for name in ("h4-inclinacoes", "h3-quadratura"):
        assert (out / f"figures/{name}.png").stat().st_size > 100
        assert (out / f"figures/{name}.pdf").read_bytes().startswith(b"%PDF-")
