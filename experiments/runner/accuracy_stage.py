#!/usr/bin/env python3
"""Medições de acurácia de um experimento (DEC-031) — Fase 1, antes da campanha de desempenho e sem medir tempo.

Reúne, numa etapa que pode ser retomada, as medições que dependem de execuções próprias:
  limits      limites de discretização (dt, dt/2, dt/4) de cada carga do experimento (error_limits.py);
  evolution   erro ao longo do tempo de todas as estratégias do HotSpot3D na carga longa do Rodinia, guardando o estado
              final para as imagens do campo (accuracy_evolution.py --keep-final);
  fixed_steps o mesmo erro com o mesmo número de passos em domínios diferentes, para separar o efeito do domínio do efeito do
              número de passos, que na campanha de desempenho variam juntos;
  propagation amostras do campo de todas as estratégias do Fletcher (run_propagation.py).

Uma etapa concluída não se repete numa retomada. Uma falha fica registrada em accuracy_stage/report.csv e não impede as
seguintes nem a campanha de desempenho; o código de saída indica se alguma falhou.
"""
import argparse
import csv
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FULL_FIXED_STEPS = (("hs3d-c120", 1000, 200), ("hs3d-c248", 1000, 200), ("hs3d-c504", 1000, 200))


def design_workloads(path):
    return sorted({r["workload_id"] for r in C.read_csv(path)})


def plan(args):
    """Etapas como (nome, script, argumentos), na ordem em que rodam."""
    limits = [a for w in design_workloads(args.design) for a in ("--workload-id", w)]
    if args.set == "smoke":
        return [("limits", "error_limits.py", ["--workload-id", "hs3d-c120", "--workload-id", "fl-tti-c120-a16-t0.5"]),
                ("evolution", "accuracy_evolution.py", ["--workload-id", "hs3d-c120", "--precisions", "fp32,q32d,fp16dsr", "--steps", "200",
                                                        "--checkpoint-every", "100", "--keep-final"]),
                ("propagation", "run_propagation.py", ["--workload-id", "fl-tti-c120-a16-t0.5", "--precisions", "fp32,fp16s", "--every", "100", "--stride", "2"])]
    steps = [("limits", "error_limits.py", limits),
             ("evolution", "accuracy_evolution.py", ["--workload-id", "hs3d-512x512x8-s20000", "--precisions", "all", "--checkpoint-every", "1000", "--keep-final"])]
    for wid, n_steps, every in FULL_FIXED_STEPS:
        steps.append((f"fixed_steps_{wid}", "accuracy_evolution.py", ["--workload-id", wid, "--precisions", "all", "--steps", str(n_steps), "--checkpoint-every", str(every)]))
    steps.append(("propagation", "run_propagation.py", ["--workload-id", "fl-tti-c248-a16-t0.5", "--precisions", "all", "--every", "5", "--stride", "2"]))
    return steps


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-dir", required=True)
    ap.add_argument("--design", required=True, help="desenho da campanha: define as cargas dos limites de discretização")
    ap.add_argument("--set", choices=("full", "smoke"), default="full")
    ap.add_argument("--stop-file", help="se existir, nenhuma etapa nova começa")
    ap.add_argument("--output-root", default=os.path.join(C.ROOT, "data", "raw"))
    ap.add_argument("--step-timeout-s", type=float, default=4 * 3600)
    args = ap.parse_args()

    home = os.path.join(os.path.abspath(args.output_root), "accuracy_stage")
    os.makedirs(home, exist_ok=True)
    report = os.path.join(home, "report.csv")
    failed = 0
    for name, script, step_args in plan(args):
        done = os.path.join(home, f"{name}.done")
        if os.path.exists(done):
            print(f"[{C.utcnow()}] {name}: já concluída", flush=True)
            continue
        if args.stop_file and os.path.exists(args.stop_file):
            print(f"[{C.utcnow()}] parada pedida antes de {name}", flush=True)
            break
        attempt = 1
        while os.path.exists(os.path.join(args.output_root, f"accuracy_{name}_a{attempt}")):
            attempt += 1
        campaign = f"accuracy_{name}_a{attempt}"
        cmd = [sys.executable, os.path.join(HERE, script), "--build-dir", args.build_dir, *step_args, "--campaign-id", campaign, "--output-root", args.output_root]
        start = C.utcnow()
        print(f"[{start}] {name}: {' '.join(cmd)}", flush=True)
        with open(os.path.join(home, f"{name}_a{attempt}.log"), "w") as log:
            try:
                code = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=args.step_timeout_s).returncode
            except subprocess.TimeoutExpired:
                code = "timeout"
        new = not os.path.exists(report)
        with open(report, "a", newline="") as f:
            wr = csv.writer(f)
            if new:
                wr.writerow(["step", "attempt", "campaign", "start_utc", "end_utc", "exit_code"])
            wr.writerow([name, attempt, campaign, start, C.utcnow(), code])
        print(f"[{C.utcnow()}] {name}: código {code}", flush=True)
        if code == 0:
            open(done, "w").close()
        else:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
