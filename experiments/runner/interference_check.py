#!/usr/bin/env python3
"""Diagnóstico de interferência na GPU — Fase 1 (coleta).

Executa o HotSpot3D adaptado com um evento CUDA por passo (--per-step-events) em execuções longas e grava os
dados brutos em data/raw/<campanha>/. Numa GPU sem outros contextos ativos a duração por passo é estável;
preempções por outros contextos (por exemplo, o ambiente gráfico quando a GPU também controla monitores)
aparecem como passos isolados muito mais longos. Processos gráficos não aparecem na verificação de
concorrência do runner, que só enxerga processos de computação; por isso este diagnóstico complementa as
campanhas, na máquina local e nos nós do cluster.

Fatores: aquecimento por tempo antes da região medida (DEC-020; 0 mostra a transição de clock, o valor da
plataforma verifica que a região medida começa em regime) e intervalo de amostragem NVML (0 = desligada).
Os processos são fixados nas mesmas CPUs que o runner usaria (DEC-021). Ordem fixa e intercalada por
repetição (diagnóstico do ambiente, não comparação de tratamentos).
A detecção de picos é feita na Fase 2 (analysis/hotspot3d_pilot.Rmd, parâmetro interference).
"""
import argparse
import csv
import os
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-dir", required=True)
    ap.add_argument("--workload-id", default="hs3d-512x512x8-s100")
    ap.add_argument("--workloads", default=os.path.join(C.ROOT, "experiments", "workloads", "hotspot3d", "workloads.csv"))
    ap.add_argument("--precisions", default="fp32,fp64")
    ap.add_argument("--warmup-ms-levels", default="0,1000", help="níveis do aquecimento por tempo, em ms")
    ap.add_argument("--nvml-intervals-ms", default="20", help="níveis do intervalo NVML em ms (0 = desligada)")
    ap.add_argument("--cpu-affinity", default="auto", help='"auto", "none" ou lista separada por vírgula')
    ap.add_argument("--steps", type=int, default=6000,
                    help="sobrescreve os passos do workload; a execução deve durar bem mais que a transição de clock")
    ap.add_argument("--repetitions", type=int, default=3)
    ap.add_argument("--sleep-s", type=float, default=2.0, help="pausa entre execuções")
    ap.add_argument("--device", default="0")
    ap.add_argument("--output-root", default=os.path.join(C.ROOT, "data", "raw"))
    ap.add_argument("--campaign-id")
    args = ap.parse_args()

    w = dict({x["workload_id"]: x for x in C.read_csv(args.workloads)}[args.workload_id])
    w["steps"] = str(args.steps)
    precisions = [p for p in args.precisions.split(",") if p]
    if any(p not in C.PRECISIONS["hotspot3d"] for p in precisions):
        raise SystemExit(f"estratégias do HotSpot3D: {C.PRECISIONS['hotspot3d']}")
    nvml_levels = [int(x) for x in args.nvml_intervals_ms.split(",") if x]
    warmup_levels = [int(x) for x in args.warmup_ms_levels.split(",") if x]
    spec = args.cpu_affinity if args.cpu_affinity in ("auto", "none") else [int(c) for c in args.cpu_affinity.split(",")]
    cpus = C.resolve_cpus(spec, args.device)
    exe = os.path.join(os.path.abspath(args.build_dir), "hotspot3d")
    host = socket.gethostname()
    camp_id = args.campaign_id or f"interference_{host}_{C.utcnow().replace(':', '').replace('-', '')[:15]}Z"
    camp = os.path.join(os.path.abspath(args.output_root), camp_id)
    if os.path.exists(camp):
        raise SystemExit(f"campanha já existe: {camp}")
    os.makedirs(camp)
    uuid = C.device_uuid(args.device)
    C.write_json(os.path.join(camp, "campaign.json"), {
        "campaign_id": camp_id, "kind": "interference_check", "hostname": host, "created_utc": C.utcnow(),
        "workload": w, "precisions": precisions, "nvml_intervals_ms": nvml_levels, "warmup_ms_levels": warmup_levels,
        "cpu_affinity": cpus, "repetitions": args.repetitions,
        "sleep_s": args.sleep_s, "binary_sha256": C.sha256(exe), "git": C.git_state(),
        "build_git": C.build_git_info(os.path.abspath(args.build_dir)), "environment": C.environment_identity(),
        "device_index": args.device,
        "device_uuid": uuid, "fixed_env": C.BASE_ENV, "argv": sys.argv})
    C.collect_environment(os.path.join(camp, "environment", "start"), args.build_dir)
    C.write_json(os.path.join(camp, "environment", "controls_start.json"), C.controls_status(args.device))
    env = C.run_env()

    fields = ["order", "repetition", "precision", "warmup_ms", "nvml_interval_ms", "steps", "run_id", "run_dir",
              "exit_code", "timed_out", "start_utc", "end_utc", "runner_wall_s", "start_temp_c", "cpu_affinity",
              "concurrent_apps_before", "concurrent_apps_after", "contaminated"]
    with open(os.path.join(camp, "runs.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=fields)
        wr.writeheader()
        order = 0
        conditions = [(wu, nvml, p) for wu in warmup_levels for nvml in nvml_levels for p in precisions]
        for rep in range(1, args.repetitions + 1):
            for wu, nvml, p in conditions:
                order += 1
                run_id = f"{camp_id}-{order:03d}"
                rdir = os.path.join(camp, "runs", f"{order:03d}_{p}_w{wu}_nvml{nvml}_r{rep}")
                time.sleep(args.sleep_s)
                before = C.compute_apps(uuid)
                temp = C.gpu_temperature(uuid)
                cmd = [exe, "--precision", p, *C.workload_args(w), "--mode", "benchmark", "--per-step-events",
                       "--warmup-ms", str(wu), "--nvml-interval-ms", str(nvml), "--no-save-final",
                       "--output-dir", rdir, "--run-id", run_id, "--device", args.device]
                rec = C.run_process(cmd, rdir, None, env, cpus)
                after = C.compute_apps(uuid)
                wr.writerow({
                    "order": order, "repetition": rep, "precision": p, "warmup_ms": wu, "nvml_interval_ms": nvml,
                    "steps": args.steps, "run_id": run_id, "run_dir": os.path.relpath(rdir, camp),
                    "exit_code": rec["exit_code"], "timed_out": rec["timed_out"], "start_utc": rec["start_utc"],
                    "end_utc": rec["end_utc"], "runner_wall_s": f"{rec['runner_wall_s']:.6f}",
                    "start_temp_c": "" if temp is None else temp, "cpu_affinity": ",".join(map(str, cpus or [])),
                    "concurrent_apps_before": "" if before is None else len(before),
                    "concurrent_apps_after": "" if after is None else len(after),
                    "contaminated": bool(before) or bool(after)})
                f.flush()
                print(f"[{C.utcnow()}] #{order} {p} aquecimento={wu} ms nvml={nvml} ms rep {rep}: código "
                      f"{rec['exit_code']}", flush=True)
    C.collect_environment(os.path.join(camp, "environment", "end"), args.build_dir)
    C.write_json(os.path.join(camp, "environment", "controls_end.json"), C.controls_status(args.device))
    with open(os.path.join(camp, "MANIFEST.sha256"), "w") as man:
        for dirpath, _, files in sorted(os.walk(camp)):
            for name in sorted(files):
                if name != "MANIFEST.sha256":
                    full = os.path.join(dirpath, name)
                    man.write(f"{C.sha256(full)}  {os.path.relpath(full, camp)}\n")
    print(f"-> {camp}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
