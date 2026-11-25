"""Translate verified stencil receipts without treating unfinished blocks as measurements."""

import csv
import importlib.util
from pathlib import Path

import pytest

from reprohpc.api import ReproError, publish_session, sha256, write_json

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("reprohpc_consolidation",
                                              ROOT / "analysis/factorial/consolidate_reprohpc.py")
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


def fixture(tmp_path, name):
    root = tmp_path / f"scratch-{name}"
    campaign = root / "trials/b0001/stencil"
    campaign.mkdir(parents=True)
    (campaign / "runs.csv").write_text("run_order,session,status,valid,run_dir\n"
                                       "1,1,ok,false,runs/failed\n1,1,ok,true,runs/accepted\n")
    (campaign / "sentinels.csv").write_text("session,tag\n1,start\n")
    evolution = campaign / "runs/accepted/evolution.csv"
    evolution.parent.mkdir(parents=True)
    evolution.write_text("step,error\n1,0\n")
    write_json(campaign / "campaign.json", {"git": {"commit": "a"*40}, "design_sha256": "b"*64})
    write_json(root / "experiment.json", {"metadata": {
        "measurement_use": "reprohpc_native", "native_batches": [{"run_order": "1..1"}, {"run_order": "2..2"}]}})
    write_json(root / "report.json", {"run_id": name, "allocation": {"job_id": "100", "host": "tupi1"},
        "state": "incomplete", "completed_blocks": [1], "trials": [
            {"block": 1, "trial_id": "b0001", "status": "ok"},
            {"block": 2, "trial_id": "b0002", "status": "invalid"}]})
    run = tmp_path / name
    publish_session(root, run / "session-0001")
    return run


def test_consolidation_retains_native_attempts_and_allocation_identity(tmp_path):
    run = fixture(tmp_path, "first")
    (run / "session-0002").mkdir()
    output = tmp_path / "tables"
    report = MOD.consolidate([run], output)
    with (output / "runs_all.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 2 and report["sources"][0]["other_attempts"] == ["b0002"]
    assert [row["final_attempt"] for row in rows] == ["False", "True"]
    assert all(row["session"] == "100" and row["native_session"] == "1" for row in rows)
    with (output / "evolution_all.csv").open() as stream:
        assert next(csv.DictReader(stream))["run_dir"] == rows[1]["run_dir"]
    assert report["sources"][1]["state"] == "unpublished" and len(report["problems"]) == 1


def test_consolidation_rejects_duplicate_rows_on_the_same_node(tmp_path):
    first = fixture(tmp_path, "first")
    second = fixture(tmp_path, "second")
    with pytest.raises(ReproError, match="Repeated accepted native rows"):
        MOD.consolidate([first, second], tmp_path / "tables")
    assert not (tmp_path / "tables").exists()


def test_flag_driven_rows_are_verified_and_exported_with_the_plan(tmp_path):
    scratch = tmp_path / "scratch"
    native = scratch / "trials/b0001-c0001-r001/stencil"
    native.mkdir(parents=True)
    (native / "runs.csv").write_text("run_order,session,status,valid\n1,1,ok,true\n")
    (scratch / "plan.csv").write_text("run_order,trial_id\n1,b0001-c0001-r001\n2,b0001-c0002-r001\n")
    preparation = scratch / "preparation/001"
    preparation.mkdir(parents=True)
    design = preparation / "design.csv"
    design.write_text("run_order,precision\n1,fp32\n2,fp64\n")
    design_hash = sha256(design)
    plan_hash = sha256(scratch / "plan.csv")
    write_json(preparation / "design.meta.json", {"output_sha256": design_hash, "reprohpc_plan_sha256": plan_hash,
                                                 "measurement_use": "automation_validation_only"})
    write_json(native / "campaign.json", {"git": {"commit": "a" * 40}, "design_sha256": design_hash})
    write_json(scratch / "experiment.json", {"metadata": {}})
    write_json(scratch / "report.json", {"run_id": "sample", "allocation": {"job_id": "200", "host": "tupi4"},
                                         "state": "incomplete", "completed_blocks": [], "completed_rows": [1],
                                         "plan_csv_sha256": plan_hash,
                                         "trials": [{"block": 1, "trial_id": "b0001-c0001-r001", "status": "ok"}]})
    run = tmp_path / "run"
    publish_session(scratch, run / "session-0001")
    output = tmp_path / "output"
    with pytest.raises(ReproError, match="validation run"):
        MOD.consolidate([run], output)
    report = MOD.consolidate([run], output, include_validation=True)
    assert report["sources"][0]["included_rows"] == [1]
    assert (output / "design.csv").read_bytes() == design.read_bytes()
    assert report["rows_by_table"]["runs_all.csv"] == 1


def test_typed_final_rows_are_exported_as_results_with_their_framework_status(tmp_path):
    scratch = tmp_path / "scratch"
    for trial, rows in (("b0001-c0001-r001", "1,1,ok,true\n"), ("b0001-c0002-r001", "2,1,timeout,false\n2,1,censored,false\n")):
        native = scratch / "trials" / trial / "stencil"
        native.mkdir(parents=True)
        (native / "runs.csv").write_text("run_order,session,status,valid\n" + rows)
    (scratch / "plan.csv").write_text("run_order,trial_id\n1,b0001-c0001-r001\n2,b0001-c0002-r001\n")
    preparation = scratch / "preparation/001"
    preparation.mkdir(parents=True)
    design = preparation / "design.csv"
    design.write_text("run_order,precision\n1,fp32\n2,fp64\n")
    plan_hash = sha256(scratch / "plan.csv")
    write_json(preparation / "design.meta.json", {"output_sha256": sha256(design), "reprohpc_plan_sha256": plan_hash,
                                                 "measurement_use": "scientific_measurement"})
    for trial in ("b0001-c0001-r001", "b0001-c0002-r001"):
        write_json(scratch / "trials" / trial / "stencil/campaign.json", {"git": {"commit": "a" * 40},
                                                                           "design_sha256": sha256(design)})
    write_json(scratch / "experiment.json", {"metadata": {}})
    write_json(scratch / "report.json", {"run_id": "typed", "allocation": {"job_id": "300", "host": "grace1"},
                                         "state": "completed", "completed_blocks": [1], "completed_rows": [1, 2],
                                         "plan_csv_sha256": plan_hash, "trials": [
                                             {"block": 1, "trial_id": "b0001-c0001-r001", "status": "ok"},
                                             {"block": 1, "trial_id": "b0001-c0002-r001", "status": "censored"}]})
    run = tmp_path / "run"
    publish_session(scratch, run / "session-0001")
    report = MOD.consolidate([run], tmp_path / "output")
    assert report["sources"][0]["included_rows"] == [1, 2] and report["sources"][0]["other_attempts"] == []
    with (tmp_path / "output/runs_all.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    assert [(row["run_order"], row["status"], row["reprohpc_status"], row["final_attempt"]) for row in rows] == [
        ("1", "ok", "ok", "True"), ("2", "timeout", "censored", "False"), ("2", "censored", "censored", "True")]
