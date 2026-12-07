#!/usr/bin/env python3
"""V23 · análise dos diagnósticos das revisões (protocolo em validations/review-diagnostics/protocolo.md).

Uso: review-diagnostics-analyze.py EVIDENCIA X1_GRADE SAIDA

EVIDENCIA é o diretório do passo (v23-JOB-STEP), conferido pelo MANIFEST.sha256 antes da leitura. X1_GRADE é a tabela
grade_em.csv da edição do X1, usada na checagem de reprodução do item c. SAIDA recebe as tabelas derivadas e um
resumo em Markdown. Só usa a biblioteca padrão; as regras de validade e de leitura são as do protocolo.
"""

import csv
import hashlib
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

TARGET_KHZ = {"base": 2100000, "low": 1200000}
CPUS = (12, 13, 14, 15)
LIMIT_K = 0.001
REPRO_TOL = 1e-9
SERIES_X1 = {"state-sr": ("state", "SR"), "increment-sr": ("increment", "SR"), "increment-rn": ("increment", "RN")}


def verify_manifest(root):
    bad = []
    for line in (root / "MANIFEST.sha256").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        path = root / name.strip().removeprefix("./")
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            bad.append(name)
    if bad:
        raise SystemExit(f"Manifesto não confere em {len(bad)} arquivos, por exemplo {bad[:3]}")


def read_csv(path):
    with open(path, newline="") as stream:
        return list(csv.DictReader(stream))


RATIO_FIELDS = ("estimand", "arm", "implementation", "grid", "graph", "n", "median", "min", "max", "reading")


def write_csv(path, rows, fields=None):
    fields = fields or (list(rows[0]) if rows else list(RATIO_FIELDS))
    with open(path, "w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def trials(root):
    lock = int((root / "gpu-lock.txt").read_text().split()[1])
    rows = []
    for row in read_csv(root / "timing.csv"):
        result = json.loads((root / row["run_dir"] / "result.json").read_text()) if row["exit_code"] == "0" else {}
        timing, nvml = result.get("timing", {}), result.get("nvml", {})
        target = TARGET_KHZ[row["arm"]]
        freqs = [int(row[f"cpu{c}_khz_{when}"]) for c in CPUS for when in ("before", "after")
                 if row[f"cpu{c}_khz_{when}"] not in ("", "None")]
        cpu_ok = bool(freqs) and all(abs(f - target) <= 0.03 * target for f in freqs)
        clock_min, clock_max = nvml.get("sm_clock_min_mhz"), nvml.get("sm_clock_max_mhz")
        clock_ok = clock_min is not None and clock_max is not None and clock_min >= 0.99 * lock and clock_max <= lock * 1.01
        rows.append({**{k: row[k] for k in ("block", "arm", "order", "implementation", "grid", "graph")},
                     "exit_code": row["exit_code"], "kernel": result.get("config", {}).get("kernel"),
                     "kernel_time_per_sim_s": timing.get("kernel_time_per_sim_s"),
                     "kernel_region_s": timing.get("kernel_region_s"),
                     "kernel_region_host_s": timing.get("kernel_region_host_s"),
                     "repetitions": timing.get("repetitions"), "host_user_s": result.get("host_usage", {}).get("user_s"),
                     "sm_clock_min_mhz": clock_min, "sm_clock_max_mhz": clock_max,
                     "power_mean_w": (nvml.get("power_mean_mw") or 0) / 1000 or None,
                     "temp_mean_c": nvml.get("temp_mean_c"), "clock_event_reasons_union": nvml.get("clock_event_reasons_union"),
                     "power_capped": bool((nvml.get("clock_event_reasons_union") or 0) & 4),
                     "mem_clock_min_mhz": nvml.get("mem_clock_min_mhz"), "mem_clock_max_mhz": nvml.get("mem_clock_max_mhz"),
                     "cpu_khz_min": min(freqs) if freqs else None, "cpu_khz_max": max(freqs) if freqs else None,
                     "valid_cpu": cpu_ok, "valid_clock": clock_ok,
                     "valid": row["exit_code"] == "0" and cpu_ok and clock_ok,
                     "final_checksum": result.get("output", {}).get("final_checksum")})
    return lock, rows


def summarize(values):
    values = [v for v in values if v is not None]
    if not values:
        return {"n": 0, "median": None, "min": None, "max": None}
    return {"n": len(values), "median": statistics.median(values), "min": min(values), "max": max(values)}


def ratios(rows, only_valid):
    time = {(int(r["block"]), r["implementation"], r["grid"], r["graph"]): float(r["kernel_time_per_sim_s"])
            for r in rows if r["kernel_time_per_sim_s"] is not None and (r["valid"] or not only_valid)}
    arm = {int(r["block"]): r["arm"] for r in rows}
    out = defaultdict(list)

    def ratio(a, b):
        return time[a] / time[b] if a in time and b in time else None

    for (block, impl, grid, graph) in list(time):
        if graph == "0":
            out[("G graph on/off", arm[block], impl, grid, "-")].append(ratio((block, impl, grid, "1"), (block, impl, grid, "0")))
        if impl == "fp32":
            out[("K fp32mixed/fp32", arm[block], "-", grid, graph)].append(
                ratio((block, "fp32mixed", grid, graph), (block, "fp32", grid, graph)))
            out[("bf16/fp32", arm[block], "-", grid, graph)].append(ratio((block, "bf16", grid, graph), (block, "fp32", grid, graph)))
            out[("bf16/fp32mixed", arm[block], "-", grid, graph)].append(
                ratio((block, "bf16", grid, graph), (block, "fp32mixed", grid, graph)))
        if arm.get(block) == "low":
            out[("C low/base", "pair", impl, grid, graph)].append(ratio((block, impl, grid, graph), (block - 1, impl, grid, graph)))
    table = []
    for (name, arm_label, impl, grid, graph), values in sorted(out.items()):
        s = summarize(values)
        table.append({"estimand": name, "arm": arm_label, "implementation": impl, "grid": grid, "graph": graph, **s,
                      "reading": reading(s["median"])})
    return table


def reading(value):
    if value is None:
        return "indeterminado"
    gap = abs(value - 1)
    return "desprezível" if gap < 0.01 else "pequeno" if gap < 0.05 else "relevante"


def horizon(root, grade):
    rows = read_csv(root / "horizon.csv")
    x1 = {}
    for g in read_csv(grade):
        if g["application"] == "hotspot3d" and g["e"] == "5" and g["specials"] == "IEEE":
            grid = 512 if g["workload_id"].startswith("hs3d-512") else 1024
            x1[(g["component"], g["rounding"], int(g["m"]), grid, g["rounding_seed"])] = float(g["error"])
    repro = []
    for r in rows:
        if r["step"] != "5000" or r["max_abs_error"] in ("", None):
            continue
        component, rounding = SERIES_X1[r["series"]]
        key = (component, rounding, int(r["m"]), int(r["grid"]), r["seed"])
        reference = x1.get(key)
        if reference is None and rounding == "RN":  # RN é determinístico: qualquer semente do X1 vale
            reference = next((v for k, v in x1.items() if k[:4] == key[:4]), None)
        ours = float(r["max_abs_error"])
        repro.append({"series": r["series"], "m": r["m"], "grid": r["grid"], "seed": r["seed"], "v23_step5000": ours,
                      "x1_final": reference,
                      "relative_difference": None if reference is None else abs(ours - reference) / max(abs(reference), 1e-300),
                      "reproduced": None if reference is None else
                      abs(ours - reference) <= REPRO_TOL * max(abs(reference), 1e-300)})
    transitions = []
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r["max_abs_error"] not in ("", None):
            by[(r["series"], r["grid"], int(r["step"]))][int(r["m"])].append(float(r["max_abs_error"]))
    for (series, grid, step), per_m in sorted(by.items()):
        ms = sorted(per_m)
        all_ok = [m for m in ms if all(e <= LIMIT_K for e in per_m[m])]
        any_ok = [m for m in ms if any(e <= LIMIT_K for e in per_m[m])]
        slopes = []
        for a, b in zip(ms, ms[1:]):
            ea, eb = statistics.median(per_m[a]), statistics.median(per_m[b])
            slopes.append(f"{a}->{b}:{math.log2(eb / ea):+.2f}" if ea > 0 and eb > 0 else f"{a}->{b}:NA")
        transitions.append({"series": series, "grid": grid, "step": step, "m_window": f"{ms[0]}-{ms[-1]}",
                            "smallest_m_all_seeds": all_ok[0] if all_ok else f">{ms[-1]}",
                            "smallest_m_any_seed": any_ok[0] if any_ok else f">{ms[-1]}",
                            "median_error_by_m": " ".join(f"{m}:{statistics.median(per_m[m]):.3g}" for m in ms),
                            "local_log2_slopes": " ".join(slopes)})
    return rows, repro, transitions


def markdown(path, lock, trial_rows, ratio_rows, repro, transitions, root):
    valid = sum(r["valid"] for r in trial_rows)
    lines = ["# V23: resumo gerado por código", "",
             f"Evidência `{root.name}`; trava gráfica pedida {lock} MHz; clock SM alcançado de "
             f"{min(r['sm_clock_min_mhz'] for r in trial_rows if r['sm_clock_min_mhz'])} a "
             f"{max(r['sm_clock_max_mhz'] for r in trial_rows if r['sm_clock_max_mhz'])} MHz; "
             f"{sum(r['power_capped'] for r in trial_rows)} ensaios com limite de potência; "
             f"{valid} de {len(trial_rows)} ensaios válidos pelo protocolo.",
             "", "## Razões de tempo de kernel por simulação (todos os ensaios)", "",
             "| Estimando | Braço | Implementação | Malha | Grafo | n | Mediana | Mín. | Máx. | Leitura |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in ratio_rows:
        fmt = lambda v: "" if v is None else f"{v:.4f}"
        lines.append(f"| {r['estimand']} | {r['arm']} | {r['implementation']} | {r['grid']} | {r['graph']} | {r['n']} | "
                     f"{fmt(r['median'])} | {fmt(r['min'])} | {fmt(r['max'])} | {r['reading']} |")
    checked = [r for r in repro if r["reproduced"] is not None]
    ok = sum(bool(r["reproduced"]) for r in checked)
    lines += ["", f"## Item c: reprodução do X1 em 5.000 passos: {ok} de {len(checked)} "
              f"({len(repro) - len(checked)} sem ponto correspondente no X1)", "",
              "## Transições por horizonte (limite de 0,001 K)", "",
              "| Série | Malha | Passo | Janela de M | Menor M (todas) | Menor M (alguma) | Erro mediano por M | Inclinações locais |",
              "|---|---|---|---|---|---|---|---|"]
    for t in transitions:
        lines.append(f"| {t['series']} | {t['grid']} | {t['step']} | {t['m_window']} | {t['smallest_m_all_seeds']} | "
                     f"{t['smallest_m_any_seed']} | {t['median_error_by_m']} | {t['local_log2_slopes']} |")
    path.write_text("\n".join(lines) + "\n")


def main():
    root, grade, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    verify_manifest(root)
    out.mkdir(parents=True, exist_ok=True)
    lock, trial_rows = trials(root)
    write_csv(out / "trials.csv", trial_rows)
    ratio_rows = ratios(trial_rows, only_valid=False)
    write_csv(out / "ratios.csv", ratio_rows)
    write_csv(out / "ratios-valid-only.csv", ratios(trial_rows, only_valid=True))
    write_csv(out / "graph-check.csv", read_csv(root / "graph-check.csv"))
    horizon_rows, repro, transitions = horizon(root, grade)
    write_csv(out / "horizon.csv", horizon_rows)
    write_csv(out / "reproduction-x1.csv", repro)
    write_csv(out / "transitions.csv", transitions)
    markdown(out / "summary.md", lock, trial_rows, ratio_rows, repro, transitions, root)
    checked = [r for r in repro if r["reproduced"] is not None]
    print(f"{len(trial_rows)} ensaios, {len(ratio_rows)} razões, {sum(bool(r['reproduced']) for r in checked)}/{len(checked)} reproduzidos")


if __name__ == "__main__":
    main()
