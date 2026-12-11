#!/usr/bin/env python3
"""Pack a closed scientific or validation execution and, with verified quota evidence, publish it in Git LFS."""

import argparse
from datetime import datetime, timedelta, timezone
import fcntl
from hashlib import sha256 as hash_bytes
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from reprohpc.api import ReproError, open_session, read_json, require, sha256, verify_session

LIMIT_BYTES = 10_000_000_000
RESERVE_BYTES = 1_000_000_000
MAX_OBJECT_BYTES = 2_000_000_000
MAX_USAGE_AGE = timedelta(minutes=15)
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
COMMIT = re.compile(r"[0-9a-f]{40}")
MANIFEST = "MANIFEST.sha256"
MANIFEST_LINE = re.compile(r"(?P<digest>[0-9a-f]{64})  \./(?P<name>[^\\\n]+)")
GITHUB_REMOTE = re.compile(r"(?:git@github\.com:|ssh://git@github\.com/|https://github\.com/)"
                           r"(?P<owner>[A-Za-z0-9-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?")


def git(*args, **options):
    command = ["git", *map(str, args)]
    result = subprocess.run(command, capture_output=True, check=False, **options)
    require(result.returncode == 0, f"git {' '.join(command[1:3])} failed (exit {result.returncode})")
    return result.stdout


def committed_file(revision, record):
    return git("show", f"{revision}:{record['path']}")


def verify_definition(record, experiment):
    revision = record["project_revision"]
    require(COMMIT.fullmatch(revision), "Execution has no complete project revision")
    specification = record["specification"]
    require(record["id"] == experiment and specification["path"] == f"experiments/{experiment}/experiment.json",
            "Execution does not come from the scientific experiments directory")
    definition = committed_file(revision, specification)
    require(hash_bytes(definition).hexdigest() == specification["sha256"], "Unverified experiment definition")
    document = json.loads(definition)
    protocol = document["protocol"]
    require(document["id"] == experiment and record["protocol"] == protocol and
            protocol["status"] == "registered" and protocol["measurement_use"] == "scientific",
            "Only registered scientific executions can be archived")
    preregistration = record["preregistration"]
    require(preregistration["path"] == protocol["preregistration"] and
            hash_bytes(committed_file(revision, preregistration)).hexdigest() == preregistration["sha256"],
            "Unverified preregistration")


def verified_run(root, path):
    raw = root / "experiments-raw-output"
    run = Path(os.path.abspath(path))
    require(run.is_relative_to(raw) and run.resolve() == run and run.is_dir(),
            "Select an execution inside experiments-raw-output without symlinks")
    parts = run.relative_to(raw).parts
    require(len(parts) == 3 and all(NAME.fullmatch(name) for name in parts),
            "Expected experiments-raw-output/EXPERIMENT/NODE/EXECUTION")
    experiment, _, execution = parts
    outer = [run / "identity.json", run / "execution.json"]
    markers = run / ".started"
    sessions = run / "sessions"
    require(all(path.resolve() == path for path in [*outer, markers, sessions]),
            "Execution metadata and session directories must not be symlinks")
    identity, header = [read_json(path) for path in outer]
    require(header["execution_id"] == execution and header["config_sha256"] == identity["config_sha256"],
            "Execution directory does not match its identity")
    metadata = header["experiment"]["metadata"]
    record = metadata["experiment"]
    verify_definition(record, experiment)
    require(record["specification"]["path"] in metadata.get("staged_provenance", {}).get("definitions", []),
            "The worker did not verify the experiment definition against the revision")

    plans = set()
    completed = False
    folders = sorted(sessions.iterdir())
    saved_markers = sorted(markers.glob("*.json"))
    require(folders and {path.name for path in folders} == {path.stem for path in saved_markers},
            "Execution has missing session records")
    require(all(path.is_file() and not path.is_symlink() for path in saved_markers), "Unsafe session marker")
    outer.extend(saved_markers)
    for folder in folders:
        session = folder.name
        require(NAME.fullmatch(session) and folder.is_dir() and not folder.is_symlink(), "Unsafe session directory")
        marker = read_json(markers / f"{session}.json")
        require(marker.get("publication_state") in ("published", "closed", "evidence_published"),
                f"Session {session} has not been closed")
        publications = sorted(folder.iterdir())
        final_names = {f"attempt-{session}", f"evidence-{session}"}
        require(marker["publication_state"] == "closed" or final_names.intersection(p.name for p in publications),
                f"Session {session} lacks a final publication")
        for publication in publications:
            require(publication.name in final_names or re.fullmatch(r"checkpoint-\d{4,}", publication.name),
                    f"Unexpected entry in session {session}")
            receipt = verify_session(publication)
            report = receipt["report"]
            require(receipt["schema"] == 2 and str(report["session_id"]) == session and
                    report["run_id"] == header["run_id"] and report["config_sha256"] == identity["config_sha256"],
                    f"Mismatched session receipt: {publication.name}")
            with open_session(publication, receipt) as files:
                config = json.load(files.extractfile("experiment.json"))
            require(config["metadata"] == metadata, f"Mismatched experiment provenance: {publication.name}")
            if publication.name == f"attempt-{session}" and report["state"] == "completed":
                completed = True
            if "plan_sha256" in report:
                plans.add(report["plan_sha256"])
            outer.extend(publication / name for name in ("receipt.json", "report.json", "manifest.json", "artifacts"))
    require(completed and len(plans) == 1, "Execution has no completed final attempt on a single verified plan")
    return Path("experiments-raw-output").joinpath(*parts).with_name(execution + ".tar.zst"), outer


def verified_validation(root, path, accepted=()):
    """Validation scripts outside ReproHPC leave SHA-256 manifests in place of session receipts (DEC-104).

    Every file of the execution must be listed by a manifest of its own directory or above, and every listed file
    must match. A known difference passes only when named in ``accepted``; the caller reports it."""
    raw = root / "validations" / "raw-output"
    run = Path(os.path.abspath(path))
    require(run.is_relative_to(raw) and run.resolve() == run and run.is_dir(),
            "Select a validation execution inside validations/raw-output without symlinks")
    parts = run.relative_to(raw).parts
    require(len(parts) == 3 and all(NAME.fullmatch(name) for name in parts),
            "Expected validations/raw-output/VALIDATION/NODE/EXECUTION")
    files, manifests = set(), []
    for folder, folders, names in os.walk(run):
        for name in folders + names:
            entry = Path(folder) / name
            require(not entry.is_symlink() and (entry.is_dir() or entry.is_file()),
                    f"Unsupported entry in the execution: {entry.relative_to(run)}")
        for name in names:
            entry = Path(folder) / name
            if name == MANIFEST:
                manifests.append(entry)
            else:
                files.add(entry)
    require(run / MANIFEST in manifests, f"The execution has no {MANIFEST}")
    listed = {}
    for manifest in sorted(manifests):
        for line in manifest.read_text().splitlines():
            match = MANIFEST_LINE.fullmatch(line)
            require(match is not None and ".." not in Path(match["name"]).parts,
                    f"Malformed line in {manifest.relative_to(run)}")
            target = manifest.parent / match["name"]
            require(target in files, f"{manifest.relative_to(run)} lists a missing file: {target.relative_to(run)}")
            listed.setdefault(target, set()).add(match["digest"])
    outside = sorted(path.relative_to(run).as_posix() for path in files - listed.keys())
    require(not outside, f"Files outside the manifests: {', '.join(outside[:5])}")
    accepted = {run / name for name in accepted}
    require(accepted <= listed.keys(), "An accepted mismatch must name a listed file")
    exceptions = []
    for target in sorted(listed):
        if listed[target] != {sha256(target)}:
            require(target in accepted, f"SHA-256 differs from the manifest: {target.relative_to(run)}")
            exceptions.append(target.relative_to(run).as_posix())
    require(len(exceptions) == len(accepted), "An accepted mismatch matches its manifest")
    return Path("validations/raw-output").joinpath(*parts).with_name(parts[-1] + ".tar.zst"), [run], exceptions


def compress(run, files, archive):
    def portable(info):
        require(info.isfile() or info.isdir() or info.islnk(), f"Unsupported archive member: {info.name}")
        info.uid = info.gid = info.mtime = 0
        info.uname = info.gname = ""
        return info

    with subprocess.Popen(["zstd", "-q", "-T1", "-o", str(archive), "-"], stdin=subprocess.PIPE) as compressor:
        with tarfile.open(fileobj=compressor.stdin, mode="w|") as stream:
            for path in files:
                stream.add(path, arcname=str(path.relative_to(run.parent)), filter=portable)
        compressor.stdin.close()
        require(compressor.wait() == 0, "Zstandard compression failed")


def check_quota(receipt, owner, additional_bytes, now):
    require(receipt is not None, "Missing current GitHub account storage evidence; publication blocked")
    usage = read_json(receipt)
    require(isinstance(usage, dict) and all(isinstance(usage.get(key), str)
                                          for key in ("account", "verified_at", "source")),
            "Quota evidence needs an account, verification timestamp and source")
    observed = datetime.fromisoformat(usage["verified_at"].replace("Z", "+00:00"))
    require(observed.tzinfo is not None and timedelta(0) <= now - observed <= MAX_USAGE_AGE,
            "GitHub LFS storage evidence is stale or has no verified time")
    require(usage["account"].casefold() == owner.casefold() and usage.get("scope") == "account" and
            usage.get("metric") == "stored_bytes_upper_bound" and bool(usage["source"].strip()),
            "Need a verified whole-account bound on currently stored LFS bytes")
    stored = usage.get("bytes")
    require(type(stored) is int and stored >= 0, "Invalid GitHub LFS storage in bytes")
    projected = stored + additional_bytes
    require(projected <= LIMIT_BYTES - RESERVE_BYTES,
            f"Upload would use up to {projected:,} bytes, above the {LIMIT_BYTES - RESERVE_BYTES:,}-byte ceiling")
    return projected


def stage_archive(base, path, archive, oid, size, index):
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    git("read-tree", base, env=env)
    attr = git("check-attr", "--cached", "filter", "--", path, env=env).decode().strip()
    require(attr.endswith(": filter: lfs"), "The published branch must already track this path through Git LFS")
    sidecar = path.with_suffix(path.suffix + ".sha256")
    require(not git("ls-files", "--", path, sidecar, env=env), "The archive or its checksum is already published")
    with archive.open("rb") as source:
        pointer = git("lfs", "clean", "--", path, stdin=source)
    expected = f"version https://git-lfs.github.com/spec/v1\noid sha256:{oid}\nsize {size}\n".encode()
    require(pointer == expected, "Git LFS pointer does not match the archive size and SHA-256")
    checksum = f"{oid}  {path.name}\n".encode()
    for name, contents in [(path, pointer), (sidecar, checksum)]:
        blob = git("hash-object", "-w", "--stdin", input=contents).decode().strip()
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},{name.as_posix()}", env=env)
    tree = git("write-tree", env=env).decode().strip()
    subject = (f"data: archive {path.parts[2]} validation execution" if path.parts[0] == "validations"
               else f"data: archive {path.parts[1]} execution")
    return git("commit-tree", tree, "-p", base, "-m", subject).decode().strip()


def publish(path, archive, oid, size, usage, index):
    require(0 < size <= MAX_OBJECT_BYTES, "The archive exceeds the GitHub Pro per-file limit (2 GB)")
    owner_remote = git("remote", "get-url", "--push", "origin").decode().strip()
    match = GITHUB_REMOTE.fullmatch(owner_remote)
    require(match is not None, "Expected origin to be a GitHub repository")
    owner, repository = match["owner"], match["repo"]
    fetch = GITHUB_REMOTE.fullmatch(git("remote", "get-url", "origin").decode().strip())
    require(fetch is not None and fetch.groupdict() == match.groupdict(), "Origin fetch and push repositories differ")
    endpoint = f"https://github.com/{owner}/{repository}.git/info/lfs"
    lfs_env = git("lfs", "env").decode().splitlines()
    require(any(line.startswith(f"Endpoint={endpoint} ") for line in lfs_env),
            "Git LFS endpoint does not match the GitHub origin")
    require(not any(line.startswith("Endpoint (origin)=") and not line.startswith(f"Endpoint (origin)={endpoint} ")
                    for line in lfs_env), "Origin declares a different LFS endpoint")
    base = git("ls-remote", "--exit-code", "origin", "refs/heads/main").decode().split()[0]
    check_quota(usage, owner, size, datetime.now(timezone.utc))
    git("fetch", "--no-tags", "origin", "refs/heads/main")
    commit = stage_archive(base, path, archive, oid, size, index)
    require(git("ls-remote", "--exit-code", "origin", "refs/heads/main").decode().split()[0] == base,
            "origin/main changed during preparation; fetch it and recheck the quota")
    projected = check_quota(usage, owner, size, datetime.now(timezone.utc))
    git("lfs", "push", "--object-id", "origin", oid)
    try:
        git("push", "origin", f"{commit}:refs/heads/main")
    except ReproError as error:
        raise ReproError(f"LFS object {oid} was sent, but origin/main was not updated. "
                         "Include that object in a fresh quota check before retrying.") from error
    return {"commit": commit, "account_bytes_upper_bound": projected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--publish", action="store_true", help="Commit and push this archive to origin/main")
    parser.add_argument("--usage", type=Path, help="Verified whole-account usage receipt (required with --publish)")
    parser.add_argument("--accept-mismatch", action="append", default=[], metavar="FILE",
                        help="Validation only: a listed file, relative to the execution, known to differ from its "
                             "manifest; repeat for each file")
    args = parser.parse_args()
    try:
        root = Path(git("rev-parse", "--show-toplevel").decode().strip())
        run = Path(os.path.abspath(args.run))
        usage = args.usage.absolute() if args.usage else None
        require(not args.publish or usage is not None, "Provide current GitHub LFS storage evidence with --usage")
        validation = run.is_relative_to(root / "validations" / "raw-output")
        require(validation or not args.accept_mismatch, "--accept-mismatch applies only to validation executions")
        os.chdir(root)
        if validation:
            path, files, exceptions = verified_validation(root, run, args.accept_mismatch)
        else:
            path, files = verified_run(root, run)
        with TemporaryDirectory(prefix="stencil-archive-") as temp:
            temporary = Path(temp)
            archive = temporary / path.name
            compress(run, files, archive)
            oid, size = sha256(archive), archive.stat().st_size
            result = {"path": str(path), "sha256": oid, "bytes": size}
            if validation:
                result["manifest_exceptions"] = exceptions
            if args.publish:
                common_dir = Path(git("rev-parse", "--git-common-dir").decode().strip())
                with (common_dir / "stencil-archive.lock").open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    result.update(publish(path, archive, oid, size, usage, temporary / "index"))
        print(json.dumps(result, indent=2))
    except (ReproError, OSError, ValueError, KeyError, TypeError, tarfile.TarError) as error:
        parser.exit(2, f"Archive refused: {error}\n")


if __name__ == "__main__":
    main()
