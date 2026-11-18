"""The telemetry A/B pairs trials across arms, resamples blocks and applies the registered decision rule."""

import csv
import json
import math
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis" / "telemetry"))
import telemetry_overhead as T  # noqa: E402

TREATMENTS = (("fletcher", "fl-tti-c184-a16-t0.5"), ("hotspot3d", "hs3d-512x512x8-s5000"))


def run_rows(blocks: int, factor: float = 1.0, fp32_factor: float = 1.0) -> dict[str, dict]:
    rows = {}
    for block in range(1, blocks + 1):
        for case, (application, workload) in enumerate(TREATMENTS):
            for offset, precision in enumerate(("fp32", "fp64")):
                trial = f"b{block:04}-c{2 * case + offset + 1:04}-r001"
                noise = 1 + 0.001 * math.sin(block * 7 + case * 3 + offset)
                scale = factor * (fp32_factor if precision == "fp32" else 1.0)
                rows[trial] = {"reprohpc_trial": trial, "replicate": str(block), "application": application,
                               "workload_id": workload, "precision": precision, "valid": "True",
                               "kernel_time_per_sim_s": str(0.5 * noise * scale), "time_total_s": str(0.6 * noise * scale),
                               "energy_region_mj": str(1000 * noise * scale)}
    return rows


def test_pairs_follow_trial_ids_and_list_unusable_rows():
    sampled, unsampled = run_rows(3, factor=1.01), run_rows(3)
    sampled["b0001-c0001-r001"]["valid"] = "False"
    unsampled["b0002-c0002-r001"]["kernel_time_per_sim_s"] = "0"
    del unsampled["b0003-c0003-r001"]
    pairs, excluded = T.pair_trials(sampled, unsampled, T.PRIMARY_METRIC)
    assert excluded == ["b0001-c0001-r001", "b0002-c0002-r001", "b0003-c0003-r001"]
    assert len(pairs) == 9 and all(math.isclose(pair.log_ratio, math.log(1.01)) for pair in pairs)


def test_arms_from_different_plans_are_refused():
    sampled, unsampled = run_rows(1), run_rows(1)
    unsampled["b0001-c0001-r001"]["precision"] = "fp64"
    with pytest.raises(ValueError, match="share one frozen plan"):
        T.pair_trials(sampled, unsampled, T.PRIMARY_METRIC)


def test_estimates_contrast_each_precision_with_its_fp64_reference():
    pairs, _ = T.pair_trials(run_rows(4, factor=1.002, fp32_factor=1.01), run_rows(4), T.PRIMARY_METRIC)
    result = T.estimates(pairs)
    assert math.isclose(result[T.OVERALL], math.log(1.002) + math.log(1.01) / 2)
    for application, workload in TREATMENTS:
        assert math.isclose(result[T.contrast(application, workload, "fp32")], math.log(1.01))


def test_block_bootstrap_is_reproducible_and_keeps_blocks_whole():
    pairs, _ = T.pair_trials(run_rows(5, factor=1.003), run_rows(5), T.PRIMARY_METRIC)
    first, second = T.block_bootstrap(pairs, resamples=200, seed=7), T.block_bootstrap(pairs, resamples=200, seed=7)
    assert first == second and len(first[T.OVERALL]) == 200
    assert all(math.isclose(value, math.log(1.003)) for value in first[T.OVERALL])


@pytest.mark.parametrize(("low", "high", "expected"), [
    (-0.005, 0.005, "equivalent"), (0.011, 0.02, "material"), (-0.02, -0.011, "material"),
    (0.0, 0.012, "inconclusive"), (-0.012, 0.0, "inconclusive"),
])
def test_classification_uses_the_one_percent_margin_on_the_log_scale(low, high, expected):
    assert T.classify(low, high) == expected


@pytest.mark.parametrize(("intervals", "stage", "outcome", "interval_s"), [
    ({"overall": (-0.002, 0.003), "contrast": (-0.004, 0.004)}, 1, "equivalent", 0.5),
    ({"overall": (0.0105, 0.015), "contrast": (-0.004, 0.004)}, 1, "material", 1.0),
    ({"overall": (0.03, 0.05), "contrast": (-0.004, 0.004)}, 2, "escalate", None),
    ({"overall": (-0.002, 0.012), "contrast": (-0.004, 0.004)}, 1, "extend", None),
    ({"overall": (-0.002, 0.012), "contrast": (-0.004, 0.004)}, 2, "inconclusive", 1.0),
])
def test_the_registered_rule_keeps_coarsens_extends_or_escalates(intervals, stage, outcome, interval_s):
    decision = T.decide(intervals, stage)
    assert (decision["outcome"], decision["interval_s"]) == (outcome, interval_s)


def test_planning_narrows_with_blocks_and_widens_with_noise():
    pools = {("fletcher", "fl", "fp32"): [-0.002, 0.0, 0.001, 0.02], ("fletcher", "fl", "fp64"): [-0.0005, 0.0, 0.0005]}
    rows = {(row["blocks"], row["noise_scale"], row["estimand"]): row["halfwidth_percent"]
            for row in T.plan(pools, simulations=400, seed=3)}
    assert rows[(20, 1.0, T.OVERALL)] < rows[(10, 1.0, T.OVERALL)] < rows[(10, 3.0, T.OVERALL)]


def write_csv(path: Path, rows: dict[str, dict]) -> Path:
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(next(iter(rows.values()))), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows.values())
    return path


def test_decide_writes_the_decision_and_its_pairs(tmp_path):
    sampled = write_csv(tmp_path / "sampled.csv", run_rows(10, factor=1.001))
    unsampled = write_csv(tmp_path / "unsampled.csv", run_rows(10))
    assert T.main(["decide", "--sampled", str(sampled), "--unsampled", str(unsampled), "--stage", "1",
                   "--into", str(tmp_path / "out")]) == 0
    decision = json.loads((tmp_path / "out/decide.json").read_text())
    assert decision["outcome"] == "equivalent" and decision["interval_s"] == 0.5 and decision["pairs"] == 40
    assert math.isclose(decision["estimates"][T.OVERALL]["ratio"], 1.001, rel_tol=1e-9)
    assert set(decision["secondary"]) == set(T.SECONDARY_METRICS)
    assert len((tmp_path / "out/pairs.csv").read_text().splitlines()) == 41


def test_plan_reads_the_committed_tupi6_replicates(tmp_path):
    replicates = ROOT / "analysis/telemetry/tupi6-d285fc3-replicates.csv"
    assert T.main(["plan", "--replicates", str(replicates), "--simulations", "200", "--into", str(tmp_path)]) == 0
    plan = json.loads((tmp_path / "plan.json").read_text())
    assert {row["estimand"] for row in plan["rows"]} == {T.OVERALL, *(T.contrast(a, w, "fp32") for a, w in TREATMENTS)}
    assert (tmp_path / "plan.csv").is_file()


def test_unparsable_measurements_are_excluded_and_an_empty_comparison_is_refused():
    sampled, unsampled = run_rows(1), run_rows(1)
    for row in sampled.values():
        row["kernel_time_per_sim_s"] = "NA"
    pairs, excluded = T.pair_trials(sampled, unsampled, T.PRIMARY_METRIC)
    assert not pairs and len(excluded) == 4
    with pytest.raises(ValueError, match="share no usable trial"):
        T.analyze(sampled, unsampled, stage=1)
