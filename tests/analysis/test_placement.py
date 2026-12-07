"""V21 (X2 triage): losses against |delta|/gap, SR/RN ratios, bias and seed sizing on synthetic tables (G5)."""

import csv
import json
import math
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAN = {
    "schema": "stencil-placement-triage/1",
    "positions": [
        {"application": "fletcher", "id": "original-write", "label": "Fletcher · escrita (original)",
         "formulation": "original", "component": "state", "fields": ["p", "q"]},
        {"application": "fletcher", "id": "c1-write", "label": "Fletcher · escrita de p (C1)",
         "formulation": "c1", "component": "state", "fields": ["p", "q"]},
        {"application": "fletcher", "id": "c1-increment", "label": "Fletcher · incremento u (C1)",
         "formulation": "c1", "component": "increment", "fields": ["increment_p", "increment_q"]},
        {"application": "hotspot3d", "id": "write", "label": "HotSpot3D · escrita",
         "formulation": "original", "component": "state", "fields": ["temperature"]},
        {"application": "hotspot3d", "id": "increment", "label": "HotSpot3D · incremento δ",
         "formulation": "original", "component": "increment", "fields": ["increment"]}],
    "controls": [{"application": "fletcher", "strategy_id": "fp64-c1", "check": "C1 em FP64 igual ao fp64",
                  "max_relative_l2": 1e-12}],
    "sr_tolerance_sigmas": 6,
    "noise_ratio_log2": 0.5,
    "sizing": {"confidence": 0.95, "log2_ratio_halfwidths": [0.05, 0.1, 0.2], "bias_relative_halfwidths": [0.1]},
}
GRID = ("node", "application", "workload_id", "strategy_id", "trial_id", "formulation", "component", "e", "m",
        "rounding", "rounding_seed", "error", "rmse", "rmse_interior", "rmse_q", "bias", "bias_q", "l2_p", "l2_q", "l2",
        "amplitude", "amplitude_q", "correlation", "correlation_q")
DELTAS = (-0.1, -0.05, 0.0, 0.05, 0.1)  # log2(RMS SR / RMS RN) - 0.5 per seed: sd = 0.0790569


def cell(application, formulation, component, e, m, rounding, seed, rms, bias, trial, amp=0.0):
    prefix = "logical-c1-" if formulation == "c1" else "logical-"
    strategy = f"{prefix}{component}-e{e}m{m}" + ("-sr" if rounding == "SR" else "")
    fletcher = application == "fletcher"
    return {"node": "fixture", "application": application, "workload_id": "fl" if fletcher else "hs",
            "strategy_id": strategy, "trial_id": trial, "formulation": formulation, "component": component, "e": e,
            "m": m, "rounding": rounding, "rounding_seed": seed, "error": rms * 10, "rmse": rms,
            "rmse_interior": rms if fletcher else "", "rmse_q": rms if fletcher else "", "bias": bias,
            "bias_q": bias if fletcher else "", "l2_p": 4 * rms if fletcher else "", "l2_q": 4 * rms if fletcher else "",
            "l2": "" if fletcher else 4 * rms, "amplitude": 1 + amp, "amplitude_q": 1 + amp if fletcher else "",
            "correlation": 1 - 1e-4, "correlation_q": 1 - 1e-4 if fletcher else ""}


def synthetic(tmp_path):
    rows, trial = [], iter(range(1, 1000))
    tid = lambda: f"b0001-c{next(trial):04d}-r001"  # noqa: E731
    # Fletcher original write: SR costs sqrt(2) in RMS (seeds spread by DELTAS) and loses the RN bias.
    for m in (7, 9):
        rn = 2.0 ** -m
        rows.append(cell("fletcher", "original", "state", 8, m, "RN", "1", rn, 0.2 * rn, tid(), amp=-0.01))
        for seed, (d, b, a) in zip("12345", zip(DELTAS, (-0.01, 0.01, 0.0, 0.02, -0.02),
                                                (0.002, -0.002, 0.0, 0.001, -0.001))):
            rows.append(cell("fletcher", "original", "state", 8, m, "SR", seed, rn * 2 ** (0.5 + d), b * rn, tid(),
                             amp=a))
    # Fletcher C1 increment: SR halves the RMS (sustained improvement).
    rn = 2.0 ** -9
    rows.append(cell("fletcher", "c1", "increment", 8, 9, "RN", "1", rn, 0.0, tid()))
    for seed in "12345":
        rows.append(cell("fletcher", "c1", "increment", 8, 9, "SR", seed, rn / 2, 0.0, tid()))
    # HotSpot3D write: RN stagnates with a large negative bias; SR removes it.
    rows.append(cell("hotspot3d", "original", "state", 8, 10, "RN", "1", 0.5, -0.5, tid()))
    for seed, b in zip("12345", (0.004, -0.003, 0.001, -0.002, 0.0)):
        rows.append(cell("hotspot3d", "original", "state", 8, 10, "SR", seed, 0.05, b, tid()))
    # Determinism: an identical RN repeat and a diverging one.
    first = next(r for r in rows if r["strategy_id"] == "logical-state-e8m9" and r["application"] == "fletcher")
    rows.append({**first, "trial_id": "b0002-c0001-r001", "rounding_seed": "2"})
    diverging = next(r for r in rows if r["strategy_id"] == "logical-state-e8m10")
    rows.append({**diverging, "trial_id": "b0002-c0002-r001", "rounding_seed": "2", "rmse": 0.6})
    evidence = tmp_path / "evidence" / "tables"
    evidence.mkdir(parents=True)
    with (evidence / "grade_em.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=GRID)
        writer.writeheader()
        writer.writerows(rows)

    native = tmp_path / "native"
    native.mkdir()
    by_strategy = {}
    for r in rows:
        by_strategy.setdefault((r["strategy_id"], r["rounding_seed"]), r)
    gap_rows = []

    def histogram(source, field, bands, saturated, predicted, expected):
        for band, attempts, lost in bands:
            low = None if band == 0 else -12 + band - 1
            high = None if band == 17 else -12 + band
            gap_rows.append({"node": "fixture", "trial_id": source["trial_id"], "application": source["application"],
                             "workload_id": source["workload_id"], "strategy_id": source["strategy_id"],
                             "seed": source["rounding_seed"], "field": field, "band": band,
                             "log2_low": "" if low is None else low, "log2_high": "" if high is None else high,
                             "attempts": attempts, "lost": lost, "saturated": saturated,
                             "predicted_lost_nearest": predicted, "expected_lost_stochastic": expected})
    rn_ok = by_strategy["logical-state-e8m10", "1"]
    histogram(rn_ok, "temperature", [(3, 10, 10), (14, 5, 0)], 0, 10, 10.0)
    rn_bad = by_strategy["logical-state-e8m7", "1"]
    histogram(rn_bad, "p", [(3, 10, 10), (14, 5, 1)], 0, 10, 10.0)
    histogram(rn_bad, "increment_p", [(3, 10, 0)], 0, 10, 10.0)  # not a field of this position: filtered out
    sr_ok = by_strategy["logical-state-e8m10-sr", "1"]
    histogram(sr_ok, "temperature", [(11, 1000, 690), (14, 5, 0)], 0, 1000, 700.0)
    sr_bad = by_strategy["logical-state-e8m10-sr", "2"]
    histogram(sr_bad, "temperature", [(11, 1000, 900)], 0, 1000, 700.0)
    with (native / "update_gap.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(gap_rows[0]))
        writer.writeheader()
        writer.writerows(gap_rows)

    evolution = []
    for (strategy, seed), source in by_strategy.items():
        if source["application"] != "fletcher" or source["m"] != 9 or source["formulation"] != "original":
            continue
        for step in (10, 20):
            evolution.append({"node": "fixture", "trial_id": source["trial_id"], "application": "fletcher",
                              "workload_id": "fl", "strategy_id": strategy, "field": "p", "step": step,
                              "time_s": step / 10, "rmse": source["rmse"] * step, "mean_signed_error": 0})
    with (native / "evolution_all.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(evolution[0]))
        writer.writeheader()
        writer.writerows(evolution)
    (native / "runs_all.csv").write_text(
        "node,trial_id,application,workload_id,strategy_id,acc_relative_l2_error,acc_q_relative_l2_error,"
        "acc_max_abs_error,acc_rmse\n"
        "fixture,c1,fletcher,fl,fp64-c1,6e-16,8e-16,1e-18,1e-19\n"
        "fixture,c2,fletcher,fl,fp32,2e-6,1.7e-6,1e-7,1e-8\n")
    plan = tmp_path / "analysis-plan.json"
    plan.write_text(json.dumps(PLAN))
    return native, tmp_path / "evidence", plan


def table(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="requires the analysis environment")
def test_placement_triage_on_synthetic_tables(tmp_path):
    native, evidence, plan = synthetic(tmp_path)
    out = tmp_path / "placement"
    result = subprocess.run(["Rscript", "analysis/numerical/placement.R", str(native), str(evidence), str(plan),
                             str(out)], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr

    summary = {(r["position"], r["m"], r["field"]): r for r in table(out / "tables/resumo_sementes.csv")}
    noise = summary["original-write", "9", "p"]
    assert noise["seeds"] == "5" and abs(float(noise["log2_ratio"]) - 0.5) < 1e-9
    assert abs(float(noise["log2_ratio_sd"]) - math.sqrt(0.025 / 4)) < 1e-9
    assert noise["bias_includes_zero"] == "TRUE" and abs(float(noise["bias_rn"]) - 0.2 * 2 ** -9) < 1e-15
    # RN damps the amplitude by 1%; SR leaves no amplitude bias. 1 - correlation is 1e-4 in every row.
    assert abs(float(noise["amplitude_rn"]) + 0.01) < 1e-12 and noise["amplitude_includes_zero"] == "TRUE"
    assert abs(float(noise["decorrelation_sr"]) - 1e-4) < 1e-12
    assert abs(float(summary["c1-increment", "9", "q"]["log2_ratio"]) + 1) < 1e-9
    write = summary["write", "10", "temperature"]
    assert float(write["bias_rn"]) == -0.5 and write["bias_includes_zero"] == "TRUE"
    assert abs(float(write["log2_ratio"]) - math.log2(0.1)) < 1e-9

    sizing = {(r["position"], r["m"], r["field"], r["target"], r["halfwidth"]): r["seeds_needed"]
              for r in table(out / "tables/dimensionamento.csv")}
    # t(n-1) * 0.0790569 / sqrt(n) first falls below 0.2, 0.1 and 0.05 at n = 3, 5 and 13.
    assert [sizing["original-write", "9", "p", "log2 RMS SR/RN", h] for h in ("0.2", "0.1", "0.05")] == ["3", "5", "13"]
    assert sizing["c1-increment", "9", "p", "log2 RMS SR/RN", "0.1"] == "2"  # identical seeds: no spread
    assert ("original-write", "9", "p", "amplitude SR / L2 RN", "0.1") in sizing

    losses = {(r["strategy_id"], r["rounding_seed"], r["field"]): r for r in table(out / "tables/perdas.csv")}
    assert losses["logical-state-e8m10", "1", "temperature"]["consistent"] == "TRUE"
    assert losses["logical-state-e8m7", "1", "p"]["consistent"] == "FALSE"
    assert ("logical-state-e8m7", "1", "increment_p") not in losses
    assert losses["logical-state-e8m10-sr", "1", "temperature"]["consistent"] == "TRUE"
    assert losses["logical-state-e8m10-sr", "2", "temperature"]["consistent"] == "FALSE"
    assert float(losses["logical-state-e8m10", "1", "temperature"]["predicted_nearest_fraction"]) == 10 / 15

    curve = {(r["position"], r["m"], r["rounding"], r["band"]): r for r in table(out / "tables/curva_perda.csv")}
    assert float(curve["write", "10", "RN", "3"]["lost_fraction"]) == 1.0
    assert curve["write", "10", "RN", "3"]["log2_mid"] == "-9.5"

    checks = table(out / "tables/verificacoes.csv")
    assert {(c["check"], c["rows"], c["passed"]) for c in checks if c["application"] == "fletcher"} >= {
        ("C1 em FP64 igual ao fp64", "1", "1")}
    determinism = {r["strategy_id"]: r["identical"] for r in table(out / "tables/determinismo.csv")}
    assert determinism == {"logical-state-e8m9": "TRUE", "logical-state-e8m10": "FALSE"}

    trend = table(out / "tables/evolucao.csv")
    assert trend and all(abs(float(r["log2_ratio"]) - 0.5) < 1e-9 for r in trend)
    for name in ("curva-perda", "rms-final", "razao-sr-rn", "vies", "amplitude", "evolucao-razao"):
        assert (out / f"figures/{name}.png").stat().st_size > 100


PLAN_X2 = {**PLAN, "schema": "stencil-placement-plan/1",
           "workloads": {"confirmatory": {"fletcher": "fl", "hotspot3d": "hs"}},
           "h1": {"application": "hotspot3d", "positions": ["write", "increment"], "fields": ["temperature"],
                  "bias_dominance": 0.9, "stagnation_lost_fraction": 0.01, "sr_bias_band": 0.1, "minimum_seeds": 3},
           "h2": {"application": "fletcher", "positions": ["original-write", "c1-write", "c1-increment"],
                  "fields": ["p", "q"], "band_log2": [0.25, 0.75], "minimum_seeds": 3}}


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="requires the analysis environment")
def test_placement_hypotheses_on_synthetic_tables(tmp_path):
    """X2 (DEC-097): H1 and H2 verdicts per cell and position on the triage fixture plus two HotSpot3D cells with
    known outcomes: a bias-regime cell whose RN error is not bias-dominated (contradicts) and one whose SR bias
    interval straddles the band (inconclusive)."""
    native, evidence, _ = synthetic(tmp_path)
    grid = evidence / "tables/grade_em.csv"
    with grid.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    trial = iter(range(500, 600))
    tid = lambda: f"b0001-c{next(trial):04d}-r001"  # noqa: E731
    rows.append(cell("hotspot3d", "original", "state", 8, 13, "RN", "1", 1.0, -0.5, tid()))
    for seed, b in zip("12345", (0.01, -0.02, 0.0, 0.02, -0.01)):
        rows.append(cell("hotspot3d", "original", "state", 8, 13, "SR", seed, 0.01, b, tid()))
    # Increment cell whose RN state (temperature) loses half its updates: the registered regime is stagnation, read
    # from the temperature field even though the position's own field is the increment.
    increment_rn = cell("hotspot3d", "original", "increment", 5, 4, "RN", "1", 1.0, -0.5, tid())
    rows.append(increment_rn)
    for seed, b in zip("12345", (0.01, -0.01, 0.0, 0.02, -0.02)):
        rows.append(cell("hotspot3d", "original", "increment", 5, 4, "SR", seed, 0.01, b, tid()))
    rows.append(cell("hotspot3d", "original", "state", 8, 16, "RN", "1", 1.0, -0.95, tid()))
    for seed, b in zip("12345", (0.05, 0.15, 0.1, 0.08, 0.12)):
        rows.append(cell("hotspot3d", "original", "state", 8, 16, "SR", seed, 0.01, b, tid()))
    with grid.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=GRID)
        writer.writeheader()
        writer.writerows(rows)
    with (native / "update_gap.csv").open("a", newline="") as stream:
        writer = csv.writer(stream)
        for field, lost in (("temperature", 50), ("increment", 0)):
            writer.writerow(["fixture", increment_rn["trial_id"], "hotspot3d", "hs", increment_rn["strategy_id"], "1", field,
                             3, -10, -9, 100, lost, 0, 100, 100.0])
    plan = tmp_path / "plan-x2.json"
    plan.write_text(json.dumps(PLAN_X2))
    out = tmp_path / "placement-x2"
    result = subprocess.run(["Rscript", "analysis/numerical/placement.R", str(native), str(evidence), str(plan),
                             str(out)], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr

    h2 = {(r["position"], r["m"], r["field"]): r for r in table(out / "tables/h2_celulas.csv")}
    assert {h2["original-write", m, f]["verdict"] for m in ("7", "9") for f in ("p", "q")} == {"confirma"}
    assert h2["original-write", "9", "p"]["role"] == "confirmatória"
    assert (h2["c1-increment", "9", "p"]["verdict"], h2["c1-increment", "9", "p"]["sr_improves"]) == ("contraria", "TRUE")
    assert abs(float(h2["original-write", "9", "p"]["log2_ratio_second_half"]) - 0.5) < 1e-9
    summary2 = {r["position"]: r for r in table(out / "tables/h2_resumo.csv")}
    assert (summary2["original-write"]["verdict"], summary2["original-write"]["cells"]) == ("confirma", "4")
    assert summary2["c1-increment"]["verdict"] == "contraria"

    h1 = {(r["position"], r["m"]): r for r in table(out / "tables/h1_celulas.csv")}
    stagnation = h1["write", "10"]
    assert (stagnation["regime"], stagnation["rn_part"], stagnation["sr_part"], stagnation["verdict"]) == \
        ("estagnação", "não se aplica", "atende", "confirma")
    weak = h1["write", "13"]
    assert (weak["regime"], weak["rn_part"], weak["verdict"]) == ("viés", "não atende", "contraria")
    straddle = h1["write", "16"]
    assert (straddle["rn_part"], straddle["sr_part"], straddle["verdict"]) == ("atende", "inconclusiva", "inconclusiva")
    increment = h1["increment", "4"]
    assert (increment["regime"], increment["rn_part"], increment["sr_part"], increment["verdict"]) == \
        ("estagnação", "não se aplica", "atende", "confirma")
    summary1 = {r["position"]: r for r in table(out / "tables/h1_resumo.csv")}
    assert (summary1["write"]["cells"], summary1["write"]["verdict"]) == ("3", "inconclusiva")
