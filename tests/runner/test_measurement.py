"""Test the native measurement lifecycle without launching CUDA."""

from types import SimpleNamespace

import pytest
from reprohpc.api import ReproError, sha256

import evidence
import measurement


def test_only_prepared_binaries_can_be_measured(tmp_path, monkeypatch):
    executable = tmp_path / "exec"
    executable.write_text("tested")
    executable.chmod(0o700)
    execution = {"binaries_sha256": {"exec": sha256(executable)}}
    identity = {"dirty": False, "commit": "a" * 40}
    monkeypatch.setattr(measurement.C, "git_state", lambda: identity)
    monkeypatch.setattr(measurement.C, "build_git_info", lambda path: identity)
    assert measurement.verify_build(tmp_path, execution, executable, None)[2] == execution["binaries_sha256"]
    executable.write_text("changed")
    with pytest.raises(ReproError, match="Prepared executable changed"):
        measurement.verify_build(tmp_path, execution, executable, None)


def test_measurement_retains_invalid_attempts_and_uses_the_worker_session(tmp_path, monkeypatch):
    monkeypatch.setenv("REPROHPC_SESSION_ID", "allocation-2")
    args = SimpleNamespace(protocol="full", region_seconds=None, max_attempts=3, require_memory_clock=False)
    controls = SimpleNamespace(affinity=(2, 3), requested=lambda name: None)
    treatment = {"application": "fletcher", "precision": "fp64", "accuracy": 0}
    measure = measurement.Measurement(tmp_path, {}, treatment, {}, tmp_path, args, tmp_path / "controls", controls, [])
    seen = []

    def prepare():
        measure.directory.mkdir()
        return {}

    def attempt(index, previous):
        seen.append((index, len(previous), measure.session))
        return {"run_order": 1, "status": "ok", "valid": index == 2, "invalid_reasons": "" if index == 2 else "sm_clock"}

    monkeypatch.setattr(measure, "prepare", prepare)
    monkeypatch.setattr(measure, "attempt", attempt)
    monkeypatch.setattr(measure, "record_environment", lambda when: None)
    rows = measure.run()
    assert seen == [(1, 0, "allocation-2"), (2, 1, "allocation-2")]
    assert [row["retry_reason"] for row in rows] == ["sm_clock", ""]
    manifest = (tmp_path / "stencil/MANIFEST.sha256").read_text()
    assert "runs.csv" in manifest and "campaign.json" in manifest


def test_nominal_hotspot_coordinates_allow_coefficient_rounding_but_keep_step_identity():
    ref = {"schema": "hotspot3d_field_samples/1", "endianness": "little", "field": "temperature",
           "dt": 0.000000146, "dx": 0.016, "dy": 0.016, "dz": 0.0005, "steps": [0, 50]}
    assert evidence.matching_samples(ref, {**ref, "dx": ref["dx"] * (1 + 2**-24)})
    assert not evidence.matching_samples(ref, {**ref, "dt": ref["dt"] * 2})
    assert not evidence.matching_samples(ref, {**ref, "steps": [0, 51]})
