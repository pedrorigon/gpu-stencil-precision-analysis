#!/usr/bin/env python3
"""Investigação dirigida (DEC-041; docs/09, seção 9): a fase 4 sob demanda e a fase 1 avulsa, numa campanha separada.

O desenho (experiments/design/investigation_design.py, a partir da lista de investigação da análise: as combinações com
gatilho e os controles sorteados) traz, por linha, a combinação (aplicação, estratégia, carga, semente) e o modo:
  profile          métricas do Nsight Compute dos kernels de passo (kernel_profile.py; o mesmo perfil das fases de
                   evidência do executor unificado);
  fields           modo validate com diagnósticos numéricos e amostras do campo a cada fração dos passos do desenho:
                   estado final contra a referência FP64 (accuracy_<campo>.json) e evolução do erro (evolution.csv);
  evolution        o mesmo, sem os diagnósticos;
  temporal_limits  limites de discretização temporal da carga (error_limits.py: referência com dt, dt/2 e dt/4).
Nada aqui é medição de desempenho: os tempos registrados não entram na análise, e as amostras ficam em fields/ (figuras).
A referência FP64 de cada carga é gerada uma vez, com as mesmas amostras.

Saída: results/raw/<commit7>-investigation-<nó>-<UTC>/: investigation.csv (uma linha por linha do desenho, gravada ao
fim de cada uma), os recibos de cada etapa, campaign.json e MANIFEST.sha256. Com --resume, as etapas com recibo final não
se repetem. Mesma interface dos executores (campaign.sbatch, pcad_session.sh e factorial.sbatch o chamam pelo desenho,
common.design_runner); experiments/runner/slurm/investigation.sbatch é o job.
"""
import functools
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import rowstate as S  # noqa: E402
import run_campaign as R  # noqa: E402
from unified_evidence import Evidence, drop_full_state, error_evolution, fields_for, state_name  # noqa: E402

SCHEMA = "stencil_investigation/1"
MODES = ("profile", "fields", "evolution", "temporal_limits")
FINAL = ("ok", "resource_unavailable", "domain_unsupported")


class Investigation:
    """O suficiente de uma campanha para as fases de evidência (Evidence) e o registro da investigação."""

    v2 = True

    def __init__(self, args):
        self.args = args
        self.design = C.read_csv(args.design)
        self.design_meta = C.design_meta(args.design)
        if self.design_meta.get("schema") != SCHEMA:
            raise SystemExit(f"{args.design}: desenho de investigação ({SCHEMA}) esperado; gere-o com investigation_design.py")
        bad = sorted({r["mode"] for r in self.design} - set(MODES))
        if bad:
            raise SystemExit(f"modos desconhecidos no desenho: {bad}")
        self.rows = [r for r in self.design if all(self.matches(r, s) for s in args.select)]
        self.plat = C.load_json(args.platform)
        self.catalogs = args.workloads or C.workload_catalogs()
        self.workloads = C.load_workloads(self.catalogs)
        missing = sorted({r["workload_id"] for r in self.rows} - set(self.workloads))
        if missing:
            raise SystemExit(f"cargas desconhecidas: {missing}")
        self.build = os.path.abspath(args.build_dir)
        self.device = str(self.plat.get("device", 0))
        self.host_memory = self.plat.get("host_memory")
        self.timeout = float(self.plat.get("run_timeout_s", 1800))
        self.keep_max = int(self.plat.get("keep_state_max_bytes", 0))
        self.env = C.run_env(self.plat.get("extra_env"))
        self.id = args.campaign_id or C.raw_id(self.design_meta.get("experiment") or "investigation")
        self.dir = os.path.join(os.path.abspath(args.output_root or C.RAW_ROOT), self.id)
        self.meta_path = os.path.join(self.dir, "campaign.json")
        self.record_csv = os.path.join(self.dir, "investigation.csv")
        self.uuid = None
        self.evidence = None
        self.stop_reason = ""

    @functools.cached_property
    def cpus(self):
        """CPUs dos processos medidos, descobertas no primeiro uso e não na construção, como em run_campaign (DIFF-50)."""
        return C.resolve_cpus(self.plat.get("cpu_affinity"), self.device)

    @staticmethod
    def matches(row, selector):
        col, _, value = selector.partition("=")
        if ".." in value:
            lo, hi = value.split("..")
            return int(lo) <= int(row[col]) <= int(hi)
        return row.get(col) == value

    # Interface usada por Evidence.
    def should_stop(self, budget=0):
        if self.args.stop_file and Path(self.args.stop_file).exists():
            self.stop_reason = self.stop_reason or "Stop file"
            return True
        return False

    def reference_budget(self, wid, runs=1):
        return self.timeout * runs

    def command(self, row, directory, mode, extra):
        return C.command(self.build, self.workloads[row["workload_id"]], row["precision"], directory, f"{self.id}:{row['run_order']}",
                         self.device, mode, 0, 0, self.host_memory, extra)

    def prepare(self):
        if os.path.exists(self.dir) and not self.args.resume:
            raise SystemExit(f"investigação já existe (use --resume ou outro --campaign-id): {self.dir}")
        tree, built = C.git_state(), C.build_git_info(self.build)
        if self.plat.get("require_clean_git") and (tree["dirty"] is not False or not built or built["dirty"]
                                                  or built["commit"] != tree["commit"]):
            raise SystemExit("require_clean_git: árvore com alterações ou build de outro commit (nada foi criado)")
        os.makedirs(os.path.join(self.dir, "inputs"), exist_ok=True)
        sidecar = os.path.splitext(self.args.design)[0] + ".meta.json"
        for src in (self.args.design, sidecar, self.args.platform):
            copy = os.path.join(self.dir, "inputs", os.path.basename(src))
            if os.path.exists(copy):
                if C.sha256(copy) != C.sha256(src):
                    raise SystemExit(f"--resume com entrada diferente da original: {src}")
            else:
                shutil.copy2(src, copy)
        self.uuid = C.device_uuid(self.device)
        exes = {f"{r['application']}:{r['precision']}": C.executable(self.build, r["application"], r["precision"])
                for r in self.rows}
        exes.update({f"{app}:{C.REFERENCE}": C.executable(self.build, app, C.REFERENCE) for app in {r["application"] for r in self.rows}})
        meta = C.load_json(self.meta_path) if os.path.exists(self.meta_path) else {
            "campaign_id": self.id, "schema": SCHEMA, "measurement_use": "investigation_not_performance",
            "created_utc": C.utcnow(), "hostname": C.node_name(), "design_file": os.path.relpath(os.path.abspath(self.args.design), C.ROOT),
            "design_sha256": C.sha256(self.args.design), "design_metadata": self.design_meta, "platform_config": self.plat,
            "git": tree, "build_git": built, "binary_sha256": {k: C.sha256(e) for k, e in exes.items() if os.path.exists(e)},
            "environment": C.environment_identity(), "device_uuid": self.uuid, "sessions": []}
        meta["sessions"].append({"start_utc": C.utcnow(), "resume": self.args.resume, "argv": sys.argv,
                                 "image_id": os.environ.get("STENCIL_IMAGE_ID") or None,
                                 "slurm_job_id": os.environ.get("SLURM_JOB_ID", "")})
        C.write_json(self.meta_path, meta)
        self.evidence = Evidence(self)

    def done_rows(self):
        if not os.path.exists(self.record_csv):
            return set()
        return {r["run_order"] for r in C.read_csv(self.record_csv) if r["status"] in FINAL}

    def fields(self, row, diagnostics):
        """Modo validate com amostras (e diagnósticos), comparado com a referência FP64 de mesmas amostras."""
        app, precision, wid = row["application"], row["precision"], row["workload_id"]
        workload = self.workloads[wid]
        base = Path(self.dir) / "investigation" / f"{int(row['run_order']):04d}_{row['mode']}_{precision}_{wid}"
        receipt = Evidence.final_receipt(base, FINAL)
        if receipt:
            return receipt
        reference = self.evidence.reference(workload)
        directory = Evidence.next_attempt(base)
        extra = (["--diagnostics"] if diagnostics else []) + ["--rounding-seed", row["rounding_seed"]]
        extra += ["--save-q"] if app == "fletcher" else []
        extra += self.evidence.sample_options(workload)
        rec = self.evidence.execute(workload, precision, directory, extra)
        status = {0: "ok", 5: "resource_unavailable", 6: "domain_unsupported"}.get(rec["exit_code"], "failed")
        metrics, evo_status, evo_rows = {}, "", 0
        if status == "ok" and reference.get("status") == "ok":
            ref_dir = Path(self.dir) / reference["run_dir"]
            for field in fields_for(app):
                metrics[field] = C.compare_states(self.build, str(ref_dir / state_name(field)), str(directory / state_name(field)),
                                                  str(directory / f"accuracy_{field}.json"))
                metrics[field]["criterion_pass"] = S.acceptance(app, metrics[field])
                C.write_json(str(directory / f"accuracy_{field}.json"), metrics[field])
            evo_status, rows = error_evolution(self.build, app, ref_dir, directory)
            for r in rows:
                C.append_csv_row(str(directory / "evolution.csv"), {"run_order": row["run_order"], "application": app,
                                                                     "precision": precision, "workload_id": wid,
                                                                     "rounding_seed": row["rounding_seed"], **r})
            evo_rows = len(rows)
        elif status == "ok":
            evo_status = "reference_missing"
        if status == "ok":
            for field in fields_for(app):
                drop_full_state(directory / state_name(field), self.keep_max)
        receipt = {"status": status, "application": app, "precision": precision, "workload_id": wid, "mode": row["mode"],
                   "rounding_seed": row["rounding_seed"], "run_dir": str(directory.relative_to(self.dir)), "errors": metrics,
                   "criterion_pass": bool(metrics) and all(m["criterion_pass"] for m in metrics.values()),
                   "evolution_status": evo_status, "evolution_rows": evo_rows, "timing_comparable": False}
        C.write_json(str(directory / "receipt.json"), receipt)
        return receipt

    def run(self):
        done = self.done_rows()
        limits = [r for r in self.rows if r["mode"] == "temporal_limits" and r["run_order"] not in done]
        executed = failures = 0
        for row in self.rows:
            if row["run_order"] in done or row["mode"] == "temporal_limits":
                continue
            if self.should_stop(self.timeout):
                return executed, failures
            start = C.utcnow()
            if row["mode"] in ("fields", "evolution"):
                receipt = self.fields(row, diagnostics=row["mode"] == "fields")
            else:
                receipt = self.evidence.profile(row, {"status": "ok"})
            self.record(row, receipt, start)
            executed += 1
            failures += receipt["status"] not in FINAL
        if limits and not self.should_stop(self.timeout):
            # error_limits.py por carga, pelas fases de evidência (Evidence.temporal_limits percorre self.rows).
            everything, self.rows = self.rows, limits
            start = C.utcnow()
            try:
                self.evidence.temporal_limits()
            finally:
                self.rows = everything
            for row in limits:
                base = Path(self.dir) / "validation" / "temporal_limits" / row["workload_id"]
                receipt = Evidence.final_receipt(base, ("ok",)) or {"status": "failed", "run_dir": ""}
                receipt.setdefault("run_dir", str(base.relative_to(self.dir)))
                self.record(row, receipt, start)
                executed += 1
                failures += receipt["status"] != "ok"
        return executed, failures

    def record(self, row, receipt, start):
        main = next(iter((receipt.get("errors") or {}).values()), {}) if receipt.get("errors") else {}
        C.append_csv_row(self.record_csv, {
            "run_order": row["run_order"], "mode": row["mode"], "role": row.get("role", ""), "triggers": row.get("triggers", ""),
            "application": row["application"], "precision": row["precision"], "workload_id": row["workload_id"],
            "rounding_seed": row["rounding_seed"], "status": receipt.get("status", ""), "run_dir": receipt.get("run_dir", ""),
            "criterion_pass": receipt.get("criterion_pass", ""), "relative_l2_error": main.get("relative_l2_error", ""),
            "max_abs_error": main.get("max_abs_error", ""), "evolution_status": receipt.get("evolution_status", ""),
            "evolution_rows": receipt.get("evolution_rows", ""), "profile_launches": receipt.get("launches", ""),
            "start_utc": start, "end_utc": C.utcnow()})
        R.log(f"investigação #{row['run_order']} {row['mode']} {row['precision']} {row['workload_id']}: {receipt.get('status')}")

    def finish(self, executed, failures):
        meta = C.load_json(self.meta_path)
        meta["sessions"][-1].update(end_utc=C.utcnow(), executed=executed, failures=failures, stop_reason=self.stop_reason)
        meta["remaining_rows"] = len([r for r in self.rows if r["run_order"] not in self.done_rows()])
        C.write_json(self.meta_path, meta)
        if self.evidence:
            self.evidence.release_references()
        with open(os.path.join(self.dir, "MANIFEST.sha256"), "w") as stream:
            for path in sorted(Path(self.dir).rglob("*")):
                if path.is_file() and not path.is_symlink() and path.name != "MANIFEST.sha256":
                    stream.write(f"{C.sha256(str(path))}  {path.relative_to(self.dir)}\n")


def main(argv=None):
    parser = R.argument_parser()
    parser.description = __doc__
    parser.add_argument("--ncu", default=os.environ.get("STENCIL_NCU"), help="Nsight Compute CLI; ausência é registrada")
    parser.add_argument("--profile-launch-count", type=int, default=3)
    parser.add_argument("--evidence-frames", type=int, default=21)
    parser.add_argument("--evidence-grid", type=int, default=32)
    parser.add_argument("--stage-timeout-s", type=float, default=12 * 3600)
    args = parser.parse_args(argv)
    inv = Investigation(args)
    if args.dry_run:
        print(f"{len(inv.rows)} linhas de investigação: " + ", ".join(f"{m} {sum(r['mode'] == m for r in inv.rows)}" for m in MODES))
        for row in inv.rows:
            mode = "benchmark" if row["mode"] == "profile" else "validate"
            print(row["mode"], " ".join(map(str, inv.command(row, "<run_dir>", mode, []))))
        return 0
    inv.prepare()
    executed, failures = inv.run()
    inv.finish(executed, failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
