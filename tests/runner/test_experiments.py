"""The versioned experiments validate against their applications, catalogs and metrics."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENTS = sorted(path.parent.name for path in (ROOT / "experiments").glob("*/experiment.json"))
PILOT_PLAN_SHA256 = "64e56289d0e02bf002605a5fdce82d6da088bd5b5d93d8480dec294ac22d0285"


def reprohpc(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "reprohpc", *args], cwd=ROOT, capture_output=True, text=True)


@pytest.mark.parametrize("name", EXPERIMENTS)
def test_every_experiment_validates_for_every_target(name):
    result = reprohpc("experiment", "validate", f"experiments/{name}", "--allow-unrevisioned-stage")
    assert result.returncode == 0, result.stderr
    assert all(target["trials"] > 0 for target in json.loads(result.stdout)["targets"].values())


def test_publication_smoke_reproduces_the_registered_pilot_plan(tmp_path):
    plan = tmp_path / "plan.csv"
    result = reprohpc("experiment", "plan", "experiments/publication-smoke", "--target", "tupi",
                      "--allow-unrevisioned-stage", "--plan-csv", str(plan))
    assert result.returncode == 0, result.stderr
    assert hashlib.sha256(plan.read_bytes()).hexdigest() == PILOT_PLAN_SHA256


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="Rscript generates the design")
def test_scientific_design_is_reproduced_by_its_generator():
    result = reprohpc("experiment", "design", "experiments/precision-reduced-v3")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["reproduced"] is True


def test_draft_experiments_cannot_execute_without_explicit_consent():
    result = reprohpc("experiment", "run", "experiments/precision-reduced-v3", "--target", "tupi", "--mode", "batch")
    assert result.returncode == 2 and "is a draft" in result.stderr
