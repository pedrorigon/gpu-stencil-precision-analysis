"""Contracts between ReproHPC flag-driven plans and the native stencil workload."""

import csv
import json
import re
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from reprohpc.api import ReproError, sha256, write_json

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "applications/integration/run.sh"
DISPATCH = ROOT / "applications/integration/dispatch.py"
SAMPLE_CASES = ["--case", '{"application":"fletcher","workload_id":"fl-tti-unified-smoke"}',
                "--case", '{"application":"hotspot3d","workload_id":"hs3d-unified-smoke"}']


def adapter():
    import dispatch
    return dispatch


def make_plan(path, *options):
    command = [sys.executable, "-m", "reprohpc", "plan", "--template", str(TEMPLATE), "--stage", str(DISPATCH),
               "--plan-csv", str(path), *options]
    return subprocess.run(command, capture_output=True, check=False).returncode


def settings(**values):
    return SimpleNamespace(**({"protocol": "smoke", "region_seconds": None, "warmup_ms": 20,
                               "max_repetitions": None, "sentinel_workload": None, "sentinel_precision": "fp32",
                               "measurement_use": None, "require_memory_clock": False, "block_policy": "original"}
                              | values))


@pytest.mark.parametrize(("protocol", "measurement_use"), [("smoke", None), ("full", "automation_validation_only")])
def test_materialization_preserves_cli_order_and_seeds(tmp_path, protocol, measurement_use):
    plan = tmp_path / "plan.csv"
    assert make_plan(plan, "--factor", 'strategy_id=["fp32","fp64"]', *SAMPLE_CASES,
                     "--replicates", "2", "--seed", "20261117", "--seeds", "paired") == 0
    module = adapter()
    rows = module.materialize_design(ROOT, tmp_path / "native", plan, settings(
        protocol=protocol, measurement_use=measurement_use, region_seconds=2, max_repetitions=100000))
    with plan.open(newline="") as stream:
        original = list(csv.DictReader(stream))
    assert len(rows) == 8
    assert [(str(row["run_order"]), row["precision"], row["rounding_seed"]) for row in rows] == [
        (item["run_order"], item["strategy_id"], item["seed"]) for item in original]
    assert [row["accuracy"] for row in rows] == [1] * 4 + [0] * 4
    metadata = json.loads((tmp_path / "native/design.meta.json").read_text())
    assert metadata["reprohpc_plan_sha256"] == sha256(plan)
    assert metadata["measurement_use"] == measurement_use
    assert metadata["schema"] == "stencil-native-design/1"


def test_materialization_applies_graph_and_accuracy_constants(tmp_path):
    plan = tmp_path / "plan.csv"
    assert make_plan(plan, "--factor", 'strategy_id=["fp32","fp64"]', *SAMPLE_CASES,
                     "--replicates", "2", "--seed", "20261208", "--seeds", "paired") == 0
    rows = adapter().materialize_design(ROOT, tmp_path / "native", plan, settings(
        protocol="full", measurement_use="automation_validation_only", region_seconds=2,
        cuda_graph=True, accuracy_policy="none"))
    assert len(rows) == 8 and {row["cuda_graph"] for row in rows} == {1} and {row["accuracy"] for row in rows} == {0}
    metadata = json.loads((tmp_path / "native/design.meta.json").read_text())
    assert metadata["cuda_graph"] is True and metadata["accuracy_policy"] == "none"
    default = adapter().materialize_design(ROOT, tmp_path / "default", plan, settings(protocol="full", region_seconds=2))
    assert {row["cuda_graph"] for row in default} == {0} and [row["accuracy"] for row in default] == [1] * 4 + [0] * 4


def test_native_plan_supports_canonical_strategies_and_rejects_wrong_workload(tmp_path):
    plan = tmp_path / "plan.csv"
    assert make_plan(plan, "--factor", "application=fletcher", "--factor", "strategy_id=fp64",
                     "--factor", "workload_id=fl-tti-unified-smoke") == 0
    module = adapter()
    row, = module.materialize_design(ROOT, tmp_path / "canonical", plan, settings())
    assert row["strategy_id"] == row["implementation_id"] == row["precision"] == "fp64"
    assert row["kernel_version"] == 1
    assert make_plan(plan, "--factor", "application=fletcher", "--factor", "strategy_id=fp64",
                     "--factor", "workload_id=hs3d-unified-smoke") == 0
    with pytest.raises(ReproError, match="does not belong"):
        module.materialize_design(ROOT, tmp_path / "incompatible", plan, settings())


def test_native_plan_rejects_unused_factors(tmp_path):
    plan = tmp_path / "plan.csv"
    assert make_plan(plan, "--factor", "strategy_id=fp32", "--factor", "unused=1", *SAMPLE_CASES) == 0
    with pytest.raises(ReproError, match="Unsupported stencil factors"):
        adapter().materialize_design(ROOT, tmp_path / "unsupported", plan, settings())


def extract(trial):
    module = ROOT / "applications/integration/metrics/extractors/stencil_runs.py"
    return {record["metric"]: record for record in json.loads(
        subprocess.check_output([sys.executable, str(module), str(trial)], text=True))}


def test_extractor_emits_exactly_the_catalogued_metrics(tmp_path):
    (tmp_path / "stencil").mkdir()
    (tmp_path / "stencil/runs.csv").write_text("valid,kernel_time_per_sim_s\ntrue,0.1\n")
    catalog = json.loads((ROOT / "applications/integration/metrics/catalog.json").read_text())["metrics"]
    assert set(extract(tmp_path)) == set(catalog)
    for name in ("fletcher", "hotspot3d"):
        manifest = json.loads((ROOT / f"applications/{name}/application.json").read_text())
        assert set(manifest["metrics"]["produces"]) == set(catalog)


@pytest.mark.parametrize(("native_valid", "raw", "status", "value", "reason"), [
    ("true", "0.00021", "valid", 0.00021, None),
    ("false", "0.00021", "invalid", 0.00021, None),
    ("true", "NaN", "invalid", None, "non_finite"),
    ("true", "", "missing", None, None),
])
def test_station_extractor_preserves_stencil_eligibility(tmp_path, native_valid, raw, status, value, reason):
    path = tmp_path / "stencil"
    path.mkdir()
    source = "stencil/runs.csv"
    (tmp_path / source).write_text(f"valid,kernel_time_per_sim_s\n{native_valid},{raw}\n")
    assert extract(tmp_path)["kernel_time_per_sim_s"] == {"metric": "kernel_time_per_sim_s", "value": value,
                                                          "status": status, "source": source,
                                                          **({"reason": reason} if reason else {})}


@pytest.mark.parametrize(("raw", "status", "value", "reason"), [
    ("0.25", "valid", 0.25, None), ("", "missing", None, None), ("inf", "invalid", None, "non_finite"),
    ("text", "missing", None, None)])
def test_accuracy_metrics_are_missing_outside_accuracy_rows(tmp_path, raw, status, value, reason):
    (tmp_path / "stencil").mkdir()
    (tmp_path / "stencil/runs.csv").write_text(f"valid,acc_relative_l2_error\nfalse,{raw}\n")
    assert extract(tmp_path)["relative_l2_error"] | {"source": None} == {
        "metric": "relative_l2_error", "value": value, "status": status, "source": None,
        **({"reason": reason} if reason else {})}


@pytest.mark.parametrize(("row", "metric", "status", "reason"), [
    ("status=resource_unavailable,valid=false", "kernel_time_per_sim_s", "missing", "unsupported"),
    ("status=domain_unsupported,valid=false", "energy_region_mj", "missing", "not_applicable"),
    ("status=ok,valid=false,invalid_reasons=sm_clock;power_limit", "kernel_time_per_sim_s", "invalid", "protocol_violation"),
    ("status=failed,valid=false,invalid_reasons=status", "kernel_time_per_sim_s", "invalid", None),
    ("status=ok,valid=true,accuracy=false", "relative_l2_error", "missing", "not_measured"),
    ("status=ok,valid=true,accuracy=true", "relative_l2_error", "missing", None),
])
def test_extractor_states_why_a_metric_has_no_valid_value(tmp_path, row, metric, status, reason):
    fields = dict(item.split("=") for item in row.split(","))
    (tmp_path / "stencil").mkdir()
    with (tmp_path / "stencil/runs.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(fields))
        writer.writeheader()
        writer.writerow(fields)
    result = extract(tmp_path)[metric]
    assert (result["status"], result.get("reason")) == (status, reason)


def test_extractor_requires_the_attempts_of_one_native_row(tmp_path):
    (tmp_path / "stencil").mkdir()
    (tmp_path / "stencil/runs.csv").write_text("run_order,valid\n1,true\n2,true\n")
    module = ROOT / "applications/integration/metrics/extractors/stencil_runs.py"
    result = subprocess.run([sys.executable, str(module), str(tmp_path)], capture_output=True, text=True)
    assert result.returncode != 0 and "attempts of one native row" in result.stderr


def test_extractor_reports_the_first_valid_attempt_of_the_row(tmp_path):
    (tmp_path / "stencil").mkdir()
    (tmp_path / "stencil/runs.csv").write_text("run_order,valid,kernel_time_per_sim_s\n4,false,0.9\n4,true,0.2\n4,true,0.3\n")
    assert extract(tmp_path)["kernel_time_per_sim_s"]["value"] == 0.2
    (tmp_path / "stencil/runs.csv").write_text("run_order,valid,kernel_time_per_sim_s\n4,false,0.9\n4,false,0.8\n")
    assert extract(tmp_path)["kernel_time_per_sim_s"] | {"source": None} == {
        "metric": "kernel_time_per_sim_s", "value": 0.8, "status": "invalid", "source": None}


@pytest.mark.parametrize(("operation", "stage_test"), [("profile", "test_kernel_profile_parse"),
                                                      ("fields", "test_hotspot3d_increment")])
def test_hotspot_only_probe_prepares_and_records_its_own_validation_scope(tmp_path, monkeypatch, operation, stage_test):
    module = adapter()
    build, output = (tmp_path / name for name in ("build", "out"))
    for directory in (build, output):
        directory.mkdir()
    for binary in ("hotspot3d", "hotspot3d_nofma", "stencil_compare"):
        (build / binary).write_text(binary)
    for key, value in {"WORKSPACE": tmp_path, "OUTPUT_DIR": output, "SOURCE_DIR": tmp_path,
                       "PLAN_CSV": tmp_path / "plan.csv"}.items():
        monkeypatch.setenv("REPROHPC_" + key, str(value))

    def materialize(_source, layout, _plan, _args):
        layout.mkdir()
        for name in ("design.csv", "design.meta.json"):
            (layout / name).write_text(name)
        return [{"application": "hotspot3d", "precision": "fp32mixed"}]

    commands = []

    def command(argv, **_kwargs):
        commands.append(argv)
        return "CUDA release 12.9, V12.9.86" if argv[0] == "nvcc" else f"{build}\n"

    monkeypatch.setattr(module, "materialize_design", materialize)
    monkeypatch.setattr(module.subprocess, "check_output", command)
    monkeypatch.setattr(module.subprocess, "run", command)
    module.prepare(settings(operation=operation, protocol="full", increment_diagnostics=(operation == "fields")))
    assert commands[0][1:] == ["stencil_compare", "hotspot3d", "hotspot3d_nofma"]
    proof = json.loads((output / module.BUILD_RECORD).read_text())
    selected = re.compile(proof["ctest_filter"])
    assert selected.fullmatch("test_hotspot3d_modes") and selected.fullmatch(stage_test)
    assert not selected.fullmatch("test_fletcher_physics")
    assert "--no-tests=error" in commands[1] and commands[1][-1] == selected.pattern


def test_dispatch_reads_executor_row_and_only_profiles_during_probe(tmp_path, monkeypatch):
    module = adapter()
    layout = tmp_path / "stencil-layout"
    layout.mkdir()
    output = tmp_path / "out"
    output.mkdir()
    (layout / "design.csv").write_text("run_order,trial_id,workload_id\n1,test,fl-tti-unified-smoke\n")
    write_json(tmp_path / module.BUILD_RECORD, {"build": "build", "design_sha256": sha256(layout / "design.csv")})
    controls = tmp_path / "control.json"
    write_json(controls, {})
    for key, value in {"WORKSPACE": tmp_path, "OUTPUT_DIR": output, "CONTROL_RECORD": controls, "SOURCE_DIR": ROOT,
                       "ROWS_CSV": tmp_path / "row.csv", "FIRST_ROW": "1", "LAST_ROW": "1",
                       "CALIBRATION_SECONDS": "5", "CALIBRATION_SOAK_S": "30"}.items():
        monkeypatch.setenv("REPROHPC_" + key, str(value))
    (tmp_path / "row.csv").write_text("run_order,trial_id\n1,test\n")
    commands = []
    monkeypatch.setattr(module.subprocess, "run", lambda argv, **_: commands.append(argv))
    args = settings(host_memory="pinned", operation="measurement")
    assert module.execute(args, "clock-verify") == 0
    assert Path(commands[0][1]).relative_to(ROOT).as_posix() == "applications/integration/probe_load.py"
    assert commands[0][commands[0].index("--soak") + 1] == "30"
    monkeypatch.setattr(module, "read_control_record", lambda path: SimpleNamespace(requested=lambda name: None))
    native = []
    def measurement(build, record, row, workload, output, args, controls, observed, prior):
        native.append((row["trial_id"], workload["application"]))
        return SimpleNamespace(run=lambda: [{"status": "ok", "valid": True, "session": "test"}])
    monkeypatch.setattr(module, "Measurement", measurement)
    assert module.execute(args, "run") == 0
    assert len(commands) == 1 and native == [("test", "fletcher")]
    args.require_memory_clock = True
    with pytest.raises(ReproError, match="requires a paired GPU memory clock"):
        module.execute(args, "run")
    (tmp_path / "row.csv").write_text("run_order,trial_id\n1,other\n")
    with pytest.raises(ReproError, match="differs from the prepared design"):
        module.execute(args, "run")


@pytest.mark.parametrize("workload", ("fl-tti-unified-smoke", "hs3d-unified-smoke"))
def test_clock_probe_keeps_load_and_disables_final_state_storage(tmp_path, monkeypatch, workload):
    import probe_load

    design = tmp_path / "design.csv"
    design.write_text(f"workload_id,precision,rounding_seed\n{workload},fp64,29\n")
    monkeypatch.setattr(sys, "argv", ["probe_load.py", "--design", str(design), "--row", "1",
                                    "--build-dir", str(tmp_path / "build"), "--host-memory", "pinned",
                                    "--output", str(tmp_path / "probe"), "--seconds", "5", "--soak", "30"])
    commands = []
    monkeypatch.setattr(probe_load.subprocess, "run", lambda argv, **_: commands.append(argv) or SimpleNamespace(returncode=0))
    assert probe_load.main() == 0
    command, = commands
    assert "--no-save-final" in command
    assert command[command.index("--min-region-s") + 1] == "35"
    assert command[command.index("--rounding-seed") + 1] == "29"
    assert command[command.index("--mode") + 1] == "benchmark"


@pytest.mark.parametrize("value", ["0", "-1", str(2**31)])
def test_dispatch_rejects_nonrepresentable_repetition_caps(value, monkeypatch, capsys):
    module = adapter()
    monkeypatch.setattr(module.sys, "argv", [str(DISPATCH), "--protocol=smoke", f"--max-repetitions={value}"])
    assert module.main() == 1
    assert "positive native integer" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["fletcher", "hotspot3d"])
def test_template_runs_a_file_the_manifest_stages(name):
    manifest = json.loads((ROOT / f"applications/{name}/application.json").read_text())
    template = (ROOT / manifest["entrypoint"]["template"]).read_text()
    staged = {Path(path).name for path in manifest["entrypoint"]["stage"]}
    called = set(re.findall(r'\$\{REPROHPC_WORKSPACE:\?\}/([\w.-]+)', template))
    assert called and called <= staged


def history(tmp_path, attempts):
    """A reprohpc.trial-history/1 index with the native runs.csv of each earlier attempt."""
    entries = []
    for session, status, rows in attempts:
        directory = tmp_path / "history" / f"{session}-001" / "stencil"
        directory.mkdir(parents=True)
        (directory / "runs.csv").write_text("run_order,trial_id,status,valid,session\n" + "".join(f"7,t7,{row},1\n" for row in rows))
        entries.append({"session": session, "attempt": 1, "status": status, "directory": f"history/{session}-001"})
    index = tmp_path / "history.json"
    write_json(index, {"schema": "reprohpc.trial-history/1", "trial_id": "t7", "attempts": entries})
    return index


def test_prior_attempts_come_from_the_framework_history_and_skip_settled_evidence(tmp_path, monkeypatch):
    module = adapter()
    index = history(tmp_path, [("0001", "invalid", ["timeout,false"]), ("0002", "ok", ["ok,true"])])
    monkeypatch.setenv("REPROHPC_TRIAL_HISTORY", str(index))
    row = {"trial_id": "t7"}
    rows = module.prior_attempts(row)
    assert [(r["session"], r["status"]) for r in rows] == [("0001", "timeout")]
    monkeypatch.delenv("REPROHPC_TRIAL_HISTORY")
    assert module.prior_attempts(row) == []


@pytest.mark.parametrize(("current", "earlier", "expected"), [
    (["ok,true"], [], 0),
    (["domain_unsupported,false"], [], 0),
    (["censored,false"], ["timeout,false"], "censored"),
    (["failed_final,false"], ["failed,false"], "invalid_terminal"),
    (["ok,false", "ok,false", "ok,false"], ["ok,false", "ok,false", "ok,false"], "invalid_terminal"),
    (["timeout,false"], [], "stop"),
    (["ok,false", "ok,false", "ok,false"], [], "stop"),
])
def test_typed_outcomes_apply_dec041_across_sessions(current, earlier, expected):
    from reprohpc.api import CENSORED_EXIT, INVALID_TERMINAL_EXIT
    module = adapter()
    def attempts(values, session):
        return [dict(zip(("run_order", "status", "valid", "session"), f"7,{row},{session}".split(","))) for row in values]
    rows, prior = attempts(current, "0002"), attempts(earlier, "0001")
    codes = {"censored": CENSORED_EXIT, "invalid_terminal": INVALID_TERMINAL_EXIT}
    if expected == "stop":
        with pytest.raises(ReproError, match="retry in a later session"):
            module.typed_outcome(rows, prior)
    else:
        assert module.typed_outcome(rows, prior) == codes.get(expected, expected)
