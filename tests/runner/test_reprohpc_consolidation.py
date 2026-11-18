"""Translate verified stencil receipts without treating unfinished blocks as measurements."""

import csv
import importlib.util
from pathlib import Path

import pytest

from reprohpc.io import ReproError, publish_session, write_json

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("reprohpc_consolidation",
                                              ROOT / "experiments/stencil-precision/analysis/consolidate.py")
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
