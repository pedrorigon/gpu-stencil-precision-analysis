"""Consolidation uses structured receipts and retains the full planned denominator."""

import csv
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from reprohpc.api import ReproError, publish_session, sha256, write_json
from reprohpc.design import write_plan_csv
from reprohpc.io import digest

from dispatch import materialize_design

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis"))
import factorial.consolidate as consolidation  # noqa: E402
from factorial.consolidate import consolidate  # noqa: E402

BLOCKS = json.loads((ROOT / "applications/integration/block-shapes.json").read_text())
GPU = "NVIDIA L40S"


@pytest.fixture(autouse=True)
def block_table(monkeypatch):
    # The fixture's revision is not in the git history: the current table stands in for the one at that revision.
    monkeypatch.setattr(consolidation, "revision_block_table", lambda revision: BLOCKS)


def block_record(row, source, wrong_shape):
    """The block shape the runner records with each measured treatment since DEC-083 (none before it)."""
    if source is None:
        return {}
    app = row["application"]
    shape = {"original": lambda: BLOCKS["original"][app], "factor": lambda: row["block_shape"],
             "tuned": lambda: BLOCKS["tuned"][GPU][app][row["strategy_id"]]}[source]()
    return {"block_shape": wrong_shape or shape, "block_source": source}


def fixture(tmp_path, execution="first", *, use="scientific", complete=False, samples_in_region=2, block_source="original",
            wrong_shape=None, factor_shape=None, recorded_integral=305000.0, instant=True, node="tupi1", etapa3=False,
            frozen_flags=None):
    """etapa3 prepares the rows with the Etapa 3 constants (CUDA Graphs, accuracy outside the timed rows); frozen_flags
    says whether the frozen workload command carries them (default: as prepared)."""
    run = tmp_path / "sample" / node / execution
    scratch = tmp_path / f"scratch-{execution}"
    preparation = scratch / "preparation"
    preparation.mkdir(parents=True)
    ids = ["b0001-c0001-r001", "b0001-c0002-r001", "b0001-c0003-r001"]
    trials = [{"trial_id": label, "block": 1, "repeat": 1, "seed": 123,
               "factors": {"application": "fletcher", "strategy_id": strategy, "workload_id": "fl-tti-unified-smoke",
                           **({"block_shape": factor_shape} if factor_shape else {})}}
              for label, strategy in zip(ids, ("fp64", "fp32", "e4m3-state"))]
    plan = {"trials": trials}
    write_json(scratch / "plan.json", plan)
    write_plan_csv(scratch / "plan.csv", plan)
    rows = materialize_design(ROOT, preparation / "001", scratch / "plan.csv",
                              SimpleNamespace(measurement_use="scientific_measurement" if use == "scientific" else use,
                                              cuda_graph=etapa3, accuracy_policy="none" if etapa3 else "first-block-and-sr"))
    design_sha = sha256(preparation / "001/design.csv")
    catalog = "applications/integration/strategy-catalog.json"
    record = {"id": "sample", "project_revision": "a"*40, "target": "tupi",
              "protocol": {"status": "registered", "measurement_use": use},
              "applications": {"fletcher": {"catalogs": {catalog: sha256(ROOT / catalog)}}}}
    flags = ["--cuda-graph", "--accuracy-policy=none"] if (etapa3 if frozen_flags is None else frozen_flags) else []
    write_json(scratch / "experiment.json", {"metadata": {"experiment": record},
                                             "workload": {"command": ["bash", "workload.sh", "--protocol=full", *flags]}})
    statuses = [["ok", "ok"], ["timeout", "censored"]] + ([["ok"]] if complete else [])
    history = []
    for trial, row, attempts in zip(trials, rows, statuses):
        location = scratch / "trials" / trial["trial_id"] / "stencil"
        location.mkdir(parents=True)
        row = {**row, **block_record(row, block_source, wrong_shape)}
        evidence = [{**row, "session": "0001", "attempt": idx, "status": status, "gpu_name": GPU,
                     "valid": status == "ok" and idx == len(attempts), "run_dir": f"runs/a{idx}"}
                    for idx, status in enumerate(attempts, 1)]
        with (location / "runs.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(evidence[0]))
            writer.writeheader()
            writer.writerows(evidence)
        write_json(location / "campaign.json", {"schema": "stencil-native-trial/1", "session": "0001",
                   "git": {"commit": record["project_revision"], "dirty": False},
                   "design_sha256": design_sha, "design_row": {key: str(value) for key, value in row.items()}})
        history.append({**trial, "status": attempts[-1]})
    samples = scratch / "trials" / ids[0] / "stencil/runs/a2/evolution.csv"
    samples.parent.mkdir(parents=True)
    samples.write_text("step,field\n1,p\n")
    # NVML samples of that run: two inside the measured region [1, 2], one before and one after it. The runner
    # integrates the one-second average (power_mw: 305 J in the region); the instant power gives 325 J (DEC-090).
    instant_column = ",power_instant_mw" if instant else ""
    readings = [(0.5, 2520, 100000, 110000), (1.0, 2400, 300000, 320000), (2.0, 2200, 310000, 330000),
                (3.5, 2500, 90000, 95000)]
    (samples.parent / "nvml_samples.csv").write_text(f"t_s,sm_clock_mhz,power_mw{instant_column}\n" + "".join(
        f"{t},{clock},{power}" + (f",{fast}" if instant else "") + "\n" for t, clock, power, fast in readings))
    write_json(samples.parent / "result.json", {"nvml": {
        "available": True, "region_start_s": 1.0, "region_end_s": 2.0, "n_samples_in_region": samples_in_region,
        "sm_clock_min_mhz": 2200, "sm_clock_max_mhz": 2400, "energy_integrated_region_mj": recorded_integral}})
    write_json(scratch / "report.json", {"state": "completed" if complete else "incomplete", "run_id": execution,
               "session_id": "0001", "allocation": {"job_id": "100", "host": node},
               "config_sha256": "config", "plan_sha256": digest(plan), "plan_csv_sha256": sha256(scratch / "plan.csv"),
               "completed_rows": [1, 2, 3] if complete else [1], "trials": history})
    publish_session(scratch, run / "sessions/0001/attempt-0001")
    (run / ".started").mkdir()
    write_json(run / ".started/0001.json", {"publication_state": "published"})
    if not complete:
        write_json(run / ".started/0002.json", {"publication_state": "pending"})
    return run


def table(folder, name):
    with (folder / f"{name}.csv").open(newline="") as stream:
        return list(csv.DictReader(stream))


def test_acceptance_is_distinct_from_native_validity_and_preserves_unattempted_rows(tmp_path):
    run = fixture(tmp_path)
    output = tmp_path / "analysis"
    report = consolidate([run], output)
    assert len(report["problems"]) == 1
    assert [(r["run_order"], r["state"], int(r["attempts"])) for r in table(output, "planned")] == [
        ("1", "accepted", 1), ("2", "attempted", 1), ("3", "not_attempted", 0)]
    rows = table(output, "runs_all")
    assert [row["reprohpc_accepted"] for row in rows] == ["True", "True", "False", "False"]
    assert [row["final_attempt"] for row in rows] == ["False", "True", "False", "True"]
    assert all(row["session"] == "0001" and row["job"] == "100" for row in rows)
    assert table(output, "evolution_all")[0]["run_dir"] == rows[1]["run_dir"]
    assert [row["nvml_sm_clock_mean_mhz"] for row in rows] == ["", "2300.0", "", ""]
    assert [row["nvml_energy_integrated_instant_region_mj"] for row in rows] == ["", "325000.0", "", ""]


def test_each_measured_shape_must_match_its_source_at_the_trial_revision(tmp_path):
    cases = {"before-dec-083": (None, None), "original": ("original", None), "tuned": ("tuned", None),
             "factor": ("factor", "16x8")}
    for name, (source, factor) in cases.items():
        run = fixture(tmp_path / name, block_source=source, factor_shape=factor)
        consolidate([run], tmp_path / name / "analysis")
        rows = table(tmp_path / name / "analysis", "runs_all")
        assert {row.get("block_source", "") for row in rows} == {source or ""}
    assert {row["block_shape"] for row in table(tmp_path / "tuned/analysis", "runs_all")} == {"32x8", "64x4"}
    for name, source, factor in (("wrong-tuned", "tuned", None), ("wrong-factor", "factor", "64x2")):
        run = fixture(tmp_path / name, block_source=source, wrong_shape="16x8", factor_shape=factor)
        with pytest.raises(ReproError, match="differs from its source"):
            consolidate([run], tmp_path / name / "analysis")
    run = fixture(tmp_path / "unrecorded-factor", block_source=None, factor_shape="16x8")
    with pytest.raises(ReproError, match="Incomplete block shape record"):
        consolidate([run], tmp_path / "unrecorded-factor" / "analysis")


def test_the_achieved_clock_must_recount_the_region_summary(tmp_path):
    run = fixture(tmp_path, samples_in_region=3)
    with pytest.raises(ReproError, match="NVML samples differ from the region summary"):
        consolidate([run], tmp_path / "analysis")


def test_the_instant_energy_integral_needs_the_runner_integral_and_every_instant_reading(tmp_path):
    with pytest.raises(ReproError, match="NVML samples differ from the region energy integral"):
        consolidate([fixture(tmp_path / "differs", recorded_integral=300000.0)], tmp_path / "differs/analysis")
    output = tmp_path / "without/analysis"
    consolidate([fixture(tmp_path / "without", instant=False)], output)
    assert [row["nvml_energy_integrated_instant_region_mj"] for row in table(output, "runs_all")] == ["", "", "", ""]


def test_typed_terminal_rows_are_not_pending(tmp_path):
    run = fixture(tmp_path, complete=True)
    output = tmp_path / "analysis"
    consolidate([run], output)
    assert [r["state"] for r in table(output, "planned")] == ["accepted"] * 3
    assert table(output, "planned")[1]["reprohpc_status"] == "censored"


def test_consolidation_rejects_validation_as_science(tmp_path):
    run = fixture(tmp_path, use="automation_validation_only")
    with pytest.raises(ReproError, match="scientific execution"):
        consolidate([run], tmp_path / "analysis")
    assert consolidate([run], tmp_path / "validation", include_validation=True)


def test_consolidation_rejects_repeated_node_and_tampering(tmp_path):
    first, second = fixture(tmp_path), fixture(tmp_path, "second")
    with pytest.raises(ReproError, match="one execution per node"):
        consolidate([first, second], tmp_path / "analysis")
    artifact = next(first.glob("sessions/*/*/artifacts/plan.csv"))
    artifact.chmod(0o600)
    artifact.write_text("bad data\n")
    with pytest.raises(ReproError, match="checksum, size or mode"):
        consolidate([first], tmp_path / "analysis")


def test_etapa3_constants_come_from_the_frozen_workload_command(tmp_path):
    output = tmp_path / "analysis"
    consolidate([fixture(tmp_path, etapa3=True)], output)
    assert {(row["cuda_graph"], row["accuracy"]) for row in table(output, "planned")} == {("1", "0")}
    with pytest.raises(ReproError, match="Prepared treatments do not match"):
        consolidate([fixture(tmp_path / "unflagged", etapa3=True, frozen_flags=False)], tmp_path / "unflagged/analysis")


def test_one_execution_per_node_consolidates_across_nodes(tmp_path):
    first = fixture(tmp_path, node="tupi4", etapa3=True)
    second = fixture(tmp_path, "second", node="tupi6", etapa3=True)
    output = tmp_path / "analysis"
    report = consolidate([first, second], output)
    assert sorted(source["node"] for source in report["sources"]) == ["tupi4", "tupi6"]
    planned = table(output, "planned")
    assert sorted({row["node"] for row in planned}) == ["tupi4", "tupi6"] and len(planned) == 6
    assert {(row["node"], row["campaign"]) for row in table(output, "runs_all")} == {("tupi4", "first"), ("tupi6", "second")}
