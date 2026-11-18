"""Contracts between the standalone runner and the stencil validation workload."""

from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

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


def test_control_profile_passes_reprohpc_settings_and_hashes_the_source(tmp_path):
    from reprohpc.io import sha256

    controls = ADAPTER / "pcad-cpu-controls.json"
    path = generate(tmp_path, "--controls", str(controls), "--numa", "0")
    config = Experiment.load(path)
    assert config.controls["cpu_frequency_khz"].value == "base"
    assert config.controls["boost"].value is False
    assert config.controls["numa_nodes"].value == (0,) and not config.controls["numa_nodes"].required
    assert set(config.profile.allow_mutation) == {"governor", "cpu_frequency_khz", "boost"}
    assert config.metadata["control_profile_sha256"] == sha256(controls)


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


def test_migration_smoke_prepares_existing_cmake_targets(tmp_path, monkeypatch):
    import importlib.util
    import re

    spec = importlib.util.spec_from_file_location("stencil_workload", ADAPTER / "stencil_workload.py")
    workload = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workload)
    output = tmp_path / "output"
    output.mkdir()
    monkeypatch.setenv("REPROHPC_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("REPROHPC_OUTPUT_DIR", str(output))
    (tmp_path / "source").symlink_to(ROOT, target_is_directory=True)
    monkeypatch.setattr(workload, "copy_source", lambda *_: None)
    monkeypatch.setattr(workload, "image_identity", lambda *_: "image")
    monkeypatch.setattr(workload, "podman", lambda *_: [])
    commands = []

    def checked(command, **_):
        commands.append(command)
        stdout = "/work/build\n" if command[0] == "environment/build.sh" else "release 12.9, V12.9.86"
        return SimpleNamespace(stdout=stdout)

    monkeypatch.setattr(workload, "checked", checked)
    workload.prepare(SimpleNamespace(source=ROOT, revision="a" * 40, image="image", bundle=None,
                                     archive=None, archive_sha256=None, design=workload.SMOKE_DESIGN,
                                     design_sha256=None))

    targets = commands[0][1:]
    cmake = (ROOT / "CMakeLists.txt").read_text()
    assert all(re.search(rf"^add_\w+\({target}(?:\s|\))", cmake, re.MULTILINE) for target in targets)
    assert "fletcher" in targets and "fletcher_fp64" in targets


def test_native_batch_keeps_platform_warmup_and_passes_clock_to_nvml_check(tmp_path, monkeypatch):
    import importlib.util

    from reprohpc.io import read_json, write_json

    spec = importlib.util.spec_from_file_location("stencil_workload", ADAPTER / "stencil_workload.py")
    workload = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workload)
    output = tmp_path / "output"
    (output / "stencil").mkdir(parents=True)
    source = tmp_path / "source"
    source.mkdir()
    write_json(source / "platform.json", {"warmup_runs": 1, "concurrency_policy": "wait"})
    write_json(tmp_path / workload.BUILD_RECORD, {"image_id": "image", "design": "design.csv", "build": "/work/build"})
    (output / "stencil/runs.csv").write_text("run_order,status,valid\n1,ok,true\n")
    monkeypatch.setenv("REPROHPC_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("REPROHPC_OUTPUT_DIR", str(output))
    controls = tmp_path / "controls.json"
    write_json(controls, {"controls": {"affinity": {"status": "ready", "target": [2, 3]}}})
    monkeypatch.setenv("REPROHPC_CONTROL_RECORD", str(controls))
    monkeypatch.setattr(workload, "podman", lambda _image, _source, _output, _id, record, _tested: ["podman", str(record)])
    commands = []
    monkeypatch.setattr(workload, "checked", commands.append)

    workload.measure(SimpleNamespace(platform="platform.json", application=None, precision=None,
                                     batch=1, ranges="1..1", require_sm_clock=1800))

    platform = read_json(output / "platform.json")
    assert platform["warmup_runs"] == 1 and platform["concurrency_policy"] == "wait"
    assert platform["cpu_affinity"] == [2, 3]
    assert platform["controls"]["expect_sm_clock_mhz"] == 1800
    assert platform["controls"]["reprohpc_record"] == workload.CONTAINER_CONTROLS
    assert commands[0][:2] == ["podman", str(controls)]
    assert commands[0][-2:] == ["--select", "run_order=1..1"]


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
            scratch=None, min_scratch_gib=None, node="tupi1", validation_smoke=False, set="full", design=None, platform=None,
            batch_rows=127, embedded_bundle=None, bundle=None, archive_sha256=None, source="~/stencil",
            adapter=None, controls=None, governor=None, gpu_clock=1800, numa=None, walltime_s=900, exclude=[],
            results="~/results")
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
    assert config.resources.min_scratch_gib == 150
    assert config.controls["gpu_clock_mhz"].required
    assert config.workload.command[-2:] == ("--require-sm-clock", "1800")
    assert "{workspace}/stencil_workload.py" in config.workload.command
    assert "--design-sha256" in config.workload.prepare[-1]
    assert subprocess.run([sys.executable, str(worker), "--version"], check=True, capture_output=True).stdout.strip()
