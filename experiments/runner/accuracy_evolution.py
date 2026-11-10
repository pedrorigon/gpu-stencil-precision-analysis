#!/usr/bin/env python3
"""Evolução temporal do erro (métrica 12 da Etapa 1; docs/05 §4.5) — Fase 1.

Para um workload do HotSpot3D (o Fletcher não grava checkpoints), executa a referência FP64 e cada estratégia
candidata no modo validate com checkpoints a cada K passos, compara cada par de checkpoints sincronizados
(mesmo passo; formato, escala e deslocamento lidos do descritor de cada checkpoint) com stencil_compare e grava
data/raw/<campanha>/accuracy_evolution.csv. Os resultados numéricos são determinísticos (estados idênticos
bit a bit entre execuções; tests/correctness/test_hotspot3d_modes.py), por isso uma execução por precisão
basta — replicação é necessária para tempos, não para estes erros.
Os checkpoints são apagados após a comparação (hashes preservados em checkpoints.sha256).

Experimento unificado (DEC-038/039): aceita as estratégias do catálogo inteiro (common.ALL_PRECISIONS; "all" continua
sendo a lista histórica, para os desenhos antigos) e --rounding-seed, a semente das estratégias com arredondamento
estocástico, repassada a cada candidata. Cada estratégia tem seu resultado em strategies.csv: uma que falha, ou que não
alcança o domínio (código 6) ou a memória (código 5), não interrompe as demais. Código de saída 1 se alguma falhou de fato.
"""
import argparse
import csv
import os
import shutil
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

METRICS = ["relative_l2_error", "diff_l2_norm", "reference_l2_norm", "max_abs_error", "rmse", "mean_abs_error",
           "reference_max_abs", "max_abs_error_rel_reference_max", "ulp_max", "ulp_mean", "ulp_p50", "ulp_p95", "ulp_p99", "ulp_percentiles_exact", "ulp_zero_count",
           "nonfinite_candidate", "nonfinite_reference", "bitwise_equal"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-dir", required=True)
    ap.add_argument("--workload-id", required=True)
    ap.add_argument("--workloads", action="append", help="catálogo (repetível); padrão: todos os de experiments/workloads/")
    ap.add_argument("--precisions", default="fp32", help="lista separada por vírgula, ou all (a referência é sempre fp64)")
    ap.add_argument("--keep-final", action="store_true",
                    help="guarda o último checkpoint de cada estratégia em fields/, para as imagens do campo (Fase 2)")
    ap.add_argument("--checkpoint-every", type=int, required=True)
    ap.add_argument("--steps", type=int, help="sobrescreve o número de passos do workload")
    ap.add_argument("--device", default="0")
    ap.add_argument("--output-root", default=os.path.join(C.ROOT, "data", "raw"))
    ap.add_argument("--campaign-id")
    ap.add_argument("--rounding-seed", type=int, default=0,
                    help="semente do arredondamento estocástico das candidatas (a referência FP64 não a usa)")
    args = ap.parse_args()
    if not 0 <= args.rounding_seed < 2 ** 64:
        ap.error("--rounding-seed fora de [0, 2^64)")

    catalogs = args.workloads or C.workload_catalogs()
    w = dict(C.load_workloads(catalogs)[args.workload_id])
    if args.steps is not None:
        w["steps"] = str(args.steps)
    # A referência FP64 nunca é candidata dela mesma: na lista do experimento unificado ela vem junto das outras, e
    # rodá-la de novo no mesmo diretório apagaria os checkpoints da referência (DEC-039).
    listed = C.PRECISIONS["hotspot3d"] if args.precisions == "all" else args.precisions.split(",")
    precisions = [p for p in listed if p and p != C.REFERENCE]
    if w["application"] != "hotspot3d" or any(p not in C.ALL_PRECISIONS["hotspot3d"] for p in precisions):
        raise SystemExit(f"workload do HotSpot3D e estratégias em {C.ALL_PRECISIONS['hotspot3d']}")
    build = os.path.abspath(args.build_dir)
    exe = C.executable(build, "hotspot3d", C.REFERENCE)
    cells = int(w["nx"]) * int(w["ny"]) * int(w["nz"])
    steps = int(w["steps"])
    n_ck = steps // args.checkpoint_every + 1 + (steps % args.checkpoint_every != 0)
    # Pico de disco: todos os checkpoints da referência e de uma estratégia candidata coexistem.
    need = cells * n_ck * (8 + max(C.STATE_BYTES.get(p, 2) for p in precisions)) + cells * 8
    host = socket.gethostname()
    camp_id = args.campaign_id or f"accuracy_{args.workload_id}_{host}_{C.utcnow().replace(':', '').replace('-', '')[:15]}Z"
    camp = os.path.join(os.path.abspath(args.output_root), camp_id)
    if os.path.exists(camp):
        raise SystemExit(f"campanha já existe: {camp}")
    os.makedirs(camp)
    free = shutil.disk_usage(camp).free
    if need > 0.8 * free:
        shutil.rmtree(camp)
        raise SystemExit(f"espaço insuficiente: ~{need / 2**30:.2f} GiB necessários, {free / 2**30:.2f} GiB livres "
                         f"(aumente --checkpoint-every ou use outro --output-root)")

    for catalog in catalogs:
        shutil.copy2(catalog, os.path.join(camp, f"{os.path.basename(os.path.dirname(os.path.abspath(catalog)))}_{os.path.basename(catalog)}"))
    C.write_json(os.path.join(camp, "campaign.json"), {
        "campaign_id": camp_id, "kind": "accuracy_evolution", "hostname": host, "created_utc": C.utcnow(),
        "workload": w, "precisions": precisions, "reference": "fp64", "checkpoint_every": args.checkpoint_every,
        "rounding_seed": args.rounding_seed,
        "binary_sha256": C.sha256(exe), "git": C.git_state(), "build_git": C.build_git_info(build),
        "environment": C.environment_identity(), "device_index": args.device,
        "device_uuid": C.device_uuid(args.device), "fixed_env": C.BASE_ENV, "argv": sys.argv})
    C.collect_environment(os.path.join(camp, "environment"), build)
    env = C.run_env()

    fields = os.path.join(camp, "fields")

    def keep_field(path, precision):
        """Guarda o estado final e seu descritor; o hash já foi registrado em checkpoints.sha256."""
        os.makedirs(fields, exist_ok=True)
        shutil.copy2(path, os.path.join(fields, f"{precision}.bin"))
        descriptor = os.path.splitext(path)[0] + ".json"
        if os.path.exists(descriptor):
            shutil.copy2(descriptor, os.path.join(fields, f"{precision}.json"))

    def run(precision):
        """Uma execução com checkpoints; devolve (diretório, código de saída, passos dos checkpoints ou None)."""
        d = os.path.join(camp, precision)
        cmd = [exe, "--precision", precision, *C.workload_args(w), "--mode", "validate", "--checkpoint-every",
               str(args.checkpoint_every), "--output-dir", d, "--run-id", f"{camp_id}-{precision}", "--device",
               args.device, "--nvml-interval-ms", "0", "--no-save-final"]
        if precision != C.REFERENCE:
            cmd += ["--rounding-seed", str(args.rounding_seed)]
        rec = C.run_process(cmd, d, None, env)
        if rec["exit_code"] != 0:
            return d, rec["exit_code"], None
        return d, 0, C.load_json(os.path.join(d, "result.json"))["output"]["checkpoint_steps"]

    ref_dir, ref_code, ref_steps = run("fp64")
    if ref_code != 0:
        raise SystemExit(f"falha na referência fp64 (código {ref_code}); ver {ref_dir}/stderr.txt")
    out_csv = os.path.join(camp, "accuracy_evolution.csv")
    outcomes = []
    with open(out_csv, "w", newline="") as f, open(os.path.join(camp, "checkpoints.sha256"), "w") as hashes:
        wr = csv.writer(f)
        wr.writerow(["workload_id", "precision", "step", *METRICS])
        for p in precisions:
            cand_dir, code, cand_steps = run(p)
            # Domínio ou memória fora do alcance são resultados da estratégia (DEC-028/038), não falhas.
            status = {0: "ok", 5: "resource_unavailable", 6: "domain_unsupported"}.get(code, "failed")
            if status == "ok" and cand_steps != ref_steps:
                status = "checkpoints_mismatch"
            outcomes.append({"precision": p, "status": status, "exit_code": code,
                             "checkpoints": len(cand_steps or []), "run_dir": p})
            if status != "ok":
                # Checkpoints de uma execução que não terminou não entram na comparação nem ficam no disco.
                shutil.rmtree(os.path.join(cand_dir, "checkpoints"), ignore_errors=True)
                print(f"{p}: {status} (código {code}); ver {cand_dir}/stderr.txt", flush=True)
                continue
            for s in cand_steps:
                name = f"step_{s:08d}.bin"
                cand = os.path.join(cand_dir, "checkpoints", name)
                ref = os.path.join(ref_dir, "checkpoints", name)
                m = C.compare_states(build, ref, cand, os.path.join(cand_dir, f"accuracy_{s:08d}.json"))
                wr.writerow([args.workload_id, p, s, *[m.get(k, "") for k in METRICS]])
                hashes.write(f"{C.sha256(cand)}  {p}/checkpoints/{name}\n")
                if args.keep_final and s == cand_steps[-1]:
                    keep_field(cand, p)
                os.remove(cand)
            print(f"{p}: {len(cand_steps)} checkpoints comparados", flush=True)
        for s in ref_steps:
            name = f"step_{s:08d}.bin"
            hashes.write(f"{C.sha256(os.path.join(ref_dir, 'checkpoints', name))}  fp64/checkpoints/{name}\n")
            if args.keep_final and s == ref_steps[-1]:
                keep_field(os.path.join(ref_dir, "checkpoints", name), C.REFERENCE)
            os.remove(os.path.join(ref_dir, "checkpoints", name))
    with open(os.path.join(camp, "strategies.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=["precision", "status", "exit_code", "checkpoints", "run_dir"])
        wr.writeheader()
        wr.writerows(outcomes)
    failed = [o["precision"] for o in outcomes if o["status"] in ("failed", "checkpoints_mismatch")]
    print(f"-> {out_csv}; estratégias com falha: {', '.join(failed) or 'nenhuma'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
