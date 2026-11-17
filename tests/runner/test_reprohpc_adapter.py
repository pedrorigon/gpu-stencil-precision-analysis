"""Contracts between the standalone runner and the stencil validation workload."""

from pathlib import Path
import subprocess
import sys

from reprohpc.config import Experiment
from reprohpc.design import make_plan

ROOT = Path(__file__).resolve().parents[2]
ADAPTER = ROOT / "experiments/reprohpc"


def generate(tmp_path, *extra):
    output = tmp_path / "experiment.json"
    subprocess.run([sys.executable, str(ADAPTER / "configure.py"), "--partition", "tupi",
                    "--source", "/test/source", "--revision", "a" * 40, "--adapter",
                    str(ADAPTER / "stencil_workload.py"), "--image", "test-preview", "--output", str(output),
                    *extra], check=True)
    return output


def test_small_smoke_generates_two_complete_blocks(tmp_path):
    path = generate(tmp_path, "--exclude", "tupi6", "--governor", "performance", "--gpu-clock", "1800")
    config = Experiment.load(path)
    assert config.resources.exclude == ("tupi6",)
    assert config.controls["governor"].required
    assert not config.controls["gpu_clock_mhz"].required
    plan = make_plan(config.design)
    assert len(plan["trials"]) == 8
    assert {trial["block"] for trial in plan["trials"]} == {1, 2}
    assert config.metadata["measurement_use"] == "migration_validation_only"


def test_native_design_runs_as_one_workload(tmp_path):
    config = Experiment.load(generate(tmp_path, "--design", "experiments/design/precision_factorial_validation.csv"))
    assert len(make_plan(config.design)["trials"]) == 1
    assert "{application}" not in config.workload.command
    assert "--design" in config.workload.prepare[0]


def test_bundle_stages_adapter_and_bundle_on_node(tmp_path):
    bundle = tmp_path / "code.bundle"
    bundle.write_bytes(b"test payload")
    config = Experiment.load(generate(tmp_path, "--embedded-bundle", str(bundle)))
    launch = config.workload.prepare[0]
    workspace = tmp_path / "stage"
    workspace.mkdir()
    subprocess.run([arg.format_map({"workspace": str(workspace)}) for arg in launch], check=True)
    assert (workspace / "stencil.bundle").read_bytes() == bundle.read_bytes()
    assert (workspace / "stencil_workload.py").read_bytes() == (ADAPTER / "stencil_workload.py").read_bytes()
    assert "{workspace}/stencil_workload.py" in config.workload.command
