"""The direct × ReproHPC overhead protocol: frozen design, paired analysis and one local block."""

import csv
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "validations/controller-overhead/overhead.py"


def module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


overhead = module(DRIVER, "controller_overhead")
analysis = module(ROOT / "validations/controller-overhead/analyze.py", "controller_overhead_analysis")


def test_blocks_rotate_arms_counterbalance_positions_and_share_their_row_order():
    plan = overhead.design(7, 6, ["cpu", "triad"], [0.5, 5.0], ["R0", "R1", "R2"])
    assert [block["arm"] for block in plan] == ["R0", "R1", "R2", "R0", "R1", "R2"]
    assert [block["order"] for block in plan[:4]] == [["D", "R0", "R0", "D"], ["D", "R1", "R1", "D"],
                                                      ["D", "R2", "R2", "D"], ["R0", "D", "D", "R0"]]
    assert all(sorted((row["class"], row["duration_s"]) for row in block["rows"]) == [
        ("cpu", 0.5), ("cpu", 5.0), ("triad", 0.5), ("triad", 5.0)] for block in plan)
    assert overhead.design(7, 6, ["cpu", "triad"], [0.5, 5.0], ["R0", "R1", "R2"]) == plan


def synthetic(effect: float, noise: float = 0.002, allocations: int = 3, blocks: int = 8, after: bool = False) -> list[dict]:
    generator = random.Random(1)
    rows = []
    for allocation in range(allocations):
        for block in range(blocks):
            arm = "R1" if block % 2 else "R0"
            for position, group in enumerate(["D", arm, arm, "D"] if block % 4 < 2 else [arm, "D", "D", arm], 1):
                for name, base in (("cpu", 2.0), ("gpu-long", 5.0)):
                    scale = math.exp(generator.gauss(0, noise)) * (1 + effect if group != "D" else 1)
                    rows.append({"allocation": f"a{allocation}", "block": str(block), "position": str(position),
                                 "arm": group, "class": name, "duration_s": "5.0", "status": "ok",
                                 "elapsed_s": str(base * scale), "device_s": str(base * scale) if name == "gpu-long" else "",
                                 "outer_s": str(base * scale + 0.05), "after_checkpoint": str(after and group != "D")})
    return rows


def test_equivalent_arms_pass_and_a_three_percent_slowdown_fails():
    same = analysis.analyze(synthetic(0.0), resamples=400)
    assert same["pairs"] and all(item["equivalent"] for item in same["pairs"])
    slow = analysis.analyze(synthetic(0.03), resamples=400)
    assert not any(item["equivalent"] for item in slow["pairs"])
    assert all(1.02 < item["ratio"] < 1.04 for item in slow["pairs"] if item["outcome"] in ("cpu", "kernel"))
    assert {(item["arm"], item["class"]) for item in same["pairs"]} == {
        (arm, name) for arm in ("R0", "R1") for name in ("cpu", "gpu-long")}


def test_dose_response_and_post_checkpoint_rows_are_assessed():
    rows = synthetic(0.0, after=True)
    for row in rows:
        if row["arm"] == "R1" and row["class"] == "cpu":
            row["elapsed_s"] = str(float(row["elapsed_s"]) * 1.05)
    result = analysis.analyze(rows, resamples=400)
    cpu = next(item for item in result["dose_response"] if item["class"] == "cpu" and item["outcome"] == "cpu")
    gpu = next(item for item in result["dose_response"] if item["class"] == "gpu-long" and item["outcome"] == "kernel")
    assert not cpu["compatible_with_zero"] and gpu["compatible_with_zero"]
    checkpoint = {(item["arm"], item["outcome"]): item for item in result["post_checkpoint"]}
    assert not checkpoint[("R1", "cpu")]["within_margin"] and checkpoint[("R0", "kernel")]["within_margin"]


def test_the_analysis_is_reproducible_from_its_seed():
    rows = synthetic(0.001)
    assert analysis.analyze(rows, resamples=200) == analysis.analyze(rows, resamples=200)


@pytest.mark.skipif(shutil.which("cc") is None or shutil.which("taskset") is None, reason="needs a C compiler and taskset")
def test_one_local_block_runs_both_arms_with_the_same_rows_and_cpus(tmp_path):
    design = tmp_path / "design.json"
    subprocess.run([sys.executable, str(DRIVER), "design", "--seed", "3", "--blocks", "1", "--classes", "cpu", "files",
                    "--durations", "0.05", "--output", str(design)], check=True)
    cpu = str(min(os.sched_getaffinity(0)))
    environment = {**os.environ, "PYTHONPATH": str(ROOT / "reprohpc")}
    subprocess.run([sys.executable, str(DRIVER), "allocation", "--design", str(design), "--output", str(tmp_path / "out"),
                    "--cpus", cpu, "--site", "local", "--mode", "local"], check=True, env=environment, cwd=tmp_path)
    with (tmp_path / "out/results.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    assert [row["arm"] for row in rows] == ["D", "D", "R0", "R0", "R0", "R0", "D", "D"]
    assert {row["status"] for row in rows} == {"ok"}
    by_arm = {}
    for row in rows:
        by_arm.setdefault((row["position"], row["arm"]), []).append(row["class"])
    orders = list(by_arm.values())
    assert all(order == orders[0] for order in orders)
    assert all(float(row["elapsed_s"]) > 0 and float(row["outer_s"]) >= float(row["elapsed_s"]) for row in rows)
    assert json.loads((tmp_path / "out/units.json").read_text()).keys() == {"cpu", "files"}


def test_intervals_keep_the_variation_between_allocations():
    # The ReproHPC arm shifts by +2%, 0% and -2% in the three allocations: the mean is near zero, but three allocations
    # cannot show that the post-checkpoint effect stays within 1%. Resampling rows alone would claim it does.
    rows = synthetic(0.0, noise=0.0005, after=True)
    shift = {"a0": 1.02, "a1": 1.0, "a2": 0.98}
    for row in rows:
        if row["arm"] != "D":
            for column in ("elapsed_s", "device_s", "outer_s"):
                if row[column]:
                    row[column] = str(float(row[column]) * shift[row["allocation"]])
    result = analysis.analyze(rows, resamples=2000)
    checkpoint = {(item["arm"], item["outcome"]): item for item in result["post_checkpoint"]}
    assert 0.995 < checkpoint[("R1", "cpu")]["ratio"] < 1.005 and not checkpoint[("R1", "cpu")]["within_margin"]
    assert all(not item["equivalent"] for item in result["pairs"] if item["outcome"] == "kernel")
