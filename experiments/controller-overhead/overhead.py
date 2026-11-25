#!/usr/bin/env python3
"""Direct execution versus ReproHPC: workloads, design, the direct arm and the ReproHPC arms in one allocation.

The protocol is the proposal in docs/reprohpc-scientific-audit.md (Direct execution and ReproHPC overhead). Each block
compares the direct arm D with one ReproHPC arm in ABBA or BAAB order of four sessions; both arms of a block run every
class and duration once, in the same seeded order, with the same binaries, CPUs and thread count.
"""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
CLASSES = {"gpu-long": ("gpu", "long"), "gpu-launch": ("gpu", "launch"), "h2d": ("gpu", "h2d"),
           "cpu": ("cpu_loop",), "triad": ("triad",), "files": ("small_files",)}
GPU_CLASSES = ("gpu-long", "gpu-launch", "h2d")
DURATIONS_S = (0.5, 5.0, 60.0)
# Framework sampling and checkpoint interval of each ReproHPC arm; R0 disables both.
ARMS = {"R0": {"monitor_interval_s": 0.0, "commit_every_s": None},
        "R1": {"monitor_interval_s": 0.5, "commit_every_s": 900},
        "R2": {"monitor_interval_s": 0.1, "commit_every_s": 30}}
PUBLICATION = {"write_mib_s": 4, "verify_mib_s": 4, "hash_mib_s": 20, "metadata_s": 0.05, "close_s": 20, "guard_s": 15,
               "default_trial_s": 120, "default_trial_mib": 1, "default_trial_files": 20, "max_publish_s": 300,
               "max_unpublished_s": 1800}
RESULT_FIELDS = ("allocation", "node", "block", "position", "arm", "row", "class", "duration_s", "units", "elapsed_s",
                 "device_s", "outer_s", "start_utc", "after_checkpoint", "status")


def command(binaries: Path, name: str, units: int, result: Path, scratch: Path) -> list[str]:
    binary, *mode = CLASSES[name]
    extra = [str(scratch)] if name == "files" else list(mode)
    return [str(binaries / binary), str(units), str(result), *extra]


class Launcher:
    """Runs a workload natively or, like ReproHPC's per-trial containers, in a fresh container of the same image."""

    def __init__(self, image: str | None = None, gpu: str | None = None):
        self.image, self.gpu = image, gpu

    def __call__(self, argv: list[str], cpus: list[int], threads: int, mounts: list[Path]) -> tuple[dict, float]:
        placed = ["taskset", "-c", ",".join(map(str, cpus)), *argv]
        environment = {"OMP_NUM_THREADS": str(threads), "OMP_PROC_BIND": "true"}
        if self.image:
            placed = ["podman", "run", "--rm", "--pull=never", "--hostname", os.uname().nodename,
                      *(item for path in mounts for item in ("-v", f"{path}:{path}")),
                      *(("--device", f"nvidia.com/gpu={self.gpu}") if self.gpu else ()),
                      *(item for key, value in environment.items() for item in ("--env", f"{key}={value}")),
                      self.image, *placed]
        start = time.monotonic()
        subprocess.run(placed, check=True, env={**os.environ, **environment})
        return json.loads(Path(argv[2]).read_text()), time.monotonic() - start


def build(binaries: Path, image: str | None) -> None:
    source = HERE / "workloads"
    binaries.mkdir(parents=True, exist_ok=True)
    if image:
        subprocess.run(["podman", "run", "--rm", "--pull=never", "-v", f"{source}:{source}:ro",
                        "-v", f"{binaries}:{binaries}", image, "bash", str(source / "build.sh"), str(binaries)], check=True)
    else:
        subprocess.run([str(source / "build.sh"), str(binaries)], check=True)


def calibrate(binaries: Path, classes: list[str], durations: list[float], cpus: list[int], scratch: Path,
              launch: Launcher) -> dict:
    """Units of work whose measured region lasts about each target duration on this node."""
    units: dict[str, dict[str, int]] = {}
    for name in classes:
        probe = scratch / f"calibrate-{name}"
        probe.mkdir(parents=True, exist_ok=True)
        once, _ = launch(command(binaries, name, 1, probe / "result.json", probe), cpus, len(cpus), [binaries, probe])
        per_unit = max(once["elapsed_s"], 1e-6)
        units[name] = {str(duration): max(1, round(duration / per_unit)) for duration in durations}
    return units


def design(seed: int, blocks: int, classes: list[str], durations: list[float], arms: list[str]) -> list[dict]:
    """Blocks rotate the ReproHPC arms; each arm alternates ABBA and BAAB; rows are shuffled once per block."""
    generator = random.Random(seed)
    seen = {arm: 0 for arm in arms}
    plan = []
    for block in range(1, blocks + 1):
        arm = arms[(block - 1) % len(arms)]
        order = ["D", arm, arm, "D"] if seen[arm] % 2 == 0 else [arm, "D", "D", arm]
        seen[arm] += 1
        rows = [{"class": name, "duration_s": duration} for name in classes for duration in durations]
        generator.shuffle(rows)
        plan.append({"block": block, "arm": arm, "order": order,
                     "rows": [{"row": index, **row} for index, row in enumerate(rows, 1)]})
    return plan


def run_direct(session: dict, units: dict, binaries: Path, scratch: Path, cpus: list[int], launch: Launcher) -> list[dict]:
    results = []
    for row in session["rows"]:
        directory = scratch / f"row-{row['row']:03}"
        directory.mkdir(parents=True)
        count = units[row["class"]][str(row["duration_s"])]
        start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        result, outer = launch(command(binaries, row["class"], count, directory / "result.json", directory),
                               cpus, len(cpus), [binaries, directory])
        results.append({**row, "units": count, "elapsed_s": result["elapsed_s"], "device_s": result["device_s"],
                        "outer_s": outer, "start_utc": start, "after_checkpoint": False, "status": "ok"})
    return results


RARM_TEMPLATE = """#!/usr/bin/env bash
# One ReproHPC trial of the overhead study: the planned row selects the class, duration and units.
set -euo pipefail
exec python3 "$REPROHPC_WORKSPACE/overhead.py" trial
"""


def trial() -> int:
    """Inside a ReproHPC trial: run the planned row with the staged binaries and the session's CPUs."""
    workspace, output = Path(os.environ["REPROHPC_WORKSPACE"]), Path(os.environ["REPROHPC_OUTPUT_DIR"])
    rows = {str(row["row"]): row for row in json.loads((workspace / "rows.json").read_text())}
    units = json.loads((workspace / "units.json").read_text())
    row = rows[os.environ["REPROHPC_FACTOR_row"]]
    for path in workspace.iterdir():
        if path.name in ("cpu_loop", "triad", "small_files", "gpu"):
            path.chmod(0o700)
    count = units[row["class"]][str(row["duration_s"])]
    cpus = sorted(os.sched_getaffinity(0))
    os.environ.update(OMP_NUM_THREADS=str(len(cpus)), OMP_PROC_BIND="true")
    scratch = output / "scratch"
    scratch.mkdir()
    subprocess.run(command(workspace, row["class"], count, output / "result.json", scratch), check=True)
    return 0


def reprohpc_session(session: dict, arm: str, units: dict, binaries: Path, cpus: list[int], state: Path,
                     results: Path, site: str, mode: str = "allocation", image: str | None = None,
                     image_id: str | None = None, gpus: int = 0) -> list[str]:
    """The flag-driven ReproHPC command for one session: rows run in the session's order as the factor row."""
    state.mkdir(parents=True)
    (state / "rows.json").write_text(json.dumps(session["rows"]))
    (state / "units.json").write_text(json.dumps(units))
    (state / "run.sh").write_text(RARM_TEMPLATE)
    shutil.copyfile(Path(__file__), state / "overhead.py")
    settings = ARMS[arm]
    argv = [sys.executable, "-m", "reprohpc", "run", "--mode", mode, "--site", site, "--template", str(state / "run.sh"),
            "--stage", str(state / "overhead.py"), "--stage", str(state / "rows.json"), "--stage", str(state / "units.json"),
            *(item for path in sorted(binaries.iterdir()) for item in ("--stage", str(path))),
            "--factor", f"row={json.dumps([row['row'] for row in session['rows']])}", "--order", "ordered",
            "--artifact", "result.json", "--control", f"affinity={json.dumps(cpus)}", "--controls", "observe",
            "--monitor-interval-s", str(settings["monitor_interval_s"]), "--results-dir", str(results),
            "--state", str(state / "controller"), "--name", f"overhead-{arm.lower()}"]
    if settings["commit_every_s"]:
        profile = state / "publication.json"
        profile.write_text(json.dumps({**PUBLICATION, "commit_every_s": settings["commit_every_s"]}))
        argv += ["--io-profile", str(profile)]
    if image:
        argv += ["--image", image, "--image-id", image_id]
    if gpus:
        argv += ["--gpus", str(gpus)]
    return argv


def reprohpc_results(results: Path, session: dict) -> list[dict]:
    """Rows of the session's verified publication; a row that follows a checkpoint commit is marked."""
    from reprohpc.api import published_attempts, verify_session

    rows = {row["row"]: row for row in session["rows"]}
    collected = []
    for run in sorted(path for path in results.iterdir() if path.is_dir()):
        checkpoints = {len(json.loads(path.read_text())["trials"]) for path in run.rglob("checkpoint-*/report.json")}
        for publication in published_attempts(run):
            report = verify_session(publication)["report"]
            for index, trial_record in enumerate(report.get("trials", [])):
                row = rows[int(trial_record["factors"]["row"])]
                result_path = publication / "artifacts" / "trials" / trial_record["trial_id"] / "result.json"
                result = json.loads(result_path.read_text()) if result_path.is_file() else {}
                execution = trial_record.get("execution", {})
                collected.append({**row, "units": result.get("units"), "elapsed_s": result.get("elapsed_s"),
                                  "device_s": result.get("device_s"), "outer_s": execution.get("runner_wall_s"),
                                  "start_utc": execution.get("start_utc"), "after_checkpoint": index in checkpoints,
                                  "status": trial_record["status"]})
    return collected


def write_results(path: Path, rows: list[dict]) -> None:
    exists = path.is_file()
    with path.open("a", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=RESULT_FIELDS, extrasaction="ignore", lineterminator="\n")
        if not exists:
            writer.writeheader()
        writer.writerows(rows)


def binary_hashes(binaries: Path) -> dict:
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(binaries.iterdir())}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("trial")
    plan = commands.add_parser("design", help="Write the frozen block design")
    plan.add_argument("--seed", type=int, required=True)
    plan.add_argument("--blocks", type=int, required=True)
    plan.add_argument("--classes", nargs="+", default=list(CLASSES))
    plan.add_argument("--durations", nargs="+", type=float, default=list(DURATIONS_S))
    plan.add_argument("--output", type=Path, required=True)
    run = commands.add_parser("allocation", help="Run the design's blocks inside the current allocation")
    run.add_argument("--design", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--cpus", required=True, help="Comma-separated CPUs for every arm")
    run.add_argument("--first-block", type=int, default=1)
    run.add_argument("--last-block", type=int)
    run.add_argument("--site", required=True, help="ReproHPC site of the allocation, such as pcad/tupi")
    run.add_argument("--mode", default="allocation", choices=("allocation", "local"))
    run.add_argument("--image", help="Loaded container image for every arm; requires --image-id")
    run.add_argument("--image-id", help="Pinned local image ID of --image")
    args = parser.parse_args()
    if args.action == "trial":
        return trial()
    if args.action == "design":
        args.output.write_text(json.dumps({"seed": args.seed, "classes": args.classes, "durations_s": args.durations,
                                           "blocks": design(args.seed, args.blocks, args.classes, args.durations,
                                                            list(ARMS))}, indent=1) + "\n")
        return 0
    frozen = json.loads(args.design.read_text())
    cpus = [int(item) for item in args.cpus.split(",")]
    output = args.output
    if args.image and not args.image_id:
        raise SystemExit("overhead: --image requires --image-id")
    binaries = output / "bin"
    build(binaries, args.image)
    classes = frozen["classes"]
    gpu = None
    if set(classes) & set(GPU_CLASSES):
        gpu = subprocess.run(["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], check=True,
                             capture_output=True, text=True).stdout.split()[0]
    launch = Launcher(args.image, gpu if args.image else None)
    missing = sorted(name for name in classes if not (binaries / CLASSES[name][0]).is_file())
    if missing:
        raise SystemExit(f"overhead: no binary for {', '.join(missing)}; the GPU classes need nvcc")
    units = calibrate(binaries, classes, frozen["durations_s"], cpus, output / "calibration", launch)
    (output / "units.json").write_text(json.dumps(units, indent=1))
    (output / "binaries.json").write_text(json.dumps(binary_hashes(binaries), indent=1))
    allocation = os.environ.get("SLURM_JOB_ID") or os.environ.get("OAR_JOB_ID") or "local"
    node = os.uname().nodename
    for block in frozen["blocks"]:
        if block["block"] < args.first_block or (args.last_block and block["block"] > args.last_block):
            continue
        session = block
        for position, arm in enumerate(block["order"], 1):
            directory = output / f"block-{block['block']:03}" / f"{position}-{arm}"
            if arm == "D":
                rows = run_direct(session, units, binaries, directory, cpus, launch)
            else:
                subprocess.run(reprohpc_session(session, arm, units, binaries, cpus, directory, directory / "results",
                                                args.site, args.mode, args.image, args.image_id, 1 if gpu else 0),
                               check=True)
                rows = reprohpc_results(directory / "results", session)
            write_results(output / "results.csv", [{**row, "allocation": allocation, "node": node,
                                                    "block": block["block"], "position": position, "arm": arm}
                                                   for row in rows])
    return 0


if __name__ == "__main__":
    sys.exit(main())
