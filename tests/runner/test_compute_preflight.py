"""R4: contratos de alocação e de build com recibos simulados, sem acessar GPUs."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments" / "runner"))
import compute_preflight as P


@pytest.fixture
def no_scheduler(monkeypatch):
    for key in ("SLURM_JOB_ID", "OAR_JOB_ID", "OAR_NODEFILE"):
        monkeypatch.delenv(key, raising=False)


def test_dedicated_requires_explicit_selection(no_scheduler):
    assert P.allocation("standalone", "fixture")["scheduler"] == "standalone"
    with pytest.raises(ValueError, match="alocação"):
        P.allocation("auto", "fixture")
    with pytest.raises(ValueError, match="Slurm"):
        P.allocation("slurm", "tupi4")


def test_slurm_reuses_pcad_allocation_check(no_scheduler, monkeypatch):
    monkeypatch.setenv("SLURM_JOB_ID", "123")
    def checked(report, node):
        assert node == "tupi4"
        return {"job": "123", "partition": "tupi", "left_s": 15}
    monkeypatch.setattr(P, "check_job", checked)
    assert P.allocation("auto", "tupi4")["scheduler"] == "slurm"
    with pytest.raises(ValueError, match="andamento"):
        P.allocation("standalone", "tupi4")


def test_oar_requires_allocated_host(no_scheduler, monkeypatch, tmp_path):
    nodes = tmp_path / "nodes"
    nodes.write_text("gpu-1.cluster.example\ngpu-1.cluster.example\ngpu-2.cluster.example\n")
    with pytest.raises(ValueError, match="reserve"):
        P.allocation("oar", "gpu-1")
    monkeypatch.setenv("OAR_JOB_ID", "456")
    monkeypatch.setenv("OAR_NODEFILE", str(nodes))
    assert P.allocation("auto", "gpu-1") == {"scheduler": "oar", "job": "456", "hosts": ["gpu-1", "gpu-2"]}
    with pytest.raises(ValueError, match="fora da alocação"):
        P.allocation("auto", "frontend")
    monkeypatch.setenv("SLURM_JOB_ID", "123")
    with pytest.raises(ValueError, match="indique uma alocação"):
        P.allocation("auto", "gpu-1")


def test_smoke_report_tracks_hardware_gates(no_scheduler, monkeypatch, tmp_path):
    monkeypatch.setattr(P, "run", lambda args: (0, "NVIDIA A100-SXM4-80GB, GPU-fixture, 8.0, 580.01\n"))
    platform = Path(P.C.ROOT) / "experiments/platforms/a100-portability.json"
    out = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["compute_preflight.py", "--platform", str(platform),
                                     "--scheduler", "standalone", "--report", str(out)])
    P.main()
    data = json.loads(out.read_text())
    assert data["gpu"]["compute_capability"] == 80 and data["build"] is None
    table = {(r["application"], r["implementation_id"]): r for r in data["strategy_targets"]}
    assert table["fletcher", "tc16v8"]["meets_minimum_cc"]
    assert not table["fletcher", "tce4m3"]["meets_minimum_cc"]
    assert table["hotspot3d", "fp8e4m3s"]["meets_minimum_cc"]
    with pytest.raises(ValueError, match="incompatível"):
        P.gpu_identity(0, {"model": "H200", "sm": 90})
    monkeypatch.setattr(P, "run", lambda args: (1, "fixture error"))
    with pytest.raises(ValueError, match="consulta da GPU"):
        P.gpu_identity(0, {"model": "H200", "sm": 90})


def test_build_uses_pinned_toolchain_and_current_revision(tmp_path, monkeypatch):
    (tmp_path / "CMakeCache.txt").write_text("CMAKE_CUDA_ARCHITECTURES:STRING=80-real;89;90\n")
    compile_info = tmp_path / "CMakeFiles/3.28"
    compile_info.mkdir(parents=True)
    compiler = compile_info / "CMakeCUDACompiler.cmake"
    compiler.write_text('set(CMAKE_CUDA_COMPILER_VERSION "12.9.80")\n')
    monkeypatch.setattr(P.C, "build_git_info", lambda d: {"commit": "fixture", "dirty": False})
    monkeypatch.setattr(P.C, "git_state", lambda: {"commit": "fixture", "dirty": False})
    assert P.build_identity(tmp_path, 80, "12.9")["cuda_version"] == "12.9.80"
    assert P.build_identity(tmp_path, 90, "12.9")["cuda_architectures"] == ["80-real", "89", "90"]
    with pytest.raises(ValueError, match="sm_86"):
        P.build_identity(tmp_path, 86, "12.9")
    with pytest.raises(ValueError, match="CUDA 12.8"):
        P.build_identity(tmp_path, 80, "12.8")
    monkeypatch.setattr(P.C, "git_state", lambda: {"commit": "different", "dirty": False})
    with pytest.raises(ValueError, match="commit atual"):
        P.build_identity(tmp_path, 80, "12.9")
