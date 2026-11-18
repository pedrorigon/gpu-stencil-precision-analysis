import hashlib
from pathlib import Path
import shutil
import subprocess


LAUNCHER = Path(__file__).resolve().parents[2] / "toolchain" / "seed_nvcc.sh"


def launch(root, compiler, *arguments):
    toolchain = root / "toolchain"
    toolchain.mkdir(parents=True)
    launcher = shutil.copy(LAUNCHER, toolchain)
    result = subprocess.run(["bash", launcher, str(compiler), *map(str, arguments)],
                            capture_output=True, text=True, check=True)
    return result.stdout.splitlines()


def test_seed_tracks_translation_unit_across_build_roots(tmp_path):
    compiler = tmp_path / "compiler"
    compiler.write_text("#!/bin/bash\nprintf '%s\\n' \"$@\"\n")
    compiler.chmod(0o755)
    for clone, filename in (("one", "main.cu"), ("two", "main.cu"), ("three", "other.cu")):
        unit = tmp_path / clone / "src" / filename
        unit.parent.mkdir(parents=True)
        unit.touch()
        expected = hashlib.sha256(f"src/{filename}".encode()).hexdigest()
        assert launch(unit.parents[1], compiler, "-c", unit) == [f"--frandom-seed={expected}", "-c", str(unit)]


def test_launcher_passes_through_non_compilation_arguments(tmp_path):
    assert launch(tmp_path / "clone", "/bin/echo", "--version") == ["--version"]
