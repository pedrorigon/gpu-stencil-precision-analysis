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

Desenho v2 (DEC-041, achados C1 e C2 da auditoria; DIFF-43): a trava é calibrada no primeiro job de cada campanha, com
o mesmo procedimento em todo modelo de GPU (pcad_session.sh). (1) Varredura sem trava: todas as estratégias ativas do
catálogo num conjunto de cargas que cobre os regimes de memória do desenho (DEFAULT_WORKLOADS: dados no L2 e na memória,
nas duas aplicações); cada execução repete a simulação até --min-region-s (padrão 5 s). A trava sugerida é o maior clock
aceito abaixo do menor clock sustentado menos a folga. (2) Verificação nessa trava (--expect-clock, --stratified com o
probe.csv da varredura): os pares carga x estratégia que limitaram ou passaram de --power-fraction do limite de
potência, os kernels Tensor Core e DP4A e as --top-power estratégias de maior potência, com regiões mais longas e um
aquecimento prolongado antes (--soak-s); se a trava não se sustentar, a sessão desce um degrau e verifica de novo. Nos
jobs seguintes, a mesma verificação, curta. O trecho inicial descartado é o da estabilização: a janela começa na primeira
amostra a partir da qual o clock não sai de uma faixa de --band-mhz (pelo menos o primeiro meio segundo, pela leitura
atrasada da NVML, e no máximo metade da região).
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
FIELDS = ["workload_id", "precision", "repetition", "exit_code", "status", "kernel_region_s", "kernel_region_total_s",
          "repetitions", "n_samples_in_region", "n_samples_used", "settle_s", "stable", "sm_clock_min_mhz", "sm_clock_max_mhz",
          "clock_event_reasons_union", "limiting_reasons", "temp_max_c", "power_max_mw", "power_instant_max_mw",
          "power_limit_mw", "run_dir"]
# Calibração rápida (DEC-041, DIFF-43; receita em common.CALIBRATION_RECIPE): uma carga por aplicação, a de maior
# potência conhecida. HotSpot3D 1024x1024x32, em que a L40S e a RTX 4090 limitaram por potência; Fletcher c120 (no c376, os
# kernels Tensor Core ficaram em 200 a 240 W, longe do limite, e os inteiros levam minutos por simulação). Todas as
# estratégias ativas, uma vez cada, com regiões de 2 s: cerca de 10 min numa RTX 4090.
DEFAULT_WORKLOADS = ["hs3d-1024x1024x32-s5000", "fl-tti-c120-a16-t0.5"]
STRATIFIED_WORKLOADS = ["hs3d-1024x1024x32-s5000", "fl-tti-c120-a16-t0.5"]
LIMITING_MASK = sum(LIMITING)
# Teto de repetições das execuções da sonda: nas malhas pequenas (desenho de teste), uma simulação leva décimos de
# milissegundo, e o teto padrão do binário (10.000) acabava antes da região mínima, deixando a execução de fora (curta).
MAX_REPETITIONS = "1000000"
ALWAYS_FAMILIES = ("tensor", "dp4a")  # kernels refeitos no DEC-040: mais rápidos, potência ainda não sondada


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


def settle_index(clocks, band_mhz):
    """Primeira amostra a partir da qual o clock fica dentro de uma faixa de band_mhz até o fim da região, ou None."""
    lo = hi = None
    start = None
    for i in range(len(clocks) - 1, -1, -1):  # do fim para o começo: a faixa do trecho final
        c = clocks[i]
        lo, hi = (c, c) if lo is None else (min(lo, c), max(hi, c))
        if hi - lo > band_mhz:
            break
        start = i
    return start


def window_stats(run_dir, nv, band_mhz=30, stale_s=0.5):
    """Clock SM mínimo e máximo e motivos de limitação nas amostras da região, sem o trecho de estabilização: a janela
    começa na primeira amostra a partir da qual o clock não sai de uma faixa de band_mhz (pelo menos stale_s depois do
    início, pela leitura atrasada da NVML; no máximo na metade da região). Sem estabilização até a metade, a janela é a
    segunda metade e stable=False: o mínimo dela entra na decisão como está (lado seguro)."""
    a, b = nv.get("region_start_s"), nv.get("region_end_s")
    path = os.path.join(run_dir, "nvml_samples.csv")
    if a is None or b is None or not os.path.exists(path):
        return None
    samples = []
    for r in C.read_csv(path):
        t = float(r["t_s"])
        if a + min(stale_s, 0.5 * (b - a)) <= t <= b and int(r["sm_clock_mhz"]) >= 0:
            samples.append((t, int(r["sm_clock_mhz"]), int(r["clock_event_reasons"])))
    if not samples:
        return {"n": 0}
    mid = a + 0.5 * (b - a)
    half = next((i for i, s in enumerate(samples) if s[0] >= mid), len(samples) - 1)
    k = settle_index([c for _, c, _ in samples], band_mhz)
    stable = k is not None and k <= half
    window = samples[k:] if stable else samples[half:]
    reasons = 0
    for _, _, r in window:
        if r >= 0:
            reasons |= r
    clocks = [c for _, c, _ in window]
    return {"n": len(clocks), "min": min(clocks), "max": max(clocks), "reasons": reasons, "stable": stable,
            "settle_s": round(window[0][0] - a, 3)}


def stratified_precisions(app, path, top):
    """Amostra estratificada de uma aplicação para a verificação curta: os kernels Tensor Core e DP4A e as `top` de maior
    potência média de 1 s (máximo por estratégia) num CSV de execuções (runs.csv: application, precision,
    nvml_power_max_mw; probe.csv: workload_id, precision, power_max_mw)."""
    active = C.active_precisions(app)
    always = [p for p in active if C.strategy_info(app, p)["family"] in ALWAYS_FAMILIES]
    power = {}
    if path and os.path.exists(path):
        for r in C.read_csv(path):
            row_app = r.get("application") or ("hotspot3d" if r.get("workload_id", "").startswith("hs3d") else "fletcher")
            if row_app != app or r.get("precision") not in active:
                continue
            try:
                value = float(r.get("nvml_power_max_mw") or r.get("power_max_mw") or "")
            except ValueError:
                continue
            power[r["precision"]] = max(power.get(r["precision"], value), value)
    ranked = [p for p in sorted(power, key=lambda p: (-power[p], p)) if p not in always]
    return always + ranked[:top]


def calibration_workloads(defaults, design_wids, catalog):
    """As cargas da calibração e da verificação que fazem parte do desenho em execução (os exemplos que serão medidos). Para
    uma aplicação sem nenhuma delas no desenho, a maior carga dela no desenho, em células; sem desenho, as padrão. No
    desenho completo, as padrão estão nele; num desenho de teste (smoke), são as malhas dele."""
    if not design_wids:
        return list(defaults)
    out = []
    for app in ("hotspot3d", "fletcher"):
        mine = [w for w in defaults if catalog[w]["application"] == app and w in design_wids]
        if not mine:
            own = [w for w in sorted(design_wids) if w in catalog and catalog[w]["application"] == app]
            if own:
                mine = [max(own, key=lambda w: int(catalog[w]["nx"]) * int(catalog[w]["ny"]) * int(catalog[w]["nz"]))]
        out += mine
    return out


def stratified_pairs(path, top, workloads, catalog, power_fraction=0.9):
    """Pares (carga, estratégia) da verificação: os kernels Tensor Core e DP4A nas cargas dadas (uma por aplicação) e, de
    um CSV de execuções (probe.csv da varredura ou runs.csv da campanha), todo par que limitou por potência ou
    temperatura ou passou de power_fraction do limite de potência, e o par de maior potência das `top` estratégias de
    maior potência de cada aplicação. Em ordem de potência decrescente (o primeiro serve de aquecimento)."""
    pairs, power = {}, {}
    for app in ("hotspot3d", "fletcher"):
        always = [p for p in C.active_precisions(app) if C.strategy_info(app, p)["family"] in ALWAYS_FAMILIES]
        for w in (w for w in workloads if catalog[w]["application"] == app):
            for p in always:
                pairs[(w, p)] = 0.0
    rows = C.read_csv(path) if path and os.path.exists(path) else []
    best = {}
    for r in rows:
        w, p = r.get("workload_id"), r.get("precision")
        if w not in catalog:
            continue
        app = catalog[w]["application"]
        if p not in C.active_precisions(app):
            continue
        try:
            watts = float(r.get("nvml_power_max_mw") or r.get("power_max_mw") or "")
        except ValueError:
            watts = None
        try:
            limit = float(r.get("gpu_nvml_enforced_power_limit_mw") or r.get("power_limit_mw") or "")
        except ValueError:
            limit = None
        reasons = r.get("nvml_clock_event_reasons_union") or r.get("clock_event_reasons_union") or ""
        limited = bool(r.get("limiting_reasons")) or (reasons.lstrip("-").isdigit() and int(reasons) > 0 and int(reasons) & LIMITING_MASK)
        if watts is not None:
            power[(w, p)] = max(power.get((w, p), watts), watts)
            if best.get((app, p), (None, -1.0))[1] < watts:
                best[(app, p)] = ((w, p), watts)
        if limited or (watts is not None and limit and watts >= power_fraction * limit):
            pairs[(w, p)] = power.get((w, p), 0.0)
    for app in ("hotspot3d", "fletcher"):
        ranked = sorted(((pair, watts) for (a, _), (pair, watts) in best.items() if a == app), key=lambda x: (-x[1], x[0]))
        for pair, watts in ranked[:top]:
            pairs[pair] = watts
    for pair in pairs:
        pairs[pair] = max(pairs[pair], power.get(pair, 0.0))
    return [pair for pair, _ in sorted(pairs.items(), key=lambda x: (-x[1], x[0]))]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-dir", required=True)
    ap.add_argument("--design", help="desenho em execução: a calibração e a verificação usam as cargas dele (calibration_workloads)")
    ap.add_argument("--workload-id", action="append",
                    help="repetível; padrão: as cargas do desenho v2 em DEFAULT_WORKLOADS (com --stratified, STRATIFIED_WORKLOADS)")
    ap.add_argument("--workloads", action="append", help="catálogo (repetível); padrão: todos os de experiments/workloads/")
    ap.add_argument("--precisions", default="active",
                    help="lista separada por vírgula; active (padrão: as ativas do catálogo) ou all (a lista histórica)")
    ap.add_argument("--stratified", metavar="CSV", help="verificação curta: kernels Tensor Core e DP4A e as de maior potência "
                                                        "nesse CSV (runs.csv ou probe.csv); 'none' para só os primeiros")
    ap.add_argument("--top-power", type=int, default=4, help="com --stratified: quantas de maior potência por aplicação")
    ap.add_argument("--power-fraction", type=float, default=0.9,
                    help="com --stratified: entram os pares que passaram desta fração do limite de potência")
    ap.add_argument("--soak-s", type=float, default=0.0,
                    help="aquecimento prolongado antes das execuções: o primeiro par por este tempo, fora do resultado")
    ap.add_argument("--band-mhz", type=int, default=30, help="faixa do clock que marca o regime estável")
    ap.add_argument("--hotspot3d-steps-scale", type=int, default=1,
                    help="multiplica os passos do HotSpot3D (antes da repetição interna, o padrão era 4)")
    ap.add_argument("--repetitions", type=int, default=2)
    ap.add_argument("--platform", default=os.path.join(C.ROOT, "experiments", "platforms", "default.json"))
    ap.add_argument("--margin-mhz", type=float, default=30.0, help="folga abaixo do menor clock sustentado")
    ap.add_argument("--min-region-s", type=float, default=5.0,
                    help="região de kernels mínima: o binário repete a simulação até ela, e a leitura só vale acima dela")
    ap.add_argument("--expect-clock", type=int, help="verifica a trava aplicada (MHz) em vez de sugerir uma")
    ap.add_argument("--tolerance-mhz", type=int, default=15, help="diferença aceita entre a trava pedida e a observada")
    ap.add_argument("--output-root", default=C.RAW_ROOT)
    ap.add_argument("--campaign-id")
    args = ap.parse_args()

    catalogs = args.workloads or C.workload_catalogs()
    catalog = C.load_workloads(catalogs)
    design_wids = {r["workload_id"] for r in C.read_csv(args.design)} if args.design else set()
    wids = args.workload_id or calibration_workloads(STRATIFIED_WORKLOADS if args.stratified else DEFAULT_WORKLOADS,
                                                     design_wids, catalog)
    missing = [w for w in wids if w not in catalog]
    if missing:
        raise SystemExit(f"workloads desconhecidos: {missing}")
    plan = None
    if args.stratified:
        strata = None if args.stratified == "none" else args.stratified
        plan = stratified_pairs(strata, args.top_power, wids, catalog, args.power_fraction)
        chosen = {app: sorted({p for w, p in plan if catalog[w]["application"] == app}) for app in ("hotspot3d", "fletcher")}
    elif args.precisions == "active":
        chosen = {app: list(C.active_precisions(app)) for app in ("hotspot3d", "fletcher")}
    elif args.precisions == "all":
        chosen = {app: list(C.PRECISIONS[app]) for app in ("hotspot3d", "fletcher")}
    else:
        listed = [p for p in args.precisions.split(",") if p]
        chosen = {app: [p for p in listed if p in C.ALL_PRECISIONS[app]] for app in ("hotspot3d", "fletcher")}
    if plan is None:
        plan = [(w, p) for w in wids for p in chosen[catalog[w]["application"]]]
    for w in sorted({w for w, _ in plan}):
        if catalog[w]["application"] == "hotspot3d" and args.hotspot3d_steps_scale != 1:
            catalog[w] = dict(catalog[w], steps=str(int(catalog[w]["steps"]) * args.hotspot3d_steps_scale))
    plat = C.load_json(args.platform)
    device = str(plat.get("device", 0))
    build = os.path.abspath(args.build_dir)
    cpus = C.resolve_cpus(plat.get("cpu_affinity"), device)
    pairs = supported_clocks(device)
    host = socket.gethostname()
    kind = "verify" if args.expect_clock else "probe"
    camp_id = args.campaign_id or C.raw_id(f"clock-{kind}")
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
        "workloads": [catalog[w] for w in sorted({w for w, _ in plan})], "precisions": chosen, "pairs": plan,
        "stratified": args.stratified, "soak_s": args.soak_s, "power_fraction": args.power_fraction,
        "min_region_s": args.min_region_s, "band_mhz": args.band_mhz,
        "hotspot3d_steps_scale": args.hotspot3d_steps_scale, "repetitions": args.repetitions,
        "platform_config": plat, "margin_mhz": args.margin_mhz, "expect_clock_mhz": args.expect_clock,
        "cpu_affinity": cpus, "git": C.git_state(), "build_git": C.build_git_info(build),
        "environment": C.environment_identity(), "device_index": device, "device_uuid": C.device_uuid(device),
        "controls": C.controls_status(device), "fixed_env": C.BASE_ENV, "argv": sys.argv})
    env = C.run_env(plat.get("extra_env"))

    rows = []
    if args.soak_s > 0 and plan:  # aquecimento prolongado com o par de maior potência, fora do resultado
        wid, prec = plan[0]
        d = os.path.join(camp, "soak")
        cmd = C.command(build, catalog[wid], prec, d, f"{camp_id}-soak", device, "benchmark",
                        plat.get("nvml_interval_ms", 20) or 20, float(plat.get("warmup_ms", 1000)), plat.get("host_memory"),
                        extra=["--no-save-final", "--min-region-s", f"{args.soak_s:g}", "--max-repetitions", MAX_REPETITIONS])
        rec = C.run_process(cmd, d, float(plat.get("run_timeout_s", 1800)), env, cpus)
        print(f"aquecimento: {wid} {prec} por {args.soak_s:g} s, código {rec['exit_code']}", flush=True)
    for rep in range(1, args.repetitions + 1):
        for wid, prec in plan:
            d = os.path.join(camp, "runs", f"{wid}_{prec}_r{rep}")
            cmd = C.command(build, catalog[wid], prec, d, f"{camp_id}-{wid}-{prec}-r{rep}", device, "benchmark",
                            plat.get("nvml_interval_ms", 20) or 20, float(plat.get("warmup_ms", 1000)),
                            plat.get("host_memory"),
                            extra=["--no-save-final", "--min-region-s", f"{args.min_region_s:g}",
                                   "--max-repetitions", MAX_REPETITIONS])
            rec = C.run_process(cmd, d, float(plat.get("run_timeout_s", 1800)), env, cpus)
            res = C.load_json(os.path.join(d, "result.json")) if os.path.exists(os.path.join(d, "result.json")) else {}
            nv = res.get("nvml") or {}
            ws = window_stats(d, nv, args.band_mhz) if res.get("status") == "ok" else None
            if ws is None:  # sem limites da região ou sem amostras: o resumo do programa
                ws = {"n": nv.get("n_samples_in_region") or 0, "min": nv.get("sm_clock_min_mhz", ""),
                      "max": nv.get("sm_clock_max_mhz", ""), "reasons": nv.get("clock_event_reasons_union")}
            reasons = ws.get("reasons")
            limiting = [name for bit, name in LIMITING.items() if isinstance(reasons, int) and reasons & bit]
            status = res.get("status", "no_result")
            timing = res.get("timing") or {}
            region = timing.get("kernel_region_total_s", timing.get("kernel_region_s")) or 0
            # Memória insuficiente ou domínio não suportado são resultados da combinação, não falhas da sonda.
            if rec["exit_code"] in (5, 6):
                status = "resource_unavailable" if rec["exit_code"] == 5 else "domain_unsupported"
            if status == "ok" and (ws["n"] < 3 or region < 0.95 * args.min_region_s):
                status = "short_region"
            row = {"workload_id": wid, "precision": prec, "repetition": rep, "exit_code": rec["exit_code"],
                   "status": status, "kernel_region_s": timing.get("kernel_region_s", ""),
                   "kernel_region_total_s": timing.get("kernel_region_total_s", ""),
                   "repetitions": timing.get("repetitions", ""), "settle_s": ws.get("settle_s", ""),
                   "stable": ws.get("stable", ""),
                   "n_samples_in_region": nv.get("n_samples_in_region", ""), "n_samples_used": ws["n"],
                   "sm_clock_min_mhz": ws.get("min", ""), "sm_clock_max_mhz": ws.get("max", ""),
                   "clock_event_reasons_union": reasons if reasons is not None else "",
                   "limiting_reasons": "; ".join(limiting), "temp_max_c": nv.get("temp_max_c", ""),
                   "power_max_mw": nv.get("power_max_mw", ""), "power_instant_max_mw": nv.get("power_instant_max_mw", ""),
                   "power_limit_mw": (res.get("nvml_device") or {}).get("enforced_power_limit_mw", ""),
                   "run_dir": os.path.relpath(d, camp)}
            rows.append(row)
            print(f"{wid} {prec} r{rep}: {row['status']}, clock SM {row['sm_clock_min_mhz']}-{row['sm_clock_max_mhz']} MHz"
                  f"{', ' + row['limiting_reasons'] if limiting else ''}", flush=True)
    with open(os.path.join(camp, "probe.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=FIELDS)
        wr.writeheader()
        wr.writerows(rows)

    ok = [r for r in rows if r["status"] == "ok" and isinstance(r["sm_clock_min_mhz"], int) and r["sm_clock_min_mhz"] > 0]
    failed = [r for r in rows if r["status"] not in ("ok", "short_region", "resource_unavailable", "domain_unsupported")]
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
