#!/usr/bin/env python3
"""Runner de campanhas — Fase 1 (controle e coleta), docs/03 Aula 10.

Lê um desenho experimental (CSV gerado em R, research-logbook/artifacts/designs/) e executa cada linha NA ORDEM
`run_order`, em processos independentes, no nó onde for invocado (máquina local ou nó alocado pelo
Slurm). Aplicações: hotspot3d e fletcher (common.PRECISIONS), com as mesmas opções nomeadas de
instrumentação e o mesmo result.json. Para cada campanha cria results/raw/<campaign_id>/ (nunca sobrescreve; <campaign_id> =
<commit7>-<experimento>-<nó>-<UTC>, DEC-041; as campanhas anteriores ficam em data/raw):

  inputs/            cópias do desenho (+ .meta.json), dos catálogos de workloads e da configuração de plataforma
  environment/       inventário do ambiente no início e no fim de cada sessão (workload and ReproHPC receipts)
  references/<w>/    referência FP64 de cada workload (modo validate, não medida) para a acurácia
  warmup/s<sessão>_<k>/  aquecimento no início de cada sessão (fora do desenho; registrado em warmup.csv)
  runs/<ordem>_a<tentativa>_.../  result.json, stdout/stderr, nvml_samples.csv, accuracy.json, hash do estado
  runs.csv           uma linha por tentativa, inclusive falhas e contaminadas (gravada incrementalmente)
  campaign.json      metadados da campanha; MANIFEST.sha256 com o hash de todos os arquivos

Tentativas: se outro processo de computação usar a GPU antes, durante ou logo após uma execução, a
tentativa é marcada como contaminada, preservada, e a linha é reexecutada (até max_attempts).
Rastreabilidade (DEC-026): com "require_clean_git" na plataforma, a campanha só começa com a árvore limpa e o
build feito a partir do commit atual; a identidade do ambiente (flake.lock, shell Nix, contêiner) vai para
campaign.json em qualquer caso.
Métricas derivadas (speedup, throughput) são calculadas na Fase 2 (analysis/), a partir dos brutos.
"""
import argparse
import csv
import functools
import os
import shutil
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import rowstate as S  # noqa: E402
import strategy_registry as V2  # noqa: E402

# 2: aquecimento por tempo (DEC-020), afinidade de CPU, controles (DEC-021)
# 3: Fletcher e estratégias de 8/16 bits (DEC-004, DEC-019), acurácia pelo descritor do estado, árvore limpa
#    e identidade do ambiente (DEC-026)
# 4: estratégias e malhas da varredura (DEC-028): coluna accuracy do desenho, "não coube" como resultado (não falha)
# 5: energia, potência média, memória e uso de CPU por execução; parada entre linhas (--stop-file); nova tentativa de
#    linhas com falha numa retomada (--retry-failed); parada depois de falhas seguidas, sem queimar o desenho (DEC-031)
# 7: desenho v2 (DEC-041): regra única de validade (valid, invalid_reasons), taxonomia de falhas com teto, acurácia dos
#    campos p e q, critério de aceitação por linha, tempo por simulação (repetições internas até a região mínima),
#    energia da região, checksum do estado final, evolução do erro nas linhas de acurácia e escrita com fsync
RUNNER_VERSION = "7"
FINAL_STATE = "final_state.bin"
DESIGN_REQUIRED = ("run_order", "design_row", "application", "precision", "workload_id", "replicate")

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
                    "relative_l2_error_interior", "rmse_interior", "mean_signed_error", "mean_signed_error_interior"]


def log(msg):
    print(f"[{C.utcnow()}] {msg}", flush=True)


def flatten_result(res):
    return {RENAMED_COLUMNS.get((s, k), SECTION_PREFIX[s] + k): (res.get(s) or {}).get(k, "") for s, k in RESULT_COLUMNS}


def per_simulation(row):
    """Binários sem repetição interna (anteriores ao DEC-041) medem uma simulação por região: o tempo por simulação é
    a própria região."""
    region = row.get("kernel_region_s")
    if row.get("repetitions") in ("", None) and region not in ("", None):
        row.update(repetitions=1, kernel_time_per_sim_s=region, kernel_time_per_sim_min_s=region,
                   kernel_time_per_sim_max_s=region)
    return row


def validate_design(design, workloads):
    if not design:
        raise SystemExit("desenho vazio")
    missing = [c for c in DESIGN_REQUIRED if c not in design[0]]
    if missing:
        raise SystemExit(f"colunas ausentes no desenho: {missing}")
    if sorted(int(r["run_order"]) for r in design) != list(range(1, len(design) + 1)):
        raise SystemExit("run_order deve ser 1..N sem repetições")
    for r in design:
        w = workloads.get(r["workload_id"])
        if w is None:
            raise SystemExit(f"workload desconhecido: {r['workload_id']}")
        if w["application"] != r["application"]:
            raise SystemExit(f"aplicação do desenho difere da do workload na linha {r['run_order']}")
        if r.get("strategy_id"):
            try:
                V2.design_strategy(r)
            except ValueError as error:
                raise SystemExit(f"linha {r['run_order']}: {error}") from error
        elif r["precision"] not in C.ALL_PRECISIONS[r["application"]]:
            raise SystemExit(f"estratégia não implementada em {r['application']}: {r['precision']}")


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


def selected(value, wanted):
    """--select COL=VAL: o valor exato ou, com VAL = A..B, um inteiro de A a B (ex.: replicate=6..10, os blocos de
    réplica que cabem a um nó na coleta fragmentada; DEC-040)."""
    if ".." in wanted:
        first, _, last = wanted.partition("..")
        if not (first.isdigit() and last.isdigit()):
            raise SystemExit(f"--select: faixa inválida ({wanted}); use A..B com inteiros")
        return (value or "").isdigit() and int(first) <= int(value) <= int(last)
    return value == wanted


class Campaign:
    # Padrões da regra de validade (o __init__ os ajusta pela plataforma e o executor unificado pelo desenho).
    min_region_s = None
    expect_power_limit_mw = None
    nvml_expected = True
    drop_reference_states = True

    def __init__(self, args):
        self.design = C.read_csv(args.design)
        self.catalogs = args.workloads or C.workload_catalogs()
        self.workloads = C.load_workloads(self.catalogs)
        validate_design(self.design, self.workloads)
        self.canonical_catalog = any(r.get("strategy_id") for r in self.design)
        if self.canonical_catalog:
            V2.verify_legacy()
        self.design.sort(key=lambda r: int(r["run_order"]))
        self.selection = {}
        for s in args.select:
            key, sep, value = s.partition("=")
            if not sep:
                raise SystemExit("--select espera COL=VAL")
            self.selection[key] = value
        self.rows = [r for r in self.design if all(selected(r.get(k), v) for k, v in self.selection.items())]
        self.plat = C.load_json(args.platform)
        self.build = os.path.abspath(args.build_dir)
        # Binários usados: os das linhas selecionadas e o da referência FP64 de cada aplicação.
        pairs = {(r["application"], r["precision"]) for r in self.rows}
        pairs |= {(app, C.REFERENCE) for app, _ in pairs}
        self.exes = {f"{app}:{prec}": C.executable(self.build, app, prec) for app, prec in sorted(pairs)}
        missing = [e for e in self.exes.values() if not os.access(e, os.X_OK)]
        if missing:
            raise SystemExit(f"binários não encontrados: {missing} (execute toolchain/build.sh)")
        self.host_memory = self.plat.get("host_memory")
        self.args = args
        self.host = socket.gethostname()
        # Layout dos dados (DEC-041): results/raw/<commit7>-<experimento>-<nó>-<UTC>, salvo --output-root e --campaign-id.
        self.experiment = C.design_experiment(args.design)
        self.id = args.campaign_id or C.raw_id(self.experiment)
        self.dir = os.path.join(os.path.abspath(args.output_root or C.RAW_ROOT), self.id)
        self.env = C.run_env(self.plat.get("extra_env"))
        self.device = str(self.plat.get("device", 0))
        self.timeout = float(self.plat.get("run_timeout_s", 1800))
        self.keep_max = int(self.plat.get("keep_state_max_bytes", 0))
        self.warmup_ms = float(self.plat.get("warmup_ms", 0))
        self.uuid = None
        self.refs = {}
        self.ref_sha = {}
        self.meta_path = os.path.join(self.dir, "campaign.json")
        self.runs_csv = os.path.join(self.dir, "runs.csv")
        # Regra única de validade (DEC-041): o desenho v2 define a região mínima; a plataforma, a trava e o limite.
        self.min_region_s = None
        controls = self.plat.get("controls") or {}
        limit_w = controls.get("expect_power_limit_w")
        self.expect_power_limit_mw = None if limit_w in (None, "") else round(float(limit_w) * 1000)
        self.nvml_expected = float(self.plat.get("nvml_interval_ms", 20) or 0) > 0
        self.attempt_log = {}  # run_order -> tentativas registradas em runs.csv, na ordem
        self.drop_reference_states = True

    @property
    def delegated(self):
        """A ReproHPC worker owns the session: it proves the source revision and publishes the prepared binaries."""
        return bool((self.plat.get("controls") or {}).get("reprohpc_record"))

    @functools.cached_property
    def cpus(self):
        """CPUs dos processos medidos, descobertas no primeiro uso, antes de qualquer execução, e não na construção (DIFF-50):
        o --dry-run não executa nada e funciona onde não há os.sched_getaffinity (macOS); nos nós, o valor é o mesmo."""
        return C.resolve_cpus(self.plat.get("cpu_affinity"), self.device)

    def command(self, wid, precision, outdir, run_id, mode="benchmark", nvml=True, extra=()):
        return C.command(self.build, self.workloads[wid], precision, outdir, run_id, self.device, mode,
                         self.plat.get("nvml_interval_ms", 20) if nvml else 0, self.warmup_ms, self.host_memory, extra)

    def controls(self):
        """Read session control evidence and evaluate local platform expectations."""
        settings = self.plat.get("controls") or {}
        if path := settings.get("reprohpc_record"):
            return C.load_json(path), []
        status = C.controls_status(self.device)
        return status, C.check_controls(status, settings.get("expect") or {})

    def record_controls(self, when, status, mismatches):
        C.write_json(os.path.join(self.dir, "environment", f"controls_{when}_{self.session}.json"), status)
        meta = C.load_json(self.meta_path)
        delegated = self.delegated
        meta["sessions"][-1][f"controls_{when}"] = ({"provider": "reprohpc", "ok": None, "mismatches": []}
                                                   if delegated else {"ok": not mismatches, "mismatches": mismatches})
        C.write_json(self.meta_path, meta)
        for m in mismatches:
            log(f"  controle fora do esperado ({when}): {m['key']} = {m['actual']!r}, esperado {m['expected']!r}")

    def record_environment(self, when):
        outdir = os.path.join(self.dir, "environment", f"{when}_{self.session}")
        if self.delegated:
            os.makedirs(outdir, exist_ok=True)
            C.write_json(os.path.join(outdir, "container.json"), {
                "observed_utc": C.utcnow(), "affinity": sorted(os.sched_getaffinity(0)),
                "gpu_uuid": self.uuid, "software": C.environment_identity(), "build": C.build_git_info(self.build),
            })
        else:
            C.collect_environment(outdir, self.build)

    def check_git(self):
        """Árvore e build no commit atual, sem alterações (DEC-026). Devolve (estado da árvore, do build)."""
        tree, built = C.git_state(), C.build_git_info(self.build)
        if self.plat.get("require_clean_git"):
            problems = []
            if tree["dirty"] is not False:
                problems.append(f"árvore com {tree['n_changes']} alterações não registradas: " + "; ".join(tree["changes"][:5]))
            if not built:
                problems.append("build sem generated/git_info.hpp (refaça toolchain/build.sh)")
            elif built["dirty"] or built["commit"] != tree["commit"]:
                problems.append(f"build {'com alterações não registradas' if built['dirty'] else 'de outro commit'} "
                                f"({built['commit']}; atual {tree['commit']}): refaça toolchain/build.sh com a árvore limpa")
            if problems:
                raise SystemExit("require_clean_git (nada foi criado): " + " | ".join(problems))
        return tree, built

    def prepare(self):
        if os.path.exists(self.dir) and not self.args.resume:
            raise SystemExit(f"campanha já existe (use --resume ou outro --campaign-id): {self.dir}")
        tree, built = self.check_git()
        status, mismatches = self.controls()
        if mismatches and (self.plat.get("controls") or {}).get("policy") == "require":
            raise SystemExit("controles de hardware fora do esperado e política 'require' (nada foi criado): "
                             + "; ".join(f"{m['key']}={m['actual']} (esperado {m['expected']})" for m in mismatches)
                             + ". Select and validate the required controls with ReproHPC.")
        inputs = os.path.join(self.dir, "inputs")
        sidecar = os.path.splitext(self.args.design)[0] + ".meta.json"
        sources = [s for s in (self.args.design, sidecar, *self.catalogs, self.args.platform) if os.path.exists(s)]
        if self.canonical_catalog:
            sources.append(str(V2.CATALOG))
        names = [self.input_name(src) for src in sources]
        if len(set(names)) != len(names):
            raise SystemExit(f"entradas com o mesmo nome: {names}")
        if os.path.exists(self.meta_path):
            # Uma queda pode ter deixado uma linha pela metade: ela sai do arquivo e fica guardada ao lado.
            for name in ("runs.csv", "warmup.csv", "sentinels.csv", "validation.csv", "profiles.csv"):
                C.repair_csv_tail(os.path.join(self.dir, name), log)
            # Retomada: as entradas têm de ser as mesmas da sessão original (nada em inputs/ é sobrescrito).
            for src in sources:
                copy = os.path.join(inputs, self.input_name(src))
                if not os.path.exists(copy) or C.sha256(copy) != C.sha256(src):
                    raise SystemExit(f"--resume com entrada diferente da original: {src} (compare com {copy})")
        else:
            os.makedirs(self.dir if self.delegated else inputs, exist_ok=True)
            for src in [] if self.delegated else sources:
                shutil.copy2(src, os.path.join(inputs, self.input_name(src)))
        self.uuid = C.device_uuid(self.device)
        binaries = {k: C.sha256(e) for k, e in self.exes.items()}
        meta = C.load_json(self.meta_path) if os.path.exists(self.meta_path) else {
            "campaign_id": self.id, "runner_version": RUNNER_VERSION, "hostname": self.host,
            "created_utc": C.utcnow(), "design_file": os.path.relpath(self.args.design, C.ROOT),
            "design_sha256": C.sha256(self.args.design),
            "workloads_sha256": {self.input_name(c): C.sha256(c) for c in self.catalogs},
            "inputs_sha256": {self.input_name(src): C.sha256(src) for src in sources},
            "platform_config": self.plat, "build_dir": self.build, "binary_sha256": binaries,
            "git": tree, "build_git": built, "environment": C.environment_identity(),
            "device_index": self.device, "device_uuid": self.uuid,
            "selection": self.selection, "fixed_env": C.BASE_ENV, "argv": sys.argv, "cpu_affinity": self.cpus,
            "sessions": []}
        if self.canonical_catalog:
            meta["strategy_catalog_sha256"] = C.sha256(V2.CATALOG)
        if meta["runner_version"] != RUNNER_VERSION:
            raise SystemExit(f"--resume de campanha criada pelo runner {meta['runner_version']} (atual {RUNNER_VERSION})")
        # Uma retomada tem de usar os mesmos binários (o mesmo build) da sessão original.
        changed = {k: v for k, v in binaries.items() if meta["binary_sha256"].get(k, v) != v}
        if changed:
            raise SystemExit(f"--resume com binários diferentes dos da sessão original: {sorted(changed)}")
        meta["binary_sha256"] = {**binaries, **meta["binary_sha256"]}
        # A mesma imagem do contêiner em todas as sessões (DEC-041, achado P2): o ID da primeira que o registrou.
        image = os.environ.get("STENCIL_IMAGE_ID") or None
        recorded = next((s.get("image_id") for s in meta["sessions"] if s.get("image_id")), None) \
            or (meta.get("environment") or {}).get("image_id")
        if recorded and image and recorded != image:
            raise SystemExit(f"--resume com outra imagem do contêiner: {image[:19]} (a campanha usou {recorded[:19]})")
        if recorded and not image:
            log("aviso: ID da imagem do contêiner indisponível nesta sessão; a campanha usou " + recorded[:19])
        meta["sessions"].append({"start_utc": C.utcnow(), "resume": self.args.resume, "selection": self.selection,
                                 "image_id": image,
                                 "argv": sys.argv, "git": tree, "environment": C.environment_identity()})
        C.write_json(self.meta_path, meta)
        self.session = len(meta["sessions"])
        log(f"campanha {self.id}: {len(self.rows)} linhas do desenho em {self.host}, GPU {self.uuid}, "
            f"CPUs {self.cpus}, aquecimento {self.warmup_ms:.0f} ms")
        self.record_environment("start")
        self.record_controls("start", status, mismatches)

    @staticmethod
    def input_name(src):
        """Nome da cópia em inputs/: catálogos de workloads levam o nome da aplicação (applications/<app>/workloads/)."""
        base = os.path.basename(src)
        if base.startswith("workloads") and base.endswith(".csv"):
            return f"{base[:-4]}_{os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(src))))}.csv"
        return base

    def make_references(self):
        """Referência FP64 por workload (modo validate, sem NVML): base para as métricas de acurácia.

        Numa retomada, se o estado da referência já foi removido (finish), ela é regerada em outro diretório
        (nada é sobrescrito) e o SHA-256 é conferido com o da referência original.
        """
        for wid in sorted({r["workload_id"] for r in self.pending() if self.wants_accuracy(r)}):
            base = os.path.join(self.dir, "references", wid)
            if os.path.exists(os.path.join(base, FINAL_STATE)):
                self.refs[wid] = os.path.join(base, FINAL_STATE)
                continue
            rdir = f"{base}_s{self.session}" if os.path.exists(base) else base
            log(f"referência FP64: {wid} -> {os.path.relpath(rdir, self.dir)}")
            rec = C.run_process(self.command(wid, C.REFERENCE, rdir, f"{self.id}-ref-{wid}", "validate", nvml=False),
                                rdir, self.timeout, self.env, self.cpus)
            ref_state = os.path.join(rdir, FINAL_STATE)
            if rec["exit_code"] != 0 or not os.path.exists(ref_state):
                log(f"  falha na referência {wid} (código {rec['exit_code']}); acurácia indisponível")
                self.refs[wid] = None
                continue
            previous = os.path.join(base, FINAL_STATE + ".sha256")
            if rdir != base and os.path.exists(previous):
                with open(previous) as f:
                    same = f.read().split()[0] == C.sha256(ref_state)
                log(f"  referência regerada {'IDÊNTICA' if same else 'DIFERENTE'} da original (SHA-256)")
            self.refs[wid] = ref_state

    def warmup(self):
        """Aquecimento da GPU no início de cada sessão (fora do desenho), com a configuração da primeira linha
        pendente; uma retomada também começa aquecida."""
        rows = self.pending()
        if not rows:
            return
        r0 = rows[0]
        path = os.path.join(self.dir, "warmup.csv")
        new = not os.path.exists(path)
        with open(path, "a", newline="") as f:
            wr = csv.writer(f)
            if new:
                wr.writerow(["session", "warmup", "workload_id", "precision", "exit_code", "start_utc", "end_utc",
                             "runner_wall_s"])
            for k in range(1, int(self.plat.get("warmup_runs", 0)) + 1):
                wdir = os.path.join(self.dir, "warmup", f"s{self.session}_{k}")
                cmd = self.command(r0["workload_id"], r0["precision"], wdir, f"{self.id}-warmup-s{self.session}-{k}",
                                   extra=["--no-save-final"])
                rec = C.run_process(cmd, wdir, self.timeout, self.env, self.cpus)
                wr.writerow([self.session, k, r0["workload_id"], r0["precision"], rec["exit_code"], rec["start_utc"],
                             rec["end_utc"], f"{rec['runner_wall_s']:.6f}"])
                log(f"aquecimento s{self.session} {k}: código {rec['exit_code']}")

    @staticmethod
    def wants_accuracy(r):
        """Coluna accuracy do desenho (DEC-028): sem ela, a acurácia é medida em todas as linhas, como antes."""
        return (r.get("accuracy") or "1") != "0"

    def pending(self):
        """Linhas selecionadas ainda sem tentativa registrada em runs.csv. Falhas registradas só são refeitas com
        --retry-failed; o registro da falha continua em runs.csv, e a nova tentativa ganha outra numeração."""
        self.attempt_log = self.load_attempts()
        retry = bool(self.args.retry_failed)
        attempts = int(self.plat.get("max_attempts", 1))
        return [r for r in self.rows if not S.row_done(self.attempt_log.get(r["run_order"], []), retry, attempts)]

    def load_attempts(self):
        """Tentativas registradas em runs.csv, por linha do desenho (run_order), na ordem do arquivo. As de sessões
        anteriores (--prior-attempts) vêm antes e contam para a DEC-041, mas não são copiadas para este runs.csv."""
        log_ = {}
        prior = getattr(self.args, "prior_attempts", None)
        if prior:
            for a in C.read_csv(prior):
                log_.setdefault(a["run_order"], []).append(a)
        if os.path.exists(self.runs_csv):
            for a in C.read_csv(self.runs_csv):
                log_.setdefault(a["run_order"], []).append(a)
        return log_

    def accuracy_options(self, r):
        """Opções extras do binário nas linhas com acurácia (o desenho v2 grava também o campo q do Fletcher)."""
        return ()

    def run_dir(self, r, attempt):
        return os.path.join(self.dir, "runs", f"{int(r['run_order']):04d}_a{attempt}_{r['precision']}_{r['workload_id']}")

    def attempt(self, r, attempt):
        """Executa uma tentativa de uma linha do desenho e devolve a linha de runs.csv."""
        run_id = f"{self.id}-{int(r['run_order']):04d}-a{attempt}"
        rdir = self.run_dir(r, attempt)
        before, waited = C.wait_for_exclusive_gpu(self.uuid, self.plat.get("concurrency_policy", "wait"),
                                                  float(self.plat.get("concurrency_wait_max_s", 0)),
                                                  float(self.plat.get("concurrency_poll_s", 10)), log)
        start_temp, temp_wait = C.wait_for_temperature(self.uuid, self.plat.get("max_start_temp_c"),
                                                       float(self.plat.get("temp_wait_max_s", 600)),
                                                       float(self.plat.get("temp_poll_s", 5)), log)
        extra = tuple(self.accuracy_options(r)) if self.wants_accuracy(r) else ("--no-save-final",)
        load1 = C.load_average_1m()
        rec = C.run_process(self.command(r["workload_id"], r["precision"], rdir, run_id, extra=extra), rdir, self.timeout,
                            self.env, self.cpus)
        after = C.compute_apps(self.uuid)
        res_path = os.path.join(rdir, "result.json")
        res = C.load_json(res_path) if os.path.exists(res_path) else {}
        # Taxonomia do desenho v2 (DEC-041): memória insuficiente (5) e domínio não suportado (6) são resultados; a
        # segunda falha do tratamento de uma linha vira final (censored/failed_final) e não volta mais à fila.
        status, failure_detail = S.normalize_status(res.get("status", "no_result"), rec["exit_code"], rec["timed_out"],
                                                    rec.get("launch_error", ""))
        status = S.finalize_status(status, self.__dict__.get("attempt_log", {}).get(r["run_order"], []))
        procs = (res.get("nvml") or {}).get("compute_procs_max_in_region")
        contaminated = bool(before) or bool(after) or (isinstance(procs, int) and procs > 1)
        concurrency_unknown = before is None or after is None  # nvidia-smi sem resposta: não dá para afirmar isolamento
        ref = self.refs.get(r["workload_id"])
        acc, acc_q = {}, {}
        if status == "ok" and ref and os.path.exists(os.path.join(rdir, FINAL_STATE)):
            acc = C.compare_states(self.build, ref, os.path.join(rdir, FINAL_STATE), os.path.join(rdir, "accuracy.json"))
            ref_q, cand_q = os.path.join(os.path.dirname(ref), "final_state_q.bin"), os.path.join(rdir, "final_state_q.bin")
            if os.path.exists(cand_q) and os.path.exists(ref_q):
                acc_q = C.compare_states(self.build, ref_q, cand_q, os.path.join(rdir, "accuracy_q.json"))
        digest, kept = keep_or_drop_state(rdir, self.keep_max)
        keep_or_drop_state(rdir, self.keep_max, "final_state_q.bin")
        # Trava de clock (DEC-021): o driver descarta em silêncio pares não aceitos; confere-se o clock SM observado.
        expect_clock = (self.plat.get("controls") or {}).get("expect_sm_clock_mhz")
        nv = dict(res.get("nvml") or {})
        nv["enforced_power_limit_mw"] = (res.get("nvml_device") or {}).get("enforced_power_limit_mw")
        clock_ok = "" if expect_clock is None else nv.get("sm_clock_min_mhz") == expect_clock == nv.get("sm_clock_max_mhz")
        if clock_ok is False:
            log(f"  clock SM na região {nv.get('sm_clock_min_mhz')}-{nv.get('sm_clock_max_mhz')} MHz, esperado {expect_clock}")
        timing = res.get("timing") or {}
        # Região mínima (DEC-041): a soma das repetições; binários sem repetição têm uma só (kernel_region_s).
        region = timing.get("kernel_region_total_s", timing.get("kernel_region_s"))
        valid, reasons = S.validity(status, contaminated, concurrency_unknown, nv, expect_clock, region,
                                    self.min_region_s, self.expect_power_limit_mw, self.nvml_expected)
        row = dict(r)
        row.update({
            "attempt": attempt, "run_id": run_id, "campaign_id": self.id, "hostname": self.host,
            "status": status, "failure_detail": failure_detail, "valid": "" if valid is None else valid,
            "invalid_reasons": ";".join(reasons), "retry_reason": "", "contaminated": contaminated,
            "exit_code": rec["exit_code"],
            "timed_out": rec["timed_out"], "start_utc": rec["start_utc"], "end_utc": rec["end_utc"],
            "runner_wall_s": f"{rec['runner_wall_s']:.6f}",
            "concurrent_apps_before": "" if before is None else len(before),
            "concurrent_apps_after": "" if after is None else len(after),
            "concurrent_app_names": ";".join(sorted({os.path.basename(a["name"]) for a in (before or []) + (after or [])})),
            "concurrency_wait_s": f"{waited:.1f}", "start_temp_c": "" if start_temp is None else start_temp,
            "temp_wait_s": f"{temp_wait:.1f}", "cpu_affinity": ",".join(map(str, self.cpus or [])),
            "host_load_1m_before": load1,
            "run_dir": os.path.relpath(rdir, self.dir),
            "final_state_sha256": digest, "final_state_kept": kept, "sm_clock_as_expected": clock_ok,
            "reference_sha256": self.ref_digest(r["workload_id"], ref) if ref else "",
            "reference_q_sha256": self.ref_digest((r["workload_id"], "q"), ref_q) if acc_q else "",
        })
        row.update(flatten_result(res))
        per_simulation(row)
        row.update({"acc_" + k: acc.get(k, "") for k in ACCURACY_COLUMNS})
        row.update({"acc_q_" + k: acc_q.get(k, "") for k in ACCURACY_COLUMNS})
        fields = [m for m in (acc, acc_q) if m]
        app = r["application"]
        row["acc_criterion_metric"] = S.ACCEPTANCE[app][0] if app in S.ACCEPTANCE else ""
        row["acc_criterion_pass"] = (all(S.acceptance(app, m) for m in fields)
                                     if fields and app in S.ACCEPTANCE else "")
        if acc.get("error"):
            log(f"  acurácia indisponível: {acc['error']}")
        log(f"#{r['run_order']} tentativa {attempt} {r['precision']} {r['workload_id']} rep {r['replicate']}: "
            f"{status}{' CONTAMINADA' if contaminated else ''} "
            f"total={res.get('timing', {}).get('time_total_s', 'NA')} s, L2rel={acc.get('relative_l2_error', 'NA')}")
        return row

    def ref_digest(self, wid, ref):
        if wid not in self.ref_sha:
            self.ref_sha[wid] = C.sha256(ref)
        return self.ref_sha[wid]

    def append_row(self, row):
        C.append_csv_row(self.runs_csv, row)
        self.__dict__.setdefault("attempt_log", {}).setdefault(str(row["run_order"]), []).append(
            {k: str(v) for k, v in row.items()})

    def run_design(self):
        max_attempts = int(self.plat.get("max_attempts", 1))
        pause = float(self.plat.get("sleep_between_runs_s", 0))
        failures = executed = in_a_row = 0
        limit_in_a_row = int(self.plat.get("max_consecutive_failures", 5))
        self.stop_reason = ""
        for r in self.pending():
            # O arquivo de parada é conferido entre duas linhas: nenhuma execução é interrompida no meio.
            if self.args.stop_file and os.path.exists(self.args.stop_file):
                self.stop_reason = f"arquivo de parada {self.args.stop_file}"
                log(f"parada pedida: {self.stop_reason}")
                break
            # Diretório de uma tentativa interrompida (sem linha em runs.csv) é preservado: numeração segue.
            first = 1
            while os.path.exists(self.run_dir(r, first)):
                first += 1
            for attempt in range(first, first + max_attempts):
                row = self.attempt(r, attempt)
                self.append_row(row)
                time.sleep(pause)
                if row["status"] != "ok" or S.attempt_valid({k: str(v) for k, v in row.items()}):
                    break
            executed += 1
            failed = row["status"] not in ("ok",) + S.OUTCOMES
            failures += failed
            in_a_row = in_a_row + 1 if failed else 0
            # Falhas seguidas indicam problema da máquina, e não da linha: parar preserva as linhas ainda não tentadas.
            if limit_in_a_row and in_a_row >= limit_in_a_row:
                self.stop_reason = f"{in_a_row} linhas seguidas com falha"
                log(f"parada: {self.stop_reason}")
                break
        return executed, failures

    def finish(self, executed, failures):
        self.record_environment("end")
        self.record_controls("end", *self.controls())
        # Referências grandes saem do disco ao final, com hash registrado: são reproduzíveis bit a bit
        # (mesmo binário e GPU; ver tests/correctness/test_hotspot3d_modes.py).
        # R4 (DEC-041): com --keep-references e linhas pendentes, as referências ficam para o job seguinte.
        if self.drop_reference_states:
            for ref_state in filter(None, self.refs.values()):
                keep_or_drop_state(os.path.dirname(ref_state), self.keep_max)
        meta = C.load_json(self.meta_path)
        meta["sessions"][-1].update({"end_utc": C.utcnow(), "executed_rows": executed, "failed_rows": failures,
                                     "stop_reason": self.stop_reason, "pending_rows": len(self.pending())})
        C.write_json(self.meta_path, meta)
        with open(os.path.join(self.dir, "MANIFEST.sha256"), "w") as man:
            for dirpath, _, files in sorted(os.walk(self.dir)):
                for name in sorted(files):
                    if name != "MANIFEST.sha256":
                        path = os.path.join(dirpath, name)
                        man.write(f"{C.sha256(path)}  {os.path.relpath(path, self.dir)}\n")
        log(f"fim: {executed} linhas executadas, {failures} com falha -> {self.dir}")


def argument_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", required=True, help="CSV do desenho experimental (gerado em R)")
    ap.add_argument("--workloads", action="append",
                    help="catálogo de workloads (repetível); padrão: applications/<aplicação>/workloads/*.csv de todas")
    ap.add_argument("--platform", default=os.path.join(C.ROOT, "applications", "shared", "stencil", "default-measurement.json"))
    ap.add_argument("--build-dir", required=True, help="diretório de build (saída de toolchain/build.sh)")
    ap.add_argument("--output-root", default=C.RAW_ROOT,
                    help="raiz dos dados brutos (padrão results/raw; as campanhas antigas ficam em data/raw)")
    ap.add_argument("--campaign-id", help="padrão: <commit7>-<experimento>-<nó>-<UTC> (DEC-041)")
    ap.add_argument("--select", action="append", default=[], metavar="COL=VAL",
                    help="executa apenas linhas com COL=VAL, ou COL=A..B (faixa de inteiros); repetível; registrado em campaign.json")
    ap.add_argument("--resume", action="store_true", help="continua campanha existente sem repetir execuções")
    ap.add_argument("--retry-failed", action="store_true", help="na retomada, refaz linhas cuja última tentativa falhou")
    ap.add_argument("--prior-attempts", help="CSV com as tentativas desta linha em sessões anteriores; só para as regras "
                                             "da DEC-041, sem cópia para runs.csv")
    ap.add_argument("--stop-file", help="se este arquivo existir, a campanha termina entre duas linhas, sem erro")
    ap.add_argument("--dry-run", action="store_true", help="mostra os comandos sem executar")
    return ap


def main():
    args = argument_parser().parse_args()
    if os.path.basename(C.design_runner(args.design)) != "run_campaign.py":
        # Por aqui, as réplicas SR repetiriam a mesma semente e faltariam as fases de evidência (DEC-038/039).
        raise SystemExit(f"{args.design} é um desenho unificado (DEC-038): execute-o com applications/shared/stencil/run_experiment.py")
    camp = Campaign(args)
    if camp.args.dry_run:
        for r in camp.rows:
            print(" ".join(camp.command(r["workload_id"], r["precision"], "<run_dir>", "<run_id>")))
        return 0
    camp.prepare()
    camp.make_references()
    camp.warmup()
    executed, failures = camp.run_design()
    camp.finish(executed, failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
