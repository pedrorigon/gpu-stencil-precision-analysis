#!/usr/bin/env python3
"""Plan, submit and resume stencil campaigns through the pinned ReproHPC worker."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from batch_plan import batches
import configure

ROOT = Path(__file__).resolve().parents[2]
ADAPTER = "experiments/reprohpc/stencil_workload.py"
LOCK = Path(__file__).with_name("reprohpc.lock.json")
DESIGNS = {
    "smoke": "precision_factorial_smoke",
    "acceptance": "precision_factorial_acceptance",
    "validation": "precision_factorial_validation",
    "full": "precision_factorial",
}


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, stdout=subprocess.PIPE).stdout


def show(revision, path):
    return git("show", f"{revision}:{path}")


def campaign_config(args):
    args.revision = git("rev-parse", "--verify", f"{args.revision}^{{commit}}").decode().strip()
    platform_path = f"experiments/platforms/pcad-{args.partition}-factorial.json"
    site = json.loads(show(args.revision, platform_path))["site"]
    args.image = args.image or site["container"].removeprefix("podman:")
    arch = "aarch64" if args.partition == "grace" else "x86_64"
    if not args.archive:
        archive = site["image_archive"]
        args.archive = archive[arch] if isinstance(archive, dict) else archive
    if not args.scratch:
        scratch = site["scratch"]
        args.scratch = scratch.get(args.node, scratch["default"]) if isinstance(scratch, dict) else scratch
    if args.validation_smoke:
        if args.design or args.batch_rows is not None or args.set != "smoke":
            raise ValueError("The preregistered validation smoke uses its own design")
        args.platform = args.platform or "experiments/platforms/default.json"
        return configure.render(args, adapter_source=show(args.revision, ADAPTER))
    if args.set in ("full", "validation") and not args.node:
        raise ValueError("Specify --node for a campaign whose native blocks must remain on one host")
    if args.min_scratch_gib is None:
        args.min_scratch_gib = site.get("min_free_gib")
    args.design = args.design or f"experiments/design/{DESIGNS[args.set]}.csv"
    args.platform = args.platform or platform_path
    design = show(args.revision, args.design)
    metadata = json.loads(show(args.revision, str(Path(args.design).with_suffix(".meta.json"))))
    digest = hashlib.sha256(design).hexdigest()
    if metadata.get("output_sha256") and metadata["output_sha256"] != digest:
        raise ValueError("The pinned design's checksum differs from its native metadata")
    plan = batches(design.decode(), metadata, args.batch_rows)
    return configure.render(args, adapter_source=show(args.revision, ADAPTER),
                            native_batches=plan, native_sha256=digest)


def worker_command(args):
    lock = json.loads(LOCK.read_text())
    worker = args.worker or os.environ.get("STENCIL_REPROHPC_WORKER")
    if not worker:
        raise ValueError("Set --worker or STENCIL_REPROHPC_WORKER to the pinned ReproHPC zipapp")
    path = Path(worker).expanduser().resolve()
    with path.open("rb") as stream:
        checksum = hashlib.sha256(stream.read()).hexdigest()
    if checksum != lock["worker_sha256"]:
        raise ValueError("ReproHPC worker checksum differs from experiments/reprohpc/reprohpc.lock.json")
    return [sys.executable, str(path)], lock["worker_sha256"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run", help="Submit one PCAD campaign through ReproHPC")
    configure.options(run, controller=True)
    run.set_defaults(scratch=None)
    run.add_argument("--set", choices=DESIGNS, default="smoke")
    run.add_argument("--batch-rows", type=int, help="Split each native replicate into consecutive ranges")
    run.add_argument("--validation-smoke", action="store_true", help="Use the separately preregistered migration smoke")
    run.add_argument("--scheduler-host", required=True, help="OpenSSH alias for the PCAD Slurm service")
    run.add_argument("--dry-run", action="store_true")
    run.add_argument("--write-config", type=Path)
    for operation in ("status", "resume", "reconcile", "results"):
        sub.add_parser(operation, help=f"Delegate {operation} to ReproHPC")
    for operation, command in sub.choices.items():
        command.add_argument("--worker", type=Path)
        if operation == "results":
            command.add_argument("directory", type=Path)
        else:
            command.add_argument("--state", type=Path, required=True)
    sub.choices["reconcile"].add_argument("--confirm-no-job", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "run":
            config = campaign_config(args)
            if args.write_config:
                with args.write_config.open("x") as output:
                    json.dump(config, output, indent=2)
                    output.write("\n")
            command, checksum = worker_command(args)
            with TemporaryDirectory(prefix="stencil-reprohpc-") as temp:
                config_file = Path(temp) / "experiment.json"
                config_file.write_text(json.dumps(config))
                flags = ["--dry-run"] if args.dry_run else []
                return subprocess.run([*command, "run", str(config_file), "--state", str(args.state),
                                       "--scheduler-host", args.scheduler_host, "--embed-worker",
                                       "--worker", command[1], "--worker-sha256", checksum, *flags]).returncode
        command, _ = worker_command(args)
        if args.action == "resume":
            state = json.loads((args.state / "ledger.json").read_text())
            return subprocess.run([*command, "run", str(args.state / "experiment.json"), "--resume",
                                   "--scheduler-host", state["target"]["host"], "--state", str(args.state)]).returncode
        if args.action == "results":
            return subprocess.run([*command, "results", str(args.directory)]).returncode
        flags = ["--confirm-no-job"] if args.action == "reconcile" and args.confirm_no_job else []
        return subprocess.run([*command, args.action, "--state", str(args.state), *flags]).returncode
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        print(f"stencil: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
