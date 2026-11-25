"""The Grid'5000 smoke plans its deployment, and its provisioning grants no general privilege."""

import getpass
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from conftest import needs_bundle_history

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "validations/grid5000-smoke/provision-debian13.sh"
JOB_ID = "8"
HOST = "chuc-3"


def test_the_provisioning_script_is_valid_bash():
    assert subprocess.run(["bash", "-n", str(SCRIPT)]).returncode == 0


@pytest.mark.parametrize("forbidden", ["NOPASSWD", "StrictHostKeyChecking", "adduser", "/etc/sudoers", "ssh "])
def test_the_provisioning_script_grants_no_general_privilege_and_names_no_node(forbidden):
    assert forbidden not in SCRIPT.read_text()


def test_the_smoke_plans_its_deployment_inside_a_deploy_job(tmp_path):
    needs_bundle_history("validations/_config/grid5000.json")
    binary = tmp_path / "bin"
    binary.mkdir()
    job = {JOB_ID: {"job_id": int(JOB_ID), "job_user": getpass.getuser(), "state": "Running", "types": ["deploy"],
                    "assigned_network_address": [HOST]}}
    (binary / "oarstat").write_text(f"#!/bin/sh\nprintf '%s\\n' '{json.dumps(job)}'\n")
    (binary / "oarstat").chmod(0o700)
    nodes = tmp_path / "nodes"
    nodes.write_text(f"{HOST}\n")
    environment = {**os.environ, "PATH": f"{binary}:{os.environ['PATH']}", "OAR_JOB_ID": JOB_ID,
                   "OAR_FILE_NODES": str(nodes)}
    result = subprocess.run([sys.executable, "-m", "reprohpc", "experiment", "deploy", "validations/grid5000-smoke",
                             "--target", "chuc", "--image", "debian13-big", "--image-revision", "2026111800",
                             "--provision", str(SCRIPT.relative_to(ROOT)), "--deployment", "validations/_config/grid5000.json",
                             "--allow-unrevisioned-stage"],
                            cwd=ROOT, env=environment, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert not plan["applied"] and plan["hosts"] == [HOST]
    assert plan["command"] == ["kadeploy3", "debian13-big", "-u", "deploy", "--env-version", "2026111800", "-m", HOST]
    assert [step["step"] for step in plan["provisioning_plan"]] == ["reprohpc-control", SCRIPT.name]
