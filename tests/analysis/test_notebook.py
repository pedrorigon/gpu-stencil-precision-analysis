"""The parameterized Quarto project renders a verified analysis snapshot without editing source."""

import base64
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
    assert (site / "precision-replication-pilot/index.html").is_file()
    assert sha256(prereg) == before
    assert finalize.render(SimpleNamespace(id=experiment), output) == site


def test_derived_snapshot_is_idempotent_and_detects_edits(tmp_path, monkeypatch):
    monkeypatch.setattr(finalize, "ROOT", tmp_path)
    spec = SimpleNamespace(id="precision-tradeoff", layout={"results": "experiments-results"})
    snapshot = {"experiment": spec.id, "scope_complete": False}
    initial = finalize.derive(spec, [], snapshot, None)
    assert finalize.derive(spec, [], snapshot, None) == initial
    (initial / "unexpected.csv").write_text("changed\n")
    with pytest.raises(ReproError, match="analysis snapshot differs"):
        finalize.derive(spec, [], snapshot, None)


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
