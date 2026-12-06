"""The fields operation can publish only the hashes of the full final states (V20, DEC-093)."""

import hashlib
from types import SimpleNamespace

import pytest

import common as C
import evidence as E
import probes
import rowstate as S

STATE = b"\x00\x01" * 32


@pytest.fixture
def simulated(monkeypatch):
    def run(command, base, timeout, env, cpus):
        base.mkdir(parents=True, exist_ok=True)
        for name in ("final_state.bin", "final_state_q.bin"):
            (base / name).write_bytes(STATE)
        for folder in ("states", "states_q"):
            (base / folder).mkdir()
            for step in (0, 5):
                (base / folder / f"step_{step:08d}.bin").write_bytes(STATE)
        return {"exit_code": 0, "timed_out": False}
    monkeypatch.setattr(C, "run_process", run)
    monkeypatch.setattr(C, "command", lambda *args, **kwargs: ["true"])
    monkeypatch.setattr(C, "compare_states", lambda build, reference, candidate, out: {"max_abs_error": 0.0})
    monkeypatch.setattr(E, "error_evolution", lambda *args: ("ok", []))
    monkeypatch.setattr(S, "acceptance", lambda application, metrics: True)
    workload = C.load_workloads(C.workload_catalogs())["fl-tti-c184-a16-t0.5"]
    row = {"application": "fletcher", "precision": "exmy-state-e8m7", "rounding_seed": "1"}

    def collect(directory, policy, samples="keep"):
        args = SimpleNamespace(fixed_steps=None, increment_diagnostics=False, host_memory="pinned",
                               fields_final_states=policy, fields_samples=samples)
        return probes.field_evidence(args, "/build", row, workload, directory, None)
    return collect


@pytest.mark.parametrize("policy, kept", [("keep", True), ("hash", False)])
def test_full_final_states_are_kept_or_replaced_by_their_hashes(tmp_path, simulated, policy, kept):
    status, values = simulated(tmp_path / "fields", policy)
    digest = hashlib.sha256(STATE).hexdigest()
    assert status == {"status": "ok", "evolution_rows": 0}
    assert values["reference_sha256"] == values["reference_q_sha256"] == digest
    for name in ("reference", "candidate"):
        for state in ("final_state.bin", "final_state_q.bin"):
            path = tmp_path / "fields" / name / state
            assert path.exists() == kept
            if not kept:
                assert path.with_name(state + ".sha256").read_text() == f"{digest}  {state}\n"


@pytest.mark.parametrize("samples, kept", [("keep", True), ("hash", False)])
def test_samples_are_kept_or_replaced_by_their_hashes(tmp_path, simulated, samples, kept):
    simulated(tmp_path / "fields", "hash", samples)
    digest = hashlib.sha256(STATE).hexdigest()
    for name in ("reference", "candidate"):
        run = tmp_path / "fields" / name
        for folder in ("states", "states_q"):
            files = sorted((run / folder).glob("step_*.bin"))
            assert len(files) == (2 if kept else 0)
            if not kept:
                assert (run / f"{folder}.sha256").read_text() == "".join(
                    f"{digest}  {folder}/step_{step:08d}.bin\n" for step in (0, 5))


@pytest.mark.parametrize("operation, message", [("measurement", "sample policies belong to an untimed fields"),
                                                ("fields", "REPROHPC_PHASE")])
def test_the_policy_is_accepted_only_by_the_fields_operation(operation, message):
    """The option parses, and only a fields experiment accepts it (the second case stops later, at the phase)."""
    import os
    import subprocess
    import sys
    import dispatch
    env = {key: value for key, value in os.environ.items() if key != "REPROHPC_PHASE"}
    result = subprocess.run([sys.executable, dispatch.__file__, "--protocol", "full", "--operation", operation,
                             "--fields-final-states", "hash", "--fields-samples", "hash"],
                            capture_output=True, text=True, env=env)
    assert result.returncode != 0 and message in result.stderr
