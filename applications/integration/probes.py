"""Untimed evidence collected as explicitly scheduled ReproHPC rows."""

import os

from reprohpc.api import CENSORED_EXIT, INVALID_TERMINAL_EXIT, require

import collect_refinement as refinement
import common as C
import evidence as E
import kernel_profile as profiler
import rowstate as S
from subprocess import SubprocessError

from measurement import ACCURACY_COLUMNS, manifest, verify_build


def field_evidence(args, build, row, workload, directory, cpus):
    if args.fixed_steps is not None:
        require(row["application"] == "hotspot3d", "An explicit step count applies to HotSpot3D")
        workload = dict(workload, steps=args.fixed_steps)
    every, stride = E.sample_spec(workload)
    extra = ["--diagnostics", "--state-every", every, "--state-stride", stride]
    if row["application"] == "fletcher":
        extra += ["--save-q"]

    for name, binary, seed in (("reference", C.REFERENCE, "0"), ("candidate", row["precision"], row["rounding_seed"])):
        base = directory / name
        command = C.command(build, workload, binary, str(base), "stencil-" + name, 0, "validate", 0,
                            host_memory=args.host_memory, extra=[*extra, "--rounding-seed", seed])
        execution = C.run_process(command, base, 1800, C.run_env(), cpus)
        C.write_json(base / "execution.json", execution)
        if execution["exit_code"] != 0:
            status, reason = S.normalize_status(None, execution["exit_code"], execution["timed_out"], execution.get("launch_error", ""))
            return {"status": status, "reason": f"{name}: {reason}"}, {}

    fields = E.fields_for(row["application"])
    metrics = {field: C.compare_states(build, directory / "reference" / E.state_name(field),
                                      directory / "candidate" / E.state_name(field),
                                      directory / f"accuracy_{field}.json") for field in fields}
    status, samples = E.error_evolution(build, row["application"], directory / "reference", directory / "candidate")
    for sample in samples:
        C.append_csv_row(directory / "evolution.csv", {**row, **sample})
    values = {prefix + key: metrics.get(field, {}).get(key, "") for prefix, field in
              (("acc_", fields[0]), ("acc_q_", "q")) for key in ACCURACY_COLUMNS}
    values["acc_criterion_pass"] = all(S.acceptance(row["application"], metrics[field]) for field in fields)
    if any(m.get("error") for m in metrics.values()) or status != "ok":
        return {"status": "compare_missing", "reason": status}, values
    return {"status": "ok", "evolution_rows": len(samples)}, values


def collect(args, build, execution, row, workload, output, controls):
    app = row["application"]
    binary = C.executable(build, app, row["precision"])
    reference = C.executable(build, app, C.REFERENCE) if args.operation != "profile" else None
    tree, built, checksums = verify_build(build, execution, binary, reference)
    root = output / "stencil"
    directory = root / "runs" / args.operation
    directory.mkdir(parents=True)
    session = os.environ["REPROHPC_SESSION_ID"]
    values = {}
    if args.operation == "fields":
        receipt, values = field_evidence(args, build, row, workload, directory, controls.affinity)
    elif args.operation == "refinement":
        require(row["strategy_id"] == C.REFERENCE and row["precision"] == C.REFERENCE,
                "Refinement requires an FP64 treatment")
        require(not args.horizontal_refinement or app == "hotspot3d", "Horizontal refinement applies to HotSpot3D")
        if args.horizontal_refinement:
            workload = refinement.hotspot_pilot(directory / "inputs", 1)
        try:
            result = refinement.collect_workload(build, workload, directory, 0, args.horizontal_refinement,
                                                 cpus=controls.affinity, host_memory=args.host_memory)
            C.write_json(directory / "refinement.json", {"schema": refinement.SCHEMA, "workloads": [result], "failures": []})
            receipt = {"status": "ok"}
        except (OSError, ValueError) as error:
            receipt = {"status": "failed", "reason": str(error)}
    else:
        try:
            receipt = profiler.collect(build, workload, row, directory, count=args.profile_launch_count,
                                       host_memory=args.host_memory, cpus=controls.affinity)
        except (OSError, ValueError, SubprocessError) as error:
            receipt = {"status": "profile_failed", "reason": str(error)}
    receipt.update(timing_comparable=False, phase=args.operation)
    C.write_json(directory / "receipt.json", receipt)
    C.append_csv_row(root / "runs.csv", {**row, **values, "session": session, "attempt": 1, "status": receipt["status"],
                                       "run_dir": directory.relative_to(root).as_posix(), "valid": False,
                                       "invalid_reasons": "evidence_only", "measurement_use": args.measurement_use,
                                       "phase": args.operation, "failure_detail": receipt.get("reason", "")})
    C.write_json(root / "campaign.json", {"schema": "stencil-native-trial/1", "design_row": row, "git": tree,
                                          "build_git": built, "binary_sha256": checksums, "session": session,
                                          "design_sha256": execution["design_sha256"], "measurement_use": args.measurement_use})
    manifest(root)
    if receipt["status"] == "timeout":
        return CENSORED_EXIT
    if receipt["status"] in ("failed", "compare_missing", "profile_failed", "no_launches_profiled"):
        return INVALID_TERMINAL_EXIT
    return 0
