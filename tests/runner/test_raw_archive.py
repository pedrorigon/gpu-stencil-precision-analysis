"""Check scientific and validation archive admission and the exact payload sent to Git LFS."""

from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from reprohpc.api import ReproError, publish_session, sha256, write_json

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("archive_raw", ROOT / "experiments/_tools/archive_raw.py")
ARCHIVE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ARCHIVE)


@pytest.fixture
def execution(tmp_path, monkeypatch):
    repo = tmp_path / "study"
    repo.mkdir()
    monkeypatch.chdir(repo)
    ARCHIVE.git("init", "-q")
    definition = repo / "experiments/example/experiment.json"
    definition.parent.mkdir(parents=True)
    prereg = repo / "prereg.md"
    prereg.write_text("Frozen protocol\n")
    protocol = {"status": "registered", "measurement_use": "scientific", "preregistration": "prereg.md"}
    write_json(definition, {"id": "example", "protocol": protocol})
    shutil.copyfile(ROOT / ".gitattributes", repo / ".gitattributes")
    ARCHIVE.git("add", ".")
    tree = ARCHIVE.git("write-tree").decode().strip()
    monkeypatch.setattr(ARCHIVE, "committed_file",
                        lambda revision, item: ARCHIVE.git("show", f"{tree}:{item['path']}"))
    rel = definition.relative_to(repo).as_posix()
    record = {"id": "example", "project_revision": "a" * 40,
              "specification": {"path": rel, "sha256": sha256(definition)}, "protocol": protocol,
              "preregistration": {"path": "prereg.md", "sha256": sha256(prereg)}}
    metadata = {"experiment": record, "staged_provenance": {"definitions": [rel]}}
    campaign = repo / "experiments-raw-output/example/tupi1/execution"
    campaign.mkdir(parents=True)
    write_json(campaign / "identity.json", {"config_sha256": "config"})
    write_json(campaign / "execution.json", {"run_id": "run", "execution_id": "execution", "config_sha256": "config",
                                             "experiment": {"metadata": metadata}})
    (campaign / ".started").mkdir()
    write_json(campaign / ".started/0001.json", {"publication_state": "published"})
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    write_json(scratch / "experiment.json", {"metadata": metadata})
    write_json(scratch / "report.json", {"state": "completed", "session_id": "0001", "run_id": "run",
                                        "plan_sha256": "plan", "config_sha256": "config"})
    (scratch / "metrics.csv").write_text("seconds\n0.3\n")
    publish_session(scratch, campaign / "sessions/0001/attempt-0001")
    return repo, campaign


def test_only_closed_registered_scientific_executions_are_eligible(execution):
    repo, campaign = execution
    name, sources = ARCHIVE.verified_run(repo, campaign)
    assert name.as_posix() == "experiments-raw-output/example/tupi1/execution.tar.zst"
    assert any(path.name == "artifacts" for path in sources)

    validation = repo / ".reprohpc/validations/raw/example/tupi1/execution"
    validation.parent.mkdir(parents=True)
    campaign.rename(validation)
    with pytest.raises(ReproError, match="inside experiments-raw-output"):
        ARCHIVE.verified_run(repo, validation)
    validation.rename(campaign)

    marker = campaign / ".started/0001.json"
    write_json(marker, {"publication_state": "pending"})
    with pytest.raises(ReproError, match="not been closed"):
        ARCHIVE.verified_run(repo, campaign)
    write_json(marker, {"publication_state": "published"})
    header = json.loads((campaign / "execution.json").read_text())
    header["experiment"]["metadata"]["experiment"]["protocol"]["measurement_use"] = "exploratory"
    write_json(campaign / "execution.json", header)
    with pytest.raises(ReproError, match="registered scientific"):
        ARCHIVE.verified_run(repo, campaign)


def test_quota_refuses_missing_stale_uncertain_and_oversized_usage(tmp_path):
    now = datetime(2026, 11, 25, 18, tzinfo=timezone.utc)
    receipt = tmp_path / "usage.json"
    observed = {"account": "Owner", "scope": "account", "metric": "stored_bytes_upper_bound",
                "bytes": 8_800_000_000, "verified_at": "2026-11-25T18:00:00Z", "source": "account inventory"}

    with pytest.raises(ReproError, match="Missing"):
        ARCHIVE.check_quota(None, "owner", 1, now)
    write_json(receipt, observed)
    assert ARCHIVE.check_quota(receipt, "owner", 200_000_000, now) == 9_000_000_000
    with pytest.raises(ReproError, match="above"):
        ARCHIVE.check_quota(receipt, "owner", 200_000_001, now)
    with pytest.raises(ReproError, match="stale"):
        ARCHIVE.check_quota(receipt, "owner", 1, now + timedelta(minutes=16))
    with pytest.raises(ReproError, match="whole-account"):
        ARCHIVE.check_quota(receipt, "another-owner", 1, now)
    write_json(receipt, observed | {"metric": "monthly_gib_hours"})
    with pytest.raises(ReproError, match="whole-account"):
        ARCHIVE.check_quota(receipt, "owner", 1, now)
    with pytest.raises(ReproError, match="per-file limit"):
        ARCHIVE.publish(None, None, None, 2_000_000_001, receipt, None)


def test_unverifiable_quota_stops_before_any_git_write(monkeypatch, tmp_path):
    def read_remote(*args):
        if args[:2] == ("remote", "get-url"):
            return b"git@github.com:owner/study.git\n"
        if args == ("lfs", "env"):
            return b"Endpoint=https://github.com/owner/study.git/info/lfs (auth=none)\n"
        if args[0] == "ls-remote":
            return b"0000000000000000000000000000000000000000\trefs/heads/main\n"
        pytest.fail(f"Quota check must precede git {args[0]}")

    monkeypatch.setattr(ARCHIVE, "git", read_remote)
    receipt = tmp_path / "billing.json"
    write_json(receipt, {"usageItems": []})
    with pytest.raises(ReproError, match="Quota evidence needs"):
        ARCHIVE.publish(None, None, None, 100, receipt, None)


@pytest.mark.skipif(not shutil.which("git-lfs") or not shutil.which("zstd"), reason="requires Git LFS and Zstandard")
def test_archive_tree_contains_a_pointer_and_sidecar_only(execution, tmp_path, monkeypatch):
    repo, campaign = execution
    (campaign / "unsealed.log").write_text("This log is outside the verified receipts")
    path, sources = ARCHIVE.verified_run(repo, campaign)
    archive = tmp_path / path.name
    ARCHIVE.compress(campaign, sources, archive)
    subprocess.run(["zstd", "-tq", str(archive)], check=True)
    contents = subprocess.check_output(["tar", "--zstd", "-tf", str(archive)], text=True)
    assert "/receipt.json" in contents and "/metrics.csv" in contents
    assert "unsealed.log" not in contents
    oid, size = sha256(archive), archive.stat().st_size
    base = ARCHIVE.git("write-tree").decode().strip()
    git = ARCHIVE.git
    def git_with_commit_stub(*args, **kwargs):
        if args[0] == "commit-tree":
            assert args[2:4] == ("-p", base)
            return args[1].encode()
        return git(*args, **kwargs)
    monkeypatch.setattr(ARCHIVE, "git", git_with_commit_stub)
    archive_tree = ARCHIVE.stage_archive(base, path, archive, oid, size, tmp_path / "index")
    assert ARCHIVE.git("show", f"{archive_tree}:{path}").decode().splitlines()[-2:] == [
        f"oid sha256:{oid}", f"size {size}"]
    assert ARCHIVE.git("show", f"{archive_tree}:{path}.sha256").decode().strip() == f"{oid}  {path.name}"
    assert ARCHIVE.git("write-tree").decode().strip() == base
    assert subprocess.run(["git", "rev-parse", "--verify", "HEAD"], capture_output=True).returncode != 0


def write_manifest(folder):
    files = sorted(path for path in folder.rglob("*") if path.is_file() and path.name != ARCHIVE.MANIFEST)
    (folder / ARCHIVE.MANIFEST).write_text(
        "".join(f"{sha256(path)}  ./{path.relative_to(folder).as_posix()}\n" for path in files))


@pytest.fixture
def validation(tmp_path, monkeypatch):
    repo = tmp_path / "study"
    run = repo / "validations/raw-output/example/cluster/run-1"
    (run / "node-1").mkdir(parents=True)
    monkeypatch.chdir(repo)
    ARCHIVE.git("init", "-q")
    shutil.copyfile(ROOT / ".gitattributes", repo / ".gitattributes")
    ARCHIVE.git("add", ".gitattributes")
    (run / "job.log").write_text("start\n")
    (run / "node-1/rows.csv").write_text("seconds\n0.3\n")
    write_manifest(run / "node-1")
    write_manifest(run)
    return repo, run


def test_validation_executions_need_every_file_in_a_matching_manifest(validation):
    repo, run = validation
    path, sources, exceptions = ARCHIVE.verified_validation(repo, run)
    assert path.as_posix() == "validations/raw-output/example/cluster/run-1.tar.zst"
    assert sources == [run] and exceptions == []
    with pytest.raises(ReproError, match="inside validations/raw-output"):
        ARCHIVE.verified_validation(repo, repo / ".reprohpc/validations/raw/example/cluster/run-1")

    (run / "job.log").write_text("start\ndone\n")
    with pytest.raises(ReproError, match="differs from the manifest: job.log"):
        ARCHIVE.verified_validation(repo, run)
    assert ARCHIVE.verified_validation(repo, run, ["job.log"])[2] == ["job.log"]
    (run / "job.log").write_text("start\n")
    with pytest.raises(ReproError, match="matches its manifest"):
        ARCHIVE.verified_validation(repo, run, ["job.log"])
    with pytest.raises(ReproError, match="must name a listed file"):
        ARCHIVE.verified_validation(repo, run, ["absent.log"])

    (run / "node-1/extra.txt").write_text("unlisted\n")
    with pytest.raises(ReproError, match="outside the manifests: node-1/extra.txt"):
        ARCHIVE.verified_validation(repo, run)
    (run / "node-1/extra.txt").unlink()
    (run / "link").symlink_to("job.log")
    with pytest.raises(ReproError, match="Unsupported entry"):
        ARCHIVE.verified_validation(repo, run)
    (run / "link").unlink()
    (run / "node-1/rows.csv").unlink()
    with pytest.raises(ReproError, match="lists a missing file: node-1/rows.csv"):
        ARCHIVE.verified_validation(repo, run)
    (run / "node-1/rows.csv").write_text("seconds\n0.3\n")
    (run / ARCHIVE.MANIFEST).unlink()
    with pytest.raises(ReproError, match="no MANIFEST.sha256"):
        ARCHIVE.verified_validation(repo, run)


@pytest.mark.skipif(not shutil.which("git-lfs") or not shutil.which("zstd"), reason="requires Git LFS and Zstandard")
def test_validation_archive_keeps_the_execution_tree_and_names_the_validation(validation, tmp_path, monkeypatch):
    repo, run = validation
    path, sources, _ = ARCHIVE.verified_validation(repo, run)
    archives = [tmp_path / "first.tar.zst", tmp_path / "second.tar.zst"]
    for archive in archives:
        ARCHIVE.compress(run, sources, archive)
    assert sha256(archives[0]) == sha256(archives[1])
    contents = subprocess.check_output(["tar", "--zstd", "-tf", str(archives[0])], text=True).split()
    assert [name.rstrip("/") for name in contents] == [
        "run-1", "run-1/MANIFEST.sha256", "run-1/job.log", "run-1/node-1", "run-1/node-1/MANIFEST.sha256",
        "run-1/node-1/rows.csv"]
    oid, size = sha256(archives[0]), archives[0].stat().st_size
    base = ARCHIVE.git("write-tree").decode().strip()
    git, subjects = ARCHIVE.git, []
    def git_with_commit_stub(*args, **kwargs):
        if args[0] == "commit-tree":
            subjects.append(args[-1])
            return args[1].encode()
        return git(*args, **kwargs)
    monkeypatch.setattr(ARCHIVE, "git", git_with_commit_stub)
    archive_tree = ARCHIVE.stage_archive(base, path, archives[0], oid, size, tmp_path / "index")
    assert subjects == ["data: archive example validation execution"]
    assert ARCHIVE.git("show", f"{archive_tree}:{path}").decode().splitlines()[-2:] == [
        f"oid sha256:{oid}", f"size {size}"]
    assert ARCHIVE.git("show", f"{archive_tree}:{path}.sha256").decode().strip() == f"{oid}  {path.name}"
