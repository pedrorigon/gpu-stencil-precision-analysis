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


INCREMENT_VARIANTS = {"fp16d", "fp16dsr", "bf16d", "bf16dsr"}


def field_evidence(args, build, row, workload, directory, cpus):
    if args.fixed_steps is not None:
        require(row["application"] == "hotspot3d", "An explicit step count applies to HotSpot3D")
        workload = dict(workload, steps=args.fixed_steps)
    every, stride = E.sample_spec(workload)
    extra = []
    if args.increment_diagnostics:
        every = C.workload_steps(workload)
    else:
        extra.append("--diagnostics")
    extra += ["--state-every", every, "--state-stride", stride]
    if row["application"] == "fletcher":
        extra += ["--save-q"]

    for name, binary, seed in (("reference", C.REFERENCE, "0"), ("candidate", row["precision"], row["rounding_seed"])):
        base = directory / name
        collect_increment = args.increment_diagnostics and name == "candidate" and binary in INCREMENT_VARIANTS
        sample_flags = ["--increment-diagnostics"] if collect_increment else []
        command = C.command(build, workload, binary, str(base), "stencil-" + name, 0, "validate", 0,
                            host_memory=args.host_memory, extra=[*extra, *sample_flags, "--rounding-seed", seed])
        execution = C.run_process(command, base, 1800, C.run_env(), cpus)
        C.write_json(base / "execution.json", execution)
        if execution["exit_code"] != 0:
            status, reason = S.normalize_status(None, execution["exit_code"], execution["timed_out"], execution.get("launch_error", ""))
            return {"status": status, "reason": f"{name}: {reason}"}, {}
        if collect_increment and not (base / "increment_samples.csv").is_file():
            return {"status": "compare_missing", "reason": "increment_samples_missing"}, {}

    fields = E.fields_for(row["application"])
    metrics = {field: C.compare_states(build, directory / "reference" / E.state_name(field),
                                      directory / "candidate" / E.state_name(field),
                                      directory / f"accuracy_{field}.json") for field in fields}
    status, samples = E.error_evolution(build, row["application"], directory / "reference", directory / "candidate")
    for sample in samples:
        C.append_csv_row(directory / "evolution.csv", {**row, **sample})
    values = {prefix + key: metrics.get(field, {}).get(key, "") for prefix, field in
              (("acc_", fields[0]), ("acc_q_", "q")) for key in ACCURACY_COLUMNS}
    for field in fields:
        key = "reference_q_sha256" if field == "q" else "reference_sha256"
        path = directory / "reference" / E.state_name(field)
        if path.is_file():
            values[key] = C.sha256(path)
    values["acc_criterion_pass"] = all(S.acceptance(row["application"], metrics[field]) for field in fields)
    if getattr(args, "fields_final_states", "keep") == "hash":
        # Depois das métricas e da evolução, os estados finais completos da referência e do candidato ficam só com o
        # SHA-256 (arquivo .sha256 ao lado).
        for name in ("reference", "candidate"):
            for field in fields:
                E.drop_full_state(directory / name / E.state_name(field), 0)
    if getattr(args, "fields_samples", "keep") == "hash":
        # A evolução já está em evolution.csv: as amostras espaçadas ficam só com o SHA-256 de cada arquivo.
        for name in ("reference", "candidate"):
            E.drop_samples(directory / name)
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
        horizontal_pilot = row["workload_id"] == refinement.HOTSPOT_PILOT
        require(args.horizontal_refinement == horizontal_pilot,
                "The horizontal refinement flag and workload must select the same HotSpot3D pilot")
        if args.horizontal_refinement:
            generated = refinement.hotspot_pilot(directory / "inputs", 1)
            require(all(int(workload[key]) == generated[key] for key in ("nx", "ny", "nz", "steps")),
                    "The generated horizontal pilot differs from the catalogue")
            workload = generated
        try:
            result = refinement.collect_workload(build, workload, directory, 0, args.horizontal_refinement,
                                                 levels=args.temporal_levels, cpus=controls.affinity,
                                                 host_memory=args.host_memory)
            C.write_json(directory / "refinement.json", {"schema": refinement.SCHEMA, "workloads": [result], "failures": []})
            receipt = {"status": "ok"}
        except (OSError, ValueError) as error:
            receipt = {"status": "failed", "reason": str(error)}
    else:
        try:
            receipt = profiler.collect(build, workload, row, directory, count=args.profile_launch_count, cache=args.profile_cache,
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
    if receipt["status"] in ("failed", "compare_missing", "profile_failed", "no_launches_profiled",
                             "ncu_unavailable", "counter_permission_denied"):
        return INVALID_TERMINAL_EXIT
    return 0
