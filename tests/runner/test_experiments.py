"""The versioned experiments validate against their applications, catalogs and metrics."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from conftest import needs_bundle_history

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENTS = sorted(path.parent.name for path in (ROOT / "experiments").glob("*/experiment.json"))
PILOT_PLAN_SHA256 = "64e56289d0e02bf002605a5fdce82d6da088bd5b5d93d8480dec294ac22d0285"
# Operational paths live in versioned deployment profiles; the registered telemetry study keeps its original definition.
MIGRATED = {"publication-smoke": "sites/deployment/pcad.json", "precision-tradeoff": "sites/deployment/pcad.json",
            "grid5000-smoke": "sites/deployment/grid5000.json"}
# The registered experiment keeps its definition; the profile only advances the bundle base of its targets.
DEPLOYMENT = {**MIGRATED, "telemetry-overhead": "sites/deployment/pcad.json"}
OPERATIONAL = ("source", "bundle_base", "image_archive", "worker_python_archive", "results_dir", "log_dir", "account")


def deployment(name: str) -> list[str]:
    return ["--deployment", DEPLOYMENT[name]] if name in DEPLOYMENT else []


def reprohpc(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "reprohpc", *args], cwd=ROOT, capture_output=True, text=True)


@pytest.mark.parametrize("name", EXPERIMENTS)
def test_every_experiment_validates_for_every_target(name):
    if name in DEPLOYMENT:
        needs_bundle_history(DEPLOYMENT[name])
    result = reprohpc("experiment", "validate", f"experiments/{name}", *deployment(name), "--allow-unrevisioned-stage")
    assert result.returncode == 0, result.stderr
    assert all(target["trials"] > 0 for target in json.loads(result.stdout)["targets"].values())


@pytest.mark.parametrize("name", sorted(MIGRATED))
def test_experiments_keep_no_deployment_paths_and_need_their_profile(name):
    document = json.loads((ROOT / "experiments" / name / "experiment.json").read_text())
    sections = [document.get(key, {}) for key in ("runtime", "publication", "resources")]
    sections += [target.get(key, {}) for target in document["targets"].values()
                 for key in ("runtime", "publication", "resources")]
    assert not [key for section in sections for key in OPERATIONAL if key in section]
    result = reprohpc("experiment", "validate", f"experiments/{name}", "--allow-unrevisioned-stage")
    # Without its profile, the target lacks a deployment value (an image archive or an OAR project) and fails to compile.
    assert result.returncode == 2 and ("verified archive or ID" in result.stderr or "OAR project" in result.stderr)


def test_publication_smoke_reproduces_the_registered_pilot_plan(tmp_path):
    needs_bundle_history(DEPLOYMENT["publication-smoke"])
    plan = tmp_path / "plan.csv"
    result = reprohpc("experiment", "plan", "experiments/publication-smoke", "--target", "tupi",
                      *deployment("publication-smoke"), "--allow-unrevisioned-stage", "--plan-csv", str(plan))
    assert result.returncode == 0, result.stderr
    assert hashlib.sha256(plan.read_bytes()).hexdigest() == PILOT_PLAN_SHA256


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="Rscript generates the design")
def test_scientific_design_is_reproduced_by_its_generator():
    result = reprohpc("experiment", "design", "experiments/precision-tradeoff")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["reproduced"] is True


def test_draft_experiments_cannot_execute_without_explicit_consent():
    result = reprohpc("experiment", "run", "experiments/precision-tradeoff", "--target", "tupi", "--mode", "batch")
    assert result.returncode == 2 and "is a draft" in result.stderr
