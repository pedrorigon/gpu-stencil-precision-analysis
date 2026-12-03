"""DEC-083: block shapes come from a planned factor, a GPU's frozen tuning or the original code."""

import json
from pathlib import Path

import pytest

import common as C
from dispatch import plan_treatments
from reprohpc.api import ReproError

ROOT = Path(__file__).resolve().parents[2]
WORKLOADS = C.load_workloads(C.workload_catalogs(ROOT))
FLETCHER, HOTSPOT = WORKLOADS["fl-tti-unified-smoke"], WORKLOADS["hs3d-unified-smoke"]


def catalog(tuned=None):
    data = json.loads((ROOT / "applications/integration/block-shapes.json").read_text())
    data["tuned"] = tuned or {}
    return data


def test_the_original_policy_keeps_each_code_shape_and_command():
    for workload, shape in ((FLETCHER, "32x8"), (HOTSPOT, "64x4")):
        shaped, record = C.shaped_workload(workload, {"strategy_id": "fp32"})
        assert shaped is workload and record == {"block_shape": shape, "block_source": "original"}
    command = C.command("/build", HOTSPOT, "fp32", "/out", "run", 0)
    assert "--block-x" not in command and "--block-y" not in command
    assert C.fletcher_args(FLETCHER)[10:12] == ["32", "8"]


def test_a_planned_factor_sets_the_shape_of_both_applications():
    shaped, record = C.shaped_workload(FLETCHER, {"strategy_id": "fp64", "block_shape": "16x8"})
    assert C.fletcher_args(shaped)[10:12] == ["16", "8"] and record["block_source"] == "factor"
    shaped, _ = C.shaped_workload(HOTSPOT, {"strategy_id": "fp64", "block_shape": "128x1"})
    command = C.command("/build", shaped, "fp64", "/out", "run", 0)
    assert command[command.index("--block-x") + 1] == "128" and command[command.index("--block-y") + 1] == "1"
    with pytest.raises(ValueError, match="fora da grade"):
        C.shaped_workload(HOTSPOT, {"strategy_id": "fp64", "block_shape": "16x8"})


def test_the_tuned_policy_reads_the_gpu_choice_and_excludes_a_factor():
    tuned = catalog({"NVIDIA GeForce RTX 4090": {"fletcher": {"fp64": "32x4"}}})
    shaped, record = C.shaped_workload(FLETCHER, {"strategy_id": "fp64"}, "tuned", "NVIDIA GeForce RTX 4090", tuned)
    assert (shaped["block_x"], shaped["block_y"]) == (32, 4) and record == {"block_shape": "32x4", "block_source": "tuned"}
    with pytest.raises(ValueError, match="sem forma ajustada"):
        C.shaped_workload(FLETCHER, {"strategy_id": "fp32"}, "tuned", "NVIDIA GeForce RTX 4090", tuned)
    with pytest.raises(ValueError, match="sem forma ajustada"):
        C.shaped_workload(FLETCHER, {"strategy_id": "fp64"}, "tuned", "NVIDIA L40S", tuned)
    with pytest.raises(ValueError, match="dispensa"):
        C.shaped_workload(FLETCHER, {"strategy_id": "fp64", "block_shape": "16x8"}, "tuned", "NVIDIA L40S", tuned)


def test_the_plan_carries_and_checks_the_block_factor():
    item = {"run_order": "1", "trial_id": "t1", "replicate": "1", "seed": "7", "application": "fletcher",
            "workload_id": "fl-tti-unified-smoke", "strategy_id": "fp64", "block_shape": "64x2"}
    row, = plan_treatments(ROOT, [item])
    assert row["block_shape"] == "64x2"
    row, = plan_treatments(ROOT, [{key: value for key, value in item.items() if key != "block_shape"}])
    assert "block_shape" not in row
    with pytest.raises(ReproError, match="Block shape"):
        plan_treatments(ROOT, [dict(item, block_shape="128x1")])


def load_selector():
    import importlib.util

    spec = importlib.util.spec_from_file_location("block_shape_select", ROOT / "validations/_tools/block-shape-select.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_registered_rule_adopts_only_clear_and_bitwise_equal_gains(tmp_path):
    times = {  # (strategy, shape): kernel seconds in replicates 1-3, and the replicate-1 final state
        ("fp64", "32x8"): ((10, 10, 10), "a"), ("fp64", "16x8"): ((9, 9.1, 8.9), "a"),
        ("fp64", "32x4"): ((9.9, 9.95, 9.85), "a"), ("fp64", "64x2"): ((5, 5, 5), "b"),
        ("fp32", "32x8"): ((10, 10, 10), "c"), ("fp32", "16x8"): ((9.5, 9.6, 10.1), "c"),
    }
    attempt = tmp_path / "attempt"
    for index, ((strategy, shape), (values, state)) in enumerate(times.items()):
        for replicate, seconds in enumerate(values, 1):
            runs = attempt / f"artifacts/trials/t{index}-{replicate}/stencil/runs.csv"
            runs.parent.mkdir(parents=True)
            runs.write_text("application,strategy_id,block_shape,replicate,valid,kernel_time_per_sim_s,final_state_sha256\n"
                            f"fletcher,{strategy},{shape},{replicate},False,1,\n"
                            f"fletcher,{strategy},{shape},{replicate},True,{seconds},{state if replicate == 1 else ''}\n")
    selector = load_selector()
    table, tuned = selector.select(selector.valid_rows([attempt]), catalog())
    assert tuned == {"fletcher": {"fp64": "16x8", "fp32": "32x8"}}
    reasons = {(row["strategy_id"], row["block_shape"]): row["reason"] for row in table}
    assert reasons[("fp64", "64x2")] == "final_state_differs" and reasons[("fp64", "16x16")] == "missing_valid_replicate"
    assert next(row for row in table if row["block_shape"] == "16x8" and row["strategy_id"] == "fp32")["max_ratio"] > 1


def test_every_frozen_table_covers_the_pilot_strategies_and_matches_its_selection():
    data = json.loads((ROOT / "applications/integration/block-shapes.json").read_text())
    grid = {app: {item["id"] for item in shapes} for app, shapes in data["grid"].items()}
    pilot = json.loads((ROOT / "validations/precision-replication-pilot/experiment.json").read_text())
    strategies = {app: set(spec["levels"]["strategy_id"]) for app, spec in pilot["applications"].items()}
    assert set(data["tuned"]) == set(data.get("tuned_origin", {}))
    for gpu, table in data["tuned"].items():
        assert {app: set(choice) for app, choice in table.items()} == strategies
        assert all(shape in grid[app] for app, choice in table.items() for shape in choice.values())
        selection = ROOT / data["tuned_origin"][gpu]["selection"]
        assert json.loads((selection.parent / "tuned.json").read_text()) == {gpu: table}
