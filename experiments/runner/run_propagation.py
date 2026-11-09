#!/usr/bin/env python3
"""Propagação do campo, por estratégia, para as figuras e os vídeos (DEC-029) — Fase 1.

Executa cada estratégia do Fletcher no modo validate com --state-every: a cada K passos, o solver grava os planos pelo
ponto da fonte e o volume interior (a cada S pontos) em <campanha>/<estratégia>/states/. A referência FP64 é uma das
estratégias e roda primeiro. Os tempos destas execuções não são comparáveis (timing_comparable = false) e não entram na
análise de desempenho. O estado é determinístico, por isso basta uma execução por estratégia.
"""
import argparse
import csv
import glob
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-dir", required=True)
    ap.add_argument("--workload-id", required=True)
    ap.add_argument("--precisions", default="all", help="lista, all (catálogo histórico), ou all-v2 (inclui DEC-034)")
    ap.add_argument("--include-q",action="store_true",help="Fletcher: amostra também o campo q")
    ap.add_argument("--rounding-seed",type=int,default=0)
    ap.add_argument("--every", type=int, required=True, help="passos entre amostras")
    ap.add_argument("--stride", type=int, default=2, help="espaçamento do volume, em pontos")
    ap.add_argument("--device", default="0")
    ap.add_argument("--output-root", default=os.path.join(C.ROOT, "data", "raw"))
    ap.add_argument("--campaign-id")
    args = ap.parse_args()

    catalog = C.load_workloads(C.workload_catalogs())
    w = catalog[args.workload_id]
    if args.include_q and w["application"]!="fletcher":raise SystemExit("--include-q só existe no Fletcher")
    if not 0<=args.rounding_seed<2**64:raise SystemExit("rounding-seed deve ser uint64")
    known = C.ALL_PRECISIONS[w["application"]]
    precisions = list(C.PRECISIONS[w["application"]]) if args.precisions=="all" else list(known) if args.precisions=="all-v2" else [p for p in args.precisions.split(",") if p]
    if any(p not in known for p in precisions):
        raise SystemExit(f"estratégias conhecidas: {known}")
    precisions = [C.REFERENCE] + [p for p in precisions if p != C.REFERENCE]
    build = os.path.abspath(args.build_dir)
    host = socket.gethostname()
    camp_id = args.campaign_id or f"propagation_{host}_{C.utcnow().replace(':', '').replace('-', '')[:15]}Z"
    camp = os.path.join(os.path.abspath(args.output_root), camp_id)
    if os.path.exists(camp):
        raise SystemExit(f"campanha já existe: {camp}")
    os.makedirs(camp)
    C.write_json(os.path.join(camp, "campaign.json"), {
        "campaign_id": camp_id, "kind": "propagation", "hostname": host, "created_utc": C.utcnow(),
        "workload": w, "precisions": precisions, "reference": C.REFERENCE, "every": args.every, "stride": args.stride,
        "include_q":args.include_q,"rounding_seed":args.rounding_seed,
        "git": C.git_state(), "build_git": C.build_git_info(build), "environment": C.environment_identity(),
        "device_index": args.device, "device_uuid": C.device_uuid(args.device), "fixed_env": C.BASE_ENV, "argv": sys.argv})
    C.collect_environment(os.path.join(camp, "environment"), build)
    env = C.run_env()

    fields = ["precision", "status", "exit_code", "runner_wall_s", "samples", "sample_bytes", "binary_sha256",
              "final_state_sha256", "precision_storage", "precision_compute", "precision_model", "dtype", "q_samples"]
    with open(os.path.join(camp, "runs.csv"), "w", newline="") as f, open(os.path.join(camp, "states.sha256"), "w") as hashes:
        wr = csv.DictWriter(f, fieldnames=fields)
        wr.writeheader()
        for p in precisions:
            d = os.path.join(camp, p)
            cmd = C.command(build, w, p, d, f"{camp_id}-{p}", args.device, mode="validate", nvml_ms=0,
                            extra=["--state-every", args.every, "--state-stride", args.stride,"--rounding-seed",args.rounding_seed]+(["--save-q"] if args.include_q else []))
            rec = C.run_process(cmd, d, None, env)
            C.write_json(os.path.join(d, "run.json"), rec)
            row = {"precision": p, "exit_code": rec["exit_code"], "runner_wall_s": f"{rec['runner_wall_s']:.3f}",
                   "binary_sha256": C.sha256(C.executable(build, w["application"], p))}
            row["status"] = "ok" if rec["exit_code"] == 0 else ("resource_unavailable" if rec["exit_code"] == 5 else "failed")
            samples = sorted(glob.glob(os.path.join(d, "states", "step_*.bin")))
            row["samples"] = len(samples)
            row["sample_bytes"] = sum(os.path.getsize(s) for s in samples)
            q_samples=sorted(glob.glob(os.path.join(d,"states_q","step_*.bin")));row["q_samples"]=len(q_samples)
            for s in samples+q_samples:
                hashes.write(f"{C.sha256(s)}  {os.path.relpath(s, camp)}\n")
            if rec["exit_code"] == 0:
                r = C.load_json(os.path.join(d, "result.json"))
                cfg = r["config"]
                row.update(precision_storage=cfg.get("precision_storage"), precision_compute=cfg.get("precision_compute"),
                           precision_model=cfg.get("precision_model"), dtype=r["output"].get("dtype"),
                           final_state_sha256=C.sha256(os.path.join(d, "final_state.bin")))
            wr.writerow(row)
            f.flush()
            hashes.flush()
            print(f"{C.utcnow()} {p}: {row['status']}, {row['samples']} amostras, {row['runner_wall_s']} s", flush=True)
    C.collect_environment(os.path.join(camp, "environment_end"), build)
    print(f"-> {camp}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
