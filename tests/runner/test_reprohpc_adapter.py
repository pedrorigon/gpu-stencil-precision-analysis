"""Contracts between ReproHPC flag-driven plans and the native stencil workload."""

import csv
import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from reprohpc.api import ReproError, sha256, write_json

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "applications/shared/stencil/run.sh"
DISPATCH = ROOT / "applications/shared/stencil/dispatch.py"
SAMPLE_CASES = ["--case", '{"application":"fletcher","workload_id":"fl-tti-unified-smoke"}',
                "--case", '{"application":"hotspot3d","workload_id":"hs3d-unified-smoke"}']


def adapter():
    spec = importlib.util.spec_from_file_location("stencil_dispatch", DISPATCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_plan(path, *options):
    command = [sys.executable, "-m", "reprohpc", "plan", "--template", str(TEMPLATE), "--stage", str(DISPATCH),
               "--plan-csv", str(path), *options]
    return subprocess.run(command, capture_output=True, check=False).returncode


def settings(**values):
    return SimpleNamespace(**({"protocol": "smoke", "region_seconds": None, "warmup_ms": 20,
                               "max_repetitions": None, "sentinel_workload": None, "sentinel_precision": "fp32"} | values))


def test_materialization_preserves_cli_order_and_seeds(tmp_path):
    plan = tmp_path / "plan.csv"
    assert make_plan(plan, "--factor", 'precision=["fp32","fp64"]', *SAMPLE_CASES,
                     "--replicates", "2", "--seed", "20261117", "--seeds", "paired") == 0
    module = adapter()
    rows = module.materialize_design(ROOT, tmp_path / "native", plan, settings(region_seconds=2, max_repetitions=100000))
    with plan.open(newline="") as stream:
        original = list(csv.DictReader(stream))
    assert len(rows) == 8
    assert [(str(row["run_order"]), row["precision"], row["rounding_seed"]) for row in rows] == [
        (item["run_order"], item["precision"], item["seed"]) for item in original]
    assert [row["accuracy"] for row in rows] == [1] * 4 + [0] * 4
    metadata = json.loads((tmp_path / "native/design.meta.json").read_text())
    assert metadata["reprohpc_plan_sha256"] == sha256(plan)
    assert metadata["measurement_use"] == "automation_validation_only"
    assert (metadata["min_region_s"], metadata["max_repetitions"]) == (2, 100000)


def test_native_plan_supports_canonical_strategies_and_rejects_wrong_workload(tmp_path):
    plan = tmp_path / "plan.csv"
    assert make_plan(plan, "--factor", "application=fletcher", "--factor", "strategy_id=fp64",
                     "--factor", "workload_id=fl-tti-unified-smoke") == 0
    module = adapter()
    row, = module.materialize_design(ROOT, tmp_path / "canonical", plan, settings())
    assert row["strategy_id"] == row["implementation_id"] == row["precision"] == "fp64"
    assert row["kernel_version"] == 1
    assert make_plan(plan, "--factor", "application=fletcher", "--factor", "precision=fp64",
                     "--factor", "workload_id=hs3d-unified-smoke") == 0
    with pytest.raises(ReproError, match="does not belong"):
        module.materialize_design(ROOT, tmp_path / "incompatible", plan, settings())


def test_native_plan_rejects_unused_factors(tmp_path):
    plan = tmp_path / "plan.csv"
    assert make_plan(plan, "--factor", "precision=fp32", "--factor", "unused=1", *SAMPLE_CASES) == 0
    with pytest.raises(ReproError, match="Unsupported stencil factors: unused"):
        adapter().materialize_design(ROOT, tmp_path / "unsupported", plan, settings())


def extract(trial):
    module = ROOT / "metrics/extractors/stencil_runs.py"
    return {record["metric"]: record for record in json.loads(
        subprocess.check_output([sys.executable, str(module), str(trial)], text=True))}


def test_extractor_emits_exactly_the_catalogued_metrics(tmp_path):
    (tmp_path / "stencil").mkdir()
    (tmp_path / "stencil/runs.csv").write_text("valid,kernel_time_per_sim_s\ntrue,0.1\n")
    catalog = json.loads((ROOT / "metrics/catalog.json").read_text())["metrics"]
    assert set(extract(tmp_path)) == set(catalog)
    for name in ("fletcher", "hotspot3d"):
        manifest = json.loads((ROOT / f"applications/{name}/application.json").read_text())
        assert set(manifest["metrics"]["produces"]) == set(catalog)


@pytest.mark.parametrize(("native_valid", "raw", "status", "value"), [
    ("true", "0.00021", "valid", 0.00021),
    ("false", "0.00021", "invalid", 0.00021),
    ("true", "NaN", "invalid", None),
])
def test_station_extractor_preserves_stencil_eligibility(tmp_path, native_valid, raw, status, value):
    path = tmp_path / "stencil"
    path.mkdir()
    source = "stencil/runs.csv"
    (tmp_path / source).write_text(f"valid,kernel_time_per_sim_s\n{native_valid},{raw}\n")
    assert extract(tmp_path)["kernel_time_per_sim_s"] == {"metric": "kernel_time_per_sim_s", "value": value,
                                                          "status": status, "source": source}


@pytest.mark.parametrize(("raw", "status", "value"), [("0.25", "valid", 0.25), ("", "missing", None),
                                                     ("inf", "missing", None), ("text", "missing", None)])
def test_accuracy_metrics_are_missing_outside_accuracy_rows(tmp_path, raw, status, value):
    (tmp_path / "stencil").mkdir()
    (tmp_path / "stencil/runs.csv").write_text(f"valid,acc_relative_l2_error\nfalse,{raw}\n")
    assert extract(tmp_path)["relative_l2_error"] | {"source": None} == {
        "metric": "relative_l2_error", "value": value, "status": status, "source": None}


def test_extractor_requires_one_native_row(tmp_path):
    (tmp_path / "stencil").mkdir()
    (tmp_path / "stencil/runs.csv").write_text("valid\ntrue\ntrue\n")
    module = ROOT / "metrics/extractors/stencil_runs.py"
    result = subprocess.run([sys.executable, str(module), str(tmp_path)], capture_output=True, text=True)
    assert result.returncode != 0 and "Expected one native row" in result.stderr


def test_dispatch_reads_executor_row_and_only_profiles_during_probe(tmp_path, monkeypatch):
    module = adapter()
    layout = tmp_path / "stencil-layout"
    layout.mkdir()
    output = tmp_path / "out"
    output.mkdir()
    write_json(tmp_path / module.BUILD_RECORD, {"build": "build", "tested_binaries": None})
    controls = tmp_path / "control.json"
    write_json(controls, {"controls": {"affinity": {"status": "ready", "target": [2, 3]}}})
    for key, value in {"WORKSPACE": tmp_path, "OUTPUT_DIR": output, "CONTROL_RECORD": controls, "SOURCE_DIR": tmp_path,
                       "ROWS_CSV": tmp_path / "row.csv", "FIRST_ROW": "3", "LAST_ROW": "3",
                       "CALIBRATION_SECONDS": "5", "CALIBRATION_SOAK_S": "30"}.items():
        monkeypatch.setenv("REPROHPC_" + key, str(value))
    (tmp_path / "row.csv").write_text("run_order\n3\n")
    (output / "stencil").mkdir()
    (output / "stencil/runs.csv").write_text("run_order,status,valid\n3,ok,true\n")
    commands = []
    monkeypatch.setattr(module.subprocess, "run", lambda argv, **_: commands.append(argv))
    args = settings(host_memory="pinned", nvml_interval_ms=20, terminal_status=[])
    module.execute(args, "clock-verify")
    assert Path(commands[0][1]).relative_to(tmp_path).as_posix() == "applications/shared/stencil/probe_load.py"
    assert commands[0][commands[0].index("--soak") + 1] == "30"
    module.execute(args, "run")
    assert commands[1][-2:] == ["--select", "run_order=3..3"]
    assert json.loads((output / "platform.json").read_text())["cpu_affinity"] == [2, 3]


@pytest.mark.parametrize("value", ["0", "-1", str(2**31)])
def test_dispatch_rejects_nonrepresentable_repetition_caps(value, monkeypatch, capsys):
    module = adapter()
    monkeypatch.setattr(module.sys, "argv", [str(DISPATCH), "--max-repetitions", value])
    assert module.main() == 1
    assert "positive native integer" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["fletcher", "hotspot3d"])
def test_template_runs_a_file_the_manifest_stages(name):
    manifest = json.loads((ROOT / f"applications/{name}/application.json").read_text())
    template = (ROOT / manifest["entrypoint"]["template"]).read_text()
    staged = {Path(path).name for path in manifest["entrypoint"]["stage"]}
    called = set(re.findall(r'\$\{REPROHPC_WORKSPACE:\?\}/([\w.-]+)', template))
    assert called and called <= staged
