"""The implementation_id domain of the application manifests stays derived from the strategy catalogue."""

from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def test_implementations_follow_the_catalogue():
    tool = ROOT / "applications/integration/tools/write_implementations.py"
    assert subprocess.run([sys.executable, str(tool), "--check"], check=False).returncode == 0


def test_manifests_declare_the_implementation_parameter():
    for application in ("fletcher", "hotspot3d"):
        manifest = json.loads((ROOT / f"applications/{application}/application.json").read_text())
        assert manifest["parameters"]["implementation_id"] == {
            "json": "applications/integration/implementations.json", "pointer": f"/applications/{application}", "key": "id"}
