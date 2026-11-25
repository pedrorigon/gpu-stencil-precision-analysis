"""Translate ReproHPC treatment rows into the stencil measurement protocol."""

import argparse
import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys

from reprohpc.api import (CENSORED_EXIT, INVALID_TERMINAL_EXIT, ReproError, read_control_record, read_json, require,
                          sha256, write_json)


BUILD_RECORD = "stencil-build.json"
NATIVE_INT_MAX = 2**31 - 1
PLAN_COLUMNS = {"run_order", "trial_id", "replicate", "repeat", "seed", "application", "workload_id", "cuda_graph"}


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def materialize_design(source: Path, layout: Path, plan: Path, args) -> list[dict]:
    """Translate the framework's frozen treatment order to the native measurement schema."""
    layout.mkdir()
    planned = read_csv(plan)
    require(bool(planned), "The ReproHPC plan contains no treatments")
    catalog_root = source / "catalogs"
    registry = catalog_root / "strategies.json"
    canonical = "strategy_id" in planned[0]
    require(canonical != ("precision" in planned[0]), "Select one of the precision and strategy_id factors")
    known = PLAN_COLUMNS | ({"strategy_id", "implementation_id"} if canonical else {"precision"})
    unsupported = set(planned[0]) - known
    require(not unsupported, f"Unsupported stencil factors: {', '.join(sorted(unsupported))}")
    catalog = catalog_root / ("strategy-catalog.json" if canonical else "strategies.json")
    strategies = {app: {item["id"]: item for item in items if item["active"]}
                  for app, items in read_json(catalog)["applications"].items()}
    workloads = {row["workload_id"]: row["application"]
                 for path in sorted((source / "applications").glob("*/workloads/*.csv"))
                 for row in read_csv(path)}
    rows = []
    for index, planned_row in enumerate(planned, 1):
        app, workload_id = planned_row["application"], planned_row["workload_id"]
        require(workloads.get(workload_id) == app, f"Workload {workload_id} does not belong to {app}")
        choice = planned_row["strategy_id" if canonical else "precision"]
        strategy = strategies.get(app, {}).get(choice)
        require(strategy is not None, f"Invalid active strategy {app}/{choice}")
        replicate = int(planned_row["replicate"])
        require(index == int(planned_row["run_order"]) and replicate >= 1, "Invalid ReproHPC order or replicate")
        require(planned_row.get("cuda_graph", "0") in ("0", "False"), "The stencil protocol fixes CUDA Graphs off")
        stochastic = strategy["numerical"]["rounding"] == "SR" if canonical else strategy["stochastic"]
        precision = choice
        features = {}
        if canonical:
            precision = planned_row.get("implementation_id") or strategy["default_implementation"]
            implementation = next((item for item in strategy["implementations"] if item["id"] == precision), None)
            require(implementation is not None, f"Implementation {precision} does not belong to {app}/{choice}")
            features = {"strategy_id": choice, "implementation_id": precision, "kernel_version": implementation["kernel_version"],
                        "strategy_label": strategy["label"]}
        rows.append({"run_order": index, "seed": planned_row["seed"], "application": app, "precision": precision,
                     "workload_id": workload_id, "cuda_graph": 0, "replicate": replicate, "rounding_seed": planned_row["seed"],
                     "stochastic": str(stochastic).upper(), "accuracy": int(replicate == 1 or stochastic),
                     "expected_fit": "TRUE", "design_row": index, **features})
    design = layout / "design.csv"
    with design.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    reps = len({row["replicate"] for row in rows})
    validation = args.protocol in ("acceptance", "validation")
    measurement_use = args.measurement_use or {
        "smoke": "automation_validation_only", "validation": "strategy_validation",
        "acceptance": "strategy_validation", "full": "scientific_measurement",
    }.get(args.protocol, "exploratory")
    metadata = {"schema": "unified_stencil_experiment/2", "generator": "ReproHPC flag-driven plan",
                "reprohpc_plan_sha256": sha256(plan), "output_sha256": sha256(design), "registry_sha256": sha256(registry),
                "set": args.protocol, "experiment": f"stencil-{args.protocol}", "replicates": reps,
                "n_runs": len(rows), "constants": {"cuda_graph": False},
                "measurement_use": measurement_use,
                "min_region_s": args.region_seconds if args.region_seconds is not None else (0.05 if args.protocol == "smoke" else 2),
                "smoke_warmup_ms": args.warmup_ms,
                "accuracy_evolution": {"fraction": 0.04 if validation else 0.1},
                "phases": ["references", "randomized_performance"]}
    if args.max_repetitions is not None:
        metadata["max_repetitions"] = args.max_repetitions
    if args.sentinel_workload:
        require(any(row["workload_id"] == args.sentinel_workload for row in rows), "Sentinel workload is outside the plan")
        metadata["sentinel"] = {"workload_id": args.sentinel_workload, "precision": args.sentinel_precision}
    if validation:
        metadata["field_samples"] = {"retain": "first_replicate"}
    if canonical:
        metadata["strategy_catalog_sha256"] = sha256(catalog)
    write_json(design.with_suffix(".meta.json"), metadata)
    return rows


def prepare(args) -> None:
    workspace = Path(os.environ["REPROHPC_WORKSPACE"])
    output = Path(os.environ["REPROHPC_OUTPUT_DIR"])
    source, layout = Path(os.environ["REPROHPC_SOURCE_DIR"]), workspace / "stencil-layout"
    design_rows = materialize_design(source, layout, Path(os.environ["REPROHPC_PLAN_CSV"]), args)
    light = args.protocol == "smoke" and {row["precision"] for row in design_rows} <= {"fp32", "fp64"}
    build_args = [str(source / "toolchain/build.sh")]
    if light:
        build_args += ["stencil_compare", "fletcher", "fletcher_fp64", "hotspot3d"]
    build_output = subprocess.check_output(build_args, text=True)
    (output / "build.log").write_text(build_output)
    build = build_output.splitlines()[-1]
    build_dir = Path(build).resolve()
    require(build_dir.is_relative_to(source), "Build path is outside the staged stencil source")
    if light:
        subprocess.run(["python3", str(source / "tests/numerical/test_stencil_compare.py"), "--build-dir", build], check=True)
    else:
        subprocess.run(["ctest", "--test-dir", build, "--output-on-failure"], check=True)
    binaries = sorted(build_dir.glob("fletcher*/fletcher_CUDA")) + [build_dir / "hotspot3d", build_dir / "stencil_compare"]
    checksums = {str(path.relative_to(build_dir)): sha256(path) for path in binaries}
    digest_file = "tested-binaries.sha256"
    (build_dir / digest_file).write_text("".join(f"{value}  {name}\n" for name, value in checksums.items()))
    nvcc = subprocess.check_output(["nvcc", "--version"], text=True)
    require("release 12.9," in nvcc, "This stencil protocol requires CUDA 12.9")
    state = {"build": str(build_dir.relative_to(source)), "nvcc": nvcc,
             "design_sha256": sha256(layout / "design.csv"), "binaries_sha256": checksums,
             "tested_binaries": str((build_dir / digest_file).relative_to(source)) if not light else None}
    write_json(workspace / BUILD_RECORD, state)
    write_json(output / BUILD_RECORD, state)
    for name in ("design.csv", "design.meta.json"):
        shutil.copyfile(layout / name, output / name)


def prior_attempts(output: Path, first: int, last: int) -> Path | None:
    """The native attempts of these rows in earlier sessions, from the history ReproHPC copied into this trial.

    An earlier settled attempt only reruns when its atomic block was revoked; it is evidence, not a failure to count."""
    history = os.environ.get("REPROHPC_TRIAL_HISTORY")
    if not history:
        return None
    index = read_json(Path(history))
    require(index.get("schema") == "reprohpc.trial-history/1", "Unsupported ReproHPC trial history")
    rows = []
    for attempt in index["attempts"]:
        runs = Path(history).parent / attempt["directory"] / "stencil" / "runs.csv"
        if attempt["status"] == "ok" or not runs.is_file():
            continue
        rows += [{**row, "session": f"reprohpc-{attempt['session']}"} for row in read_csv(runs)
                 if first <= int(row["run_order"]) <= last]
    if not rows:
        return None
    path = output / "prior-attempts.csv"
    columns = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


def rowstate(source: Path):
    """The DEC-041 rules from the checked-out revision, the same module the native runner applies."""
    sys.path.insert(0, str(source / "applications/shared/stencil"))
    import rowstate as module

    return module


def typed_outcome(args, rows: list[dict], prior: Path | None, row: int, source: Path) -> int:
    """DEC-041 through the framework: results and final failures settle the row; a new failure stops the session."""
    S = rowstate(source)
    attempts = [item for item in rows if int(item["run_order"]) == row]
    require(bool(attempts), f"The native runner recorded no attempt for row {row}")
    final = attempts[-1]
    if final["valid"].lower() == "true" or final["status"] in args.terminal_status:
        return 0
    if final["status"] in S.FINAL_FAILURES:
        return CENSORED_EXIT if final["status"] == "censored" else INVALID_TERMINAL_EXIT
    earlier = [item for item in read_csv(prior) if int(item["run_order"]) == row] if prior else []
    if S.row_done(earlier + attempts, True, args.max_attempts):
        # Invalid measurements in the sessions DEC-041 allows: the row ends without a valid sample.
        return INVALID_TERMINAL_EXIT
    raise ReproError(f"Row {row} ended with {final['status']}, valid={final['valid']}; the next session repeats it")


def execute(args, phase: str) -> int:
    workspace = Path(os.environ["REPROHPC_WORKSPACE"])
    output = Path(os.environ["REPROHPC_OUTPUT_DIR"])
    source, layout = Path(os.environ["REPROHPC_SOURCE_DIR"]), workspace / "stencil-layout"
    build = read_json(workspace / BUILD_RECORD)
    controls = Path(os.environ["REPROHPC_CONTROL_RECORD"])
    observed = read_control_record(controls)
    clock = observed.requested("gpu_clock_mhz")
    first = int(os.environ["REPROHPC_FIRST_ROW"])
    last = int(os.environ["REPROHPC_LAST_ROW"])
    entries = read_csv(Path(os.environ["REPROHPC_ROWS_CSV"]))
    require([int(row["run_order"]) for row in entries] == list(range(first, last + 1)), "Invalid executor row slice")
    build_dir = str(source / build["build"])
    if phase in ("clock-scout", "clock-verify"):
        require(first == last, "Clock calibration probes one treatment at a time")
        seconds = os.environ["REPROHPC_CALIBRATION_SECONDS"]
        soak = os.environ["REPROHPC_CALIBRATION_SOAK_S"]
        subprocess.run(["python3", str(source / "applications/shared/stencil/probe_load.py"), "--design", str(layout / "design.csv"),
                        "--row", str(first), "--build-dir", build_dir, "--host-memory", args.host_memory,
                        "--seconds", seconds, "--soak", soak, "--output", str(output / "probe")], check=True)
        return 0
    require(phase == "run", f"Unsupported executor phase: {phase}")
    platform = {"device": 0, "nvml_interval_ms": args.nvml_interval_ms, "warmup_runs": 0, "warmup_ms": args.warmup_ms,
                "host_memory": args.host_memory, "cpu_affinity": observed.affinity,
                "require_clean_git": True, "concurrency_policy": "record", "max_attempts": args.max_attempts,
                "controls": {"policy": "record", "reprohpc_record": str(controls)}}
    if clock and clock.required and clock.tolerance == 0:
        platform["controls"]["expect_sm_clock_mhz"] = clock.value
    write_json(output / "platform.json", platform)
    command = ["python3", str(source / "applications/shared/stencil/run_experiment.py"), "--design", str(layout / "design.csv"),
               "--build-dir", build_dir, "--platform", str(output / "platform.json"), "--output-root", str(output),
               "--campaign-id", "stencil", "--select", f"run_order={first}..{last}"]
    prior = prior_attempts(output, first, last) if args.typed_outcomes else None
    if prior:
        command += ["--retry-failed", "--prior-attempts", str(prior)]
    env = {**os.environ, "STENCIL_IMAGE_ID": os.environ.get("REPROHPC_IMAGE_ID", "")}
    if build["tested_binaries"]:
        env["STENCIL_TESTED_BINARIES"] = str(source / build["tested_binaries"])
    subprocess.run(command, env=env, check=True)
    rows = read_csv(output / "stencil" / "runs.csv")
    require(all(first <= int(row["run_order"]) <= last for row in rows), "Stencil results include an undispatched row")
    if args.typed_outcomes:
        require(first == last, "Typed stencil outcomes require a single dispatched row")
        return typed_outcome(args, rows, prior, first, source)
    terminal = {int(row["run_order"]) for row in rows if row["valid"].lower() == "true" or row["status"] in args.terminal_status}
    require(terminal == set(range(first, last + 1)),
            "Stencil results do not cover every dispatched row with a declared terminal outcome")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", choices=("custom", "smoke", "full", "validation", "acceptance"), default="custom")
    parser.add_argument("--measurement-use", choices=("automation_validation_only", "exploratory"),
                        help="Mark a validation or sizing pilot that uses the full workload protocol")
    parser.add_argument("--region-seconds", type=float)
    parser.add_argument("--max-repetitions", type=int)
    parser.add_argument("--warmup-ms", type=float, default=500)
    parser.add_argument("--nvml-interval-ms", type=int, default=20)
    parser.add_argument("--host-memory", choices=("pinned", "pageable"), default="pinned")
    parser.add_argument("--terminal-status", action="append", default=[], choices=("domain_unsupported", "resource_unavailable", "censored"))
    parser.add_argument("--typed-outcomes", action="store_true",
                        help="Apply DEC-041 with the framework's typed exits and the row's earlier attempts")
    parser.add_argument("--max-attempts", type=int, default=1,
                        help="Native repetitions of an invalid measurement within the session (DEC-041 uses 3)")
    parser.add_argument("--sentinel-workload")
    parser.add_argument("--sentinel-precision", default="fp32")
    args = parser.parse_args()
    try:
        require(args.warmup_ms >= 0 and args.nvml_interval_ms > 0 and (args.region_seconds is None or args.region_seconds > 0),
                "Invalid native sampling or warmup duration")
        require(args.max_repetitions is None or 0 < args.max_repetitions <= NATIVE_INT_MAX,
                "The repetition cap must fit a positive native integer")
        phase = os.environ["REPROHPC_PHASE"]
        if phase == "prepare":
            prepare(args)
            return 0
        return execute(args, phase)
    except (ReproError, OSError, KeyError, IndexError, ValueError, subprocess.CalledProcessError) as error:
        print(f"stencil workload: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
