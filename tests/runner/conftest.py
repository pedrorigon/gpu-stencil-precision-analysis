"""Shared conditions of the runner tests."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "applications/integration"))


def needs_bundle_history(profile: str) -> None:
    """Skip when this checkout's history lacks the deployment profile's bundle base, as in a sandboxed copy."""
    targets = json.loads((ROOT / profile).read_text())["targets"].values()
    for base in {target.get("runtime", {}).get("bundle_base") for target in targets} - {None}:
        found = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{base}^{{commit}}"], capture_output=True)
        if found.returncode != 0:
            pytest.skip(f"needs the project history up to the bundle base {base[:12]} of {profile}")
