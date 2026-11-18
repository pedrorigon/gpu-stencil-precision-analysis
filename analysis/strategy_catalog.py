#!/usr/bin/env python3
"""Catálogo das estratégias e das métricas (docs/07), gerado a partir do que os programas registraram nas execuções.

Cada linha da tabela de estratégias vem do result.json ou do runs.csv de uma execução real, não de uma lista escrita à mão:
o que está aqui é o que o solver declarou. As métricas são as colunas de runs.csv, agrupadas.

Uso: analysis/strategy_catalog.py --hotspot3d <campanha>/runs.csv --fletcher <campanha de propagação> --output docs/07-....md
"""
import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "applications", "shared", "stencil"))
import common as C  # noqa: E402

COLUMN_GROUPS = [
    ("Identificação e desenho", "como a execução se liga ao desenho experimental", ("run_order", "seed", "application", "precision", "workload_id", "replicate", "accuracy", "expected_fit", "design_row", "attempt", "run_id", "campaign_id", "hostname")),
    ("Situação e interferência", "se a execução valeu: outros processos na GPU, temperatura inicial, CPUs e clock", ("status", "contaminated", "exit_code", "timed_out", "start_utc", "end_utc", "runner_wall_s", "concurrent_apps_before", "concurrent_apps_after", "concurrent_app_names", "concurrency_wait_s", "start_temp_c", "temp_wait_s", "cpu_affinity", "sm_clock_as_expected")),
    ("Configuração", "malha, passos e o que cada precisão faz", ("nx", "ny", "nz", "steps", "cells", "cell_updates", "input", "precision_storage", "precision_compute", "precision_accumulation", "precision_tile", "precision_model", "storage_scaled", "fp64_kind", "rounding", "update_form", "host_memory", "dt_scale", "absorb", "sx", "sy", "sz", "updated_points_per_step", "snapshot_copies", "warmup_ms")),
    ("Tempos", "tempo total, kernels, transferências, alocação e preparação (s)", ("time_total_s", "alloc_s", "h2d_s", "kernel_region_s", "kernel_region_host_s", "kernel_sum_s", "d2h_s", "free_s", "context_init_s", "warmup_s", "warmup_load_s", "warmup_load_launches", "input_prep_s", "model_build_s", "propagate_host_sum_s", "snapshot_d2h_s")),
    ("Movimentação de dados", "bytes copiados entre host e GPU", ("h2d_bytes", "d2h_bytes", "snapshot_count", "snapshot_d2h_bytes")),
    ("Memória", "alocada, por célula, tráfego mínimo, host e dispositivo", ("mem_app_device_bytes", "mem_storage_bytes_per_cell", "mem_min_bytes_per_update", "mem_host_buffer_bytes", "mem_host_model_bytes", "mem_host_pinned_bytes", "mem_host_rss_peak_bytes", "mem_cuda_free_before_alloc_bytes", "mem_cuda_free_after_alloc_bytes", "mem_cuda_total_bytes", "nvml_mem_used_first_sample_bytes", "nvml_mem_used_peak_bytes", "nvml_proc_mem_peak_bytes")),
    ("NVML na região medida", "utilização, temperatura, clock, potência e motivos de limitação", ("nvml_available", "nvml_n_samples_in_region", "nvml_compute_procs_max_in_region", "nvml_util_gpu_mean_pct", "nvml_util_gpu_max_pct", "nvml_temp_min_c", "nvml_temp_max_c", "nvml_sm_clock_min_mhz", "nvml_sm_clock_max_mhz", "nvml_power_max_mw", "nvml_clock_event_reasons_union", "nvml_sample_cost_mean_s")),
    ("GPU e build", "identidade do hardware e do binário", ("gpu_name", "gpu_uuid", "gpu_compute_capability", "gpu_cuda_driver_version", "gpu_cuda_runtime_version", "gpu_multiprocessor_count", "gpu_memory_bus_width_bits", "gpu_l2_cache_bytes", "gpu_nvml_max_sm_clock_mhz", "gpu_nvml_max_mem_clock_mhz", "build_git_commit", "build_git_dirty", "build_fmad", "build_cuda_compiler", "build_kernel_num_regs", "build_kernel_local_bytes")),
    ("Saída", "faixa do estado final, valores não finitos e saturados, hash", ("run_dir", "final_state_sha256", "final_state_kept", "reference_sha256", "output_dtype", "output_min", "output_max", "output_mean", "output_nonfinite_count", "output_saturated_count")),
    ("Acurácia em relação ao FP64", "erro L2 relativo, máximo, RMSE, médio, ULP e critérios por plano", ("acc_relative_l2_error", "acc_max_abs_error", "acc_rmse", "acc_mean_abs_error", "acc_reference_max_abs", "acc_max_abs_error_rel_reference_max", "acc_max_abs_error_rel_running_plane_max", "acc_max_abs_error_rel_running_plane_max_interior", "acc_ulp_max", "acc_ulp_mean", "acc_ulp_p50", "acc_ulp_p95", "acc_ulp_p99", "acc_ulp_percentiles_exact", "acc_ulp_zero_count", "acc_bitwise_equal", "acc_nonfinite_candidate", "acc_error")),
]


def hotspot_rows(path):
    seen = {}
    with open(path) as f:
        for r in csv.DictReader(f):
            if r["application"] == "hotspot3d" and r["status"] == "ok" and r["precision"] not in seen:
                seen[r["precision"]] = r
    return seen


def fletcher_rows(campaign):
    seen = {}
    for p in C.PRECISIONS["fletcher"]:
        path = os.path.join(campaign, p, "result.json")
        if os.path.exists(path):
            with open(path) as f:
                r = json.load(f)
            seen[p] = {"cfg": r["config"], "mem": r["memory"], "build": r["build"]}
    return seen


def rounding_of(precision):
    return "estocástico" if precision.endswith("sr") else "ao mais próximo"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hotspot3d", required=True)
    ap.add_argument("--fletcher", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    hs, fl = hotspot_rows(args.hotspot3d), fletcher_rows(args.fletcher)
    missing = [p for p in C.PRECISIONS["hotspot3d"] if p not in hs] + [p for p in C.PRECISIONS["fletcher"] if p not in fl]
    if missing:
        raise SystemExit(f"estratégias sem execução nos dados dados: {missing}")

    with open(args.hotspot3d) as f:
        columns = next(csv.reader(f))
    known = {c for _, _, group in COLUMN_GROUPS for c in group}
    unknown = [c for c in columns if c not in known]
    if unknown:
        raise SystemExit(f"colunas fora dos grupos: {unknown}")

    out = ["# 07 — Catálogo das estratégias de precisão e das métricas", "",
           "> Gerado por `analysis/strategy_catalog.py` a partir do que os programas registraram em execuções reais no tupi5",
           "> (RTX 4090). Não editar à mão. Decisões em `docs/06` (DEC-004, DEC-028, DEC-029).", "",
           f"**Total:** {len(hs)} estratégias no HotSpot3D e {len(fl)} no Fletcher, ou {len(hs) + len(fl)} combinações.", "",
           "Convenções dos nomes: `d` = forma de incremento (HotSpot3D), `z` = escala estática (Fletcher), `s` = só o armazenamento",
           "reduzido, `sr` = arredondamento estocástico, `q` = ponto fixo, `mbf16` = modelo em BF16. Em todas, o FP64 é a referência",
           "computacional, não a verdade física. Armazenar em FP8 não é calcular em FP8: as colunas separam as duas coisas.", "",
           "## HotSpot3D", "",
           "| Id | Armazenamento | Cálculo | Acumulação | Arredondamento | Forma | Com escala | B/célula | FP64 |",
           "|---|---|---|---|---|---|---|---:|---|"]
    for p in C.PRECISIONS["hotspot3d"]:
        r = hs[p]
        rounding = {"stochastic": "estocástico", "nearest": "ao mais próximo"}.get(r["rounding"], r["rounding"])
        form = {"delta": "incremento", "absolute": "absoluta"}.get(r["update_form"], r["update_form"])
        kind = {"native": "nativo", "emulated": "emulado", "n/a": "—"}.get(r["fp64_kind"], r["fp64_kind"])
        scaled = "sim" if r["storage_scaled"] == "True" else "não"
        out.append(f"| `{p}` | {r['precision_storage']} | {r['precision_compute']} | {r['precision_accumulation']} | {rounding} | {form} | "
                   f"{scaled} | {int(float(r['mem_storage_bytes_per_cell']))} | {kind} |")
    out += ["", "## Fletcher", "",
            "| Id | Campo | Tile | Cálculo | Acumulação | Modelo | Arredondamento | B/ponto no dispositivo | FMA contraído | FP64 |",
            "|---|---|---|---|---|---|---|---:|---|---|"]
    for p in C.PRECISIONS["fletcher"]:
        r = fl[p]
        c = r["cfg"]
        # dw32: emulado. Binários até 79cbfa3 registram n/a; corrigido depois, sem efeito numérico.
        kind = "emulado" if c["precision_compute"] == "dw32" else {"native": "nativo", "n/a": "—"}.get(c.get("fp64_kind"), c.get("fp64_kind"))
        per_point = r["mem"]["app_device_bytes"] / c["cells"]
        out.append(f"| `{p}` | {c['precision_storage']} | {c.get('precision_tile')} | {c['precision_compute']} | {c['precision_accumulation']} | "
                   f"{c['precision_model']} | {rounding_of(p)} | {per_point:.0f} | {'sim' if r['build']['fmad'] else 'não'} | {kind} |")
    out += ["", "## Métricas registradas em cada execução", "",
            f"`runs.csv` tem {len(columns)} colunas, com a tabela detalhada e os dados brutos ao lado de cada execução (`result.json`, `nvml_samples.csv`).", "",
            "| Grupo | O que responde | Colunas |", "|---|---|---|"]
    for name, what, group in COLUMN_GROUPS:
        listed = ", ".join(f"`{c}`" for c in group if c in columns)
        out.append(f"| {name} | {what} | {listed} |")
    out += ["", "## Métricas derivadas na análise", "",
            "Calculadas na Fase 2 (`analysis/`), a partir dos dados acima:", "",
            "- vazão em MSamples/s e GSamples/s (`cell_updates` dividido pelo tempo total e pela região de kernels) e speedup em relação ao FP64;",
            "- banda efetiva: tráfego mínimo × pontos ÷ região de kernels, e fração do pico teórico com o clock de memória observado;",
            "- redução de memória em relação ao FP64, na contagem da aplicação e no pico NVML;",
            "- fração do tempo em cópias, alocação e liberação; banda das cópias em GB/s;",
            "- limites de erro: discretização e `compare_fp`, com o critério global e o por plano (DEC-024);",
            "- dispersão e efeito de ordem: CV por célula, distância entre modos e correlação com o aquecimento;",
            "- distribuição por replicação (histogramas) e erro por ponto em relação ao FP64 (DEC-029);",
            "- erro relativo L2 ao longo da simulação (`propagation_error_by_step.csv`).", ""]
    with open(args.output, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"-> {args.output}: {len(hs)} + {len(fl)} estratégias, {len(columns)} colunas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
