"""Prepare and collect a stencil campaign as a ReproHPC workload."""

import argparse
import csv
import gzip
import os
from pathlib import Path
import shutil
import subprocess
import sys

from reprohpc.config import relative_file, require
from reprohpc.io import ReproError, read_json, sha256, write_json

SMOKE_DESIGN = "experiments/design/precision_factorial_smoke.csv"
BUILD_RECORD = "stencil-build.json"


def environment() -> dict[str, str]:
    env = dict(os.environ)
    runtime = Path("/run/user") / str(os.getuid())
    if runtime.is_dir() and os.access(runtime, os.W_OK):
        env.setdefault("XDG_RUNTIME_DIR", str(runtime))
        env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={runtime}/bus")
    return env


def podman(image: str, source: Path, outputs: Path, image_id: str) -> list[str]:
    runtime = Path(os.environ["REPROHPC_PACKAGE_PATH"]).resolve()
    require(runtime.exists(), "ReproHPC package is missing from the host")
    return [
        "podman", "run", "--rm", "--device", "nvidia.com/gpu=all", "--hostname", os.uname().nodename,
        "--label", f"reprohpc.run={os.environ['REPROHPC_RUN_ID']}",
        "-v", f"{source}:/work", "-v", f"{outputs}:/measurements",
        "-v", f"{runtime}:/opt/reprohpc:ro", "-w", "/work",
        "-e", "PYTHONPATH=/opt/reprohpc", "-e", f"STENCIL_IMAGE_ID={image_id}",
        "-e", f"SLURM_JOB_ID={os.environ.get('SLURM_JOB_ID', '')}",
        "-e", f"REPROHPC_TRIAL_ID={os.environ.get('REPROHPC_TRIAL_ID', '')}",
        image,
    ]


def checked(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(args, check=True, env=environment(), text=True, **kwargs)


def copy_source(source: Path, destination: Path, revision: str, bundle: Path | None) -> None:
    require(len(revision) == 40 and all(c in "0123456789abcdef" for c in revision), "Pass a full Git commit ID")
    checked(["git", "clone", "--quiet", "--no-checkout", "--no-hardlinks", str(source), str(destination)])
    if bundle:
        checked(["git", "-C", str(destination), "fetch", "--quiet", str(bundle), "HEAD"])
    checked(["git", "-C", str(destination), "checkout", "--quiet", "--detach", revision])


def image_identity(image: str, archive: Path | None, checksum: str | None) -> str:
    present = subprocess.run(["podman", "image", "exists", image], env=environment()).returncode == 0
    if not present:
        require(archive and archive.is_file() and checksum, "Stage a checked container image archive before using this node")
        require(sha256(archive) == checksum, "Container archive checksum mismatch")
        with gzip.open(archive, "rb") if archive.suffix == ".gz" else archive.open("rb") as stream:
            _load_image(stream)
    fields = checked(["podman", "image", "inspect", "--format", "{{.Architecture}}|{{.Id}}", image],
                     capture_output=True).stdout.strip().split("|")
    machine = {"x86_64": "amd64", "aarch64": "arm64"}.get(os.uname().machine)
    require(len(fields) == 2 and fields[0] == machine and fields[1], "Container image architecture or ID differs")
    return fields[1]


def _load_image(stream) -> None:
    with subprocess.Popen(["podman", "load"], env=environment(), stdin=subprocess.PIPE) as proc:
        try:
            shutil.copyfileobj(stream, proc.stdin, length=4 << 20)
        finally:
            proc.stdin.close()
        require(proc.wait() == 0, "Podman could not load the requested image")


def prepare(args) -> None:
    workspace = Path(os.environ["REPROHPC_WORKSPACE"])
    output = Path(os.environ["REPROHPC_OUTPUT_DIR"])
    source = workspace / "source"
    copy_source(args.source, source, args.revision, args.bundle)
    identity = image_identity(args.image, args.archive, args.archive_sha256)
    container = podman(args.image, source, output, identity)
    design = relative_file(args.design)
    smoke = design == SMOKE_DESIGN
    build_args = ["environment/build.sh"]
    if smoke:
        build_args += ["stencil_compare", "fletcher_fp32", "fletcher_fp64", "hotspot3d"]
    build_output = checked(container + build_args, stdout=subprocess.PIPE).stdout
    (output / "build.log").write_text(build_output)
    build = build_output.splitlines()[-1]
    require(build.startswith("/work/"), "Build did not return a container path")
    checked(container + ["python3", "tests/numerical/test_stencil_compare.py", "--build-dir", build])
    nvcc = checked(container + ["nvcc", "--version"], capture_output=True).stdout
    require("release 12.9," in nvcc, "This stencil protocol requires CUDA 12.9")
    record = {"revision": args.revision, "image_id": identity, "image": args.image, "build": build, "nvcc": nvcc,
              "design": design, "design_sha256": sha256(source / design),
              "design_metadata_sha256": sha256((source / design).with_suffix(".meta.json")),
              "smoke_only": smoke}
    write_json(workspace / BUILD_RECORD, record)
    write_json(output / BUILD_RECORD, record)


def native_selection(application: str | None, precision: str | None) -> list[str]:
    require(bool(application) == bool(precision), "Select both application and precision, or run the whole design")
    if not application:
        return []
    return ["--select", f"application={application}", "--select", f"precision={precision}", "--select", "replicate=1"]


def measure(args) -> None:
    workspace = Path(os.environ["REPROHPC_WORKSPACE"])
    output = Path(os.environ["REPROHPC_OUTPUT_DIR"])
    build = read_json(workspace / BUILD_RECORD)
    source = workspace / "source"
    platform = read_json(source / relative_file(args.platform))
    platform.update(cpu_affinity=None, concurrency_policy="record", require_clean_git=True,
                    keep_state_max_bytes=0, warmup_runs=0)
    platform["controls"] = {"policy": "record"}
    write_json(output / "platform.json", platform)
    container = podman(build["image_id"], source, output, build["image_id"])
    # The existing runner owns FP64 references, CUDA timings and the stencil CSV schema.
    command = ["python3", "experiments/runner/run_experiment.py", "--design", build["design"],
               "--build-dir", build["build"], "--platform", "/measurements/platform.json",
               "--output-root", "/measurements", "--campaign-id", "stencil"]
    command += native_selection(args.application, args.precision)
    checked(container + command)
    with (output / "stencil" / "runs.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    recorded = [row for row in rows if row["status"] == "ok" and row["valid"].lower() == "true"]
    if args.application and args.precision:
        require(len(recorded) == 1 and len(rows) == 1, "Expected one valid stencil row")
    else:
        metadata = read_json((source / build["design"]).with_suffix(".meta.json"))
        require(len({row["run_order"] for row in rows}) == metadata["n_runs"], "Incomplete native stencil design")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    steps = parser.add_subparsers(dest="action", required=True)
    setup = steps.add_parser("prepare")
    setup.add_argument("--source", type=Path, required=True)
    setup.add_argument("--revision", required=True)
    setup.add_argument("--image", required=True)
    setup.add_argument("--design", default=SMOKE_DESIGN)
    setup.add_argument("--archive", type=Path)
    setup.add_argument("--archive-sha256")
    setup.add_argument("--bundle", type=Path)
    experiment = steps.add_parser("measure")
    experiment.add_argument("--platform", default="experiments/platforms/default.json")
    experiment.add_argument("application", nargs="?", choices=("fletcher", "hotspot3d"))
    experiment.add_argument("precision", nargs="?", choices=("fp32", "fp64"))
    args = parser.parse_args()
    try:
        (prepare if args.action == "prepare" else measure)(args)
        return 0
    except (ReproError, OSError, KeyError, ValueError, subprocess.CalledProcessError) as error:
        print(f"stencil workload: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
