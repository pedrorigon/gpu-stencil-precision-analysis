"""Contracts between the standalone runner and the stencil validation workload."""

from base64 import b64decode
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

from reprohpc.config import Experiment
from reprohpc.design import make_plan
from reprohpc.io import sha256

ROOT = Path(__file__).resolve().parents[2]
ADAPTER = ROOT / "experiments/stencil-precision"


def generate(monkeypatch, *, study=None, **updates):
    monkeypatch.syspath_prepend(str(ADAPTER))
    spec = importlib.util.spec_from_file_location("stencil_configure", ADAPTER / "configure.py")
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    monkeypatch.setattr(entry, "git", lambda *_: b"a" * 40)
    def read_study_file(_, path):
        if study is not None and path == entry.STUDY:
            return json.dumps(study).encode()
        return (ROOT / path).read_bytes()

    monkeypatch.setattr(entry, "show", read_study_file)
    defaults = dict(revision="HEAD", partition="tupi", image="test-preview", archive=None,
                    scratch=None, min_scratch_gib=None, node=None, set="migration-smoke", design=None, platform=None,
                    batch_rows=None, embedded_bundle=None, bundle=None, archive_sha256=None,
                    source="/test/source", walltime_s=900, exclude=[], results="~/results")
    return entry.render(SimpleNamespace(**(defaults | updates)))


def test_small_smoke_generates_two_complete_blocks(tmp_path, monkeypatch):
    path = tmp_path / "experiment.json"
    path.write_text(json.dumps(generate(monkeypatch, exclude=["tupi6"])))
    config = Experiment.load(path, controls_path=ADAPTER / "migration-smoke-controls.json")
    assert config.resources.exclude == ("tupi6",)
    assert config.profile.partition == "tupi" and config.profile.backend == "pcad"
    assert config.resources.exclusive and config.resources.architecture == "x86_64"
    assert config.metadata["target_profile_sha256"] == sha256(Path(os.environ["REPROHPC_PROFILES"]) / "clusters/pcad/tupi.json")
    assert config.controls["governor"].required
    assert config.controls["numa_nodes"].value == (0,) and not config.controls["numa_nodes"].required
    plan = make_plan(config.design)
    assert len(plan["trials"]) == 8
    assert {trial["block"] for trial in plan["trials"]} == {1, 2}
    assert config.metadata["measurement_use"] == "migration_validation_only"


def test_frozen_study_with_inline_site_target_remains_renderable(monkeypatch):
    monkeypatch.delenv("REPROHPC_PROFILES", raising=False)
    study = json.loads((ADAPTER / "study.json").read_text())
    study["resources"]["exclusive"] = True
    target = study["targets"]["grace"]
    del target["site_target"]
    target["resources"] = {"architecture": "aarch64", "gpu_model": target.pop("gpu_model")}
    target["profile"] = {"name": "pcad-grace", "scheduler": "slurm", "partition": "grace", "backend": "pcad"}

    config = Experiment.parse(generate(monkeypatch, study=study, partition="grace", node="grace1", results=None))

    assert config.profile.partition == "grace"
    assert config.resources.exclusive and config.resources.architecture == "aarch64"
    assert config.resources.gpu_model == "L40S"
    assert config.results_dir == "~/reprohpc-results"
    assert "target_profile_sha256" not in config.metadata


def test_native_design_passes_to_workload_with_checksum(monkeypatch):
    config = Experiment.parse(generate(monkeypatch, set="acceptance", design="experiments/design/precision_factorial_acceptance.csv"))
    assert "{application}" not in config.workload.command
    assert "--design" in config.workload.prepare[0]
    assert "experiments/stencil-precision/design/precision_factorial_acceptance.csv" in config.workload.prepare[0]
    assert "--design-sha256" in config.workload.prepare[0]
    assert config.metadata["native_batches"]


def test_control_profile_passes_reprohpc_settings_and_hashes_the_source(tmp_path, monkeypatch):
    controls = ADAPTER / "pcad-cpu-controls.json"
    path = tmp_path / "experiment.json"
    path.write_text(json.dumps(generate(monkeypatch)))
    config = Experiment.load(path, controls_path=controls)
    assert config.controls["cpu_frequency_khz"].value == "base"
    assert config.controls["boost"].value is False
    assert set(config.profile.allow_mutation) == {"governor", "cpu_frequency_khz", "boost"}
    assert config.metadata["control_profile_sha256"] == sha256(controls)


def test_bundle_and_adapter_are_staged_by_the_framework(tmp_path, monkeypatch):
    bundle = tmp_path / "code.bundle"
    bundle.write_bytes(b"test payload")
    config = Experiment.parse(generate(monkeypatch, embedded_bundle=bundle))
    assert b64decode(config.workload.staged_files["stencil.bundle"]) == bundle.read_bytes()
    assert b64decode(config.workload.staged_files["stencil_workload.py"]) == (ADAPTER / "stencil_workload.py").read_bytes()
    assert "{workspace}/stencil_workload.py" in config.workload.command


def test_summarize_verified_native_rows(tmp_path):
    from reprohpc.io import publish_session, sha256, write_json
    import importlib.util

    spec = importlib.util.spec_from_file_location("summary", ADAPTER / "analysis/summarize_validation.py")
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
    write_json(controls, {"controls": {"affinity": {"status": "ready", "target": [2, 3]},
                                      "gpu_clock_mhz": {"requested": {"value": 1800, "required": True, "tolerance": 0}}}})
    monkeypatch.setenv("REPROHPC_CONTROL_RECORD", str(controls))
    monkeypatch.setattr(workload, "podman", lambda _image, _source, _output, _id, record, _tested: ["podman", str(record)])
    commands = []
    monkeypatch.setattr(workload, "checked", commands.append)

    workload.measure(SimpleNamespace(platform="platform.json", application=None, precision=None,
                                     batch=1, ranges="1..1"))

    platform = read_json(output / "platform.json")
    assert platform["warmup_runs"] == 1 and platform["concurrency_policy"] == "wait"
    assert platform["cpu_affinity"] == [2, 3]
    assert platform["controls"]["expect_sm_clock_mhz"] == 1800
    assert platform["controls"]["reprohpc_record"] == workload.CONTAINER_CONTROLS
    assert commands[0][:2] == ["podman", str(controls)]
    assert commands[0][-2:] == ["--select", "run_order=1..1"]


def test_configuration_preserves_native_order_at_job_boundaries(monkeypatch):
    from itertools import chain

    config = Experiment.parse(generate(monkeypatch, set="full", node="tupi1", batch_rows=127))
    trial_plan = make_plan(config.design)
    blocks = config.metadata["native_batches"]
    ranges = [tuple(map(int, block["run_order"].split(".."))) for block in blocks]
    assert [t["block"] for t in trial_plan["trials"]] == list(range(1, len(ranges) + 1))
    assert list(chain.from_iterable(range(first, last + 1) for first, last in ranges)) == list(range(1, 15361))
    assert all(last - first < 127 for first, last in ranges)
    assert config.design.stop_on_invalid_block
    assert config.resources.hosts == ("tupi1",)
    assert config.resources.min_scratch_gib == 150
    assert "{workspace}/stencil_workload.py" in config.workload.command
    assert "--design-sha256" in config.workload.prepare[-1]
