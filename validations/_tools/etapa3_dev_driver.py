#!/usr/bin/env python3
"""Etapa 3, desenvolvimento: roda cada estratégia de cálculo reduzido numa carga de figura, guarda as amostras do campo
no mesmo passo e mede o erro contra o FP64 da mesma aplicação (stencil_compare). Executado dentro da imagem fixada pelo
passo validations/_tools/etapa3-dev.sh. Classe automation_validation_only: não é medição científica.

Uso: etapa3_dev_driver.py --build DIR --out DIR [--apps hotspot3d,fletcher] [--only ID,ID]
     etapa3_dev_driver.py --build DIR --out DIR --graph   (CUDA Graph desligado e ligado, em pares intercalados)
     etapa3_dev_driver.py --build DIR --out DIR --nodes   (comparação entre nós com o protocolo de tempo do fatorial)
     etapa3_dev_driver.py --build DIR --out DIR --fidelity --part k/n [--apps A,B] [--only ID,ID] [--work DIR]
                          (fidelidade do fatorial, parte k de n; sem filtros, todas as estratégias e controles)
     etapa3_dev_driver.py --build DIR --out DIR --factorial --part k/n [--app fletcher] [--blocks B] [--deadline-epoch T]
"""
import argparse
import csv
import hashlib
import json
import os
import random
import shutil
import subprocess
import time

SEED = 20261208
HOTSPOT = ["fp64", "fp32", "fp32d", "fp32dsr", "fp32dc", "exmyd", "fp16", "bf16", "fp16a32", "bf16a32", "fp16c", "bf16c",
           "fp16res", "fp16wsr", "bf16wsr", "fp16t32", "bf16t32", "i16q12", "i32q24", "i16q12sr", "emue4m3", "emue5m2",
           "emufp6", "emufp4", "emue5m10", "emue8m7", "emue6m9", "emue8m10", "emue8m13", "emue8m16", "emue8m19",
           "emufp16sr", "emubf16sr", "emup16", "tc16", "tc16h", "tcbf16", "tce4m3", "tce5m2", "tctf32", "tctf32x3", "tcbf16x9",
           "oz64", "dw32", "tci8fp64", "tci8crt", "dp4afp64"]
FLETCHER = ["fp64", "fp32", "tc32control", "fp32diff", "fp32nd", "bf16", "fp16nd", "bf16nd", "fp16ndsr", "fp16t32",
            "bf16t32", "fp16ndk", "i16q12", "i32q24", "i16q12sr", "emue4m3", "emue5m2", "emufp6", "emufp4", "emue5m10", "emue8m7",
            "emue6m9", "emue8m10", "emue8m13", "emue8m16", "emue8m19", "emup16", "tc16", "tc16h", "tcs16", "tcbf16", "tcsbf16",
            "tce4m3", "tce5m2", "tctf32", "tctf32x3", "bfp16tc16", "bfp8tc16", "bfp8tce4m3", "tcbf16x9", "tcbf16x3", "tcbf16x6", "dw32",
            "tci8fp64", "tci8crt", "dp4afp64"]
# Cargas das figuras: o HotSpot3D 512x512x8 com 5.000 passos (a menor do fatorial) e o Fletcher 248³ em t = 0,40 s
# (400 passos), o instante da figura do campo da Etapa 2.
HOTSPOT_ARGS = ["--nx", "512", "--ny", "512", "--nz", "8", "--steps", "5000", "--mode", "validate",
                "--state-every", "5000", "--state-stride", "64"]
FLETCHER_ARGS = ["TTI", "248", "248", "248", "16", "12.5", "12.5", "12.5", "0.001", "0.4", "32", "8",
                 "--mode", "validate", "--state-every", "400", "--state-stride", "31"]


# Estratégias do fatorial da Etapa 3 (DEC-101): as consistentes e as degradadas da validação, sem os controles do
# emulador (exmyd, emue5m10, emue8m7), com o FP64.
HOTSPOT_FACTORIAL = ["fp64", "fp32", "fp32d", "fp32dsr", "fp32dc", "fp16c", "fp16res", "fp16wsr", "bf16wsr", "fp16t32",
                     "bf16t32", "i32q24", "i16q12sr", "i16q12", "emue8m10", "emue8m13", "emue8m16", "emue8m19", "emufp16sr",
                     "emubf16sr", "emup16", "tc16", "tc16h", "tctf32", "tcbf16x9", "tctf32x3", "oz64", "dw32", "tci8fp64",
                     "tci8crt", "dp4afp64"]
FLETCHER_FACTORIAL = ["fp64", "fp32", "tc32control", "fp32diff", "fp32nd", "bf16", "fp16nd", "bf16nd", "fp16ndsr", "fp16t32",
                      "bf16t32", "fp16ndk", "i32q24", "emue6m9", "emue8m10", "emue8m13", "emue8m16", "emue8m19", "emup16",
                      "tc16", "tc16h", "tcs16", "tcbf16", "tcsbf16", "tctf32", "bfp16tc16", "tcbf16x3", "tcbf16x6", "tcbf16x9",
                      "tctf32x3", "dw32", "tci8fp64", "tci8crt", "dp4afp64"]
# CUDA Graph: todas as estratégias na menor carga de cada aplicação, onde o custo de lançamento pesa mais, e seis
# estratégias baratas numa carga maior. Modo benchmark com aquecimento e região mínima, como o protocolo do fatorial.
GRAPH_LOADS = {
    "hotspot3d": [("512x512x8", ["--nx", "512", "--ny", "512", "--nz", "8", "--steps", "5000"], None),
                  ("1024x1024x32", ["--nx", "1024", "--ny", "1024", "--nz", "32", "--steps", "5000"],
                   ["fp32", "fp32dc", "fp16c", "fp16t32", "i32q24", "tc16"])],
    "fletcher": [("c120", ["TTI", "120", "120", "120", "16", "12.5", "12.5", "12.5", "0.001", "0.5", "32", "8"], None),
                 ("c248", ["TTI", "248", "248", "248", "16", "12.5", "12.5", "12.5", "0.001", "0.5", "32", "8"],
                  ["fp32", "fp16nd", "bf16", "fp16t32", "tc16", "tctf32"])],
}
GRAPH_PAIRS = 3
# Comparação entre nós: as mesmas configurações, na mesma ordem sorteada em todos os nós, com o protocolo de tempo do
# fatorial (grafo ligado, aquecimento de 500 ms, região de pelo menos 2 s), sem trava de clock.
NODE_LOADS = {
    "hotspot3d": [("512x512x8", ["--nx", "512", "--ny", "512", "--nz", "8", "--steps", "5000"]),
                  ("1024x1024x32", ["--nx", "1024", "--ny", "1024", "--nz", "32", "--steps", "5000"])],
    "fletcher": [("c184", ["TTI", "184", "184", "184", "16", "12.5", "12.5", "12.5", "0.001", "0.5", "32", "8"]),
                 ("c248", ["TTI", "248", "248", "248", "16", "12.5", "12.5", "12.5", "0.001", "0.5", "32", "8"])],
}
NODE_STRATEGIES = {
    "hotspot3d": ["fp64", "fp32", "fp16c", "tc16", "emue8m10", "emup16", "dw32", "tci8crt"],
    "fletcher": ["fp64", "fp32", "fp16nd", "tc16", "tctf32", "emue8m10", "emup16", "dw32"],
}
NODE_REPS = 3
# Fidelidade do fatorial da Etapa 3 (pré-registro de precision-strategies-e3, §4): todas as configurações e os controles
# do emulador nas 8 cargas de cada aplicação, em modo de validação, contra uma referência FP64 por carga e nó. As
# estratégias com SR rodam com as sementes dos 5 blocos do fatorial; as determinísticas, com a do bloco 1.
FIDELITY_SEEDS = ["14407380395947381592", "729347805222003532", "8411678555528156040", "13991421731609661144",
                  "17266482444470341458"]
FIDELITY_SR = {"hotspot3d": {"fp32dsr", "fp16wsr", "bf16wsr", "i16q12sr", "emufp16sr", "emubf16sr"},
               "fletcher": {"fp16ndsr"}}
FIDELITY_CONTROLS = {"hotspot3d": ["exmyd", "emue5m10", "emue8m7"], "fletcher": ["emue5m10", "emue8m7"]}
FIDELITY_LOADS = {
    "hotspot3d": [(f"{nx}x{nx}x{nz}", ["--nx", str(nx), "--ny", str(nx), "--nz", str(nz), "--steps", "5000"])
                  for nx, nz in ((512, 8), (1024, 4), (1024, 8), (1024, 16), (1024, 32), (1024, 64), (1024, 128), (1024, 256))],
    "fletcher": [(f"c{n}", ["TTI", str(n), str(n), str(n), "16", "12.5", "12.5", "12.5", "0.001", "0.5", "32", "8"])
                 for n in (120, 184, 248, 312, 376, 440, 504, 536)],
}


def command(build, app, strategy, out):
    common = ["--output-dir", out, "--nvml-interval-ms", "0", "--rounding-seed", str(SEED)]
    if app == "hotspot3d":
        return [os.path.join(build, "hotspot3d"), "--precision", strategy, *HOTSPOT_ARGS, *common]
    binary = "fletcher" if strategy == "fp32" else "fletcher_" + strategy
    return [os.path.join(build, binary, "fletcher_CUDA"), *FLETCHER_ARGS, *common]


def compare(build, reference, candidate, name="final_state"):
    """Métricas do estado final (p, ou q com name = final_state_q); no Fletcher, também o critério por plano no domínio
    físico (DEC-046)."""
    ref_meta = json.load(open(os.path.join(reference, "result.json")))
    meta = json.load(open(os.path.join(candidate, "result.json")))
    args = [os.path.join(build, "stencil_compare"), "--reference", os.path.join(reference, name + ".bin"),
            "--reference-dtype", ref_meta["output"]["dtype"], "--candidate", os.path.join(candidate, name + ".bin"),
            "--candidate-dtype", meta["output"]["dtype"]]
    shape_file = os.path.join(reference, "final_state.json")
    if os.path.exists(shape_file):
        shape = json.load(open(shape_file))
        if all(k in shape for k in ("nx", "ny", "nz")):
            args += ["--shape", f"{shape['nx']},{shape['ny']},{shape['nz']}"]
            if "interior_border" in shape:
                args += ["--interior-border", str(shape["interior_border"])]
    p = subprocess.run(args, capture_output=True, text=True, timeout=1800)
    if p.returncode:
        return {"compare_error": p.stderr[-500:]}
    return json.loads(p.stdout)


def graph_phase(args):
    """Pares intercalados (desligado e ligado em ordem sorteada) por estratégia e carga; o estado final de cada execução
    vira só o SHA-256, para conferir que o grafo não muda os bits."""
    rng = random.Random(SEED)
    work = os.path.join(args.out, "graph-work")
    root = os.path.join(args.out, "graph")
    os.makedirs(root, exist_ok=True)
    plan = []
    for app in args.apps.split(","):
        everyone = HOTSPOT_FACTORIAL if app == "hotspot3d" else FLETCHER_FACTORIAL
        for load, load_args, subset in GRAPH_LOADS[app]:
            for strategy in subset or everyone:
                for pair in range(1, GRAPH_PAIRS + 1):
                    plan.append((app, load, load_args, strategy, pair))
    rng.shuffle(plan)
    rows = []
    for order, (app, load, load_args, strategy, pair) in enumerate(plan, 1):
        for graph in rng.sample([0, 1], 2):
            out = os.path.join(work, f"{order:04d}-{graph}")
            shutil.rmtree(out, ignore_errors=True)
            os.makedirs(out)
            common = ["--output-dir", out, "--mode", "benchmark", "--nvml-interval-ms", "100", "--warmup-ms", "500",
                      "--min-region-s", "2", "--rounding-seed", str(SEED), *(["--cuda-graph"] if graph else [])]
            if app == "hotspot3d":
                cmd = [os.path.join(args.build, "hotspot3d"), "--precision", strategy, *load_args, *common]
            else:
                binary = "fletcher" if strategy == "fp32" else "fletcher_" + strategy
                cmd = [os.path.join(args.build, binary, "fletcher_CUDA"), *load_args, *common]
            t0 = time.time()
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
                code, err = p.returncode, p.stderr[-1000:]
            except subprocess.TimeoutExpired:
                code, err = -9, "timeout"
            row = {"order": order, "application": app, "load": load, "strategy": strategy, "pair": pair, "graph": graph,
                   "exit_code": code, "wall_s": round(time.time() - t0, 3)}
            if code == 0:
                timing = json.load(open(os.path.join(out, "result.json"))).get("timing", {})
                for key in ("kernel_time_per_sim_s", "kernel_time_per_sim_min_s", "kernel_time_per_sim_max_s", "repetitions",
                            "time_total_s", "time_total_excluding_graph_setup_s", "graph_setup_s", "kernel_launches"):
                    row[key] = timing.get(key)
                state = os.path.join(out, "final_state.bin")
                if os.path.exists(state):
                    h = hashlib.sha256()
                    with open(state, "rb") as f:
                        for chunk in iter(lambda: f.read(1 << 24), b""):
                            h.update(chunk)
                    row["final_state_sha256"] = h.hexdigest()
            else:
                row["stderr"] = err.replace("\n", " | ")
            shutil.rmtree(out, ignore_errors=True)
            rows.append(row)
            print(json.dumps(row), flush=True)
    keys = sorted({k for r in rows for k in r})
    first = ["order", "application", "load", "strategy", "pair", "graph", "exit_code", "wall_s"]
    with open(os.path.join(root, "graph.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=first + [k for k in keys if k not in first])
        w.writeheader()
        w.writerows(rows)
    shutil.rmtree(work, ignore_errors=True)


def node_phase(args):
    """Mesmas configurações e mesma ordem em todos os nós; grava o tempo e o resumo do NVML (clock, potência, temperatura)."""
    rng = random.Random(SEED + 1)
    work = os.path.join(args.out, "nodes-work")
    root = os.path.join(args.out, "nodes")
    os.makedirs(root, exist_ok=True)
    plan = [(app, load, load_args, strategy, rep) for rep in range(1, NODE_REPS + 1) for app in ("hotspot3d", "fletcher")
            for load, load_args in NODE_LOADS[app] for strategy in NODE_STRATEGIES[app]]
    rng.shuffle(plan)
    rows = []
    for order, (app, load, load_args, strategy, rep) in enumerate(plan, 1):
        out = os.path.join(work, f"{order:04d}")
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out)
        common = ["--output-dir", out, "--mode", "benchmark", "--nvml-interval-ms", "100", "--warmup-ms", "500",
                  "--min-region-s", "2", "--rounding-seed", str(SEED), "--cuda-graph", "--no-save-final"]
        if app == "hotspot3d":
            cmd = [os.path.join(args.build, "hotspot3d"), "--precision", strategy, *load_args, *common]
        else:
            binary = "fletcher" if strategy == "fp32" else "fletcher_" + strategy
            cmd = [os.path.join(args.build, binary, "fletcher_CUDA"), *load_args, *common]
        t0 = time.time()
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
            code, err = p.returncode, p.stderr[-1000:]
        except subprocess.TimeoutExpired:
            code, err = -9, "timeout"
        row = {"order": order, "application": app, "load": load, "strategy": strategy, "rep": rep, "exit_code": code,
               "wall_s": round(time.time() - t0, 3)}
        if code == 0:
            res = json.load(open(os.path.join(out, "result.json")))
            timing, nv = res.get("timing", {}), res.get("nvml", {}) or {}
            for key in ("kernel_time_per_sim_s", "repetitions", "time_total_s"):
                row[key] = timing.get(key)
            for key, value in nv.items():
                if isinstance(value, (int, float, str)) and not isinstance(value, bool):
                    row["nvml_" + key] = value
            row["final_checksum"] = (res.get("output") or {}).get("final_checksum")
        else:
            row["stderr"] = err.replace("\n", " | ")
        shutil.rmtree(out, ignore_errors=True)
        rows.append(row)
        print(json.dumps(row), flush=True)
    keys = sorted({k for r in rows for k in r})
    first = ["order", "application", "load", "strategy", "rep", "exit_code", "wall_s"]
    with open(os.path.join(root, "nodes.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=first + [k for k in keys if k not in first])
        w.writeheader()
        w.writerows(rows)
    shutil.rmtree(work, ignore_errors=True)


def fidelity_tasks(parts, apps=("hotspot3d", "fletcher"), only=()):
    """Tarefas (aplicação, carga, estratégia, semente) divididas entre `parts` nós pelo custo estimado (maior primeiro),
    a partir dos tempos de kernel da validação; a divisão é determinística. `apps` e `only` restringem as aplicações e
    as estratégias (sem filtro, todas as do fatorial e os controles)."""
    here = os.path.dirname(os.path.abspath(__file__))
    summary = os.path.join(here, "..", "results", "etapa3-strategies", "summary.csv")
    kernel = {(r["application"], r["strategy"]): float(r["kernel_s"] or 1.0) for r in csv.DictReader(open(summary))}
    tasks = []
    for app in ("hotspot3d", "fletcher"):
        if app not in apps:
            continue
        strategies = (HOTSPOT_FACTORIAL if app == "hotspot3d" else FLETCHER_FACTORIAL) + FIDELITY_CONTROLS[app]
        if only:
            strategies = [s for s in strategies if s in only]
        for index, (load, load_args) in enumerate(FIDELITY_LOADS[app]):
            if app == "fletcher":
                n = int(load[1:])
                scale = ((n + 32) / 280.0) ** 3 * 1.25
            else:
                scale = (2 ** max(index - 1, 0) * 2 if index else 1)  # células em relação a 512x512x8
            for strategy in strategies:
                if strategy == "fp64":
                    continue  # a referência de cada carga é calculada à parte
                seeds = FIDELITY_SEEDS if strategy in FIDELITY_SR[app] else FIDELITY_SEEDS[:1]
                for seed in seeds:
                    tasks.append((kernel.get((app, strategy), 1.0) * scale + 3.0, app, load, strategy, seed))
    tasks.sort(key=lambda t: (-t[0], t[1], t[2], t[3], t[4]))
    loads = [0.0] * parts
    assigned = [[] for _ in range(parts)]
    for task in tasks:
        k = loads.index(min(loads))
        loads[k] += task[0]
        assigned[k].append(task[1:])
    return assigned, loads


def fidelity_phase(args):
    """Executa a parte `args.part` (k/n) da fidelidade: referência FP64 por carga, candidatos em modo de validação,
    métricas do stencil_compare em p (e q no Fletcher); só os metadados e as métricas ficam, não os estados."""
    k, n = (int(x) for x in args.part.split("/"))
    apps = tuple(args.apps.split(","))
    only = set(filter(None, args.only.split(",")))
    assigned, estimate = fidelity_tasks(n, apps, only)
    mine = sorted(assigned[k - 1], key=lambda t: (t[0], t[1], t[2], t[3]))  # agrupa por carga para reusar a referência
    root = os.path.join(args.out, "fidelity")
    work = os.path.join(args.work or args.out, "fidelity-work")  # estados grandes: --work num disco local
    os.makedirs(root, exist_ok=True)
    plan = {"part": args.part, "tasks": len(mine), "estimate_s": round(estimate[k - 1], 1),
            "estimate_all_s": [round(x, 1) for x in estimate]}
    if apps != ("hotspot3d", "fletcher") or only:
        plan.update(apps=list(apps), only=sorted(only))
    json.dump(plan, open(os.path.join(root, "plan.json"), "w"), indent=1)
    rows, reference_key = [], None

    def run(app, load_args, strategy, seed, out):
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out)
        common = ["--output-dir", out, "--mode", "validate", "--nvml-interval-ms", "0", "--rounding-seed", seed]
        if app == "hotspot3d":
            cmd = [os.path.join(args.build, "hotspot3d"), "--precision", strategy, *load_args, *common]
        else:
            binary = "fletcher" if strategy == "fp32" else "fletcher_" + strategy
            cmd = [os.path.join(args.build, binary, "fletcher_CUDA"), *load_args, *common, "--save-q"]
        t0 = time.time()
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
            return p.returncode, p.stderr[-1500:], time.time() - t0
        except subprocess.TimeoutExpired:
            return -9, "timeout", time.time() - t0

    for app, load, strategy, seed in mine:
        load_args = dict(FIDELITY_LOADS[app])[load]
        ref = os.path.join(work, "reference")
        if reference_key != (app, load):
            code, err, wall = run(app, load_args, "fp64", FIDELITY_SEEDS[0], ref)
            reference_key = (app, load) if code == 0 else None
            meta = json.load(open(os.path.join(ref, "result.json"))) if code == 0 else {}
            rows.append({"application": app, "load": load, "strategy": "fp64", "seed": FIDELITY_SEEDS[0], "exit_code": code,
                         "wall_s": round(wall, 3), "kernel_s": meta.get("timing", {}).get("kernel_region_s"),
                         "final_checksum": meta.get("output", {}).get("final_checksum"),
                         **({"stderr": err.replace("\n", " | ")} if code else {})})
            print(json.dumps(rows[-1]), flush=True)
            if code:
                continue
        out = os.path.join(work, "candidate")
        code, err, wall = run(app, load_args, strategy, seed, out)
        row = {"application": app, "load": load, "strategy": strategy, "seed": seed, "exit_code": code,
               "wall_s": round(wall, 3)}
        if code == 0:
            meta = json.load(open(os.path.join(out, "result.json")))
            nc = meta["config"].get("numerical_contract", {})
            row.update(kernel_s=meta.get("timing", {}).get("kernel_region_s"), dtype=meta["output"].get("dtype"),
                       final_checksum=meta["output"].get("final_checksum"), operands=nc.get("operand_precision"),
                       backend=nc.get("backend"))
            for field, name in (("p", "final_state"), ("q", "final_state_q")):
                if not os.path.exists(os.path.join(out, name + ".bin")):
                    continue
                m = compare(args.build, ref, out, name)
                dest = os.path.join(root, app, load, f"{strategy}-{seed}")
                os.makedirs(dest, exist_ok=True)
                json.dump(m, open(os.path.join(dest, f"compare_{field}.json"), "w"), indent=1)
                for key in ("relative_l2_error", "max_abs_error", "rmse", "nonfinite_candidate", "bitwise_equal",
                            "max_abs_error_rel_running_plane_max_interior", "relative_l2_error_interior", "compare_error"):
                    if key in m:
                        row[f"{field}_{key}"] = m[key]
            shutil.copy2(os.path.join(out, "result.json"), os.path.join(root, app, load, f"{strategy}-{seed}", "result.json"))
        else:
            row["stderr"] = err.replace("\n", " | ")
        shutil.rmtree(out, ignore_errors=True)
        rows.append(row)
        print(json.dumps(row), flush=True)
    keys = sorted({key for r in rows for key in r})
    first = ["application", "load", "strategy", "seed", "exit_code", "wall_s"]
    with open(os.path.join(root, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=first + [key for key in keys if key not in first])
        w.writeheader()
        w.writerows(rows)
    shutil.rmtree(work, ignore_errors=True)


FACTORIAL_LOADS = FIDELITY_LOADS  # as 8 cargas de cada aplicação do fatorial (DEC-101)


def factorial_phase(args):
    """Fatorial de tempo com o protocolo do precision-strategies-e3 fora do ReproHPC (segunda arquitetura, GH200). O nó
    k de n executa os blocos (k-1)*B+1 a k*B; cada bloco tem todas as configurações da aplicação numa permutação própria
    (semente mestra, nó e bloco). Grava cada execução ao terminar (retomada), repete falhas até 3 tentativas e não
    começa um bloco que não caiba antes do prazo (--deadline-epoch), estimado pela duração do bloco anterior."""
    k, n = (int(x) for x in args.part.split("/"))
    app = args.app
    strategies = HOTSPOT_FACTORIAL if app == "hotspot3d" else FLETCHER_FACTORIAL
    cells = [(strategy, load, load_args) for strategy in strategies for load, load_args in FACTORIAL_LOADS[app]]
    root = os.path.join(args.out, "factorial")
    os.makedirs(os.path.join(root, "runs"), exist_ok=True)
    table = os.path.join(root, "runs.csv")
    done = set()
    if os.path.exists(table):
        done = {(r["block"], r["order"]) for r in csv.DictReader(open(table)) if r["exit_code"] == "0"}
    fields = ["block", "order", "application", "load", "strategy", "seed", "attempt", "exit_code", "start_utc", "wall_s",
              "kernel_time_per_sim_s", "kernel_time_per_sim_min_s", "kernel_time_per_sim_max_s", "repetitions",
              "time_total_s", "time_total_excluding_graph_setup_s", "graph_setup_s", "kernel_launches", "final_checksum",
              "nvml_sm_clock_min_mhz", "nvml_sm_clock_max_mhz", "nvml_mem_clock_min_mhz", "nvml_mem_clock_max_mhz",
              "nvml_power_mean_mw", "nvml_power_max_mw", "nvml_temp_min_c", "nvml_temp_max_c",
              "nvml_clock_event_reasons_union", "nvml_compute_procs_max_in_region", "nvml_n_samples_in_region", "stderr"]
    new_table = not os.path.exists(table)
    sink = open(table, "a", newline="")
    writer = csv.DictWriter(sink, fieldnames=fields, extrasaction="ignore")
    if new_table:
        writer.writeheader()
        sink.flush()
    previous = None
    for b in range(1, args.blocks + 1):
        block = (k - 1) * args.blocks + b
        if args.deadline_epoch and previous and time.time() + 1.1 * previous > args.deadline_epoch:
            print(json.dumps({"stop_before_block": block, "reason": "deadline", "previous_block_s": round(previous)}), flush=True)
            break
        order = list(range(len(cells)))
        random.Random(args.master_seed * 1000 + block).shuffle(order)
        seed = FIDELITY_SEEDS[(block - 1) % len(FIDELITY_SEEDS)]
        t_block = time.time()
        for position, index in enumerate(order, 1):
            if args.max_rows and position > args.max_rows:
                break  # ensaio: só as primeiras linhas de cada bloco
            if (str(block), str(position)) in done:
                continue
            strategy, load, load_args = cells[index]
            out = os.path.join(args.work or args.out, "factorial-work")
            for attempt in (1, 2, 3):
                shutil.rmtree(out, ignore_errors=True)
                os.makedirs(out)
                common = ["--output-dir", out, "--mode", "benchmark", "--nvml-interval-ms", "100", "--warmup-ms", "500",
                          "--min-region-s", "2", "--rounding-seed", seed, "--cuda-graph", "--no-save-final"]
                if app == "hotspot3d":
                    cmd = [os.path.join(args.build, "hotspot3d"), "--precision", strategy, *load_args, *common]
                else:
                    binary = "fletcher" if strategy == "fp32" else "fletcher_" + strategy
                    cmd = [os.path.join(args.build, binary, "fletcher_CUDA"), *load_args, *common]
                start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                t0 = time.time()
                try:
                    p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
                    code, err = p.returncode, p.stderr[-600:]
                except subprocess.TimeoutExpired:
                    code, err = -9, "timeout"
                row = {"block": block, "order": position, "application": app, "load": load, "strategy": strategy,
                       "seed": seed, "attempt": attempt, "exit_code": code, "start_utc": start,
                       "wall_s": round(time.time() - t0, 3)}
                result = os.path.join(out, "result.json")
                if os.path.exists(result):
                    res = json.load(open(result))
                    timing, nv = res.get("timing", {}), res.get("nvml", {}) or {}
                    row.update({key: timing.get(key) for key in fields if key in timing})
                    row.update({"nvml_" + key: value for key, value in nv.items() if "nvml_" + key in fields})
                    row["final_checksum"] = (res.get("output") or {}).get("final_checksum")
                    shutil.copy2(result, os.path.join(root, "runs", f"b{block:02d}-{position:03d}-{strategy}-{load}-a{attempt}.json"))
                if code:
                    row["stderr"] = err.replace("\n", " | ")
                writer.writerow(row)
                sink.flush()
                print(json.dumps({key: row.get(key) for key in ("block", "order", "strategy", "load", "attempt", "exit_code",
                                                                "kernel_time_per_sim_s")}), flush=True)
                if code == 0:
                    break
        previous = time.time() - t_block
        print(json.dumps({"block_done": block, "seconds": round(previous)}), flush=True)
    sink.close()
    shutil.rmtree(os.path.join(args.work or args.out, "factorial-work"), ignore_errors=True)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--build", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--apps", default="hotspot3d,fletcher")
    a.add_argument("--only", default="")
    a.add_argument("--graph", action="store_true")
    a.add_argument("--nodes", action="store_true")
    a.add_argument("--fidelity", action="store_true")
    a.add_argument("--part", default="1/1", help="parte executada neste nó, k/n (fidelidade e fatorial)")
    a.add_argument("--factorial", action="store_true")
    a.add_argument("--app", default="fletcher", choices=("fletcher", "hotspot3d"))
    a.add_argument("--blocks", type=int, default=4, help="blocos completos por nó no fatorial")
    a.add_argument("--master-seed", type=int, default=20261209)
    a.add_argument("--deadline-epoch", type=float, default=0.0)
    a.add_argument("--work", default="", help="diretório local das execuções do fatorial (padrão: --out)")
    a.add_argument("--max-rows", type=int, default=0, help="ensaio: no máximo N linhas por bloco (0 = todas)")
    args = a.parse_args()
    if args.factorial:
        factorial_phase(args)
        return
    if args.fidelity:
        fidelity_phase(args)
        return
    if args.graph:
        graph_phase(args)
        return
    if args.nodes:
        node_phase(args)
        return
    only = set(filter(None, args.only.split(",")))
    root = os.path.join(args.out, "fields")
    work = os.path.join(args.out, "work")
    os.makedirs(root, exist_ok=True)
    rows = []
    for app in args.apps.split(","):
        strategies = HOTSPOT if app == "hotspot3d" else FLETCHER
        reference = os.path.join(work, app, "fp64")
        for strategy in strategies:
            if only and strategy not in only and strategy != "fp64":
                continue
            out = os.path.join(work, app, strategy)
            shutil.rmtree(out, ignore_errors=True)
            os.makedirs(out)
            t0 = time.time()
            try:
                p = subprocess.run(command(args.build, app, strategy, out), capture_output=True, text=True, timeout=3600)
                code, err = p.returncode, p.stderr[-2000:]
            except subprocess.TimeoutExpired:
                code, err = -9, "timeout"
            wall = time.time() - t0
            row = {"application": app, "strategy": strategy, "exit_code": code, "wall_s": round(wall, 3)}
            if code == 0:
                meta = json.load(open(os.path.join(out, "result.json")))
                nc = meta["config"].get("numerical_contract", {})
                row.update(dtype=meta["output"].get("dtype"), operands=nc.get("operand_precision"),
                           accumulation=nc.get("accumulation_precision"), backend=nc.get("backend"),
                           storage_bits=nc.get("storage_bits_per_value"), tensor=nc.get("uses_tensor_cores"),
                           kernel_s=meta.get("timing", {}).get("kernel_region_s"))
                if strategy != "fp64":
                    m = compare(args.build, reference, out)
                    json.dump(m, open(os.path.join(out, "compare.json"), "w"), indent=1)
                    for key in ("relative_l2_error", "max_abs_error", "rmse", "nonfinite_candidate",
                                "max_abs_error_rel_running_plane_max_interior", "relative_l2_error_interior",
                                "compare_error"):
                        if key in m:
                            row[key] = m[key]
                # Amostras do campo: os planos e o volume esparso, com o manifesto.
                dest = os.path.join(root, app, strategy)
                shutil.rmtree(dest, ignore_errors=True)
                shutil.copytree(os.path.join(out, "states"), dest)
                for name in ("result.json", "compare.json"):
                    if os.path.exists(os.path.join(out, name)):
                        shutil.copy2(os.path.join(out, name), dest)
            else:
                row["stderr"] = err.replace("\n", " | ")
                os.makedirs(os.path.join(root, app, strategy), exist_ok=True)
                open(os.path.join(root, app, strategy, "stderr.txt"), "w").write(err)
            if strategy != "fp64":
                shutil.rmtree(out, ignore_errors=True)  # o estado final completo fica só o da referência
            rows.append(row)
            print(json.dumps(row), flush=True)
    keys = sorted({k for r in rows for k in r})
    first = ["application", "strategy", "exit_code", "wall_s"]
    with open(os.path.join(root, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=first + [k for k in keys if k not in first])
        w.writeheader()
        w.writerows(rows)
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
