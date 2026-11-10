#!/usr/bin/env python3
"""Sonda de clock da GPU (DEC-021) — Fase 1: escolhe e verifica a trava de clock com a carga real.

Executa os maiores workloads em todas as estratégias de cada aplicação (o consumo de potência muda com a
estratégia: na RTX 3070 o FP8 emulado bateu no limite de potência onde FP64 e FP32 não batiam; DIFF-23) no modo
benchmark, com o
aquecimento, a amostragem NVML, a memória de host e a afinidade de CPU da plataforma, e registra por execução o
clock SM mínimo e máximo na região medida, os motivos de limitação de clock, a temperatura e a potência máximas.
As estatísticas vêm das amostras de nvml_samples.csv dentro da região, descartado o primeiro segundo (ou a primeira
metade, em regiões curtas): a NVML pode repetir uma leitura antiga por até ~400 ms (DIFF-10), e uma leitura da GPU
ociosa no início da região não pode passar por clock sustentado. Na RTX 3070 a leitura ficou parada no valor
ocioso por toda uma região de 0,46 s: execuções com região de kernels menor que --min-region-s (padrão 2 s) ou com
menos de 3 amostras na janela ficam de fora (status short_region), salvo se mostrarem limitação de potência ou
temperatura, que então limita a trava (lado seguro). Os workloads padrão têm regiões de vários segundos.

Sugestão de trava: o maior clock gráfico aceito pela GPU, com o maior clock de memória (o usado sob carga), que
não passe do menor clock SM sustentado nas execuções menos uma margem. Ele fica abaixo de qualquer limitação de
potência ou temperatura observada. Com --expect-clock M, verifica uma trava já aplicada: clock SM constante e igual
em todas as execuções (mínimo = máximo), a até --tolerance-mhz de M, e nenhum motivo de potência ou temperatura; o
valor observado vai para result.json (observed_mhz). Código de saída 3 se a verificação falhar.
"""
import argparse
import csv
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

# nvmlClocksEventReasons que indicam limitação por potência ou temperatura (a trava deve evitá-los).
LIMITING = {0x4: "limite de potência (SW)", 0x8: "desaceleração de hardware", 0x20: "limite térmico (SW)",
            0x40: "limite térmico (HW)", 0x80: "freio de potência (HW)"}
FIELDS = ["workload_id", "precision", "repetition", "exit_code", "status", "kernel_region_s", "n_samples_in_region",
          "n_samples_used", "sm_clock_min_mhz", "sm_clock_max_mhz", "clock_event_reasons_union", "limiting_reasons", "temp_max_c",
          "power_max_mw", "run_dir"]


def supported_clocks(device):
    out, err = C.nvidia_smi(["-i", str(device), "--query-supported-clocks=memory,graphics",
                             "--format=csv,noheader,nounits"])
    if out is None:
        raise SystemExit(f"clocks aceitos indisponíveis: {err}")
    pairs = []
    for line in out.strip().splitlines():
        mem, gfx = [int(x.strip()) for x in line.split(",")]
        pairs.append((mem, gfx))
    return pairs


def window_stats(run_dir, nv, settle_max_s=1.0):
    """Clock SM mínimo e máximo e motivos de limitação nas amostras da região, sem o trecho inicial."""
    a, b = nv.get("region_start_s"), nv.get("region_end_s")
    path = os.path.join(run_dir, "nvml_samples.csv")
    if a is None or b is None or not os.path.exists(path):
        return None
    lo = a + min(settle_max_s, 0.5 * (b - a))
    clocks, reasons = [], 0
    for r in C.read_csv(path):
        t = float(r["t_s"])
        if lo <= t <= b and int(r["sm_clock_mhz"]) >= 0:
            clocks.append(int(r["sm_clock_mhz"]))
            if int(r["clock_event_reasons"]) >= 0:
                reasons |= int(r["clock_event_reasons"])
    if not clocks:
        return {"n": 0}
    return {"n": len(clocks), "min": min(clocks), "max": max(clocks), "reasons": reasons}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-dir", required=True)
    ap.add_argument("--workload-id", action="append", help="repetível; padrão: o maior workload de cada aplicação")
    ap.add_argument("--workloads", action="append", help="catálogo (repetível); padrão: todos os de experiments/workloads/")
    ap.add_argument("--precisions", default="all", help="lista separada por vírgula, ou all (todas da aplicação)")
    ap.add_argument("--hotspot3d-steps-scale", type=int, default=4,
                    help="multiplica os passos do HotSpot3D, para regiões de vários segundos em todas as estratégias")
    ap.add_argument("--repetitions", type=int, default=2)
    ap.add_argument("--platform", default=os.path.join(C.ROOT, "experiments", "platforms", "default.json"))
    ap.add_argument("--margin-mhz", type=float, default=30.0, help="folga abaixo do menor clock sustentado")
    ap.add_argument("--min-region-s", type=float, default=2.0, help="região de kernels mínima para a leitura valer")
    ap.add_argument("--expect-clock", type=int, help="verifica a trava aplicada (MHz) em vez de sugerir uma")
    ap.add_argument("--tolerance-mhz", type=int, default=15, help="diferença aceita entre a trava pedida e a observada")
    ap.add_argument("--output-root", default=os.path.join(C.ROOT, "data", "raw"))
    ap.add_argument("--campaign-id")
    args = ap.parse_args()

    catalogs = args.workloads or C.workload_catalogs()
    catalog = C.load_workloads(catalogs)
    wids = args.workload_id or ["hs3d-1024x1024x32-s2000", "fl-tti-244-a16-t0.5"]
    missing = [w for w in wids if w not in catalog]
    if missing:
        raise SystemExit(f"workloads desconhecidos: {missing}")
    precisions = None if args.precisions == "all" else [p for p in args.precisions.split(",") if p]
    for w in wids:
        if catalog[w]["application"] == "hotspot3d" and args.hotspot3d_steps_scale != 1:
            catalog[w] = dict(catalog[w], steps=str(int(catalog[w]["steps"]) * args.hotspot3d_steps_scale))
    plat = C.load_json(args.platform)
    device = str(plat.get("device", 0))
    build = os.path.abspath(args.build_dir)
    cpus = C.resolve_cpus(plat.get("cpu_affinity"), device)
    pairs = supported_clocks(device)
    host = socket.gethostname()
    kind = "verify" if args.expect_clock else "probe"
    camp_id = args.campaign_id or f"clock_{kind}_{host}_{C.utcnow().replace(':', '').replace('-', '')[:15]}Z"
    camp = os.path.join(os.path.abspath(args.output_root), camp_id)
    if os.path.exists(camp):
        raise SystemExit(f"campanha já existe: {camp}")
    os.makedirs(camp)
    with open(os.path.join(camp, "supported_clocks.csv"), "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["memory_mhz", "graphics_mhz"])
        wr.writerows(pairs)
    C.write_json(os.path.join(camp, "campaign.json"), {
        "campaign_id": camp_id, "kind": f"clock_{kind}", "hostname": host, "created_utc": C.utcnow(),
        "workloads": [catalog[w] for w in wids], "precisions": precisions or "all",
        "hotspot3d_steps_scale": args.hotspot3d_steps_scale, "repetitions": args.repetitions,
        "platform_config": plat, "margin_mhz": args.margin_mhz, "expect_clock_mhz": args.expect_clock,
        "cpu_affinity": cpus, "git": C.git_state(), "build_git": C.build_git_info(build),
        "environment": C.environment_identity(), "device_index": device, "device_uuid": C.device_uuid(device),
        "controls": C.controls_status(device), "fixed_env": C.BASE_ENV, "argv": sys.argv})
    env = C.run_env(plat.get("extra_env"))

    rows = []
    for rep in range(1, args.repetitions + 1):
        for wid in wids:
            for prec in precisions or C.PRECISIONS[catalog[wid]["application"]]:
                if prec not in C.PRECISIONS[catalog[wid]["application"]]:
                    continue
                d = os.path.join(camp, "runs", f"{wid}_{prec}_r{rep}")
                cmd = C.command(build, catalog[wid], prec, d, f"{camp_id}-{wid}-{prec}-r{rep}", device, "benchmark",
                                plat.get("nvml_interval_ms", 20) or 20, float(plat.get("warmup_ms", 1000)),
                                plat.get("host_memory"), extra=["--no-save-final"])
                rec = C.run_process(cmd, d, float(plat.get("run_timeout_s", 1800)), env, cpus)
                res = C.load_json(os.path.join(d, "result.json")) if os.path.exists(os.path.join(d, "result.json")) else {}
                nv = res.get("nvml") or {}
                ws = window_stats(d, nv) if res.get("status") == "ok" else None
                if ws is None:  # sem limites da região ou sem amostras: o resumo do programa
                    ws = {"n": nv.get("n_samples_in_region") or 0, "min": nv.get("sm_clock_min_mhz", ""),
                          "max": nv.get("sm_clock_max_mhz", ""), "reasons": nv.get("clock_event_reasons_union")}
                reasons = ws.get("reasons")
                limiting = [name for bit, name in LIMITING.items() if isinstance(reasons, int) and reasons & bit]
                status = res.get("status", "no_result")
                region = (res.get("timing") or {}).get("kernel_region_s") or 0
                if status == "ok" and (ws["n"] < 3 or region < args.min_region_s):
                    status = "short_region"
                row = {"workload_id": wid, "precision": prec, "repetition": rep, "exit_code": rec["exit_code"],
                       "status": status, "kernel_region_s": (res.get("timing") or {}).get("kernel_region_s", ""),
                       "n_samples_in_region": nv.get("n_samples_in_region", ""), "n_samples_used": ws["n"],
                       "sm_clock_min_mhz": ws.get("min", ""), "sm_clock_max_mhz": ws.get("max", ""),
                       "clock_event_reasons_union": reasons if reasons is not None else "",
                       "limiting_reasons": "; ".join(limiting), "temp_max_c": nv.get("temp_max_c", ""),
                       "power_max_mw": nv.get("power_max_mw", ""), "run_dir": os.path.relpath(d, camp)}
                rows.append(row)
                print(f"{wid} {prec} r{rep}: {row['status']}, clock SM {row['sm_clock_min_mhz']}-{row['sm_clock_max_mhz']} MHz"
                      f"{', ' + row['limiting_reasons'] if limiting else ''}", flush=True)
    with open(os.path.join(camp, "probe.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=FIELDS)
        wr.writeheader()
        wr.writerows(rows)

    ok = [r for r in rows if r["status"] == "ok" and isinstance(r["sm_clock_min_mhz"], int) and r["sm_clock_min_mhz"] > 0]
    failed = [r for r in rows if r["status"] not in ("ok", "short_region")]
    if failed or not ok:
        C.write_json(os.path.join(camp, "result.json"), {"ok": False, "reason": "execuções sem resultado ou sem NVML",
                                                          "failed": [r["run_dir"] for r in failed]})
        print("falha: execuções sem resultado ou sem amostras NVML na região", file=sys.stderr)
        return 3
    few = [r["run_dir"] for r in rows if r["status"] == "short_region"]
    if few:
        print(f"aviso: {len(few)} execução(ões) curtas demais para a leitura de clock ficaram de fora: {few}")
    if args.expect_clock:
        observed = sorted({r["sm_clock_min_mhz"] for r in ok} | {r["sm_clock_max_mhz"] for r in ok})
        constant = len(observed) == 1 and abs(observed[0] - args.expect_clock) <= args.tolerance_mhz
        bad = [r for r in ok if r["limiting_reasons"]]
        good = constant and not bad
        summary = {"ok": good, "expected_mhz": args.expect_clock, "observed_mhz": observed[0] if constant else None,
                   "observed_values_mhz": observed, "tolerance_mhz": args.tolerance_mhz, "runs": len(ok),
                   "failures": [{k: r[k] for k in ("workload_id", "precision", "repetition", "sm_clock_min_mhz",
                                                   "sm_clock_max_mhz", "limiting_reasons")} for r in bad]}
        C.write_json(os.path.join(camp, "result.json"), summary)
        print(f"trava de {args.expect_clock} MHz: {'confirmada, ' + str(observed[0]) + ' MHz constantes' if good else 'NÃO sustentada (observado: ' + str(observed) + ' MHz)'} "
              f"em {len(ok)} execuções")
        return 0 if good else 3
    # Lado seguro: uma execução curta que mostrou limitação de potência ou temperatura também limita a trava.
    limited_short = [r["sm_clock_min_mhz"] for r in rows if r["status"] == "short_region" and r["limiting_reasons"]
                     and isinstance(r["sm_clock_min_mhz"], int) and r["sm_clock_min_mhz"] > 0]
    min_sustained = min([r["sm_clock_min_mhz"] for r in ok] + limited_short)
    mem_top = max(m for m, _ in pairs)
    candidates = sorted({g for m, g in pairs if m == mem_top and g <= min_sustained - args.margin_mhz}, reverse=True)
    summary = {"ok": bool(candidates), "min_sustained_sm_clock_mhz": min_sustained, "margin_mhz": args.margin_mhz,
               "memory_clock_mhz": mem_top, "lock_mhz": candidates[0] if candidates else None,
               "next_lower_mhz": candidates[1:6], "limiting_seen": sorted({x for r in rows for x in r["limiting_reasons"].split("; ") if x})}
    C.write_json(os.path.join(camp, "result.json"), summary)
    print(f"menor clock SM sustentado: {min_sustained} MHz; trava sugerida: {summary['lock_mhz']} MHz "
          f"(memória {mem_top} MHz)")
    return 0 if candidates else 3


if __name__ == "__main__":
    sys.exit(main())
