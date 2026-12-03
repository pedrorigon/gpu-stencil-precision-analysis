"""Contrato da coleta de refinamento com estados sintéticos de resposta conhecida."""
from array import array
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "applications" / "integration"))
import collect_refinement as R


def test_horizontal_refinement(tmp_path):
    base = R.hotspot_pilot(tmp_path / "base", 1)
    fine = R.hotspot_pilot(tmp_path / "fine", 3)
    assert fine["nz"] == base["nz"] == 4
    base_data = Path(base["temp_file"]).read_text().splitlines()
    fine_data = Path(fine["temp_file"]).read_text().splitlines()
    assert len(base_data) == 24 * 24 * 4
    for y, x in ((0, 0), (7, 2), (23, 23)):
        a, b = (y * 24 + x) * 4, ((3*y + 1) * 72 + 3*x + 1) * 4
        assert base_data[a:a+4] == fine_data[b:b+4]
    assert set(Path(fine["power_file"]).read_text().splitlines()) == {"0"}

    data = tmp_path / "fine.bin"
    with data.open("wb") as stream:
        array("d", range(36)).tofile(stream)
    state = {"path": data, "descriptor": {"nx": 6, "ny": 3, "nz": 2, "step": 11}}
    descriptor = {"nx": 2, "ny": 1, "nz": 2}
    target = tmp_path / "projected.bin"
    assert R.restrict_horizontal(state, descriptor, 3, target) == str(target)
    assert list(array("d", target.read_bytes())) == [7, 10, 25, 28]
    assert R.C.state_descriptor(target) == dict(descriptor, step=11)
    with pytest.raises(ValueError, match="incompatíveis"):
        R.restrict_horizontal(state, descriptor, 2, target)


@pytest.fixture
def stub_executables(tmp_path, monkeypatch):
    def run(cmd, directory, timeout, env, cpus):
        path = Path(directory)
        path.mkdir(parents=True)
        name = path.name
        i = int(name[-1])
        hot = "--precision" in cmd
        app = "hotspot3d" if hot else "fletcher"
        if hot:
            nx = int(cmd[cmd.index("--nx") + 1])
            ny = int(cmd[cmd.index("--ny") + 1])
            nz = int(cmd[cmd.index("--nz") + 1])
            dt = float(cmd[cmd.index("--dt-scale") + 1]) if "--dt-scale" in cmd else 1
            assert cmd.count("--dt-scale") <= 1
            steps = int(cmd[cmd.index("--steps") + 1])
        else:
            assert "--save-q" in cmd
            nx = ny = nz = 3
            dt, steps = 0.125 / 2**i, 4 * 2**i
        config = {"steps": steps, "dt": dt, "precision": "fp64", "numerical_contract": {"version": 2}}
        R.C.write_json(path / "result.json", {"config": config, "params": {"dt": dt, "cc": 0.5}})
        for field in R.FIELDS[app]:
            prefix = "final_state_q" if field == "q" else "final_state"
            (path / (prefix + ".bin")).write_bytes(array("d", [float(i)]) * (nx * ny * nz))
            R.C.write_json(path / (prefix + ".json"),
                           {"dtype": "f64", "nx": nx, "ny": ny, "nz": nz, "endianness": "little", "step": steps})
        return {"exit_code": 0}

    def compare(build, ref, candidate, out, ref_scale, *, candidate_scale):
        if "fletcher" in str(out):
            level = lambda path: int(Path(path).parent.name[-1])
            assert (ref_scale or 1) == 4**level(ref)
            assert (candidate_scale or 1) == 4**level(candidate)
        assert Path(ref).stat().st_size == Path(candidate).stat().st_size
        metrics = {"rmse": 1.0, "reference_l2_norm": 2.0, "n_compared": 16}
        result = dict(metrics, **{k + "_interior": v for k, v in metrics.items()},
                      nonfinite_candidate=0, nonfinite_reference=0)
        R.C.write_json(out, result)
        return result

    monkeypatch.setattr(R.C, "run_process", run)
    monkeypatch.setattr(R.C, "compare_states", compare)
    monkeypatch.setattr(R.C, "collect_environment", lambda *args: None)
    monkeypatch.setattr(R.C, "device_uuid", lambda i: "test")
    build = tmp_path / "build"
    for app in R.FIELDS:
        executable = Path(R.C.executable(build, app, R.C.REFERENCE))
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.touch()
    return build


def test_collection_pipeline(tmp_path, monkeypatch, stub_executables):
    fl = R.C.load_workloads(R.C.workload_catalogs())["fl-tti-c248-a16-t0.5"]
    hs = R.hotspot_pilot(tmp_path / "hs/inputs", 1)
    fl = R.collect_workload(stub_executables, fl, tmp_path / "fletcher", 0)
    hs = R.collect_workload(stub_executables, hs, tmp_path / "hs", 0, True)
    assert set(fl["fields"]) == {"p", "q"} and fl["space"] == []
    assert set(hs["fields"]) == {"temperature"} and hs["space_ratio"] == 3
    assert len(hs["fields"]["temperature"]) == 8
    assert hs["time"][0]["input_sha256"]["power_file"]
    monkeypatch.setattr(R.C, "compare_states", lambda *a, **kw: {"error": "comparison failed"})
    with pytest.raises(ValueError, match="comparison failed"):
        R.collect_workload(stub_executables, R.hotspot_pilot(tmp_path / "fail/inputs", 1), tmp_path / "fail", 0)


def test_fletcher_series_with_a_fourth_level(tmp_path, stub_executables):
    # DEC-082: dt/8 tests the two-term model; every pair of the four levels is compared.
    fl = R.C.load_workloads(R.C.workload_catalogs())["fl-tti-c248-a16-t0.5"]
    result = R.collect_workload(stub_executables, fl, tmp_path / "fletcher", 0, levels=4)
    assert [level["steps"] for level in result["time"]] == [4, 8, 16, 32]
    assert set(result["fields"]["p"]) == {"t0t1", "t0t2", "t0t3", "t1t2", "t1t3", "t2t3"}
    for levels, pilot in ((4, True), (5, False), (2, False)):
        with pytest.raises(ValueError, match="DEC-082"):
            R.collect_workload(stub_executables, fl, tmp_path / f"reject-{levels}", 0, pilot, levels=levels)


@pytest.mark.parametrize("status, field, value, message", [
    (1, None, None, "FP64 falhou"),
    (0, "numerical_contract", {"version": 1}, "contrato numérico 2"),
    (0, "cc", -0.1, "coeficiente central"),
    (0, "dtype", "f32", "estado FP64"),
    (0, "step", -1, "estado FP64"),
])
def test_reject_bad_level(tmp_path, monkeypatch, status, field, value, message):
    def run(cmd, directory, timeout, env, cpus):
        directory.mkdir()
        config = {"steps": 8, "precision": "fp64", "numerical_contract": {"version": 2}}
        params = {"dt": 0.5, "cc": 0.5}
        descriptor = {"dtype": "f64", "endianness": "little", "step": 8}
        for group in (config, params, descriptor):
            if field in group:
                group[field] = value
        R.C.write_json(directory / "result.json", {"config": config, "params": params})
        R.C.write_json(directory / "final_state.json", descriptor)
        return {"exit_code": status}

    monkeypatch.setattr(R.C, "run_process", run)
    workload = {"application": "hotspot3d", "steps": 8, "nx": 10, "ny": 10, "nz": 4,
                "input": "synthetic", "seed": 1}
    with pytest.raises(ValueError, match=message):
        R.collect_level(tmp_path, workload, tmp_path / "time-0", "0")


@pytest.mark.parametrize("space", [False, True])
def test_incompatible_refinement_series(tmp_path, monkeypatch, space):
    def level(build, workload, directory, i):
        delta = (directory.name == ("space-2" if space else "time-2"))
        return {"dt": float(workload.get("dt_scale", 1)) + int(delta), "steps": int(workload["steps"]), "contract": {}}
    monkeypatch.setattr(R, "collect_level", level)
    w = {"application": "hotspot3d", "steps": 20, "workload_id": "test"}
    with pytest.raises(ValueError, match="espacial" if space else "temporal"):
        R.collect_workload(tmp_path, w, tmp_path / "test", "0", space)


def test_refinement_requires_little_endian(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "byteorder", "big")
    with pytest.raises(ValueError, match="little-endian"):
        R.collect_workload(tmp_path, {}, tmp_path / "sample", 0)
