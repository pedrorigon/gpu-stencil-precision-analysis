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


def test_summarize_verified_native_rows(tmp_path):
    from reprohpc.io import publish_session, sha256, write_json
    import importlib.util

    spec = importlib.util.spec_from_file_location("summary", ADAPTER / "summarize_validation.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    root = tmp_path / "scratch"
    trials = []
    for block, elapsed in [(1, 1.0), (2, 1.1)]:
        trial_id = f"trial-{block}"
        csvfile = root / "trials" / trial_id / "stencil" / "runs.csv"
        csvfile.parent.mkdir(parents=True)
        csvfile.write_text("application,precision,status,valid,kernel_time_per_sim_s,final_state_sha256\n"
                           f"hotspot3d,fp32,ok,true,{elapsed},same\n")
        trials.append({"trial_id": trial_id, "block": block, "status": "ok",
                       "factors": {"application": "hotspot3d", "precision": "fp32"},
                       "artifacts": {"stencil/runs.csv": {"sha256": sha256(csvfile)}}})
    write_json(root / "report.json", {"state": "completed", "trials": trials, "completed_blocks": [1, 2],
                                     "allocation": {"job_id": "mock"}, "framework": {"version": "test"}})
    write_json(root / "controls.json", {"controls": {}})
    publish_session(root, tmp_path / "published")
    result = mod.summarize(tmp_path / "published")
    assert result["valid_trials"] == 2
    assert result["treatments"][0]["identical_state_hashes"]
    assert result["treatments"][0]["median_kernel_time_s"] == 1.05


def test_outer_trial_selects_one_native_row_and_keeps_accuracy():
    import csv
    import importlib.util

    name = "stencil_workload"
    spec = importlib.util.spec_from_file_location(name, ADAPTER / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with (ROOT / module.SMOKE_DESIGN).open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    for app in ("fletcher", "hotspot3d"):
        for precision in ("fp32", "fp64"):
            filters = dict(item.split("=", 1) for item in module.native_selection(app, precision)[1::2])
            matches = [row for row in rows if all(row[k] == v for k, v in filters.items())]
            assert len(matches) == 1 and matches[0]["accuracy"] == "1"


def test_pcad_entry_point_preserves_native_order_at_job_boundaries(tmp_path):
    from itertools import chain

    from reprohpc.config import Experiment
    from reprohpc.cli import pack

    worker = tmp_path / "reprohpc.pyz"
    pack(worker)
    import importlib.util

    before = sys.path[:]
    try:
        sys.path.insert(0, str(ADAPTER))
        spec = importlib.util.spec_from_file_location("stencil_entry", ADAPTER / "run.py")
        entry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(entry)
        args = entry.argparse.Namespace(revision="HEAD", partition="tupi", image=None, archive=None,
            scratch=None, node="tupi1", validation_smoke=False, set="full", design=None, platform=None,
            batch_rows=127, embedded_bundle=None, bundle=None, archive_sha256=None, source="~/stencil",
            adapter=None, governor=None, gpu_clock=None, numa=None, walltime_s=900, exclude=[], results="~/results")
        config = Experiment.parse(entry.campaign_config(args))
    finally:
        sys.path[:] = before
    trial_plan = make_plan(config.design)
    blocks = config.metadata["native_batches"]
    ranges = [tuple(map(int, block["run_order"].split(".."))) for block in blocks]
    assert [t["block"] for t in trial_plan["trials"]] == list(range(1, len(ranges) + 1))
    assert list(chain.from_iterable(range(first, last + 1) for first, last in ranges)) == list(range(1, 15361))
    assert all(last - first < 127 for first, last in ranges)
    assert config.design.stop_on_invalid_block
    assert config.resources.hosts == ("tupi1",)
    assert "{workspace}/stencil_workload.py" in config.workload.command
    assert "--design-sha256" in config.workload.prepare[-1]
    assert subprocess.run([sys.executable, str(worker), "--version"], check=True, capture_output=True).stdout.strip()
