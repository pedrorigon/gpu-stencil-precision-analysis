"""The parameterized Quarto project renders a verified analysis snapshot without editing source."""

import base64
import hashlib
import json
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

import pytest

from reprohpc.api import ReproError, sha256, write_json

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis"))
import finalize


@pytest.mark.skipif(shutil.which("quarto") is None, reason="requires Quarto")
def test_quarto_renders_partial_snapshot_and_reuses_its_edition(tmp_path, monkeypatch):
    notebook = tmp_path / "lab-notebook"
    shutil.copytree(ROOT / "lab-notebook", notebook, ignore=shutil.ignore_patterns("_site", ".quarto", "*_files"))
    monkeypatch.setattr(finalize, "ROOT", tmp_path)
    experiment = "precision-tradeoff"
    prereg = notebook / experiment / "preregistration.qmd"
    before = sha256(prereg)
    output = tmp_path / "experiments-results" / experiment / "analyses" / "evidence"
    tables = output / "factorial/tables"
    figures = output / "factorial/figures"
    tables.mkdir(parents=True)
    figures.mkdir()
    (tables / "selecao_linhas_desenho.csv").write_text("node,situacao\ntupi1,pendente\n")
    (tables / "hipoteses.csv").write_text("hipotese,indicador\nP9-H3,indeterminado\n")
    (tables / "figuras.csv").write_text("figura,arquivo,descricao\nF1,synthetic,Example\n")
    (figures / "synthetic.png").write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jB9sAAAAASUVORK5CYII="))
    write_json(output / "snapshot.json", {
        "schema": "stencil-analysis-snapshot/1", "experiment": experiment, "scope_complete": False,
        "expected_targets": ["tupi", "grace"], "sources": [],
        "preregistration": {"path": prereg.relative_to(tmp_path).as_posix(), "sha256": before},
        "outputs": finalize.files_sha(output)})
    site = finalize.render(SimpleNamespace(id=experiment), output)
    html = (site / experiment / "index.html").read_text()
    assert "indeterminado" in html and "tupi1" in html and before in html
    assert 'data:image/png;base64,' in html
    assert not (site / "precision-replication-pilot").exists()  # validations render in their own site (DEC-080)
    assert sha256(prereg) == before
    assert finalize.render(SimpleNamespace(id=experiment), output) == site


@pytest.mark.skipif(shutil.which("quarto") is None, reason="requires Quarto")
def test_validation_notebook_renders_in_the_validation_site(tmp_path, monkeypatch):
    ignore = shutil.ignore_patterns("_site", ".quarto", "*_files", "results", "raw-output")
    shutil.copytree(ROOT / "lab-notebook", tmp_path / "lab-notebook", ignore=ignore)
    shutil.copytree(ROOT / "validations", tmp_path / "validations", ignore=ignore)
    monkeypatch.setattr(finalize, "ROOT", tmp_path)
    validation = "precision-e2-horizontal"
    protocol = tmp_path / "validations" / validation / "protocolo.qmd"
    before = sha256(protocol)
    output = tmp_path / "validations/results" / validation / "analyses" / "evidence"
    output.mkdir(parents=True)
    write_json(output / "snapshot.json", {
        "schema": "stencil-analysis-snapshot/1", "experiment": validation, "scope_complete": False,
        "analytical_use": "validation", "expected_targets": ["tupi"], "sources": [],
        "preregistration": {"path": protocol.relative_to(tmp_path).as_posix(), "sha256": before},
        "outputs": finalize.files_sha(output)})
    site = finalize.render(SimpleNamespace(id=validation), output)
    assert site.is_relative_to(tmp_path / "validations/_site")
    assert (site / validation / "index.html").is_file() and (site / "index.html").is_file()
    assert not (tmp_path / "lab-notebook/_site").exists()
    assert sha256(protocol) == before


def test_relocated_definition_is_verified_against_its_frozen_content(tmp_path, monkeypatch):
    monkeypatch.setattr(finalize, "ROOT", tmp_path)
    old_spec, old_prereg = "experiments/probe/experiment.json", "lab-notebook/probe/preregistration.qmd"
    new_spec, new_prereg = "validations/probe/experiment.json", "validations/probe/protocolo.qmd"
    (tmp_path / "validations/probe").mkdir(parents=True)
    write_json(tmp_path / "validations/relocations.json", {"paths": {old_spec: new_spec, old_prereg: new_prereg}})
    frozen_protocol = {"status": "registered", "measurement_use": "exploratory", "preregistration": old_prereg}
    frozen_document = {"id": "probe", "protocol": frozen_protocol, "design": {"source": "planner", "seed": 1},
                       "execution": {"arguments": ["--operation=fields"]}, "targets": {"tupi": {}}}
    frozen = {old_spec: (json.dumps(frozen_document) + "\n").encode(), old_prereg: b"# Frozen exploratory plan\n"}
    monkeypatch.setattr(finalize, "frozen_bytes", lambda revision, path: frozen[path])
    monkeypatch.setattr(finalize, "exists_at", lambda revision, path: path in frozen)
    current = {**frozen_document, "protocol": {**frozen_protocol, "preregistration": new_prereg},
               "layout": {"raw": "validations/raw-output", "results": "validations/results"}}
    write_json(tmp_path / new_spec, current)
    (tmp_path / new_prereg).write_bytes(frozen[old_prereg])
    revision = "b" * 40
    entry = {"id": "probe", "target": "tupi", "project_revision": revision, "protocol": frozen_protocol,
             "specification": {"path": old_spec, "sha256": hashlib.sha256(frozen[old_spec]).hexdigest()},
             "preregistration": {"path": old_prereg, "sha256": hashlib.sha256(frozen[old_prereg]).hexdigest()}}
    execution = SimpleNamespace(experiment=entry, provenance={"revision": revision, "definitions": [old_spec, old_prereg]})
    spec = SimpleNamespace(id="probe", document=current)
    assert finalize.verify_definition(spec, execution, tmp_path / new_prereg) == entry["preregistration"]
    write_json(tmp_path / new_spec, {**current, "design": {"source": "planner", "seed": 2}})
    with pytest.raises(ReproError, match="Relocated definition differs"):
        finalize.verify_definition(spec, execution, tmp_path / new_prereg)
    write_json(tmp_path / new_spec, current)
    (tmp_path / new_prereg).write_text("# Edited after collection\n")
    with pytest.raises(ReproError, match="Frozen input differs"):
        finalize.verify_definition(spec, execution, tmp_path / new_prereg)



def test_definition_frozen_after_the_relocation_is_read_from_its_new_path(tmp_path, monkeypatch):
    monkeypatch.setattr(finalize, "ROOT", tmp_path)
    old_prereg, new_spec, new_prereg = ("lab-notebook/probe/preregistration.qmd", "validations/probe/experiment.json",
                                        "validations/probe/protocolo.qmd")
    (tmp_path / "validations/probe").mkdir(parents=True)
    write_json(tmp_path / "validations/relocations.json",
               {"paths": {"experiments/probe/experiment.json": new_spec, old_prereg: new_prereg}})
    protocol = {"status": "registered", "measurement_use": "exploratory", "preregistration": new_prereg}
    document = {"id": "probe", "protocol": protocol, "design": {"source": "planner", "seed": 1},
                "execution": {"arguments": ["--operation=fields"]}, "targets": {"tupi": {}},
                "layout": {"raw": "validations/raw-output", "results": "validations/results"}}
    write_json(tmp_path / new_spec, document)
    (tmp_path / new_prereg).write_text("# Exploratory plan\n")
    frozen = {name: (tmp_path / name).read_bytes() for name in (new_spec, new_prereg)}
    monkeypatch.setattr(finalize, "frozen_bytes", lambda revision, path: frozen[path])
    monkeypatch.setattr(finalize, "exists_at", lambda revision, path: path in frozen)
    revision = "c" * 40
    entry = {"id": "probe", "target": "tupi", "project_revision": revision, "protocol": protocol,
             "specification": {"path": new_spec, "sha256": hashlib.sha256(frozen[new_spec]).hexdigest()},
             "preregistration": {"path": new_prereg, "sha256": hashlib.sha256(frozen[new_prereg]).hexdigest()}}
    execution = SimpleNamespace(experiment=entry, provenance={"revision": revision, "definitions": [new_spec, new_prereg]})
    spec = SimpleNamespace(id="probe", document=document)
    assert finalize.verify_definition(spec, execution, tmp_path / new_prereg) == entry["preregistration"]
    (tmp_path / new_prereg).write_text("# Edited after collection\n")
    with pytest.raises(ReproError, match="Frozen input differs"):
        finalize.verify_definition(spec, execution, tmp_path / new_prereg)

def test_derived_snapshot_is_idempotent_and_detects_edits(tmp_path, monkeypatch):
    monkeypatch.setattr(finalize, "ROOT", tmp_path)
    spec = SimpleNamespace(id="precision-tradeoff", layout={"results": "experiments-results"})
    snapshot = {"experiment": spec.id, "scope_complete": False}
    initial = finalize.derive(spec, [], snapshot, None)
    assert finalize.derive(spec, [], snapshot, None) == initial
    (initial / "unexpected.csv").write_text("changed\n")
    with pytest.raises(ReproError, match="analysis snapshot differs"):
        finalize.derive(spec, [], snapshot, None)


def test_scientific_fields_experiment_needs_its_registered_boundaries_plan(tmp_path, monkeypatch):
    """X1 measures untimed fields but tests H3 and H4: scientific only with its boundaries plan (DEC-094)."""
    monkeypatch.setattr(finalize, "ROOT", tmp_path)
    experiment_path, preregistration_path = tmp_path / "experiment.json", tmp_path / "preregistration.qmd"
    plan_path = tmp_path / "analysis-plan.json"
    experiment_path.write_text('{"design":{"source":"planner"}}\n')
    preregistration_path.write_text("# X1\n")
    plan_path.write_text(json.dumps({"schema": finalize.BOUNDARIES}) + "\n")
    hashes = {path.name: sha256(path) for path in (experiment_path, preregistration_path, plan_path)}
    monkeypatch.setattr(finalize, "committed", lambda revision, path: hashes[path])
    protocol = {"status": "registered", "measurement_use": "scientific", "preregistration": preregistration_path.name}
    spec = SimpleNamespace(id="precision-boundaries", directory=tmp_path, document={
        "protocol": protocol, "targets": {"tupi": {}}, "design": {"source": "planner"},
        "execution": {"arguments": ["--operation=fields"]}})
    revision = "b" * 40
    execution = SimpleNamespace(experiment={
        "id": spec.id, "target": "tupi", "project_revision": revision, "protocol": protocol,
        "specification": {"path": experiment_path.name, "sha256": hashes[experiment_path.name]},
        "preregistration": {"path": preregistration_path.name, "sha256": hashes[preregistration_path.name]},
    }, provenance={"revision": revision, "definitions": [experiment_path.name, preregistration_path.name]})
    assert finalize.boundaries_plan(spec) == plan_path
    assert finalize.verify_definition(spec, execution, plan_path) == execution.experiment["preregistration"]
    assert finalize.analytical_use(spec, "fields", False) == "confirmatory"
    assert finalize.analytical_use(spec, "fields", True) == "validation"
    plan_path.write_text(json.dumps({"schema": "something-else"}) + "\n")
    assert finalize.boundaries_plan(spec) is None
    assert finalize.analytical_use(spec, "fields", False) == "exploratory"
    with pytest.raises(ReproError, match="Technical validation is outside the scientific notebook"):
        finalize.verify_definition(spec, execution, plan_path)


def test_derive_runs_the_boundaries_analysis_on_the_evidence_grid(tmp_path, monkeypatch):
    monkeypatch.setattr(finalize, "ROOT", tmp_path)
    plan_path = tmp_path / "analysis-plan.json"
    plan_path.write_text(json.dumps({"schema": finalize.BOUNDARIES}) + "\n")
    calls = []

    def fake_command(*args, capture=False):
        calls.append(args[:2])
        if args[1] == "analysis/numerical/evidence.R":
            tables = Path(args[3]) / "tables"
            tables.mkdir(parents=True)
            (tables / "grade_em.csv").write_text("strategy_id\n")
        else:
            assert args[2:] == (str(Path(args[4]).parent / "evidence/tables/grade_em.csv"), str(plan_path), args[4])
            Path(args[4]).mkdir()

    monkeypatch.setattr(finalize, "command", fake_command)
    monkeypatch.setattr(finalize, "consolidate", lambda runs, output, executions: Path(output).mkdir())
    spec = SimpleNamespace(id="precision-boundaries", layout={"results": "experiments-results"})
    snapshot = {"experiment": spec.id, "scope_complete": True, "evidence_operation": "fields"}
    output = finalize.derive(spec, [SimpleNamespace(receipts=["r"])], snapshot, plan_path)
    assert calls == [("Rscript", "analysis/numerical/evidence.R"), ("Rscript", "analysis/numerical/boundaries.R")]
    assert (output / "evidence/tables/grade_em.csv").is_file() and (output / "boundaries").is_dir()


def test_finalization_verifies_the_registered_planner_definition(tmp_path, monkeypatch):
    monkeypatch.setattr(finalize, "ROOT", tmp_path)
    experiment_path = tmp_path / "experiment.json"
    preregistration_path = tmp_path / "preregistration.qmd"
    experiment_path.write_text('{"design":{"source":"planner"}}\n')
    preregistration_path.write_text("# Frozen exploratory plan\n")
    hashes = {path.name: sha256(path) for path in (experiment_path, preregistration_path)}
    monkeypatch.setattr(finalize, "committed", lambda revision, path: hashes[path])
    protocol = {"status": "registered", "measurement_use": "exploratory", "preregistration": preregistration_path.name}
    spec = SimpleNamespace(id="precision-e2-horizontal", document={
        "protocol": protocol,
        "targets": {"tupi": {}},
        "design": {"source": "planner"},
        "execution": {"arguments": ["--operation=refinement"]},
    })
    revision = "a" * 40
    execution = SimpleNamespace(experiment={
        "id": spec.id,
        "target": "tupi",
        "project_revision": revision,
        "protocol": protocol,
        "specification": {"path": experiment_path.name, "sha256": hashes[experiment_path.name]},
        "preregistration": {"path": preregistration_path.name, "sha256": hashes[preregistration_path.name]},
    }, provenance={"revision": revision, "definitions": list(hashes)})
    assert finalize.verify_definition(spec, execution, preregistration_path) == execution.experiment["preregistration"]
    execution.provenance["definitions"].remove(experiment_path.name)
    with pytest.raises(ReproError, match="worker did not verify"):
        finalize.verify_definition(spec, execution, preregistration_path)


@pytest.mark.skipif(shutil.which("quarto") is None, reason="requires Quarto")
def test_quarto_renders_the_fixed_lock_secondary_with_its_regime_contrast(tmp_path, monkeypatch):
    notebook = tmp_path / "lab-notebook"
    shutil.copytree(ROOT / "lab-notebook", notebook, ignore=shutil.ignore_patterns("_site", ".quarto", "*_files"))
    monkeypatch.setattr(finalize, "ROOT", tmp_path)
    experiment = "precision-tradeoff-fixed-lock"
    prereg = notebook / "precision-tradeoff" / "preregistration.qmd"  # the secondary shares the X6 preregistration
    output = tmp_path / "experiments-results" / experiment / "analyses" / "evidence"
    (output / "factorial/tables").mkdir(parents=True)
    (output / "contrast/tables").mkdir(parents=True)
    (output / "factorial/tables/selecao_linhas_desenho.csv").write_text("node,situacao\ntupi2,aceita\n")
    (output / "factorial/tables/t1_razoes_tempo.csv").write_text(
        "node,application,workload_id,precision,referencia,razao,ic95_inf,ic95_sup\n"
        "tupi2,hotspot3d,hs3d-512x512x8-s5000,fp16,fp64,0.8123,0.8,0.82\n")
    (output / "contrast/tables/contraste_regimes.csv").write_text(
        "node,application,workload_id,precision,referencia,razao_orcamento,razao_trava,razao_regimes,ic_inf,ic_sup,motivo\n"
        "tupi2,hotspot3d,hs3d-512x512x8-s5000,fp16,fp64,0.7411,0.8123,0.91235,0.9001,0.9247,\n")
    budget = {"path": "experiments-results/precision-tradeoff/analyses/x6", "sha256": "b" * 64, "scope_complete": True}
    write_json(output / "snapshot.json", {
        "schema": "stencil-analysis-snapshot/1", "experiment": experiment, "scope_complete": True,
        "expected_targets": ["tupi", "grace"], "sources": [], "budget_analysis": budget,
        "preregistration": {"path": prereg.relative_to(tmp_path).as_posix(), "sha256": sha256(prereg)},
        "outputs": finalize.files_sha(output)})
    site = finalize.render(SimpleNamespace(id=experiment), output)
    html = (site / experiment / "index.html").read_text()
    assert "0.91235" in html and "0.8123" in html and "b" * 64 in html


def x6_snapshot(root, name="x6", experiment="precision-tradeoff"):
    directory = root / "experiments-results" / experiment / "analyses" / name
    (directory / "factorial/tables").mkdir(parents=True)
    (directory / "factorial/tables/t1_razoes_tempo.csv").write_text("node,razao\ntupi2,0.9\n")
    write_json(directory / "snapshot.json", {"schema": "stencil-analysis-snapshot/1", "experiment": experiment,
                                             "scope_complete": True, "outputs": finalize.files_sha(directory)})
    return directory


def test_the_secondary_contrasts_an_intact_x6_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(finalize, "ROOT", tmp_path)
    spec = SimpleNamespace(relative=lambda path: Path(path).relative_to(tmp_path).as_posix())
    directory = x6_snapshot(tmp_path)
    reference = finalize.budget_reference(spec, directory)
    assert reference == {"path": "experiments-results/precision-tradeoff/analyses/x6",
                         "sha256": sha256(directory / "snapshot.json"), "scope_complete": True}
    other = x6_snapshot(tmp_path, experiment="precision-replication-pilot")
    with pytest.raises(ReproError, match="snapshot of X6"):
        finalize.budget_reference(spec, other)
    (directory / "factorial/tables/t1_razoes_tempo.csv").write_text("node,razao\ntupi2,0.5\n")
    with pytest.raises(ReproError, match="changed since its snapshot"):
        finalize.budget_reference(spec, directory)
    bare = tmp_path / "experiments-results/precision-tradeoff/analyses/bare"
    bare.mkdir(parents=True)
    write_json(bare / "snapshot.json", {"schema": "stencil-analysis-snapshot/1", "experiment": "precision-tradeoff",
                                        "scope_complete": False, "outputs": {}})
    with pytest.raises(ReproError, match="no time ratios"):
        finalize.budget_reference(spec, bare)
