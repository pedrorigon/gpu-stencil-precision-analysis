"""Evidence phases belonging to one campaign; never performance observations.

One validation is cached per deterministic treatment and per SR seed otherwise.
All execution attempts, including missing profiler/hardware, have an explicit receipt.
"""
import csv
import glob
import json
import math
import os
from pathlib import Path
import shutil
import subprocess

import common as C
import kernel_profile as K
import rowstate as S
import run_campaign as R


def truth(value):
    return str(value).lower() in ("1", "true", "yes")


def append_csv(path, row):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    if exists:
        with path.open(newline="") as stream:
            columns = next(csv.reader(stream))
        if set(row) != set(columns):
            raise ValueError("CSV schema changed: " + str(path))
    else:
        columns = list(row)
    with path.open("a", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        if not exists:
            writer.writeheader()
        writer.writerow(row)
        stream.flush()
        os.fsync(stream.fileno())


def drop_full_state(path, keep_max):
    path = Path(path)
    if not path.exists():
        return ""
    digest = C.sha256(str(path))
    path.with_name(path.name + ".sha256").write_text(f"{digest}  {path.name}\n")
    if path.stat().st_size > keep_max:
        path.unlink()
    return digest


# Amostras do campo (DEC-041): diretório de cada campo; o q do Fletcher só existe com --save-q.
SAMPLE_DIRS = {"hotspot3d": (("temperature", "states"),), "fletcher": (("p", "states"), ("q", "states_q"))}
EVOLUTION_METRICS = ["n", "n_compared", "relative_l2_error", "max_abs_error", "rmse", "mean_abs_error",
                     "reference_l2_norm", "diff_l2_norm", "reference_max_abs", "max_abs_error_rel_reference_max",
                     "nonfinite_candidate", "nonfinite_reference", "bitwise_equal", "error"]


def error_evolution(build, application, reference_dir, candidate_dir, compare=None):
    """Erro de cada amostra do campo de uma execução contra a amostra da referência FP64 no mesmo passo (DEC-041).

    As amostras são os três planos completos e o volume a cada `stride` pontos, em sequência (o mesmo vetor nas duas
    execuções): as métricas valem para esse conjunto de pontos. Devolve (status, linhas); status: ok,
    reference_missing (referência sem amostras), manifest_mismatch (forma, stride, intervalo ou passos diferentes) ou
    compare_error."""
    compare = compare or C.compare_flat
    rows, status = [], "ok"
    for field, name in SAMPLE_DIRS[application]:
        cand_dir, ref_dir = Path(candidate_dir) / name, Path(reference_dir) / name
        if not (cand_dir / "manifest.json").exists():
            continue
        if not (ref_dir / "manifest.json").exists():
            return "reference_missing", rows
        cman, rman = C.load_json(str(cand_dir / "manifest.json")), C.load_json(str(ref_dir / "manifest.json"))
        if any(cman.get(k) != rman.get(k) for k in ("nx", "ny", "nz", "stride", "every")):
            return "manifest_mismatch", rows
        ref_steps = {int(s) for s in rman.get("steps") or []}
        for step in (int(s) for s in cman.get("steps") or []):
            if step not in ref_steps:
                status = "manifest_mismatch"
                continue
            name_bin = f"step_{step:08d}.bin"
            out = cand_dir / f"compare_{step:08d}.json"
            metrics = compare(build, str(ref_dir / name_bin), rman["dtype"], str(cand_dir / name_bin), cman["dtype"], str(out))
            if out.exists():
                out.unlink()
            if metrics.get("error") and status == "ok":
                status = "compare_error"
            row = {"field": field, "step": step, "time_s": float(cman.get("dt") or 0.0) * step}
            row.update({k: metrics.get(k, "") for k in EVOLUTION_METRICS})
            rows.append(row)
    return status, rows


def hash_samples(directory):
    """Grava <campo>.sha256 com o SHA-256 de cada amostra do campo de uma execução; devolve as amostras de cada pasta."""
    found = {}
    for name in ("states", "states_q"):
        d = Path(directory) / name
        if not d.is_dir() or d.is_symlink():
            continue
        files = sorted(d.glob("step_*.bin"))
        if files:
            with (Path(directory) / f"{name}.sha256").open("w") as stream:
                for f in files:
                    stream.write(f"{C.sha256(str(f))}  {name}/{f.name}\n")
        found[name] = files
    return found


def drop_samples(directory):
    """Remove as amostras do campo de uma execução depois da comparação; ficam o manifesto e o SHA-256 de cada arquivo."""
    for files in hash_samples(directory).values():
        for f in files:
            f.unlink()


def keep_samples(directory):
    """Guarda as amostras do campo de uma execução em fields/, que a cópia final leva, com os mesmos SHA-256 de
    drop_samples: os vídeos da validação das estratégias (DEC-045) são feitos depois, fora do nó."""
    hash_samples(directory)
    Evidence.relocate_samples(Path(directory))


def fields_for(application):
    return ("p", "q") if application == "fletcher" else ("temperature",)


def state_name(field):
    return "final_state_q.bin" if field == "q" else "final_state.bin"


acceptance = S.acceptance  # critério único (DEC-041): Fletcher pelo máximo acumulado por plano, como o original


def receipts(base):
    """Recibos a*/receipt.json de uma etapa, na ordem numérica das tentativas (a2 antes de a10)."""
    paths = Path(base).glob("a*/receipt.json")
    return sorted(paths, key=lambda p: int(p.parent.name[1:]) if p.parent.name[1:].isdigit() else 0)


class Evidence:
    def __init__(self, campaign):
        self.camp = campaign
        self.root = Path(campaign.dir)
        self.refs = {}
        self.ncu = None
        self.ncu_error = ""
        try:
            self.ncu = K.find_ncu(campaign.args.ncu, campaign.build)
        except SystemExit as error:
            self.ncu_error = str(error)

    def execute(self, workload, precision, directory, extra=(), timeout=None):
        directory = Path(directory)
        cmd = C.command(self.camp.build, workload, precision, str(directory),
                        self.camp.id + ":" + str(directory.relative_to(self.root)), self.camp.device,
                        "validate", 0, 0, self.camp.host_memory, extra)
        before, _ = C.wait_for_exclusive_gpu(self.camp.uuid, self.camp.plat.get("concurrency_policy", "wait"),
                                           float(self.camp.plat.get("concurrency_wait_max_s", 0)),
                                           float(self.camp.plat.get("concurrency_poll_s", 10)), R.log)
        rec = C.run_process(cmd, str(directory), timeout or self.camp.timeout, self.camp.env, self.camp.cpus)
        rec["phase"] = "validation"
        rec["timing_comparable"] = False
        rec["concurrent_apps_before"] = before
        rec["concurrent_apps_after"] = C.compute_apps(self.camp.uuid)
        C.write_json(str(directory / "execution.json"), rec)
        self.relocate_samples(directory)
        return rec

    @staticmethod
    def relocate_samples(directory):
        # The existing final-copy policy retains **/fields/***, excluding other large states.
        for name in ("states", "states_q"):
            src = directory / name
            if src.is_dir() and not src.is_symlink():
                (directory / "fields").mkdir(exist_ok=True)
                src.rename(directory / "fields" / name)
                src.symlink_to(Path("fields") / name, target_is_directory=True)

    def sample_spec(self, workload):
        """(intervalo, stride) das amostras do campo. Desenho v2 (DEC-041): a cada fração dos passos (1/10) em todas as
        cargas, nas linhas de acurácia e na referência FP64; desenho v1: quadros só nas cargas representativas."""
        stride = max(1, math.ceil(max(int(workload[k]) for k in ("nx", "ny", "nz")) / self.camp.args.evidence_grid))
        if getattr(self.camp, "v2", False):
            fraction = float((self.camp.design_meta.get("accuracy_evolution") or {}).get("fraction") or 0.1)
            return max(1, int(round(C.workload_steps(workload) * fraction))), stride
        return self.sample_options_v1(workload)[1], stride

    def sample_options(self, workload):
        every, stride = self.sample_spec(workload)
        return ["--state-every", every, "--state-stride", stride]

    def sample_options_v1(self, workload):
        if workload["application"] == "hotspot3d":
            steps = int(workload["steps"])
        else:
            steps = math.ceil(float(workload["tmax"]) / float(workload["dt"]))
        representative = workload["workload_id"] in (
            "hs3d-c248", "fl-tti-c248-a16-t0.5", "hs3d-512x512x8-s20000",
            "hs3d-unified-smoke", "fl-tti-unified-smoke")
        every = max(1, steps // (self.camp.args.evidence_frames - 1)) if representative else max(1, steps)
        stride = max(1, math.ceil(max(int(workload[k]) for k in ("nx", "ny", "nz")) / self.camp.args.evidence_grid))
        return ["--state-every", every, "--state-stride", stride]

    @staticmethod
    def next_attempt(base):
        base = Path(base)
        number = 1
        while (base / f"a{number}").exists():
            number += 1
        return base / f"a{number}"

    def reference_ready(self, workload):
        """Se a referência FP64 desta carga já existe (com os estados) ou é indisponível: nada a executar."""
        for path in receipts(self.root / "references" / workload["workload_id"]):
            receipt = C.load_json(str(path))
            if receipt["status"] == "resource_unavailable":
                return True
            if receipt["status"] == "ok" and all((self.root / receipt["run_dir"] / state_name(f)).exists()
                                                 for f in fields_for(workload["application"])):
                return True
        return False

    def reference(self, workload):
        wid = workload["workload_id"]
        if wid in self.refs:
            return self.refs[wid]
        base = self.root / "references" / wid
        fields = fields_for(workload["application"])
        previous_hashes = {}
        for path in receipts(base):
            receipt = C.load_json(str(path))
            if receipt["status"] == "resource_unavailable":
                self.refs[wid] = receipt
                return receipt
            if receipt["status"] == "ok":
                previous_hashes = receipt.get("hashes", {})
                directory = self.root / receipt["run_dir"]
                if all((directory / state_name(f)).exists() for f in fields):
                    self.refs[wid] = receipt
                    return receipt
        directory = self.next_attempt(base)
        extra = self.sample_options(workload)
        if workload["application"] == "fletcher":
            extra += ["--save-q"]
        rec = self.execute(workload, "fp64", directory, extra)
        status = "ok" if rec["exit_code"] == 0 else "resource_unavailable" if rec["exit_code"] == 5 else "failed"
        hashes = {}
        if status == "ok":
            for field in fields:
                path = directory / state_name(field)
                hashes[field] = C.sha256(str(path))
                path.with_name(path.name + ".sha256").write_text(f"{hashes[field]}  {path.name}\n")
            if previous_hashes and previous_hashes != hashes:
                raise RuntimeError("Regenerated FP64 reference changed: " + wid)
        receipt = {"status": status, "workload_id": wid, "hashes": hashes,
                   "run_dir": str(directory.relative_to(self.root))}
        C.write_json(str(directory / "receipt.json"), receipt)
        self.refs[wid] = receipt
        return receipt

    VALIDATION_FINAL = ("ok", "resource_unavailable", "domain_unsupported")
    PROFILE_FINAL = ("ok", "ncu_unavailable", "counter_permission_denied", "resource_unavailable", "domain_unsupported")
    MAX_SETUP_ATTEMPTS = 2  # of a phase before the blocks; a third automatic attempt of a failing phase is wasted time

    @staticmethod
    def final_receipt(base, statuses):
        """The first receipt of a step (a*/receipt.json under base) with a final status, or None: the step is done."""
        for path in receipts(base):
            receipt = C.load_json(str(path))
            if receipt["status"] in statuses:
                return receipt
        return None

    def validation_base(self, row):
        app, precision, wid = (row[k] for k in ("application", "precision", "workload_id"))
        seed = int(row["rounding_seed"]) if C.strategy_info(app, precision)["stochastic"] else 0
        key = f"g{row['cuda_graph']}_seed{seed}"
        return self.root / "validation" / wid / precision / key, seed, key

    def validation_needs_run(self, row):
        return self.final_receipt(self.validation_base(row)[0], self.VALIDATION_FINAL) is None

    def profile_needs_run(self, row, validation):
        """Whether profile() would start a profiler run for this row (the only case that needs job budget)."""
        if not self.ncu or validation["status"] in ("resource_unavailable", "domain_unsupported"):
            return False
        base = self.root / "profiles" / row["workload_id"] / row["precision"]
        return self.final_receipt(base, self.PROFILE_FINAL) is None

    def validate(self, row):
        app, precision, wid = (row[k] for k in ("application", "precision", "workload_id"))
        base, seed, key = self.validation_base(row)
        receipt = self.final_receipt(base, self.VALIDATION_FINAL)
        if receipt:
            return receipt
        workload = self.camp.workloads[wid]
        reference = self.reference(workload)
        directory = self.next_attempt(base)
        extra = ["--diagnostics", "--rounding-seed", row["rounding_seed"]]
        if app == "fletcher":
            extra += ["--save-q"]
        if row["cuda_graph"] != "0":
            raise ValueError("Unified experiment requires CUDA Graphs OFF")
        extra += self.sample_options(workload)
        rec = self.execute(workload, precision, directory, extra)
        status = {0: "ok", 5: "resource_unavailable", 6: "domain_unsupported"}.get(rec["exit_code"], "failed")
        metrics, hashes = {}, {}
        if status == "ok":
            for field in fields_for(app):
                candidate = directory / state_name(field)
                if reference["status"] == "ok":
                    ref = self.root / reference["run_dir"] / state_name(field)
                    metrics[field] = C.compare_states(self.camp.build, str(ref), str(candidate), str(directory / f"accuracy_{field}.json"))
                    metrics[field]["criterion_pass"] = acceptance(app, metrics[field])
                    C.write_json(str(directory / f"accuracy_{field}.json"), metrics[field])
                else:
                    metrics[field] = {"error": "FP64 reference unavailable", "criterion_pass": False}
                hashes[field] = drop_full_state(candidate, self.camp.keep_max)
        # R3 (DEC-041): uma validação que rodou, mas não pôde ser comparada (referência indisponível, erro do comparador),
        # não é final: o recibo fica com status próprio e a validação volta a ser pedida quando houver referência.
        if status == "ok" and any(e.get("error") for e in metrics.values()):
            status = "compare_missing"
        receipt = {"status": status, "application": app, "precision": precision, "workload_id": wid,
                   "cuda_graph": truth(row["cuda_graph"]), "rounding_seed": seed,
                   "run_dir": str(directory.relative_to(self.root)), "errors": metrics, "hashes": hashes,
                   "criterion_pass": bool(metrics) and all(e["criterion_pass"] for e in metrics.values()),
                   "timing_comparable": False}
        C.write_json(str(directory / "receipt.json"), receipt)
        append_csv(self.root / "validation.csv", {"application": app, "precision": precision, "workload_id": wid,
                   "cuda_graph": row["cuda_graph"], "rounding_seed": seed, "status": status,
                   "criterion_pass": receipt["criterion_pass"], "run_dir": receipt["run_dir"]})
        R.log(f"validation {wid} {precision} {key}: {status}, criterion={receipt['criterion_pass']}")
        return receipt

    def profile(self, row, validation):
        # Profiling follows the same fixed OFF launch mode; its times are not performance observations.
        app, precision, wid = (row[k] for k in ("application", "precision", "workload_id"))
        base = self.root / "profiles" / wid / precision
        receipt = self.final_receipt(base, self.PROFILE_FINAL)
        if receipt:
            return receipt
        directory = self.next_attempt(base)
        directory.mkdir(parents=True)
        receipt = {"status": "pending", "application": app, "precision": precision, "workload_id": wid,
                   "run_dir": str(directory.relative_to(self.root)), "cuda_graph": False,
                   "rounding_seed": int(row["rounding_seed"]), "timing_comparable": False, "reason": ""}
        if validation["status"] in ("resource_unavailable", "domain_unsupported"):
            receipt.update(status=validation["status"], reason="Validation reports unavailable hardware/resources/domain")
        elif not self.ncu:
            receipt.update(status="ncu_unavailable", reason=self.ncu_error)
        else:
            workload = self.camp.workloads[wid]
            steps = int(workload["steps"]) if app == "hotspot3d" else math.ceil(float(workload["tmax"]) / float(workload["dt"]))
            fused = 4 if precision in ("fp32t4", "fp32dt4") else 2 if precision in ("fp32t2", "fp32dt2") else 1
            skip = max(0, steps // fused // 2 - 1)
            extra = ["--no-save-final", "--rounding-seed", row["rounding_seed"]]
            if app == "hotspot3d":
                extra += ["--warmup-launches", "0"]
            app_cmd = C.command(self.camp.build, workload, precision, str(directory / "app"), self.camp.id + ":profile",
                                self.camp.device, "benchmark", 0, 0, self.camp.host_memory, extra)
            cmd = [self.ncu, "--target-processes", "all", "--kernel-name", "regex:" + K.KERNEL[app],
                   "--launch-skip", str(skip), "--launch-count", str(self.camp.args.profile_launch_count),
                   "--metrics", ",".join(K.METRICS), "--export", str(directory / "profile"), *app_cmd]
            rec = C.run_process(cmd, str(directory), self.camp.timeout, self.camp.env, self.camp.cpus)
            C.write_json(str(directory / "execution.json"), rec)
            text = (directory / "stdout.txt").read_text() + (directory / "stderr.txt").read_text()
            report = directory / "profile.ncu-rep"
            if "ERR_NVGPUCTRPERM" in text:
                receipt.update(status="counter_permission_denied", reason="Driver restricts GPU performance counters")
            elif rec["timed_out"]:
                receipt.update(status="timeout", reason="Profiler time limit exceeded")
            elif rec["exit_code"] != 0 or not report.exists():
                receipt.update(status="profile_failed", reason=f"ncu exit {rec['exit_code']}; see stdout/stderr")
            else:
                imported = subprocess.run([self.ncu, "--import", str(report), "--csv", "--page", "raw", "--print-units", "base"],
                                          capture_output=True, text=True, env=self.camp.env)
                (directory / "ncu_raw.csv").write_text(imported.stdout)
                (directory / "ncu_import.stderr").write_text(imported.stderr)
                launches, units = K.parse_raw_csv(imported.stdout)
                receipt.update(status="ok" if imported.returncode == 0 and launches else "no_launches_profiled",
                               launches=len(launches), units=units, report_sha256=C.sha256(str(report)))
        C.write_json(str(directory / "receipt.json"), receipt)
        append_csv(self.root / "profiles.csv", {k: receipt[k] for k in
                   ("application", "precision", "workload_id", "status", "run_dir", "reason")})
        return receipt

    def temporal_limits(self):
        """One deterministic refinement check per selected workload, within the same parent campaign."""
        for wid in sorted({r["workload_id"] for r in self.camp.rows}):
            base = self.root / "validation" / "temporal_limits" / wid
            if not self.setup_step_pending(base, "temporal_limits " + wid):
                continue
            # error_limits.py roda a referência com dt, dt/2 e dt/4: 1 + 2 + 4 vezes a duração dela.
            if self.stopped() or self.camp.should_stop(self.camp.reference_budget(wid, 7)):
                return
            directory = self.next_attempt(base)
            args = ["--build-dir", self.camp.build, "--workload-id", wid, "--device", self.camp.device,
                    "--output-root", str(directory.parent), "--campaign-id", directory.name]
            for catalog in self.camp.catalogs:
                args += ["--workloads", catalog]
            cmd = [os.sys.executable, str(Path(C.ROOT) / "applications/shared/stencil/error_limits.py"), *args]
            # The helper owns its output directory and refuses overwrite; keep command logs beside it.
            logdir = directory.with_name(directory.name + "_launcher")
            rec = C.run_process(cmd, str(logdir), self.camp.args.stage_timeout_s, self.camp.env, self.camp.cpus)
            directory.mkdir(parents=True, exist_ok=True)
            C.write_json(str(logdir / "execution.json"), rec)
            C.write_json(str(directory / "receipt.json"), {"status": "ok" if rec["exit_code"] == 0 else "failed",
                         "timing_comparable": False, "workload_id": wid, "launcher": str(logdir.relative_to(self.root))})

    def fixed_steps(self):
        """Control the size/step confounding in HotSpot as an internal evidence phase."""
        if self.camp.design_meta.get("set") == "smoke":
            return
        import accuracy_evolution as A
        selected = {r["precision"] for r in self.camp.rows if r["application"] == "hotspot3d"}
        for wid in ("hs3d-c120", "hs3d-c248", "hs3d-c504", "hs3d-512x512x8-s20000"):
            if wid not in {r["workload_id"] for r in self.camp.rows}:
                continue
            base = self.root / "validation" / "full_temperature_evolution" / wid
            if not self.setup_step_pending(base, "fixed_steps " + wid):
                continue
            if self.stopped() or self.camp.should_stop(self.camp.timeout):
                return
            directory = self.next_attempt(base)
            args = ["--build-dir", self.camp.build, "--workload-id", wid, "--precisions", ",".join(sorted(selected)),
                    "--checkpoint-every", "1000" if "512x512" in wid else "200", "--keep-final",
                    "--output-root", str(directory.parent), "--campaign-id", directory.name,
                    "--device", self.camp.device, "--rounding-seed", self.camp.rows[0]["rounding_seed"]]
            if "512x512" not in wid:
                args += ["--steps", "1000"]
            cmd = [os.sys.executable, str(Path(A.__file__)), *args]
            logdir = directory.with_name(directory.name + "_launcher")
            rec = C.run_process(cmd, str(logdir), self.camp.args.stage_timeout_s, self.camp.env, self.camp.cpus)
            directory.mkdir(parents=True, exist_ok=True)
            C.write_json(str(logdir / "execution.json"), rec)
            C.write_json(str(directory / "receipt.json"), {"status": "ok" if rec["exit_code"] == 0 else "failed",
                         "rounding_seed": self.camp.rows[0]["rounding_seed"], "seed_scope": "representative_seed; SR ensemble in primary validation",
                         "timing_comparable": False, "workload_id": wid})

    def setup_step_pending(self, base, name):
        """Whether a phase before the blocks still has to run: not done yet, and not already failed MAX_SETUP_ATTEMPTS
        times (then every new session would repeat a failure that needs a correction; rerun_evidence.py redoes it)."""
        found = [C.load_json(str(p)) for p in receipts(base)]
        if any(r["status"] == "ok" for r in found):
            return False
        if len(found) >= self.MAX_SETUP_ATTEMPTS and not getattr(self, "force_setup", False):
            R.log(f"{name}: {len(found)} tentativas sem sucesso; não repetida (corrigir e usar rerun_evidence.py)")
            return False
        return True

    def setup_failures(self):
        """Phases before the blocks without a successful receipt among their attempts (never counted as timed rows)."""
        failed = []
        for phase in ("temporal_limits", "full_temperature_evolution"):
            for base in sorted((self.root / "validation" / phase).glob("*")):
                found = [C.load_json(str(p)) for p in receipts(base)]
                if found and not any(r["status"] == "ok" for r in found):
                    failed.append(f"{phase}/{base.name}")
        return failed

    def stopped(self):
        return bool(self.camp.args.stop_file and Path(self.camp.args.stop_file).exists())

    def release_references(self):
        for ref in self.refs.values():
            if ref["status"] == "ok":
                for field in ref["hashes"]:
                    drop_full_state(self.root / ref["run_dir"] / state_name(field), self.camp.keep_max)
