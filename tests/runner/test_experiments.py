"""The versioned experiments validate against their applications, catalogs and metrics."""

import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from conftest import needs_bundle_history

ROOT = Path(__file__).resolve().parents[2]
# Scientific experiments live in experiments/, technical validations in validations/ (DEC-076).
LOCATIONS = {path.parent.name: path.parent.relative_to(ROOT).as_posix()
             for area in ("experiments", "validations") for path in (ROOT / area).glob("*/experiment.json")}
EXPERIMENTS = sorted(LOCATIONS)
# Publication and runtime paths for the new definitions come from the deployment profile.
PCAD = "experiments/_config/pcad.json"
PCAD_VALIDATION = "validations/_config/pcad.json"
DEPLOYMENT = {**{name: PCAD if location.startswith("experiments/") else PCAD_VALIDATION
               for name, location in LOCATIONS.items()},
            "precision-e6a-profile": "validations/_config/pcad-profiling.json",
            "grid5000-smoke": "validations/_config/grid5000.json"}
# Operational smokes keep raw and results in the local operational area; the validations moved by DEC-080
# version their derived results under validations/results and keep raw executions out of Git.
VALIDATION_LAYOUTS = ({"raw": ".reprohpc/validations/raw", "results": ".reprohpc/validations/results"},
                      {"raw": "validations/raw-output", "results": "validations/results"})
OPERATIONAL = ("source", "bundle_base", "image_archive", "worker_python_archive", "results_dir", "log_dir", "account")


def deployment(name: str) -> list[str]:
    return ["--deployment", DEPLOYMENT[name]] if name in DEPLOYMENT else []


def reprohpc(*args: str) -> subprocess.CompletedProcess:
    environment = dict(os.environ, PYTHONPATH=str(ROOT / "reprohpc"))
    return subprocess.run([sys.executable, "-m", "reprohpc", *args], cwd=ROOT, env=environment, capture_output=True, text=True)


@pytest.mark.parametrize("name", EXPERIMENTS)
def test_every_experiment_validates_for_every_target(name):
    if name in DEPLOYMENT:
        needs_bundle_history(DEPLOYMENT[name])
    result = reprohpc("experiment", "validate", LOCATIONS[name], *deployment(name), "--allow-unrevisioned-stage")
    assert result.returncode == 0, result.stderr
    assert all(target["trials"] > 0 for target in json.loads(result.stdout)["targets"].values())


@pytest.mark.parametrize("name", sorted(DEPLOYMENT))
def test_experiments_keep_no_deployment_paths_and_need_their_profile(name):
    document = json.loads((ROOT / LOCATIONS[name] / "experiment.json").read_text())
    sections = [document.get(key, {}) for key in ("runtime", "publication", "resources")]
    sections += [target.get(key, {}) for target in document["targets"].values()
                 for key in ("runtime", "publication", "resources")]
    assert not [key for section in sections for key in OPERATIONAL if key in section]
    result = reprohpc("experiment", "validate", LOCATIONS[name], "--revision", "a" * 40, "--allow-unrevisioned-stage")
    # Without its profile, the target lacks a deployment value (an image archive or an OAR project) and fails to compile.
    assert result.returncode == 2 and ("verified archive or ID" in result.stderr or "OAR project" in result.stderr)


def test_publication_smoke_reproduces_the_registered_pilot_plan(tmp_path):
    needs_bundle_history(DEPLOYMENT["publication-smoke"])
    plan = tmp_path / "plan.csv"
    result = reprohpc("experiment", "plan", "validations/publication-smoke", "--target", "tupi",
                      *deployment("publication-smoke"), "--allow-unrevisioned-stage", "--plan-csv", str(plan))
    assert result.returncode == 0, result.stderr
    with plan.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 4
    assert {(r["application"], r["strategy_id"]) for r in rows} == {
        (app, strategy) for app in ("fletcher", "hotspot3d") for strategy in ("fp32", "fp64")}
    assert [r["run_order"] for r in rows] == ["1", "2", "3", "4"]
    assert len({r["seed"] for r in rows}) == 1
    native_original = plan.read_bytes().replace(b"strategy_id", b"precision", 1)
    assert hashlib.sha256(native_original).hexdigest() == "64e56289d0e02bf002605a5fdce82d6da088bd5b5d93d8480dec294ac22d0285"


def test_profile_plan_controls_kernel_organization_and_storage(tmp_path):
    from reprohpc.deployment import Deployment
    from reprohpc.specs import compile_run, load_specification

    name = "precision-e6a-profile"
    needs_bundle_history(DEPLOYMENT[name])
    plan = tmp_path / "plan.csv"
    result = reprohpc("experiment", "plan", LOCATIONS[name], "--target", "tupi", *deployment(name),
                      "--allow-unrevisioned-stage", "--plan-csv", str(plan))
    assert result.returncode == 0, result.stderr
    with plan.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 10
    pairs = {("fp32", "fp32"), ("fp32", "fp32mixed"), ("fp16-state", "fp16s"),
             ("bf16-state", "bf16s"), ("e4m3-state", "fp8e4m3s")}
    for workload in ("hs3d-512x512x8-s5000", "hs3d-1024x1024x8-s5000"):
        assert {(row["strategy_id"], row["implementation_id"]) for row in rows if row["workload_id"] == workload} == pairs
    probe = Deployment.load(ROOT / DEPLOYMENT[name]).apply(load_specification(ROOT / LOCATIONS[name]))
    compile_space = tmp_path / "compile"
    compile_space.mkdir()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    compiled = compile_run(probe, "tupi", revision, compile_space, allow_working_tree=True)
    assert "source/build/*/hotspot3d" in compiled.workload.prepared_artifacts
    assert "source/build/*/fletcher*/fletcher_CUDA" not in compiled.workload.prepared_artifacts


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="Rscript generates the design")
def test_scientific_design_is_reproduced_by_its_generator():
    result = reprohpc("experiment", "design", "experiments/precision-tradeoff")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["reproduced"] is True


def test_the_r5_pilot_and_x6_are_registered():
    """The R5 pilot was registered on 03/12/2026 (DEC-081, DEC-085); X6 and its fixed-lock secondary on 05/12/2026,
    after the R5 sizing (DEC-089) and the G1-G7 readiness check (DEC-092)."""
    for name, status in (("precision-tradeoff", "registered"), ("precision-tradeoff-fixed-lock", "registered"),
                         ("precision-replication-pilot", "registered")):
        spec = json.loads((ROOT / LOCATIONS[name] / "experiment.json").read_text())
        assert spec["protocol"]["status"] == status, name
        assert (ROOT / spec["protocol"]["preregistration"]).is_file()


def test_technical_validations_and_scientific_experiments_stay_apart():
    """Check both local layouts and effective cluster paths (DEC-076)."""
    assert {location.split("/")[0] for location in LOCATIONS.values()} == {"experiments", "validations"}
    for name, location in LOCATIONS.items():
        document = json.loads((ROOT / location / "experiment.json").read_text())
        layout = document.get("layout", {})
        validation = location.startswith("validations/")
        if validation:
            assert layout in VALIDATION_LAYOUTS, name
            if layout == VALIDATION_LAYOUTS[1]:
                assert document["protocol"]["preregistration"] == f"{location}/protocolo.qmd", name
        else:
            assert layout.get("raw", "experiments-raw-output") == "experiments-raw-output", name
            assert layout.get("results", "experiments-results") == "experiments-results", name
            assert document["protocol"]["measurement_use"] != "automation_validation_only", name
        profile = json.loads((ROOT / DEPLOYMENT[name]).read_text())["targets"]
        for target, settings in document["targets"].items():
            publication = (document.get("publication", {}) | settings.get("publication", {}) |
                           profile[target].get("publication", {}))
            base = ".reprohpc/validations/raw" if validation else "experiments-raw-output"
            assert publication["results_dir"].endswith(f"/{base}"), (name, target)
            if "log_dir" in publication:
                assert publication["log_dir"].endswith("/slurm-validation" if validation else "/slurm"), (name, target)
