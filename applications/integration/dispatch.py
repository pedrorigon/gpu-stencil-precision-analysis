"""ReproHPC application adapter for the two stencil solvers."""

import argparse
import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys

from reprohpc.api import (CENSORED_EXIT, INVALID_TERMINAL_EXIT, ReproError, read_control_record,
                          read_json, require, sha256, write_json)

import common as C
import rowstate as S
import strategy_registry as registry
from measurement import Measurement


BUILD_RECORD = "stencil-build.json"
NATIVE_INT_MAX = 2**31 - 1
FROZEN_COLUMNS = {"run_order", "trial_id", "replicate", "repeat", "seed", "application", "workload_id",
                  "strategy_id", "implementation_id", "cuda_graph", "block_shape"}


def plan_treatments(source: Path, planned: list[dict], args=None) -> list[dict]:
    """Native rows of the plan. Two experiment constants (Etapa 3, docs/14) come from the adapter arguments: CUDA
    Graphs on every row (--cuda-graph) and accuracy measured outside the timed rows (--accuracy-policy none)."""
    require(bool(planned), "The ReproHPC plan contains no treatments")
    graph = int(bool(getattr(args, "cuda_graph", False)))
    timed_only = getattr(args, "accuracy_policy", "first-block-and-sr") == "none"
    require(not set(planned[0]) - FROZEN_COLUMNS, "Unsupported stencil factors in the plan")
    catalogue = source / "applications/integration/strategy-catalog.json"
    workloads = C.load_workloads(C.workload_catalogs(source))
    rows = []
    for index, item in enumerate(planned, 1):
        app, workload_id = item["application"], item["workload_id"]
        require(workloads.get(workload_id, {}).get("application") == app, f"Workload {workload_id} does not belong to {app}")
        strategy, binary = registry.resolve(app, item["strategy_id"], item.get("implementation_id"), catalogue)
        replicate, seed = int(item["replicate"]), int(item["seed"])
        require(index == int(item["run_order"]) and replicate >= 1 and 0 <= seed < 2**64, "Invalid treatment order, replicate or seed")
        require(item.get("cuda_graph", "0") in ("0", "False"),
                "CUDA Graphs are an experiment constant (--cuda-graph), not a design factor")
        stochastic = strategy["numerical"]["rounding"] == "SR"
        shape = {"block_shape": item["block_shape"]} if item.get("block_shape") else {}
        if shape:  # DEC-083: a forma planejada precisa estar na grade da aplicação
            try:
                C.shaped_workload(workloads[workload_id], dict(item, strategy_id=strategy["id"]))
            except ValueError as error:
                raise ReproError(f"Block shape: {error}") from error
        rows.append({"run_order": index, "trial_id": item["trial_id"], "seed": item["seed"], "application": app,
                     "strategy_id": strategy["id"], "strategy_label": strategy["label"],
                     "implementation_id": binary["id"], "kernel_version": binary["kernel_version"],
                     "precision": binary["id"], "workload_id": workload_id, "replicate": replicate,
                     "rounding_seed": item["seed"], "stochastic": str(stochastic).upper(),
                     "accuracy": 0 if timed_only else int(replicate == 1 or stochastic), "cuda_graph": graph, **shape})
    return rows


def materialize_design(source: Path, layout: Path, plan: Path, args) -> list[dict]:
    layout.mkdir()
    rows = plan_treatments(source, C.read_csv(plan), args)
    catalogue = source / "applications/integration/strategy-catalog.json"
    design = layout / "design.csv"
    with design.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    write_json(design.with_suffix(".meta.json"),
               {"schema": "stencil-native-design/1", "reprohpc_plan_sha256": sha256(plan),
                "output_sha256": sha256(design), "strategy_catalog_sha256": sha256(catalogue),
                "measurement_use": args.measurement_use, "n_runs": len(rows),
                "cuda_graph": bool(getattr(args, "cuda_graph", False)),
                "accuracy_policy": getattr(args, "accuracy_policy", "first-block-and-sr")})
    return rows


def prepare(args) -> None:
    workspace = Path(os.environ["REPROHPC_WORKSPACE"])
    output = Path(os.environ["REPROHPC_OUTPUT_DIR"])
    source, layout = Path(os.environ["REPROHPC_SOURCE_DIR"]), workspace / "stencil-layout"
    design_rows = materialize_design(source, layout, Path(os.environ["REPROHPC_PLAN_CSV"]), args)
    light = args.protocol == "smoke" and {row["precision"] for row in design_rows} <= {"fp32", "fp64"}
    hotspot_only = {row["application"] for row in design_rows} == {"hotspot3d"}
    hotspot_probe = hotspot_only and (args.operation == "profile" or
                                     (args.operation == "fields" and args.increment_diagnostics))
    ctest_filter = None
    build_args = [str(source / "applications/build.sh")]
    if hotspot_probe:
        build_args += ["stencil_compare", "hotspot3d", "hotspot3d_nofma"]
        stage_test = "test_kernel_profile_parse" if args.operation == "profile" else "test_hotspot3d_increment"
        ctest_filter = f"^(test_hotspot3d_(analytic|cpu_bitwise|modes)|test_stencil_compare|{stage_test})$"
    elif light:
        build_args += ["stencil_compare", "fletcher", "fletcher_fp64", "hotspot3d"]
    build_output = subprocess.check_output(build_args, text=True)
    (output / "build.log").write_text(build_output)
    build = build_output.splitlines()[-1]
    build_dir = Path(build).resolve()
    require(build_dir.is_relative_to(source), "Build path is outside the staged stencil source")
    if light and not hotspot_probe:
        subprocess.run(["python3", str(source / "tests/numerical/test_stencil_compare.py"), "--build-dir", build], check=True)
    else:
        test_args = ["ctest", "--test-dir", build, "--output-on-failure"]
        if ctest_filter:
            test_args += ["--no-tests=error", "-R", ctest_filter]
        subprocess.run(test_args, check=True)
    binaries = sorted(build_dir.glob("fletcher*/fletcher_CUDA")) + [build_dir / "hotspot3d", build_dir / "stencil_compare"]
    checksums = {str(path.relative_to(build_dir)): sha256(path) for path in binaries}
    digest_file = "tested-binaries.sha256"
    (build_dir / digest_file).write_text("".join(f"{value}  {name}\n" for name, value in checksums.items()))
    nvcc = subprocess.check_output(["nvcc", "--version"], text=True)
    require("release 12.9," in nvcc, "This stencil protocol requires CUDA 12.9")
    state = {"build": str(build_dir.relative_to(source)), "nvcc": nvcc,
             "design_sha256": sha256(layout / "design.csv"), "binaries_sha256": checksums,
             "tested_binaries": str((build_dir / digest_file).relative_to(source)), "cuda_tests": not light or hotspot_probe}
    if ctest_filter:
        state["ctest_filter"] = ctest_filter
    write_json(workspace / BUILD_RECORD, state)
    write_json(output / BUILD_RECORD, state)
    for name in ("design.csv", "design.meta.json"):
        shutil.copyfile(layout / name, output / name)


def prior_attempts(row):
    """Use the worker's prior evidence without copying it into the current result."""
    history = os.environ.get("REPROHPC_TRIAL_HISTORY")
    if not history:
        return []
    path = Path(history)
    index = read_json(path)
    require(index.get("schema") == "reprohpc.trial-history/1", "Unsupported ReproHPC trial history")
    rows = []
    for attempt in index["attempts"]:
        runs = path.parent / attempt["directory"] / "stencil/runs.csv"
        if attempt["status"] == "ok" or not runs.is_file():
            continue
        rows.extend({**r, "session": str(attempt["session"])} for r in C.read_csv(runs)
                    if r["trial_id"] == row["trial_id"])
    return rows


def typed_outcome(rows, prior):
    final = rows[-1]
    if S.attempt_valid(final) or final["status"] in S.OUTCOMES:
        return 0
    if final["status"] == "censored":
        return CENSORED_EXIT
    if S.row_done(prior + rows):
        return INVALID_TERMINAL_EXIT
    raise ReproError(f"Row {final['run_order']} ended with {final['status']}, valid={final['valid']}; retry in a later session")


def execute(args, phase):
    source = Path(os.environ["REPROHPC_SOURCE_DIR"])
    workspace = Path(os.environ["REPROHPC_WORKSPACE"])
    output = Path(os.environ["REPROHPC_OUTPUT_DIR"])
    design = workspace / "stencil-layout/design.csv"
    execution = read_json(workspace / BUILD_RECORD)
    require(execution["design_sha256"] == sha256(design), "Prepared stencil design changed")
    build = source / execution["build"]
    first, last = (int(os.environ[f"REPROHPC_{key}_ROW"]) for key in ("FIRST", "LAST"))
    entries = C.read_csv(os.environ["REPROHPC_ROWS_CSV"])
    require(first == last and len(entries) == 1 and int(entries[0]["run_order"]) == first,
            "The stencil adapter measures one dispatched row at a time")
    row = C.read_csv(design)[first - 1]
    require(row["trial_id"] == entries[0]["trial_id"] and int(row["run_order"]) == first,
            "Dispatched row differs from the prepared design")
    if phase in ("clock-scout", "clock-verify"):
        subprocess.run([sys.executable, str(source / "applications/integration/probe_load.py"), "--design", str(design),
                        "--row", str(first), "--build-dir", str(build), "--host-memory", args.host_memory,
                        "--block-policy", args.block_policy,
                        "--seconds", os.environ["REPROHPC_CALIBRATION_SECONDS"],
                        "--soak", os.environ["REPROHPC_CALIBRATION_SOAK_S"], "--output", str(output / "probe")],
                       check=True)
        return 0
    require(phase == "run", f"Unsupported executor phase: {phase}")
    control_path = Path(os.environ["REPROHPC_CONTROL_RECORD"])
    controls = read_control_record(control_path)
    workload = C.load_workloads(C.workload_catalogs(source))[row["workload_id"]]
    if args.operation == "measurement":
        if args.require_memory_clock:
            require(controls.requested("gpu_clock_mhz") is not None and controls.requested("gpu_memory_mhz") is not None,
                    "The experiment requires a paired GPU memory clock; see the calibration receipt")
        try:
            workload, block = C.shaped_workload(workload, row, args.block_policy,
                                                C.gpu_name(C.device_uuid("0")) if args.block_policy == "tuned" else None)
        except (KeyError, ValueError) as error:
            raise ReproError(f"Block shape: {error}") from error
        row = dict(row, **block)
        prior = prior_attempts(row)
        rows = Measurement(build, execution, row, workload, output, args, control_path, controls, prior).run()
        return typed_outcome(rows, prior)
    from probes import collect

    return collect(args, build, execution, row, workload, output, controls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", choices=("smoke", "full"), required=True)
    parser.add_argument("--measurement-use", choices=("automation_validation_only", "exploratory"))
    parser.add_argument("--operation", choices=("measurement", "fields", "refinement", "profile"), default="measurement")
    parser.add_argument("--region-seconds", type=float)
    parser.add_argument("--max-repetitions", type=int)
    parser.add_argument("--warmup-ms", type=float, default=500)
    parser.add_argument("--nvml-interval-ms", type=int, default=20)
    parser.add_argument("--host-memory", choices=("pinned", "pageable"), default="pinned")
    parser.add_argument("--max-attempts", type=int, default=1)
    parser.add_argument("--retain-fields", action="store_true")
    # Operação fields: "hash" publica só o SHA-256 dos estados finais completos, depois das métricas (V20, DEC-093).
    parser.add_argument("--fields-final-states", choices=("keep", "hash"), default="keep")
    # Operação fields: "hash" publica só o SHA-256 das amostras espaçadas, depois da evolução calculada no nó (V20).
    parser.add_argument("--fields-samples", choices=("keep", "hash"), default="keep")
    parser.add_argument("--fixed-steps", type=int)
    parser.add_argument("--horizontal-refinement", action="store_true")
    parser.add_argument("--temporal-levels", type=int, choices=(3, 4), default=3)
    parser.add_argument("--increment-diagnostics", action="store_true")
    parser.add_argument("--profile-launch-count", type=int, default=3)
    parser.add_argument("--profile-cache", choices=("cold", "warm"), default="cold")
    parser.add_argument("--require-memory-clock", action="store_true")
    parser.add_argument("--block-policy", choices=C.BLOCK_POLICIES, default="original")
    # Etapa 3 (docs/14): CUDA Graph como constante do experimento e acurácia fora das linhas de tempo.
    parser.add_argument("--cuda-graph", action="store_true")
    parser.add_argument("--accuracy-policy", choices=("first-block-and-sr", "none"), default="first-block-and-sr")
    args = parser.parse_args()
    args.measurement_use = args.measurement_use or (
        "automation_validation_only" if args.protocol == "smoke" else "scientific_measurement")
    try:
        require(args.warmup_ms >= 0 and args.nvml_interval_ms > 0 and
                (args.region_seconds is None or args.region_seconds > 0), "Invalid sampling or warmup duration")
        require(args.max_attempts > 0 and args.profile_launch_count > 0, "Expected positive attempt and profile limits")
        require(args.max_repetitions is None or 0 < args.max_repetitions <= NATIVE_INT_MAX,
                "The repetition cap must fit a positive native integer")
        require(args.fixed_steps is None or args.fixed_steps > 0 and args.operation == "fields",
                "Fixed steps belong to an untimed fields experiment")
        require(not args.horizontal_refinement or args.operation == "refinement",
                "Horizontal refinement requires an FP64 refinement experiment")
        require(args.temporal_levels == 3 or args.operation == "refinement" and not args.horizontal_refinement,
                "A fourth temporal level belongs to a refinement experiment without the horizontal pilot (DEC-082)")
        require(not args.increment_diagnostics or args.operation == "fields",
                "Increment diagnostics require an untimed fields experiment")
        require(args.fields_final_states == "keep" and args.fields_samples == "keep" or args.operation == "fields",
                "The final state and sample policies belong to an untimed fields experiment")
        require(not args.require_memory_clock or args.operation == "measurement",
                "The paired memory clock rule applies to timed measurements")
        require(args.block_policy == "original" or args.operation == "measurement",
                "Tuned block shapes apply to timed measurements (DEC-083)")
        require(not args.cuda_graph or args.operation == "measurement" and args.accuracy_policy == "none",
                "CUDA Graph rows only measure time; collect accuracy in a separate fields experiment")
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
