"""Measure one treatment under a ReproHPC worker and certify its native artifacts."""

import json
import os
from pathlib import Path

from reprohpc.api import require

import common as C
import evidence as E
import rowstate as S


FINAL_STATE = "final_state.bin"

# Colunas de runs.csv extraídas de result.json: (seção, chave).
RESULT_COLUMNS = [
    ("config", "nx"), ("config", "ny"), ("config", "nz"), ("config", "steps"), ("config", "cells"),
    ("config", "cell_updates"), ("config", "input"), ("config", "precision_storage"),
    ("config", "precision_compute"), ("config", "precision_accumulation"), ("config", "precision_tile"),
    ("config", "precision_model"), ("config", "storage_scaled"), ("config", "fp64_kind"), ("config", "rounding"),
    ("config", "update_form"),
    ("config", "host_memory"), ("config", "dt_scale"), ("config", "absorb"), ("config", "sx"), ("config", "sy"),
    ("config", "sz"), ("config", "updated_points_per_step"), ("config", "snapshot_copies"), ("config", "warmup_ms"),
    ("timing", "time_total_s"), ("timing", "alloc_s"), ("timing", "h2d_s"), ("timing", "kernel_region_s"),
    ("timing", "kernel_region_host_s"), ("timing", "kernel_sum_s"), ("timing", "d2h_s"), ("timing", "free_s"),
    ("timing", "context_init_s"), ("timing", "warmup_s"), ("timing", "warmup_load_s"),
    ("timing", "warmup_load_launches"), ("timing", "input_prep_s"), ("timing", "model_build_s"),
    ("timing", "propagate_host_sum_s"), ("timing", "h2d_bytes"), ("timing", "d2h_bytes"),
    ("timing", "snapshot_count"), ("timing", "snapshot_d2h_s"), ("timing", "snapshot_d2h_bytes"),
    ("timing", "repetitions"), ("timing", "kernel_time_per_sim_s"), ("timing", "kernel_time_per_sim_min_s"),
    ("timing", "kernel_time_per_sim_max_s"), ("output", "final_checksum"),
    ("timing", "kernel_region_total_s"), ("timing", "region_wall_s"), ("timing", "repetitions_capped"),
    ("timing", "repetition_restore_s"), ("timing", "time_total_excluded_s"), ("config", "min_region_s"),
    ("output", "post_sample_every"), ("output", "post_final_checksum"),
    ("nvml", "power_instant_mean_mw"), ("nvml", "energy_region_marks_cost_s"),
    ("nvml", "energy_region_mj"), ("nvml", "energy_region_s"), ("nvml", "power_instant_max_mw"),
    ("nvml_device", "enforced_power_limit_mw"), ("nvml_device", "persistence_mode"),
    ("memory", "app_device_bytes"), ("memory", "storage_bytes_per_cell"), ("memory", "min_bytes_per_update"),
    ("memory", "host_buffer_bytes"), ("memory", "host_model_bytes"), ("memory", "host_pinned_bytes"),
    ("memory", "host_rss_peak_bytes"), ("memory", "cuda_free_before_alloc_bytes"),
    ("memory", "cuda_free_after_alloc_bytes"), ("memory", "cuda_total_bytes"),
    ("nvml", "available"), ("nvml", "n_samples_in_region"), ("nvml", "mem_used_first_sample_bytes"),
    ("nvml", "mem_used_peak_bytes"), ("nvml", "proc_mem_peak_bytes"), ("nvml", "compute_procs_max_in_region"),
    ("nvml", "util_gpu_mean_pct"), ("nvml", "util_gpu_max_pct"), ("nvml", "temp_min_c"), ("nvml", "temp_max_c"),
    ("nvml", "sm_clock_min_mhz"), ("nvml", "sm_clock_max_mhz"), ("nvml", "power_max_mw"), ("nvml", "power_mean_mw"),
    ("nvml", "energy_integrated_region_mj"), ("nvml", "energy_counter_window_mj"), ("nvml", "energy_window_s"), ("nvml", "util_mem_mean_pct"),
    ("nvml", "util_mem_max_pct"), ("nvml", "temp_mean_c"), ("nvml", "mem_clock_min_mhz"), ("nvml", "mem_clock_max_mhz"),
    ("host_usage", "user_s"), ("host_usage", "sys_s"), ("host_usage", "minor_faults"), ("host_usage", "major_faults"),
    ("host_usage", "voluntary_ctx_switches"), ("host_usage", "involuntary_ctx_switches"),
    ("nvml", "clock_event_reasons_union"), ("nvml", "sample_cost_mean_s"),
    ("device", "name"), ("device", "uuid"), ("device", "compute_capability"), ("device", "cuda_driver_version"),
    ("device", "cuda_runtime_version"), ("device", "multiprocessor_count"), ("device", "memory_bus_width_bits"),
    ("device", "l2_cache_bytes"), ("nvml_device", "max_sm_clock_mhz"), ("nvml_device", "max_mem_clock_mhz"), ("build", "git_commit"), ("build", "git_dirty"), ("build", "fmad"),
    ("build", "cuda_compiler"), ("build", "kernel_num_regs"), ("build", "kernel_local_bytes"),
    ("output", "dtype"), ("output", "min"), ("output", "max"), ("output", "mean"), ("output", "nonfinite_count"),
    ("output", "saturated_count"),
]
SECTION_PREFIX = {"config": "", "timing": "", "memory": "mem_", "nvml": "nvml_", "host_usage": "host_", "device": "gpu_",
                  "nvml_device": "gpu_nvml_", "build": "build_", "output": "output_"}
# Colunas com o nome do contrato de dados da análise (docs/09, seção 11), sem o prefixo da seção.
RENAMED_COLUMNS = {("output", "final_checksum"): "final_checksum", ("nvml", "energy_region_mj"): "energy_region_mj",
                   ("nvml", "energy_region_s"): "energy_region_s", ("nvml", "power_instant_max_mw"): "power_instant_max_mw"}
ACCURACY_COLUMNS = ["relative_l2_error", "max_abs_error", "rmse", "mean_abs_error", "reference_max_abs",
                    "max_abs_error_rel_reference_max", "max_abs_error_rel_running_plane_max",
                    "max_abs_error_rel_running_plane_max_interior", "ulp_max", "ulp_mean",
                    "ulp_p50", "ulp_p95", "ulp_p99", "ulp_percentiles_exact", "ulp_zero_count", "bitwise_equal",
                    "nonfinite_candidate", "nonfinite_reference", "n_compared", "error",
                    "n_compared_interior", "reference_l2_norm_interior", "diff_l2_norm_interior",
                    "relative_l2_error_interior", "rmse_interior", "mean_signed_error", "mean_signed_error_interior",
                    "candidate_l2_norm", "amplitude_ratio", "correlation", "amplitude_ratio_interior",
                    "correlation_interior"]


def flatten_result(res):
    return {RENAMED_COLUMNS.get((s, k), SECTION_PREFIX[s] + k): (res.get(s) or {}).get(k, "") for s, k in RESULT_COLUMNS}


def keep_or_drop_state(run_dir, keep_max_bytes, name=FINAL_STATE):
    """Registra o hash do estado final e o remove se exceder o limite (economia de disco)."""
    path = os.path.join(run_dir, name)
    if not os.path.exists(path):
        return "", False
    digest = C.sha256(path)
    with open(path + ".sha256", "w") as f:
        f.write(f"{digest}  {name}\n")
    if os.path.getsize(path) > keep_max_bytes:
        os.remove(path)
        return digest, False
    return digest, True


def verify_build(build, execution, binary, reference):
    """Use the tested binary identity and the revision installed by the worker."""
    tree, built = C.git_state(), C.build_git_info(build)
    require(tree["dirty"] is False and built and not built["dirty"] and tree["commit"] == built["commit"],
            "Source is dirty or the CUDA build belongs to another revision")
    files = [Path(binary)]
    if reference:
        files += [Path(reference), build / "stencil_compare"]
    checksums = {}
    for path in files:
        name = path.relative_to(build).as_posix()
        require(path.is_file() and os.access(path, os.X_OK), f"Missing build executable: {name}")
        digest = C.sha256(path)
        require(execution["binaries_sha256"].get(name) == digest, f"Prepared executable changed: {name}")
        checksums[name] = digest
    return tree, built, checksums


def manifest(directory):
    with (directory / "MANIFEST.sha256").open("x", encoding="utf-8") as stream:
        for path in sorted(directory.rglob("*")):
            if path.is_file() and not path.is_symlink() and path.name != "MANIFEST.sha256":
                stream.write(f"{C.sha256(path)}  {path.relative_to(directory).as_posix()}\n")


class Measurement:
    """Native evidence for one frozen treatment. The enclosing worker owns the session."""

    def __init__(self, build, execution, row, workload, output, args, control_path, observed, prior):
        self.build, self.execution = build, execution
        self.row, self.workload, self.args = row, workload, args
        self.directory = output / "stencil"
        self.control_path = control_path
        self.cpus = observed.affinity
        clock = observed.requested("gpu_clock_mhz")
        self.clock = clock if clock and (args.require_memory_clock or (clock.required and clock.tolerance == 0)) else None
        self.memory_clock = observed.requested("gpu_memory_mhz") if args.require_memory_clock else None
        # Orçamento de potência (DEC-081, proposta): o ReproHPC anterior a d878050 não o oferece.
        self.budget = getattr(observed, "power_budget", None) if self.clock else None
        self.env = C.run_env()
        self.image = os.environ.get("REPROHPC_IMAGE_ID")
        self.session = os.environ["REPROHPC_SESSION_ID"]
        self.prior = list(prior)
        self.timeout = 1800
        self.region = args.region_seconds if args.region_seconds is not None else (0.05 if args.protocol == "smoke" else 2)
        self.reference = None
        self.reference_sha = {}
        self.uuid = None
        self.binary = C.executable(build, row["application"], row["precision"])

    def picture_options(self, flag):
        every, stride = E.sample_spec(self.workload)
        return [flag, every, "--state-stride", stride, *(["--save-q"] if self.row["application"] == "fletcher" else [])]

    def record_environment(self, when):
        directory = self.directory / "environment" / when
        C.collect_environment(directory, self.build)
        C.write_json(directory / "controls.json", C.load_json(self.control_path))

    def prepare(self):
        accuracy = S.truth(self.row["accuracy"])
        reference_exe = C.executable(self.build, self.row["application"], C.REFERENCE) if accuracy else None
        tree, built, binaries = verify_build(self.build, self.execution, self.binary, reference_exe)
        self.directory.mkdir()
        self.uuid = C.device_uuid("0")
        self.record_environment("start")
        return {"schema": "stencil-native-trial/1", "campaign_id": "stencil", "design_row": self.row,
                "design_sha256": self.execution["design_sha256"], "git": tree, "build_git": built,
                "binary_sha256": binaries, "cpu_affinity": self.cpus, "device_uuid": self.uuid,
                "session": self.session, "image_id": self.image, "measurement_use": self.args.measurement_use,
                "start_utc": C.utcnow()}

    def make_reference(self):
        base = self.directory / "reference"
        command = C.command(self.build, self.workload, C.REFERENCE, str(base), "stencil-reference", 0,
                            "validate", 0, 0, self.args.host_memory, self.picture_options("--state-every"))
        before = C.compute_apps(self.uuid)
        record = C.run_process(command, base, self.timeout, self.env, self.cpus)
        record.update(timing_comparable=False, concurrent_apps_before=before,
                      concurrent_apps_after=C.compute_apps(self.uuid))
        C.write_json(base / "execution.json", record)
        status = "ok" if record["exit_code"] == 0 else "resource_unavailable" if record["exit_code"] == 5 else "failed"
        if status == "ok":
            self.reference = base
            for field in E.fields_for(self.row["application"]):
                path = base / E.state_name(field)
                self.reference_sha[field] = C.sha256(path)
            if self.args.retain_fields:
                E.hash_samples(base)
        C.write_json(base / "receipt.json", {"status": status, "hashes": self.reference_sha})

    def compare(self, directory):
        metrics = {}
        for field in E.fields_for(self.row["application"]):
            name = E.state_name(field)
            if self.reference is not None and (directory / name).is_file():
                metrics[field] = C.compare_states(self.build, self.reference / name, directory / name,
                                                  directory / f"accuracy_{field}.json")
        return metrics

    def attempt(self, attempt, previous):
        row = dict(self.row)
        identity = f"stencil-{int(row['run_order']):04d}-a{attempt}"
        directory = self.directory / "runs" / identity
        extra = ["--rounding-seed", row["rounding_seed"], "--min-region-s", self.region]
        if S.truth(row.get("cuda_graph", 0)):
            extra.append("--cuda-graph")  # constante do experimento (dispatch --cuda-graph)
        if self.args.max_repetitions is not None:
            extra += ["--max-repetitions", self.args.max_repetitions]
        accuracy = S.truth(row["accuracy"])
        extra += self.picture_options("--post-sample-every") if accuracy else ["--no-save-final"]
        command = C.command(self.build, self.workload, row["precision"], str(directory), identity, 0,
                            nvml_ms=self.args.nvml_interval_ms, warmup_ms=self.args.warmup_ms,
                            host_memory=self.args.host_memory, extra=extra)
        before = C.compute_apps(self.uuid)
        start_temp = C.gpu_temperature(self.uuid)
        load = C.load_average_1m()
        rec = C.run_process(command, directory, self.timeout, self.env, self.cpus)
        after = C.compute_apps(self.uuid)
        data = directory / "result.json"
        res = C.load_json(data) if data.is_file() else {}
        status, detail = S.normalize_status(res.get("status", "no_result"), rec["exit_code"], rec["timed_out"],
                                            rec.get("launch_error", ""))
        status = S.finalize_status(status, previous)
        nv = dict(res.get("nvml") or {})
        nv["enforced_power_limit_mw"] = (res.get("nvml_device") or {}).get("enforced_power_limit_mw")
        nprocs = nv.get("compute_procs_max_in_region")
        contaminated = bool(before) or bool(after) or (isinstance(nprocs, int) and nprocs > 1)
        timing = res.get("timing") or {}
        limit_w = (self.budget or {}).get("power_limit_w")
        valid, reasons = S.validity(status, contaminated, before is None or after is None, nv,
                                    self.clock.value if self.clock else None,
                                    timing.get("kernel_region_total_s"), self.region,
                                    expect_power_limit_mw=round(limit_w * 1000) if limit_w is not None else None,
                                    expect_mem_clock=self.memory_clock.value if self.memory_clock else None,
                                    sm_clock_tolerance=self.clock.tolerance if self.clock else 0,
                                    mem_clock_tolerance=self.memory_clock.tolerance if self.memory_clock else 0,
                                    power_budget=self.budget is not None)
        clock_ok = "" if self.clock is None else (
            S.within_budget(nv, self.clock.value, self.clock.tolerance) if self.budget is not None
            else S.clock_matches(nv, "sm", self.clock.value, self.clock.tolerance))
        fields = E.fields_for(row["application"])
        comparisons = self.compare(directory) if status == "ok" else {}
        digest, kept = keep_or_drop_state(directory, 0)
        keep_or_drop_state(directory, 0, "final_state_q.bin")
        row.update(attempt=attempt, run_id=identity, campaign_id="stencil", hostname=C.node_name(),
                   session=self.session, status=status, failure_detail=detail, valid="" if valid is None else valid,
                   invalid_reasons=";".join(reasons), contaminated=contaminated, exit_code=rec["exit_code"],
                   timed_out=rec["timed_out"], start_utc=rec["start_utc"], end_utc=rec["end_utc"],
                   runner_wall_s=rec["runner_wall_s"], host_load_1m_before=load,
                   concurrent_apps_before="" if before is None else len(before),
                   concurrent_apps_after="" if after is None else len(after),
                   concurrent_app_names=";".join(sorted({os.path.basename(a["name"]) for a in (before or []) + (after or [])})),
                   start_temp_c="" if start_temp is None else start_temp, cpu_affinity=",".join(map(str, self.cpus or [])),
                   run_dir=directory.relative_to(self.directory).as_posix(), final_state_sha256=digest,
                   final_state_kept=kept, sm_clock_as_expected=clock_ok,
                   reference_sha256=self.reference_sha.get(fields[0], ""), reference_q_sha256=self.reference_sha.get("q", ""),
                   measurement_use=self.args.measurement_use, phase="performance",
                   binary_sha256=self.execution["binaries_sha256"][Path(self.binary).relative_to(self.build).as_posix()],
                   numerical_contract=json.dumps(res.get("config", {}).get("numerical_contract", {}), sort_keys=True),
                   per_problem_setup_s=sum(float(timing.get(key) or 0) for key in ("model_build_s", "input_prep_s")),
                   acc_checksum_match=(res.get("output") or {}).get("post_checksum_equal", ""))
        if self.budget is not None:
            row.update(gpu_clock_regime="power_budget", gpu_power_limit_w=limit_w)
        row.update(flatten_result(res))
        for prefix, field in (("acc_", fields[0]), ("acc_q_", "q")):
            row.update({prefix + key: comparisons.get(field, {}).get(key, "") for key in ACCURACY_COLUMNS})
        row["acc_criterion_metric"] = S.ACCEPTANCE[row["application"]][0]
        row["acc_criterion_pass"] = (all(S.acceptance(row["application"], comparisons[field]) for field in fields)
                                     if all(field in comparisons for field in fields) else "")
        row.update(evolution_status="", evolution_rows="")
        if accuracy and status == "ok":
            outcome, samples = (E.error_evolution(self.build, row["application"], self.reference, directory)
                                if self.reference is not None else ("reference_missing", []))
            ident = {k: row[k] for k in ("run_order", "replicate", "application", "precision", "strategy_id",
                                         "implementation_id", "workload_id", "rounding_seed")}
            for sample in samples:
                C.append_csv_row(directory / "evolution.csv", {**ident, **sample})
            (E.hash_samples if self.args.retain_fields else E.drop_samples)(directory)
            row.update(evolution_status=outcome, evolution_rows=len(samples))
        C.write_json(directory / "execution-context.json", {"design_row": self.row, "binary_sha256": row["binary_sha256"]})
        return row

    def run(self):
        metadata = self.prepare()
        if S.truth(self.row["accuracy"]):
            self.make_reference()
        rows = []
        for attempt in range(1, self.args.max_attempts + 1):
            row = self.attempt(attempt, self.prior + rows)
            retry = row["status"] == "ok" and not S.attempt_valid(row) and attempt < self.args.max_attempts
            row["retry_reason"] = row["invalid_reasons"] if retry else ""
            C.append_csv_row(self.directory / "runs.csv", row)
            rows.append(row)
            if not retry:
                break
        if self.reference is not None:
            if not self.args.retain_fields:
                E.drop_samples(self.reference)
            for field in self.reference_sha:
                E.drop_full_state(self.reference / E.state_name(field), 0)
        self.record_environment("end")
        C.write_json(self.directory / "campaign.json", {**metadata, "end_utc": C.utcnow(), "attempts": len(rows)})
        manifest(self.directory)
        return rows
