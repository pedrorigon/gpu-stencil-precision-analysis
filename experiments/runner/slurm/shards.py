#!/usr/bin/env python3
"""Coleta fragmentada em jobs curtos do Slurm (DEC-040, DEC-044): plano, submissão, acompanhamento e consolidação.

A coleta de um nó é uma sequência fixa de etapas, a mesma da execução completa (factorial.sbatch): as fases anteriores aos
blocos (referências FP64; no desenho v1, também limites temporais e passos fixos) e, para cada bloco de réplica, a passada
de evidência (v1) e depois as medições, na ordem sorteada do desenho. A divisão dessa sequência em jobs é decidida antes
(DEC-044), no plano, e gravada em distribuicao.csv: cada linha é o trabalho exato de um job, um trecho contíguo da
sequência alinhado aos blocos (um bloco por job ou, se ele não couber, cada bloco no mesmo número de partes de tempo
estimado igual; o primeiro bloco divide o primeiro job com o preparo). Cada job executa a sua linha (run_experiment.py
--until) e nada além dela. Se um job não a termina (tempo, queda do nó, erro), o próximo job da mesma cadeia, no mesmo nó,
executa só a sobra, registrada como uma linha nova; as linhas seguintes não mudam. Concluído o primeiro bloco, as linhas
ainda não iniciadas são redistribuídas uma vez, com as durações medidas no nó. Todo job pede o máximo por job da QoS,
lido no cluster no plano e a cada submissão. Os jobs de um nó formam uma cadeia (um depois do outro, no mesmo nó: a
campanha fica no disco local dele); cada nó roda o desenho inteiro, e o nó é fator da análise (DEC-033).

  shards.py costs CAMPANHA|PASTA_DE_CAMPANHAS [--output custos.csv]          (num nó, onde a campanha está)
      duração medida de cada tratamento numa campanha já feita (runs.csv e as validações), para a primeira estimativa
  shards.py plan --costs custos.csv [--design D] [--qos short] [--replicates A..B] --output plano.json
      distribuição prévia: o máximo da QoS, as linhas de cada job (plano-distribuicao.csv) e a linha de cada execução
      (plano-distribuicao-linhas.csv). --replicates A..B divide os blocos entre nós: só com essa opção, nunca por padrão
  shards.py submit --plan plano.json --node NÓ [--depth 3] [--dry-run]
      inicia (ou retoma) a cadeia do nó: confere os limites da QoS no cluster e submete os próximos jobs; cada job repõe
      a fila ao começar e ao terminar (submit --continue), sem intervenção, até a campanha terminar
  shards.py status [--ledger L | --node NÓ]        situação da cadeia, dos jobs e da distribuição (só leitura)
  shards.py halt|resume --ledger L                 interrompe a cadeia (cancela os jobs na fila) ou a libera
  shards.py consolidate ÁREA_DE_CÓPIA... --into DIR
      reconstrói a campanha de cada nó (raw.tar e parts/), confere os SHA-256 e junta as tabelas dos nós
Usados pelos jobs (factorial.sbatch): job-env, limit, record e restore (o disco do nó perdeu a campanha).

Somente biblioteca padrão. Nada aqui mede: os custos só decidem a divisão do trabalho entre os jobs.
"""
import argparse
import collections
import copy
import csv
import datetime
import fcntl
import getpass
import glob
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tarfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
PLAN_SCHEMA = "stencil_shard_plan/2"
LEDGER_SCHEMA = "stencil_shard_ledger/2"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rowstate as S  # noqa: E402  (regra única de validade e de linha concluída; só biblioteca padrão)

DONE_ROW = ("resource_unavailable", "domain_unsupported")  # resultados da linha, não falhas (DEC-028/038)
FINAL_VALIDATION = ("ok", "resource_unavailable", "domain_unsupported")
FIXED_STEP_WORKLOADS = ("hs3d-c120", "hs3d-c248", "hs3d-c504", "hs3d-512x512x8-s20000")  # unified_evidence.fixed_steps
MAX_SETUP_ATTEMPTS = 2  # unified_evidence.Evidence.MAX_SETUP_ATTEMPTS


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def load_json(path):
    with open(path) as f:
        return json.load(f)


def write_json(path, obj):
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=2, sort_keys=True, ensure_ascii=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def seconds(text):
    """[D-]HH:MM:SS, MM:SS ou minutos, como o Slurm escreve durações."""
    days, _, clock = text.rpartition("-")
    parts = [int(p) for p in clock.split(":")]
    if len(parts) == 1:
        parts = [0, parts[0], 0]
    elif len(parts) == 2:
        parts = [0, *parts]
    return (int(days) if days else 0) * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]


def clock(total):
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def truth(value):
    return str(value).lower() in ("1", "true", "yes")


def in_range(value, text):
    if not text:
        return True
    first, _, last = text.partition("..")
    return int(first) <= int(value) <= int(last)


# ---------------------------------------------------------------- custos
def costs_from_campaign(campaign):
    """(aplicação, estratégia, carga) -> {"seconds": mediana das medições ok, "evidence_seconds": a validação}."""
    out = collections.defaultdict(dict)
    runs = os.path.join(campaign, "runs.csv")
    timed = collections.defaultdict(list)
    if os.path.exists(runs):
        for r in read_csv(runs):
            if r["status"] == "ok" and r.get("runner_wall_s"):
                timed[(r["application"], r["precision"], r["workload_id"])].append(float(r["runner_wall_s"]))
    for key, values in timed.items():
        out[key]["seconds"] = statistics.median(values)
    validation = os.path.join(campaign, "validation.csv")
    if os.path.exists(validation):
        for v in read_csv(validation):
            record = os.path.join(campaign, v["run_dir"], "execution.json")
            if os.path.exists(record):
                wall = load_json(record).get("runner_wall_s")
                if isinstance(wall, (int, float)):
                    key = (v["application"], v["precision"], v["workload_id"])
                    out[key]["evidence_seconds"] = max(out[key].get("evidence_seconds", 0.0), float(wall))
    return out


def load_costs(path):
    costs = {}
    for r in read_csv(path):
        key = (r["application"], r["precision"], r["workload_id"])
        costs[key] = {k: float(r[k]) for k in ("seconds", "evidence_seconds") if r.get(k) not in (None, "")}
    return costs


def is_runner_campaign(path):
    """Pasta de campanha do executor: campaign.json com o desenho (as de sessões e sondas, no mesmo results/raw, não têm)."""
    meta = os.path.join(path, "campaign.json")
    return os.path.isfile(meta) and "design_file" in load_json(meta)


def campaign_dirs(path):
    """As campanhas de um caminho: a própria campanha ou uma pasta com campanhas (data/raw ou results/raw de um nó, ou uma
    consolidação). Uma área de cópia (raw.tar, parts/) não serve: extraí-la leria dezenas de GB, e o comando roda num nó,
    não no frontend."""
    if os.path.exists(os.path.join(path, "campaign.json")):
        return [path]
    found = [d for d in sorted(glob.glob(os.path.join(path, "*"))) if is_runner_campaign(d)]
    if found:
        return found
    hint = (" (área de cópia: use a campanha no disco do nó, ou consolidate num nó)"
            if os.path.exists(os.path.join(path, "raw.tar")) or glob.glob(os.path.join(path, "parts", "part-*.tar")) else "")
    sys.exit(f"{path}: nem campanha (campaign.json) nem pasta de campanhas{hint}")


def cmd_costs(a):
    dirs = campaign_dirs(a.campaign)
    costs = {}
    for d in dirs:
        for key, c in costs_from_campaign(d).items():
            merged = costs.setdefault(key, {})
            for k, v in c.items():
                merged[k] = max(merged.get(k, 0.0), v)
    if not costs:
        sys.exit(f"nenhuma duração em {a.campaign} (runs.csv e validation.csv com execution.json)")
    out = open(a.output, "w", newline="") if a.output else sys.stdout
    w = csv.writer(out)
    w.writerow(["application", "precision", "workload_id", "seconds", "evidence_seconds"])
    for key in sorted(costs):
        c = costs[key]
        # Sem medição cronometrada ainda, a validação (que também grava estados) é o limite superior conhecido.
        timed = c.get("seconds", c.get("evidence_seconds"))
        w.writerow([*key, f"{timed:.3f}", f"{c.get('evidence_seconds', timed):.3f}"])
    if a.output:
        out.close()
        print(f"{len(costs)} tratamentos -> {a.output}")


# ---------------------------------------------------------------- plano
def evidence_key(row):
    """A validação que a linha usa (unified_evidence.Evidence.validate): uma por tratamento determinístico, uma por
    semente nos estocásticos."""
    seed = row["rounding_seed"] if truth(row["stochastic"]) else "0"
    return (row["application"], row["precision"], row["workload_id"], seed)


# Distribuição prévia (DEC-044): o trabalho de cada job, decidido antes e gravado em CSV.
SETUP_PHASES = ("temporal_discretization", "fixed_step_control")
V1_SETUP_S = 5400.0  # fases anteriores aos blocos no desenho v1, medidas na tupi5 (cerca de 1,5 h)
LINE_FIELDS = ["line", "version", "kind", "of_line", "block", "part", "with_setup", "first", "until", "steps", "runs",
               "validations", "estimated_s", "state", "job_id", "started", "ended", "reason", "leftover_line"]
ROW_FIELDS = ["step", "kind", "run_order", "line", "block", "part"]
REPLICATES_WARNING = ("AVISO: --replicates divide os blocos do desenho entre nós; o nó fica confundido com os blocos e as "
                      "comparações entre nós deixam de ser justas. Use só por decisão explícita (DEC-044).")


def step_id(kind, row):
    return f"{kind}:{row['run_order']}"


def evidence_phase(phases):
    return phases is None or "field_and_full_state_validation" in phases


def full_sequence(design, replicates="", phases=None):
    """Todas as etapas da coleta de um nó, na ordem da execução completa, a partir de nada feito."""
    fresh = {"setup_done": False, "done": set(), "validated": set(), "evidence": evidence_phase(phases)}
    return pending_steps(design, fresh, replicates)


def by_block(steps):
    groups = collections.OrderedDict()
    for kind, row in steps:
        groups.setdefault(row["replicate"], []).append((kind, row))
    return list(groups.items())


def part_time(part, cost):
    return sum(cost(row, kind) for kind, row in part)


def split_equal(steps, cost, parts):
    """`parts` trechos contínuos de tempo estimado o mais igual possível; a ordem sorteada não muda."""
    times = [cost(row, kind) for kind, row in steps]
    total, bounds, acc, j = sum(times), [0], 0.0, 0
    for i in range(1, parts):
        target = total * i / parts
        while j < len(steps) - 1 and acc + times[j] <= target:
            acc, j = acc + times[j], j + 1
        if j < len(steps) - 1 and target - acc > acc + times[j] - target:
            acc, j = acc + times[j], j + 1
        if j > bounds[-1]:
            bounds.append(j)
    bounds.append(len(steps))
    return [steps[a:b] for a, b in zip(bounds, bounds[1:]) if b > a]


def parts_needed(steps, cost, capacity):
    """O menor número de partes iguais em que cada parte cabe no tempo útil; uma etapa maior que ele fica sozinha."""
    if not steps:
        return 1
    k = max(1, math.ceil(part_time(steps, cost) / capacity)) if capacity > 0 else len(steps)
    while k < len(steps) and any(len(p) > 1 and part_time(p, cost) > capacity for p in split_equal(steps, cost, k)):
        k += 1
    return min(k, len(steps))


def new_line(number, version, block, label, part, cost, setup_s=0.0, kind="plan", of_line=""):
    return {"line": number, "version": version, "kind": kind, "of_line": of_line, "block": block, "part": label,
            "with_setup": bool(setup_s), "first": step_id(*part[0]) if part else "setup",
            "until": step_id(*part[-1]) if part else "setup", "steps": len(part),
            "runs": sum(k == "timed" for k, _ in part), "validations": sum(k == "evidence" for k, _ in part),
            "estimated_s": round(part_time(part, cost) + setup_s), "state": "pending", "job_id": "", "started": "",
            "ended": "", "reason": "", "leftover_line": ""}


def distribute(steps, cost, first_capacity, capacity, setup_s, start=1, version=1):
    """As linhas da distribuição: cada bloco num job ou, se ele não couber, em k partes de tempo igual, o mesmo k em todos
    os blocos depois do primeiro. O primeiro bloco divide o primeiro job com o preparo, com o seu próprio k; se o preparo
    deixar menos da metade do tempo útil, ele fica sozinho na primeira linha."""
    lines, blocks = [], by_block(steps)
    if setup_s and first_capacity - setup_s < capacity / 2:
        lines.append(new_line(start, version, blocks[0][0] if blocks else "", "preparo", [], cost, setup_s))
        setup_s = 0.0
    others = blocks[1:] if setup_s else blocks
    k_other = max((parts_needed(s, cost, capacity) for _, s in others), default=1)
    for position, (block, block_steps) in enumerate(blocks):
        own = bool(setup_s) and position == 0
        k = parts_needed(block_steps, cost, min(first_capacity - setup_s, capacity)) if own else k_other
        parts = split_equal(block_steps, cost, k)
        for i, part in enumerate(parts, 1):
            extra = setup_s if own and i == 1 else 0.0
            lines.append(new_line(start + len(lines), version, block, f"{i}/{len(parts)}", part, cost, extra))
    return lines


def sequence_index(sequence):
    return {step_id(kind, row): i for i, (kind, row) in enumerate(sequence)}


def line_steps(line, sequence, index):
    if line["until"] == "setup":
        return []
    return sequence[index[line["first"]]:index[line["until"]] + 1]


def row_map(lines, sequence, index):
    """A linha da distribuição de cada etapa (distribuicao-linhas.csv)."""
    return [{"step": step_id(kind, row), "kind": kind, "run_order": row["run_order"], "line": line["line"],
             "block": line["block"], "part": line["part"]}
            for line in lines for kind, row in line_steps(line, sequence, index)]


def write_rows(path, fields, rows):
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def estimate_setup(design, replicates, phases, cost):
    """Segundos do preparo da cadeia: no desenho v2, as referências FP64 (uma execução FP64 por carga); no v1, ou com as
    fases opcionais de preparo, o valor medido na tupi5."""
    if phases is None or any(p in phases for p in SETUP_PHASES):
        return V1_SETUP_S, "fases de preparo do desenho v1 (medidas na tupi5)"
    loads = sorted({(r["application"], r["workload_id"]) for r in design if in_range(r["replicate"], replicates)})
    total = sum(cost({"application": app, "precision": "fp64", "workload_id": w}, "timed") for app, w in loads)
    return float(total), f"referências FP64 de {len(loads)} cargas"


def parse_assumed(text):
    if not text:
        return None
    wall, jobs, submit = text.split(",")
    return {"max_wall_s": seconds(wall), "max_jobs": int(jobs), "max_submit": int(submit), "source": "--assume-limits"}


def qos_window(qos, assumed=None):
    """Os limites da QoS lidos no cluster agora (sacctmgr no frontend, scontrol nos nós), com o máximo por job."""
    limits = qos_limits(qos) or assumed or {}
    if not limits.get("max_wall_s"):
        sys.exit(f"o máximo por job da QoS {qos} não foi informado pelo cluster (sacctmgr, scontrol): confira, ou use "
                 "--assume-limits")
    return limits


def capacities(window, params):
    """Tempo útil do primeiro job (preparo completo) e dos seguintes (retomada), descontadas a margem e a folga."""
    first = (window - params["startup_s"] - params["margin_s"]) * params["fill"]
    later = (window - params["resume_startup_s"] - params["margin_s"]) * params["fill"]
    return first, later


def plan_parameters(a, design, phases, cost):
    params = {"startup_s": a.startup_s, "resume_startup_s": a.resume_startup_s, "margin_s": a.margin_s, "fill": a.fill,
              "default_cost": a.default_cost, "revise": not a.no_revision}
    if a.setup_s is None:
        params["setup_s"], params["setup_source"] = estimate_setup(design, a.replicates, phases, cost)
    else:
        params["setup_s"], params["setup_source"] = float(a.setup_s), "--setup-s"
    return params


def write_distribution(output, lines, sequence):
    """As duas tabelas da distribuição, ao lado do plano: as linhas (uma por job) e a linha de cada etapa."""
    stem = os.path.splitext(os.path.abspath(output))[0]
    distribution, rows = f"{stem}-distribuicao.csv", f"{stem}-distribuicao-linhas.csv"
    write_rows(distribution, LINE_FIELDS, lines)
    write_rows(rows, ROW_FIELDS, row_map(lines, sequence, sequence_index(sequence)))
    return distribution, rows


def cmd_plan(a):
    design, phases = read_csv(a.design), design_phases(a.design)
    limits = qos_window(a.qos, parse_assumed(a.assume_limits))
    cost = step_cost_function(load_costs(a.costs), default_cost=a.default_cost)
    params = plan_parameters(a, design, phases, cost)
    first, later = capacities(limits["max_wall_s"], params)
    if min(first, later) <= 0:
        sys.exit("o job não tem tempo útil no máximo da QoS: reveja --startup-s, --resume-startup-s e --margin-s")
    sequence = full_sequence(design, a.replicates, phases)
    lines = distribute(sequence, cost, first, later, params["setup_s"])
    distribution, rows = write_distribution(a.output, lines, sequence)
    total = sum(line["estimated_s"] for line in lines)
    write_json(a.output, {
        "schema": PLAN_SCHEMA, "created": now(), "design": os.path.relpath(os.path.abspath(a.design), ROOT),
        "design_sha256": sha256(a.design), "costs": os.path.abspath(a.costs), "costs_sha256": sha256(a.costs),
        "replicates": a.replicates, "qos": a.qos, "qos_limits": limits, "job_time": clock(limits["max_wall_s"]),
        "job_time_s": limits["max_wall_s"], "parameters": params, "capacity_s": {"first": round(first), "later": round(later)},
        "assignments": lines, "estimated_jobs": len(lines), "estimated_s": total,
        "distribution_csv": distribution, "distribution_sha256": sha256(distribution),
        "rows_csv": rows, "rows_sha256": sha256(rows)})
    print(f"{len(lines)} linhas (jobs) de até {clock(limits['max_wall_s'])}, o máximo da QoS {a.qos} ({limits['source']}); "
          f"{total / 3600:.1f} h estimadas; {round(later / 60)} min úteis por job -> {a.output}, {distribution}")
    if a.replicates:
        print(f"{REPLICATES_WARNING} Réplicas deste plano: {a.replicates}.", file=sys.stderr)


# ---------------------------------------------------------------- progresso (no nó, sobre a campanha)
def design_phases(design_csv):
    """Fases do desenho (metadados ao lado do CSV, gerados por precision_factorial.R): None num desenho v1, em que todas
    as fases rodam; no v2 (DEC-041), só as listadas."""
    meta = os.path.splitext(design_csv)[0] + ".meta.json"
    if not os.path.exists(meta):
        return None
    data = load_json(meta)
    return set(data.get("phases") or []) if str(data.get("schema", "")).endswith("/2") else None


def ledger_phases(ledger, campaign):
    path = os.path.join(campaign, "inputs", os.path.basename(ledger["plan"]["design"]))
    if not os.path.exists(path):
        path = os.path.join(ledger["repo"], ledger["plan"]["design"])
    return design_phases(path)


def campaign_progress(design, campaign, replicates="", phases=None):
    """O que da sequência já está feito, com as mesmas regras do executor (rowstate.row_done; run_experiment.py pending e
    validate). phases: None (desenho v1, todas as fases) ou o conjunto de fases do desenho v2."""
    rows = [r for r in design if in_range(r["replicate"], replicates)]
    done = set()
    runs = os.path.join(campaign, "runs.csv")
    if os.path.exists(runs):
        attempts = collections.defaultdict(list)
        for r in read_csv(runs):
            attempts[r["run_order"]].append(r)
        done = {k for k, a in attempts.items() if S.row_done(a, True, 3)}
    validated = set()
    validation = os.path.join(campaign, "validation.csv")
    if os.path.exists(validation):
        for v in read_csv(validation):
            if v["status"] in FINAL_VALIDATION:
                validated.add((v["application"], v["precision"], v["workload_id"], str(v["rounding_seed"])))

    def settled(base):  # fase anterior aos blocos: feita, ou falhou o máximo de vezes (não se repete sozinha)
        receipts = [load_json(p)["status"] for p in sorted(glob.glob(os.path.join(base, "a*", "receipt.json")))]
        return "ok" in receipts or len(receipts) >= MAX_SETUP_ATTEMPTS

    workloads = sorted({r["workload_id"] for r in rows})
    legacy = phases is None
    setup = os.path.isdir(campaign)
    if legacy or "temporal_discretization" in phases:
        setup = setup and all(settled(os.path.join(campaign, "validation", "temporal_limits", w)) for w in workloads)
    if legacy or "fixed_step_control" in phases:
        setup = setup and all(settled(os.path.join(campaign, "validation", "full_temperature_evolution", w))
                              for w in FIXED_STEP_WORKLOADS if w in workloads)
    pending = [r for r in rows if r["run_order"] not in done]
    evidence = legacy or "field_and_full_state_validation" in phases
    return {"rows": len(rows), "timed_done": len(rows) - len(pending), "validations": len(validated), "setup_done": setup,
            "complete": setup and not pending, "done": done, "validated": validated, "evidence": evidence}


def step_cost_function(costs, measured=None, default_cost=None, step_s=5.0):
    """Segundos estimados de uma etapa: a duração medida nesta campanha (neste nó, nesta trava), senão a do arquivo de
    custos, senão default_cost; mais step_s entre duas execuções (verificações e pausa do executor)."""
    measured = measured or {}

    def cost(row, kind):
        key = (row["application"], row["precision"], row["workload_id"])
        field = "evidence_seconds" if kind == "evidence" else "seconds"
        for source in (measured, costs):
            c = source.get(key)
            if c:
                value = c.get(field, c.get("seconds", c.get("evidence_seconds")))
                if value is not None:
                    return value + step_s
        if default_cost is None:
            raise SystemExit(f"tratamento sem duração conhecida: {key} (dê --default-cost)")
        return default_cost + step_s
    return cost


def pending_steps(design, progress, replicates=""):
    """Etapas ainda por fazer, na ordem da coleta (run_experiment.py run_design): para cada bloco com linhas pendentes, as
    validações que faltam (uma por tratamento determinístico, uma por semente nos estocásticos) e depois as medições."""
    rows = [r for r in design if in_range(r["replicate"], replicates) and r["run_order"] not in progress["done"]]
    blocks = collections.OrderedDict()
    for r in rows:
        blocks.setdefault(r["replicate"], []).append(r)
    validated = set(progress["validated"])
    steps = []
    for block in blocks.values():
        for r in block:
            key = evidence_key(r)
            if progress.get("evidence", True) and key not in validated:  # desenho v2: sem passada de evidências
                steps.append(("evidence", r))
                validated.add(key)
        steps += [("timed", r) for r in block]
    return steps


# Linhas da distribuição no nó. O que está feito vem da campanha no disco do nó (runs.csv e validation.csv), a fonte da
# verdade: o livro pode não ter o fim de um job que caiu.
def step_done(kind, row, progress):
    if kind == "timed":
        return row["run_order"] in progress["done"]
    return evidence_key(row) in progress["validated"]


def line_done(line, sequence, index, progress):
    if line["with_setup"] and not progress["setup_done"]:
        return False
    return all(step_done(k, r, progress) for k, r in line_steps(line, sequence, index))


def refresh_lines(lines, sequence, index, progress):
    """Marca como concluídas as linhas que a campanha já tem inteiras (também uma linha parcial que a sobra completou)."""
    for line in lines:
        if line["state"] in ("pending", "running", "partial") and line_done(line, sequence, index, progress):
            line.update(state="done", ended=line["ended"] or now())


def next_line(lines):
    """A primeira linha ainda por fazer: pendente, em andamento ou parcial sem sobra; as substituídas ficam de fora."""
    for line in lines:
        if line["state"] in ("pending", "running") or (line["state"] == "partial" and not line["leftover_line"]):
            return line
    return None


def add_leftover(ledger, line, ctx):
    """A sobra de uma linha que o job dela não terminou: uma linha nova, logo depois dela, só com as etapas que faltam. O
    próximo job da mesma cadeia, no mesmo nó, executa só a sobra; as linhas seguintes não mudam. O motivo é o que o
    registro do fim do job deixou na linha (record); sem ele, o job caiu sem registrar o fim."""
    missing = [(k, r) for k, r in line_steps(line, ctx.sequence, ctx.index) if not step_done(k, r, ctx.progress)]
    setup = ledger["limits"]["setup_s"] if line["with_setup"] and not ctx.progress["setup_done"] else 0.0
    number = max(int(other["line"]) for other in ledger["assignments"]) + 1
    left = new_line(number, line["version"], line["block"], line["part"], missing, ctx.cost, setup,
                    kind="leftover", of_line=line["line"])
    left["reason"] = line["reason"] or f"job {line['job_id']} sem registro de fim (queda do nó ou do job)"
    line.update(state="partial", reason=left["reason"], leftover_line=number)
    ledger["assignments"].insert(ledger["assignments"].index(line) + 1, left)
    return left


def first_block_done(lines):
    first = lines[0]["block"]
    return all(line["state"] in ("done", "replaced") for line in lines if line["block"] == first)


def revise_after_first_block(ledger, ctx):
    """Revisão planejada (DEC-044): concluído o primeiro bloco da cadeia, as linhas ainda não iniciadas são redistribuídas
    uma única vez, com as durações medidas neste nó. Devolve as linhas novas (vazio se nada mudou)."""
    lines = ledger["assignments"]
    if not ledger["limits"].get("revise") or ledger.get("revision") or not ctx.measured or not first_block_done(lines):
        return []
    todo = [line for line in lines if line["state"] == "pending" and not line["job_id"]]
    steps = [s for line in todo for s in line_steps(line, ctx.sequence, ctx.index)]
    # Registrada mesmo sem linhas a refazer (um bloco só): a revisão é uma vez, e a versão só muda se a distribuição mudar.
    ledger["revision"] = {"at": now(), "version": ledger.get("version", 1), "replaced": [], "new": []}
    if not steps:
        return []
    version = ledger.get("version", 1) + 1
    later = ledger["plan"]["capacity_s"]["later"]
    new = distribute(steps, ctx.cost, later, later, 0.0, start=max(int(line["line"]) for line in lines) + 1, version=version)
    for line in todo:
        line.update(state="replaced", reason=f"redistribuída na versão {version}, com as durações medidas no nó")
    lines.extend(new)
    ledger["version"] = version
    ledger["revision"].update(version=version, replaced=[line["line"] for line in todo], new=[line["line"] for line in new])
    return new


def chain_context(ledger, campaign):
    """O que a cadeia precisa saber da campanha no disco do nó: a sequência, o que está feito e os custos."""
    design, phases = ledger_design(ledger, campaign), ledger_phases(ledger, campaign)
    replicates = ledger.get("replicates", "")
    sequence = full_sequence(design, replicates, phases)
    measured = costs_from_campaign(campaign) if os.path.isdir(campaign) else {}
    return types.SimpleNamespace(
        sequence=sequence, index=sequence_index(sequence), measured=measured,
        progress=campaign_progress(design, campaign, replicates, phases),
        cost=step_cost_function(load_costs(ledger["costs"]), measured, ledger["limits"].get("default_cost")))


def chain_file(ledger, name):
    return os.path.join(os.path.dirname(ledger["path"]), name)


def save_distribution(ledger):
    """distribuicao.csv da cadeia: todas as linhas, com sobras, substituições e o estado de cada uma."""
    write_rows(chain_file(ledger, "distribuicao.csv"), LINE_FIELDS, ledger.get("assignments", []))


def save_version(ledger, lines, ctx):
    version = ledger.get("version", 1)
    write_rows(chain_file(ledger, f"distribuicao-v{version}.csv"), LINE_FIELDS, ledger["assignments"])
    write_rows(chain_file(ledger, f"distribuicao-linhas-v{version}.csv"), ROW_FIELDS, row_map(lines, ctx.sequence, ctx.index))


# ---------------------------------------------------------------- livro da cadeia e Slurm
class Ledger:
    """O livro da cadeia de um nó (<área de cópia>/shards.json): plano, parâmetros da submissão, jobs e progresso."""

    def __init__(self, path, read_only=False):
        self.path = path
        self.read_only = read_only  # --dry-run: só a leitura, sem criar a pasta, a trava ou o livro
        self.lock = None

    def __enter__(self):
        if not self.read_only:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self.lock = open(self.path + ".lock", "w")
            try:
                # Trava POSIX (lockf), e não flock: o livro fica no /home, servido por NFS pelo frontend. Lá, um flock local
                # e o de um nó (que o NFS emula com uma trava POSIX) não se excluem; duas travas POSIX, sim.
                fcntl.lockf(self.lock, fcntl.LOCK_EX)
            except OSError:
                pass  # sem trava neste sistema de arquivos: os jobs de um nó são sequenciais
        self.data = load_json(self.path) if os.path.exists(self.path) else None
        return self

    def __exit__(self, *exc):
        if self.lock:
            self.lock.close()

    def save(self):
        if self.read_only:
            raise RuntimeError(f"{self.path}: livro aberto só para leitura (--dry-run)")
        write_json(self.path, self.data)


def run(cmd, check=True):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError as error:  # sem as ferramentas do Slurm (fora do cluster): consulta vazia, e não um erro
        if check:
            raise SystemExit(f"{cmd[0]}: comando não encontrado ({error})")
        return subprocess.CompletedProcess(cmd, 127, "", str(error))
    if check and p.returncode != 0:
        raise SystemExit(f"{' '.join(cmd)}: {p.stderr.strip() or p.stdout.strip()}")
    return p


def qos_limits(qos):
    """Limites da QoS como o cluster os informa agora: sacctmgr (frontend) ou scontrol show assoc_mgr (nós). {} se nenhum
    dos dois responder: a submissão então depende de --assume-limits."""
    p = run(["sacctmgr", "-nP", "show", "qos", qos, "format=Name,Priority,MaxWall,MaxJobsPU,MaxSubmitPU"], check=False)
    for line in p.stdout.splitlines():
        f = line.split("|")
        if len(f) >= 5 and f[0] == qos:
            return {"priority": f[1], "max_wall_s": seconds(f[2]) if f[2] else None,
                    "max_jobs": int(f[3]) if f[3] else None, "max_submit": int(f[4]) if f[4] else None, "source": "sacctmgr"}
    p = run(["scontrol", "show", "assoc_mgr", "flags=qos", f"qos={qos}"], check=False)
    return parse_assoc_mgr(p.stdout, qos)


def parse_assoc_mgr(text, qos):
    """Limites de uma QoS na saída de `scontrol show assoc_mgr flags=qos`: MaxWallPJ em minutos, os limites por usuário
    como LIMITE(uso), "N" quando não há limite."""
    if f"QOS={qos}(" not in text:
        return {}

    def field(name):
        m = re.search(r"\b" + name + r"=(\d+|N)\b", text)
        return int(m.group(1)) if m and m.group(1) != "N" else None
    wall = field("MaxWallPJ")
    priority = field("Priority")
    return {"priority": "" if priority is None else str(priority), "max_wall_s": wall * 60 if wall else None,
            "max_jobs": field("MaxJobsPU"), "max_submit": field("MaxSubmitJobsPU"), "source": "scontrol assoc_mgr"}


def queued(qos=None, job_ids=None):
    """Jobs do usuário na fila ou rodando: {id: estado}."""
    cmd = ["squeue", "-h", "-o", "%i %T"]
    if job_ids is not None:
        if not job_ids:
            return {}
        cmd += ["-j", ",".join(str(j) for j in job_ids)]
    else:
        cmd += ["-u", getpass.getuser()]
        if qos:
            cmd += ["-q", qos]
    p = run(cmd, check=False)
    return dict(line.split()[:2] for line in p.stdout.splitlines() if len(line.split()) >= 2)


def partition_of(node):
    p = run(["sinfo", "-h", "-n", node, "-o", "%P"], check=False)
    names = [x.rstrip("*") for x in p.stdout.split()]
    # Um nó pode estar em mais de uma partição (tupi1: shared e tupi): a do seu grupo de nós vem primeiro.
    own = re.sub(r"\d+$", "", node)
    return own if own in names or not names else names[0]


def backup_dir(set_name, commit, node):
    return os.path.join(os.path.expanduser("~"), f"stencil-factorial-{set_name}", commit[:7], node)


def git_commit(repo, rev="HEAD"):
    return run(["git", "-C", repo, "rev-parse", "--verify", f"{rev}^{{commit}}"]).stdout.strip()


def submit_environment(environ=None):
    """Ambiente do sbatch de um fragmento: o de quem submete, sem as variáveis de um job (SLURM_*, SBATCH_*, a pasta
    temporária do job) nem as da coleta (STENCIL_*), que a cadeia define de novo para cada job."""
    environ = dict(os.environ if environ is None else environ)
    job = environ.get("SLURM_JOB_ID", "")
    out = {k: v for k, v in environ.items() if not k.startswith(("SLURM_", "SBATCH_", "SALLOC_", "STENCIL_"))}
    if job and job in out.get("TMPDIR", ""):
        del out["TMPDIR"]
    return out


def next_index(ledger):
    return max((j["shard"] for j in ledger["jobs"]), default=0) + 1


def refresh_jobs(ledger):
    """Atualiza o estado dos jobs do livro pelo squeue: os que saíram da fila ficam "finished"."""
    ids = [j["job_id"] for j in ledger["jobs"] if j.get("state") == "queued"]
    states = queued(job_ids=ids)
    for j in ledger["jobs"]:
        if j.get("state") == "queued" and str(j["job_id"]) not in states:
            j["state"] = "finished"
    return states


def qos_now(ledger):
    """Os limites da QoS lidos agora e o máximo por job que todo job pede (DEC-044). Abaixo do máximo usado no plano, a
    distribuição deixa de caber, e a cadeia é interrompida. Devolve (limites, nota); sem limites, nada é submetido."""
    limits = qos_limits(ledger["qos"]) or ledger.get("assumed_limits") or {}
    if not limits:
        return None, f"limites da QoS {ledger['qos']} indisponíveis (sacctmgr e scontrol): nada submetido; use --assume-limits"
    wall, planned = limits.get("max_wall_s"), ledger["plan"]["job_time_s"]
    if not wall or wall < planned:
        ledger["halted"] = (f"o máximo por job da QoS {ledger['qos']} é {clock(wall) if wall else 'desconhecido'}, menor que o "
                            f"do plano ({clock(planned)}): refaça a distribuição (shards.py plan) e retome a cadeia")
        return None, f"cadeia interrompida: {ledger['halted']}"
    ledger["job_time_s"], ledger["job_time"] = wall, clock(wall)
    return limits, ""


def jobs_to_submit(ledger, limits):
    """Quantos jobs submeter agora: até a profundidade da fila, dentro do limite da QoS e do máximo de jobs da cadeia."""
    in_system = len(queued(qos=ledger["qos"]))
    room = (limits.get("max_submit") or 10 ** 6) - in_system - 1  # um de folga para o usuário
    want = ledger["depth"] - sum(1 for j in ledger["jobs"] if j.get("state") == "queued")
    left = ledger["max_jobs"] - len(ledger["jobs"])
    notes = []
    if want > 0 and room <= 0:
        notes.append(f"QoS {ledger['qos']}: {in_system} jobs seus no sistema, limite de {limits.get('max_submit')}; nada submetido agora")
    if want > 0 and left <= 0:
        notes.append(f"a cadeia chegou ao máximo de {ledger['max_jobs']} jobs sem terminar a campanha: confira (status) e "
                     f"libere mais com shards.py resume --ledger {ledger['path']} --more-jobs N")
    return max(0, min(want, room, left)), notes


def sbatch_command(ledger, index, previous):
    # O job recebe o ambiente de quem submete (--export=ALL: sem ele, nem HOME, USER e PATH chegam ao job), menos o que é
    # de um job ou da coleta: a partir do segundo, quem submete é o job anterior, e nada dele (identificação do Slurm,
    # pasta temporária, variáveis da coleta) pode passar para o seguinte. A cadeia define o que vale.
    env = {**ledger.get("env", {}), "STENCIL_SHARD": index, "STENCIL_SHARD_LEDGER": ledger["path"],
           "STENCIL_SET": ledger["set"], "STENCIL_COMMIT": ledger["commit"], "STENCIL_BACKUP": os.path.dirname(ledger["path"])}
    cmd = ["sbatch", "--parsable", "-p", ledger["partition"], "-w", ledger["node"], f"--qos={ledger['qos']}",
           f"--time={ledger['job_time']}", f"--job-name=stencil-{ledger['set']}-{ledger['node']}-{index}",
           f"--output={os.path.join(os.path.dirname(ledger['path']), 'shard-%j.out')}",
           "--export=ALL," + ",".join(f"{k}={v}" for k, v in env.items())]
    if previous:
        cmd.append(f"--dependency=afterany:{previous}")
    return cmd + [os.path.join("experiments", "runner", "slurm", "shard.sbatch")]


def submit_job(ledger, index, previous, dry_run):
    """Um job da cadeia, depois de `previous` (no dry-run, só o comando): (o id dele, None se recusado; a nota)."""
    cmd = sbatch_command(ledger, index, previous)
    if dry_run:
        return (previous or 0) + 1, "[dry-run] " + " ".join(shlex.quote(c) for c in cmd)
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=ledger["repo"], env=submit_environment())
    if p.returncode != 0:
        return None, f"sbatch recusou o job {index} da cadeia: {p.stderr.strip()}"
    job_id = p.stdout.strip().split(";")[0]
    ledger["jobs"].append({"shard": index, "job_id": job_id, "submitted": now(), "state": "queued", "after": previous})
    return int(job_id), f"job {index} da cadeia: {job_id}" + (f", depois do {previous}" if previous else "")


def submit_more(ledger, dry_run=False, exclude_job=None):
    """Submete jobs até a profundidade da fila, respeitando os limites da QoS e o máximo de jobs da cadeia. Devolve as
    linhas do relato."""
    if ledger.get("halted"):
        return [f"cadeia interrompida ({ledger['halted']}): nada submetido; shards.py resume a libera"]
    if ledger.get("progress", {}).get("complete"):
        return ["campanha completa: nada a submeter"]
    states = refresh_jobs(ledger)
    limits, note = qos_now(ledger)
    if limits is None:
        return [note]
    count, notes = jobs_to_submit(ledger, limits)
    mine = [j for j in ledger["jobs"] if j.get("state") == "queued"]
    previous = max((int(j["job_id"]) for j in mine if str(j["job_id"]) in states), default=None)
    if previous is None and exclude_job:
        previous = int(exclude_job)  # o job que está rodando esta chamada: o próximo só depois dele
    first = next_index(ledger)
    for index in range(first, first + count):
        previous_job, note = submit_job(ledger, index, previous, dry_run)
        notes.append(note)
        if previous_job is None:
            break
        previous = previous_job
    return notes


def continue_chain(a):
    """Repõe a fila de uma cadeia existente (os jobs dela, ao começar e ao terminar)."""
    path = a.ledger or sys.exit("--continue exige --ledger")
    with Ledger(path, read_only=a.dry_run) as book:
        if book.data is None:
            sys.exit(f"livro inexistente: {path}")
        notes = submit_more(book.data, a.dry_run, exclude_job=os.environ.get("SLURM_JOB_ID"))
        if not a.dry_run:
            book.save()
    if notes:
        print("\n".join(notes))


PLAN_FILES = (("costs", "costs_sha256", "costs.csv"), ("distribution_csv", "distribution_sha256", "distribuicao-v1.csv"),
              ("rows_csv", "rows_sha256", "distribuicao-linhas-v1.csv"))  # (caminho, SHA-256, nome da cópia na cadeia)


def load_plan(path, repo):
    """O plano, conferido inteiro antes de qualquer cópia ou submissão (também no --dry-run): esquema, desenho e arquivos."""
    plan = load_json(path)
    if plan.get("schema") != PLAN_SCHEMA:
        sys.exit(f"{path} não é um plano de distribuição ({PLAN_SCHEMA}): refaça com shards.py plan")
    if sha256(os.path.join(repo, plan["design"])) != plan["design_sha256"]:
        sys.exit(f"o desenho {plan['design']} mudou desde o plano: refaça o plano")
    for key, digest, _ in PLAN_FILES:
        if sha256(plan[key]) != plan[digest]:
            sys.exit(f"{plan[key]} mudou desde o plano: refaça o plano")
    return plan


def submit_env(a):
    env = {}
    for item in a.env:
        key, eq, value = item.partition("=")
        if not eq or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key) or "," in value:
            sys.exit(f"--env espera NOME=VALOR, sem vírgulas: {item}")
        env[key] = value
    for key in ("STENCIL_CLOCK_MHZ", "STENCIL_PLATFORM"):  # o que a execução completa lê do ambiente de quem submete
        if os.environ.get(key) and key not in env:
            env[key] = os.environ[key]
    return env


def new_ledger(a, plan, path, repo, commit, set_name):
    """O livro de uma cadeia nova, com a distribuição do plano (versão 1) e cópias dos arquivos dele (já conferidos por
    load_plan): os custos e a distribuição de que a cadeia depende não mudam com o plano original."""
    env = submit_env(a)  # conferidas antes de qualquer cópia: um erro aqui não deixa arquivos pela metade
    folder = os.path.dirname(path)
    if not a.dry_run:
        for key, _, name in PLAN_FILES:
            shutil.copyfile(plan[key], os.path.join(folder, name))
    limits = {k: plan["parameters"][k] for k in ("startup_s", "resume_startup_s", "fill", "setup_s", "default_cost", "revise")}
    return {"schema": LEDGER_SCHEMA, "created": now(), "path": path, "repo": repo, "node": a.node,
            "partition": a.partition or partition_of(a.node), "qos": plan["qos"], "job_time": plan["job_time"],
            "job_time_s": plan["job_time_s"], "set": set_name, "commit": commit, "depth": a.depth,
            "replicates": plan.get("replicates", ""), "costs": os.path.join(folder, "costs.csv"), "plan": plan, "jobs": [],
            "assignments": copy.deepcopy(plan["assignments"]), "version": 1, "revision": None,
            "max_jobs": a.max_jobs or 2 * plan["estimated_jobs"] + 5, "limits": limits, "env": env,
            "progress": {}, "halted": ""}


def chain_data(data, a, plan, path, repo, commit, set_name):
    """O livro da cadeia deste nó e commit: um novo, ou o existente, se for do mesmo esquema, desenho e réplicas."""
    if data is None:
        return new_ledger(a, plan, path, repo, commit, set_name)
    if (data.get("schema") != LEDGER_SCHEMA or data["plan"]["design_sha256"] != plan["design_sha256"]
            or data.get("replicates", "") != plan.get("replicates", "")):
        sys.exit(f"{path} já tem outra cadeia (outro esquema, desenho ou réplicas) para este nó e commit: use shards.py "
                 f"status, ou outro --ledger")
    return data


def print_qos(ledger):
    limits = qos_limits(ledger["qos"]) or ledger.get("assumed_limits") or {}
    if limits:
        print(f"QoS {ledger['qos']} ({limits['source']}): prioridade {limits.get('priority', '?')}, até "
              f"{clock(limits['max_wall_s']) if limits.get('max_wall_s') else 'sem limite'} por job, "
              f"{limits.get('max_jobs')} jobs rodando e {limits.get('max_submit')} submetidos por usuário")


def design_set(repo, design):
    """Conjunto do desenho (full, smoke, validation ou acceptance: o STENCIL_SET do factorial.sbatch), o declarado nos metadados gerados
    com ele (precision_factorial.R); sem metadados, pelo nome do arquivo, como antes. Um desenho novo tomado por full
    rodaria, nos jobs da cadeia, o desenho da campanha completa."""
    meta = os.path.splitext(os.path.join(repo, design))[0] + ".meta.json"
    declared = load_json(meta).get("set") if os.path.exists(meta) else None
    return declared or ("smoke" if "smoke" in os.path.basename(design) else "full")


def cmd_submit(a):
    if a.cont:
        return continue_chain(a)
    if not (a.plan and a.node):
        sys.exit("submit exige --plan e --node (ou --continue --ledger)")
    repo = os.path.abspath(a.repo)
    plan = load_plan(a.plan, repo)
    if a.qos and a.qos != plan["qos"]:
        sys.exit(f"o plano foi feito para a QoS {plan['qos']}, não {a.qos}: refaça o plano com --qos {a.qos}")
    commit = git_commit(repo, a.commit)
    set_name = design_set(repo, plan["design"])
    path = os.path.abspath(a.ledger or os.path.join(backup_dir(set_name, commit, a.node), "shards.json"))
    with Ledger(path, read_only=a.dry_run) as book:
        book.data = chain_data(book.data, a, plan, path, repo, commit, set_name)
        if a.assume_limits:
            book.data["assumed_limits"] = parse_assumed(a.assume_limits)
        print_qos(book.data)
        if book.data.get("replicates"):
            print(f"{REPLICATES_WARNING} Réplicas desta cadeia: {book.data['replicates']}.", file=sys.stderr)
        notes = submit_more(book.data, a.dry_run)
        if not a.dry_run:
            save_distribution(book.data)
            book.save()
    print("\n".join(notes))
    print(f"livro da cadeia: {path}")


def cmd_job_env(a):
    """Variáveis do job de uma cadeia, para o shell (factorial.sbatch): eval "$(shards.py job-env ...)". Código 3 se a
    cadeia está interrompida ou a campanha completa: o job termina sem fazer nada."""
    ledger = load_json(a.ledger)
    if ledger.get("halted"):
        print(f"echo 'cadeia interrompida: {ledger['halted']}'")
        sys.exit(3)
    if ledger.get("progress", {}).get("complete"):
        print("echo 'campanha completa: nada a fazer'")
        sys.exit(3)
    env = {"STENCIL_COSTS": ledger["costs"], "STENCIL_REPLICATES": ledger.get("replicates", ""),
           "STENCIL_SET": ledger["set"], "STENCIL_COMMIT": ledger["commit"]}
    for k, v in env.items():
        if v:
            print(f"export {k}={shlex.quote(str(v))}")


def ledger_design(ledger, campaign):
    """O desenho da própria campanha (inputs/), se ela já existe: o repositório pode ter avançado."""
    path = os.path.join(campaign, "inputs", os.path.basename(ledger["plan"]["design"]))
    if not os.path.exists(path):
        path = os.path.join(ledger["repo"], ledger["plan"]["design"])
    return read_csv(path)


def job_entry(ledger):
    """A entrada deste job no livro; uma sessão da cadeia lançada à mão (num salloc) ganha uma."""
    job = os.environ.get("SLURM_JOB_ID", "")
    entry = next((j for j in ledger["jobs"] if str(j["job_id"]) == job and j.get("state") == "queued"), None)
    if entry is None:
        entry = {"shard": int(os.environ.get("STENCIL_SHARD") or next_index(ledger)), "job_id": job, "state": "queued",
                 "submitted": now(), "after": None, "manual": True}
        ledger["jobs"].append(entry)
    return entry


def assign_line(ledger, ctx, job):
    """A linha deste job: a primeira ainda por fazer; se o job dela não a terminou, a sobra dela. None: nada pendente."""
    refresh_lines(ledger["assignments"], ctx.sequence, ctx.index, ctx.progress)
    revised = revise_after_first_block(ledger, ctx)
    if revised:
        save_version(ledger, revised, ctx)
    line = next_line(ledger["assignments"])
    if line is None:
        return None, revised
    if line["state"] == "partial" or (line["job_id"] and str(line["job_id"]) != str(job)):
        line = add_leftover(ledger, line, ctx)
    line.update(state="running", job_id=job, started=line["started"] or now())
    return line, revised


def job_capacity(params, campaign, left_s, margin_s):
    """Tempo útil do job para as etapas: o que resta, menos o início da sessão (retomada, se a campanha já existe) e a
    margem do fim, vezes a folga."""
    startup = params["resume_startup_s"] if os.path.isdir(campaign) else params["startup_s"]
    return (left_s - startup - margin_s) * params["fill"]


def announce_line(ledger, line, revised, capacity):
    """As mensagens do início do job (stderr, para o registro dele): a revisão, a linha e o aviso de estimativa longa."""
    if revised:
        print(f"distribuição revista com as durações medidas no nó (versão {ledger['version']}): linhas "
              f"{revised[0]['line']} a {revised[-1]['line']}", file=sys.stderr)
    kind = f"sobra da linha {line['of_line']}" if line["kind"] == "leftover" else f"bloco {line['block']}, parte {line['part']}"
    print(f"linha {line['line']} da distribuição ({kind}): até {line['until']}, {line['steps']} etapas, "
          f"{line['estimated_s'] / 60:.0f} min estimados de {max(capacity, 0) / 60:.0f} min úteis", file=sys.stderr)
    if line["estimated_s"] > capacity:
        print("aviso: a estimativa passa do tempo útil; o executor para antes do fim do job, e a sobra vai para o próximo "
              "job da cadeia", file=sys.stderr)


def cmd_limit(a):
    """Início de um job: a linha da distribuição que ele executa (código 0, o --until na saída), ou código 3 se nada está
    pendente. Registra a linha no livro e em distribuicao.csv."""
    with Ledger(a.ledger) as book:
        ledger = book.data
        ctx = chain_context(ledger, a.campaign)
        entry = job_entry(ledger)
        capacity = job_capacity(ledger["limits"], a.campaign, a.left_s, a.margin_s)
        entry.update(started=now(), left_s=round(a.left_s), capacity_s=round(capacity))
        line, revised = assign_line(ledger, ctx, entry["job_id"])
        if line is None:
            entry.update(until="", estimated_s=0, steps=0)
        else:
            entry.update(line=line["line"], until=line["until"], estimated_s=line["estimated_s"], steps=line["steps"])
        save_distribution(ledger)
        book.save()
    if line is None:
        print("nada pendente", file=sys.stderr)
        sys.exit(3)
    announce_line(ledger, line, revised, capacity)
    print(line["until"])


def mark_job(ledger, job, **fields):
    for j in ledger["jobs"]:
        if str(j["job_id"]) == str(job) and j.get("state") == "queued":
            j.update(ended=now(), **fields)


def mark_line_unfinished(ledger, job, reason):
    """A linha deste job, se ele a deixou incompleta: parcial, com o motivo; o próximo job da cadeia executa a sobra."""
    for line in ledger.get("assignments", []):
        if str(line["job_id"]) == str(job) and line["state"] == "running":
            line.update(state="partial", reason=reason)


def close_or_refill(ledger, job, complete):
    """Campanha completa ou cadeia interrompida: cancela os jobs que esperam na fila. Senão, repõe a fila."""
    if not (complete or ledger.get("halted")):
        return submit_more(ledger, exclude_job=job)
    pending = [str(j["job_id"]) for j in ledger["jobs"] if j.get("state") == "queued" and str(j["job_id"]) != str(job)]
    if pending:
        run(["scancel", *pending], check=False)
        for j in ledger["jobs"]:
            if str(j["job_id"]) in pending:
                j["state"] = "cancelled"
    return ["campanha completa: cadeia encerrada" if complete else f"cadeia interrompida: {ledger['halted']}"]


def stall(ledger, job, why):
    """Mais um job sem progresso; dois seguidos interrompem a cadeia, com o motivo do último."""
    progress = ledger.setdefault("progress", {})
    progress["stalled_jobs"] = progress.get("stalled_jobs", 0) + 1
    if progress["stalled_jobs"] >= 2 and not ledger.get("halted"):
        ledger["halted"] = f"{progress['stalled_jobs']} jobs seguidos sem progresso (último: {job}, {why})"


def record_killed(a):
    """O Slurm encerrou o job antes da sessão (DEC-041, achado R6): só o estado do job e da linha dele mudam, e a fila é
    reposta; sem a campanha, o progresso não é lido nem conta como parado."""
    with Ledger(a.ledger) as book:
        ledger = book.data
        mark_job(ledger, a.job, state="killed", exit_code=a.rc)
        mark_line_unfinished(ledger, a.job, f"job {a.job} encerrado pelo Slurm antes do fim")
        notes = [f"job {a.job} encerrado pelo Slurm antes da sessão (código {a.rc})"] + submit_more(ledger, exclude_job=a.job)
        save_distribution(ledger)
        book.save()
    print("\n".join(notes))


def record_early_exit(a):
    """O job parou antes da sessão (verificação prévia com bloqueio, imagem, commit; factorial.sbatch): o motivo fica no
    livro, e o job conta como sem progresso; dois seguidos interrompem a cadeia, em vez de ela se esgotar em silêncio."""
    reason = a.reason or "sem motivo informado"
    with Ledger(a.ledger) as book:
        ledger = book.data
        mark_job(ledger, a.job, state="early_exit", exit_code=a.rc, reason=reason)
        mark_line_unfinished(ledger, a.job, f"job {a.job} com saída antecipada: {reason}")
        stall(ledger, a.job, f"saída antecipada: {reason}")
        notes = [f"job {a.job}: saída antecipada ({reason})"] + close_or_refill(ledger, a.job, False)
        save_distribution(ledger)
        book.save()
    print("\n".join(notes))


def record_session(ledger, a):
    """Fim de uma sessão: progresso da campanha, estado das linhas e do job; devolve as notas."""
    ctx = chain_context(ledger, a.campaign)
    prog = ctx.progress
    refresh_lines(ledger.get("assignments", []), ctx.sequence, ctx.index, prog)
    mark_line_unfinished(ledger, a.job, f"linha não concluída no job {a.job} (código {a.rc})")
    before = ledger.get("progress", {})
    counters = {k: prog[k] for k in ("rows", "timed_done", "validations", "setup_done", "complete")}
    moved = any(counters[k] != before.get(k) for k in ("timed_done", "validations", "setup_done"))
    ledger["progress"] = {**counters, "updated": now(), "job": a.job, "exit_code": a.rc,
                          "stalled_jobs": before.get("stalled_jobs", 0) if not moved else 0}
    mark_job(ledger, a.job, state="finished", exit_code=a.rc, timed_done=prog["timed_done"], validations=prog["validations"])
    if not moved and not prog["complete"]:
        stall(ledger, a.job, f"código {a.rc}")
    return [f"progresso: {prog['timed_done']} de {prog['rows']} medições, {prog['validations']} validações"
            + ("; preparo feito" if prog["setup_done"] else "; preparo pendente")], prog["complete"]


def cmd_record(a):
    """Fim de um job: registra o progresso da campanha (lido no disco do nó) e o estado da linha dele, encerra a cadeia se
    ela terminou ou parou de progredir, e repõe a fila. --killed e --early-exit: o job parou antes da sessão."""
    if getattr(a, "killed", False):
        return record_killed(a)
    if getattr(a, "early_exit", False):
        return record_early_exit(a)
    if not getattr(a, "campaign", None):
        sys.exit("record: --campaign é obrigatório (salvo com --killed ou --early-exit)")
    with Ledger(a.ledger) as book:
        ledger = book.data
        notes, complete = record_session(ledger, a)
        notes += close_or_refill(ledger, a.job, complete)
        save_distribution(ledger)
        book.save()
    print("\n".join(notes))


def find_ledger(a):
    if a.ledger:
        return a.ledger
    pattern = os.path.join(os.path.expanduser("~"), "stencil-factorial-*", "*", a.node or "*", "shards.json")
    found = sorted(glob.glob(pattern), key=os.path.getmtime)
    if not found:
        sys.exit(f"nenhum livro de cadeia em {pattern}")
    return found[-1]


def print_distribution(ledger):
    lines = ledger.get("assignments", [])
    counts = collections.Counter(line["state"] for line in lines)
    print(f"distribuição (versão {ledger.get('version', 1)}): {len(lines)} linhas; "
          + ", ".join(f"{state} {n}" for state, n in sorted(counts.items())))
    for line in lines:
        what = f"sobra da {line['of_line']}" if line["kind"] == "leftover" else f"bloco {line['block']} parte {line['part']}"
        job = f", job {line['job_id']}" if line["job_id"] else ""
        why = f" ({line['reason']})" if line["reason"] else ""
        print(f"  linha {line['line']:>3}: {what}, até {line['until']}, {line['estimated_s'] // 60} min, {line['state']}{job}{why}")


def print_chain(path, ledger):
    """Cabeçalho do status: nó, QoS, commit, réplicas (com o aviso), plano, progresso e interrupção."""
    plan, prog = ledger["plan"], ledger.get("progress", {})
    print(f"{path}\nnó {ledger['node']} ({ledger['partition']}), QoS {ledger['qos']}, jobs de {ledger['job_time']}, conjunto "
          f"{ledger['set']}, commit {ledger['commit'][:7]}" + (f", réplicas {ledger['replicates']}" if ledger.get("replicates") else ""))
    if ledger.get("replicates"):
        print(REPLICATES_WARNING)
    print(f"plano: {plan['estimated_jobs']} linhas, {plan['estimated_s'] / 3600:.1f} h estimadas; "
          f"{len(ledger['jobs'])} jobs na cadeia até agora (máximo {ledger['max_jobs']})")
    if prog:
        print(f"progresso ({prog.get('updated')}, job {prog.get('job')}): {prog.get('timed_done')} de {prog.get('rows')} medições, "
              f"{prog.get('validations')} validações" + ("; CAMPANHA COMPLETA" if prog.get("complete") else ""))
    else:
        print("nenhum job terminou ainda")
    if ledger.get("halted"):
        print(f"CADEIA INTERROMPIDA: {ledger['halted']} (shards.py resume --ledger {path} a libera)")


def print_jobs(ledger, states, last):
    for j in ledger["jobs"][-last:]:
        state = states.get(str(j["job_id"])) or ("fora da fila" if j.get("state") == "queued" else j.get("state", "?"))
        planned = f", linha {j['line']} até {j['until']}" if j.get("line") else ""
        extra = f", código {j['exit_code']}, {j.get('timed_done', '-')} medições" if "exit_code" in j else ""
        why = f" ({j['reason']})" if j.get("reason") else ""
        print(f"  job {j['shard']:>3} da cadeia: {j['job_id']} {state}{planned}{extra}{why}")


def print_status_file(path):
    if os.path.exists(path):
        print("STATUS.txt:")
        with open(path) as f:
            print("  " + f.read().strip().replace("\n", "\n  "))


def cmd_status(a):
    """Situação da cadeia, só para leitura: nada é gravado no livro (o frontend não disputa a escrita com os jobs)."""
    path = find_ledger(a)
    ledger = load_json(path)
    states = queued(job_ids=[j["job_id"] for j in ledger["jobs"] if j.get("state") == "queued"])
    print_chain(path, ledger)
    print_jobs(ledger, states, a.last)
    print_distribution(ledger)
    print_status_file(os.path.join(os.path.dirname(path), "STATUS.txt"))


def cmd_halt(a):
    with Ledger(a.ledger) as book:
        ledger = book.data
        if a.cmd == "resume":
            ledger["halted"] = ""
            ledger.setdefault("progress", {})["stalled_jobs"] = 0
            if a.more_jobs:
                ledger["max_jobs"] = len(ledger["jobs"]) + a.more_jobs
            notes = ["cadeia liberada"] + submit_more(ledger)
        else:
            ledger["halted"] = a.reason or f"pedido do usuário em {now()}"
            refresh_jobs(ledger)
            pending = [str(j["job_id"]) for j in ledger["jobs"] if j.get("state") == "queued"]
            states = queued(job_ids=pending)
            waiting = [j for j in pending if states.get(j) == "PENDING"]  # o que está rodando termina a sua etapa
            if waiting:
                run(["scancel", *waiting], check=False)
            for j in ledger["jobs"]:
                if str(j["job_id"]) in waiting:
                    j["state"] = "cancelled"
            notes = [f"cadeia interrompida; {len(waiting)} jobs na fila cancelados"]
        book.save()
    print("\n".join(notes))


# ---------------------------------------------------------------- consolidação
def restore(backup, dest):
    """Reconstrói data/raw de um nó a partir de raw.tar e das partes, conferindo cada arquivo tar. Devolve os avisos."""
    notes = []
    archives = []
    full = os.path.join(backup, "raw.tar")
    if os.path.exists(full):
        archives.append(full)
    archives += sorted(glob.glob(os.path.join(backup, "parts", "part-[0-9][0-9][0-9][0-9].tar")))
    if not archives:
        raise SystemExit(f"{backup}: nem raw.tar nem parts/part-NNNN.tar")
    numbers = [int(os.path.basename(p)[5:9]) for p in archives if os.path.basename(p).startswith("part-")]
    if numbers != list(range(1, len(numbers) + 1)):
        raise SystemExit(f"{backup}/parts: numeração com falhas ({numbers}); a consolidação exige todas as partes")
    os.makedirs(dest, exist_ok=True)
    # Na ordem em que foram gravados: as partes na da numeração, e o raw.tar (cópia completa) onde ele cair entre elas.
    archives.sort(key=lambda p: (os.path.getmtime(p), p))
    ordered = [int(os.path.basename(p)[5:9]) for p in archives if p != full]
    if ordered != sorted(ordered):
        raise SystemExit(f"{backup}/parts: as datas das partes não seguem a numeração; confira antes de consolidar")
    for archive in archives:
        record = archive + ".sha256"
        if not os.path.exists(record):
            raise SystemExit(f"{archive} sem .sha256: cópia não conferida")
        with open(record) as f:
            expected = f.read().split()[0]
        if sha256(archive) != expected:
            raise SystemExit(f"{archive} não confere com {record}")
        with tarfile.open(archive) as tar:
            for member in tar.getmembers():
                target = os.path.realpath(os.path.join(dest, member.name))
                if not target.startswith(os.path.realpath(dest) + os.sep) and target != os.path.realpath(dest):
                    raise SystemExit(f"{archive}: caminho fora do destino ({member.name})")
            try:
                tar.extractall(dest, filter="tar")
            except TypeError:  # Python anterior ao filtro de extração
                tar.extractall(dest)
        notes.append(f"{os.path.basename(archive)} conferido e aplicado")
    return notes


def cmd_restore(a):
    """Dados em texto de uma campanha de volta ao disco de um nó (factorial.sbatch, quando o disco perdeu a campanha)."""
    for note in restore(a.backup, a.dest):
        print(note)


def check_manifest(campaign):
    """MANIFEST.sha256 da campanha contra o que foi restaurado: (conferidos, ausentes por desenho, divergentes)."""
    manifest = os.path.join(campaign, "MANIFEST.sha256")
    if not os.path.exists(manifest):
        return None
    ok, absent, wrong = 0, [], []
    with open(manifest) as f:
        for line in f:
            digest, _, rel = line.rstrip("\n").partition("  ")
            path = os.path.join(campaign, rel)
            if not os.path.exists(path):
                absent.append(rel)  # estados binários e campos grandes ficam no nó (copy_raw.sh): listados, não só contados
            elif sha256(path) == digest:
                ok += 1
            else:
                wrong.append(rel)
    return ok, absent, wrong


def short_commit():
    p = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short=7", "HEAD"], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 and p.stdout.strip() else "nogit"


def cmd_consolidate(a):
    # Layout dos dados (DEC-041): uma consolidação junta campanhas de vários nós e é um produto processado, com
    # identificador próprio (sem nó) e inputs.json com as origens.
    a.into = a.into or os.path.join(ROOT, "results", "processed", f"{short_commit()}-consolidation-"
                                    f"{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}")
    report = {"created": now(), "nodes": {}, "problems": []}
    all_runs, all_validation, all_sentinels, all_evolution, fields = [], [], [], [], []
    identity = {}
    for backup in a.backups:
        backup = os.path.abspath(backup)
        node = os.path.basename(backup.rstrip("/"))
        dest = os.path.join(a.into, node)
        if os.path.exists(dest) and os.listdir(dest) and not a.force:
            sys.exit(f"{dest} já existe e não está vazio: nada é sobrescrito (outro --into, ou --force)")
        notes = restore(backup, dest)
        # Campanhas do executor: as pastas com campaign.json de um desenho. No layout de results/raw (DEC-041) ficam ao lado
        # das sessões e dos registros de outras ferramentas (diagnóstico de interferência, sondas), também com campaign.json.
        found = [d for d in sorted(glob.glob(os.path.join(dest, "*"))) if os.path.exists(os.path.join(d, "campaign.json"))]
        campaigns = [d for d in found if "design_file" in load_json(os.path.join(d, "campaign.json"))]
        entry = {"backup": backup, "archives": notes, "campaigns": {},
                 "other_records": [os.path.basename(d) for d in found if d not in campaigns]}
        for campaign in campaigns:
            meta = load_json(os.path.join(campaign, "campaign.json"))
            name = os.path.basename(campaign)
            runs = read_csv(os.path.join(campaign, "runs.csv")) if os.path.exists(os.path.join(campaign, "runs.csv")) else []
            design = read_csv(os.path.join(campaign, "inputs", os.path.basename(meta["design_file"])))
            last, attempts = {}, collections.defaultdict(list)
            for r in runs:
                last[r["run_order"]] = r
                attempts[r["run_order"]].append(r)
            valid = {k for k, a in attempts.items() if S.row_done(a, True, 3)}
            blocks = collections.Counter(r["replicate"] for r in design)
            done = collections.Counter(r["replicate"] for r in design if r["run_order"] in valid)
            manifest = check_manifest(campaign)
            info = {"design_sha256": meta["design_sha256"], "commit": (meta.get("git") or {}).get("commit"),
                    "hostname": meta.get("hostname"), "sessions": len(meta.get("sessions", [])),
                    "rows_recorded": len(last), "rows_valid": len(valid), "attempts": len(runs),
                    "complete_blocks": sorted((k for k in blocks if done[k] == blocks[k]), key=int),
                    "partial_blocks": {k: f"{done[k]}/{blocks[k]}" for k in sorted(blocks, key=int) if 0 < done[k] < blocks[k]},
                    "manifest": None if manifest is None else {"checked": manifest[0], "absent": len(manifest[1]),
                                                               "absent_examples": manifest[1][:20], "mismatched": manifest[2]}}
            # Uma sessão encerrada pelo Slurm não chega a regravar o manifesto: ele vale para a sessão anterior.
            stale = bool(meta.get("sessions")) and "end_utc" not in meta["sessions"][-1]
            info["manifest_stale"] = stale
            if manifest and manifest[2] and not stale:
                report["problems"].append(f"{node}/{name}: {len(manifest[2])} arquivos diferem do MANIFEST (ex.: {manifest[2][0]})")
            for key in ("design_sha256", "commit"):
                identity.setdefault(key, {}).setdefault(info[key], []).append(f"{node}/{name}")
            entry["campaigns"][name] = info
            for r in runs:
                r = dict(r, node=node, final_attempt=str(last[r["run_order"]] is r), campaign=name)
                for k in r:  # P5 (DEC-041): união das colunas, na ordem em que aparecem; nada some em silêncio
                    if k not in fields:
                        fields.append(k)
                all_runs.append(r)
            path = os.path.join(campaign, "sentinels.csv")
            if os.path.exists(path):
                all_sentinels += [dict(v, node=node, campaign=name) for v in read_csv(path)]
            for path in sorted(glob.glob(os.path.join(campaign, "runs", "*", "evolution.csv"))):
                run_dir = os.path.relpath(os.path.dirname(path), campaign)
                all_evolution += [dict(v, node=node, campaign=name, run_dir=run_dir) for v in read_csv(path)]
            path = os.path.join(campaign, "validation.csv")
            if os.path.exists(path):
                all_validation += [dict(v, node=node, campaign=name) for v in read_csv(path)]
        if not campaigns:
            report["problems"].append(f"{node}: nenhuma campanha (pasta com campaign.json) na cópia")
        report["nodes"][node] = entry
    for key, values in identity.items():
        if len(values) > 1:
            report["problems"].append(f"{key} difere entre campanhas: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in values.items()))
    os.makedirs(a.into, exist_ok=True)
    if all_runs:
        with open(os.path.join(a.into, "runs_all.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(all_runs)
    for name, rows_ in (("validation_all.csv", all_validation), ("sentinels_all.csv", all_sentinels),
                        ("evolution_all.csv", all_evolution)):
        if rows_:
            columns = []
            for r in rows_:
                columns += [k for k in r if k not in columns]
            with open(os.path.join(a.into, name), "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=columns)
                w.writeheader()
                w.writerows(rows_)
    write_json(os.path.join(a.into, "consolidation.json"), report)
    write_json(os.path.join(a.into, "inputs.json"), {
        "schema": "processed_inputs/1", "tool": "experiments/runner/slurm/shards.py consolidate", "tool_commit": short_commit(),
        "created": report["created"],
        "sources": [{"node": node, "backup": entry["backup"],
                     "commit_file": (open(os.path.join(entry["backup"], "COMMIT")).read().strip()
                                     if os.path.exists(os.path.join(entry["backup"], "COMMIT")) else None),
                     "campaigns": {name: {k: info[k] for k in ("commit", "design_sha256", "sessions", "manifest")}
                                   for name, info in entry["campaigns"].items()}}
                    for node, entry in report["nodes"].items()]})
    for node, entry in report["nodes"].items():
        for name, info in entry["campaigns"].items():
            print(f"{node} {name}: {info['rows_valid']} linhas válidas ({info['attempts']} tentativas), blocos completos "
                  f"{','.join(info['complete_blocks']) or 'nenhum'}; parciais {info['partial_blocks'] or 'nenhum'}; "
                  f"MANIFEST {info['manifest'] or 'ausente'}")
    print(f"{len(all_runs)} tentativas em runs_all.csv; relatório em {os.path.join(a.into, 'consolidation.json')}")
    for p in report["problems"]:
        print("PROBLEMA: " + p)
    sys.exit(1 if report["problems"] else 0)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("costs")
    s.add_argument("campaign")
    s.add_argument("--output")
    s = sub.add_parser("plan")
    s.add_argument("--design", default=os.path.join(ROOT, "experiments", "design", "precision_factorial.csv"))
    s.add_argument("--costs", required=True)
    s.add_argument("--qos", default="short", help="QoS dos jobs; a duração de cada um é o máximo dela, lido no cluster")
    s.add_argument("--assume-limits", metavar="WALL,JOBS,SUBMIT", help="limites da QoS, se o cluster não os informar")
    s.add_argument("--replicates", default="",
                   help="A..B: só esses blocos de réplica neste nó. Divide o desenho entre nós (nó confundido com os "
                        "blocos): nunca é o padrão, só com esta opção (DEC-044)")
    s.add_argument("--startup-s", type=float, default=1800,
                   help="início do primeiro job: verificação, build, suíte de testes, diagnóstico, trava, aquecimento")
    s.add_argument("--resume-startup-s", type=float, default=420,
                   help="início dos jobs seguintes (retomada: build conferido, sem suíte de testes, trava, aquecimento)")
    s.add_argument("--margin-s", type=float, default=1200, help="fim de cada job: margem da parada, manifesto e cópia da parte")
    s.add_argument("--fill", type=float, default=0.9, help="fração do tempo útil ocupada pelas etapas estimadas")
    s.add_argument("--setup-s", type=float,
                   help="preparo da cadeia (padrão: as referências FP64 pelos custos no desenho v2; 5.400 s no v1)")
    s.add_argument("--default-cost", type=float, help="segundos para um tratamento sem duração medida")
    s.add_argument("--no-revision", action="store_true",
                   help="não redistribui as linhas depois do primeiro bloco com as durações medidas no nó")
    s.add_argument("--output", required=True)
    s = sub.add_parser("submit")
    s.add_argument("--plan")
    s.add_argument("--node")
    s.add_argument("--partition")
    s.add_argument("--qos", help="confere a QoS do plano (a duração dos jobs é o máximo dela, lido a cada submissão)")
    s.add_argument("--repo", default=os.getcwd())
    s.add_argument("--commit", default="HEAD")
    s.add_argument("--depth", type=int, default=3, help="jobs da cadeia mantidos na fila (um rodando e os seguintes)")
    s.add_argument("--max-jobs", type=int, help="máximo de jobs da cadeia (padrão: o dobro da estimativa do plano, mais 5)")
    s.add_argument("--assume-limits", metavar="WALL,JOBS,SUBMIT", help="limites da QoS, se o cluster não os informar")
    s.add_argument("--env", action="append", default=[], metavar="NOME=VALOR",
                   help="variável de factorial.sbatch para todos os jobs da cadeia (ex.: STENCIL_CLOCK_MHZ=1275); repetível")
    s.add_argument("--ledger")
    s.add_argument("--continue", dest="cont", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("job-env")
    s.add_argument("--ledger", required=True)
    s = sub.add_parser("record")
    s.add_argument("--ledger", required=True)
    s.add_argument("--job", required=True)
    s.add_argument("--rc", type=int, required=True)
    s.add_argument("--campaign")
    s.add_argument("--killed", action="store_true", help="job encerrado pelo Slurm antes da sessão: só o estado dele")
    s.add_argument("--early-exit", action="store_true",
                   help="job parado antes da sessão (verificação prévia, imagem, commit): o motivo fica no livro")
    s.add_argument("--reason", help="com --early-exit: o motivo da parada")
    s = sub.add_parser("status")
    s.add_argument("--ledger")
    s.add_argument("--node")
    s.add_argument("--last", type=int, default=8)
    for name in ("halt", "resume"):
        s = sub.add_parser(name)
        s.add_argument("--ledger", required=True)
        s.add_argument("--reason")
        s.add_argument("--more-jobs", type=int, help="resume: permite mais N jobs na cadeia")
    s = sub.add_parser("limit")
    s.add_argument("--ledger", required=True)
    s.add_argument("--campaign", required=True)
    s.add_argument("--left-s", type=float, required=True, help="segundos que restam ao job")
    s.add_argument("--margin-s", type=float, default=1200, help="reserva do fim do job (parada, manifesto, cópia)")
    s = sub.add_parser("restore")
    s.add_argument("backup")
    s.add_argument("dest")
    s = sub.add_parser("consolidate")
    s.add_argument("backups", nargs="+")
    s.add_argument("--into", help="pasta da consolidação (padrão: results/processed/<commit7>-consolidation-<UTC>)")
    s.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    {"costs": cmd_costs, "plan": cmd_plan, "submit": cmd_submit, "job-env": cmd_job_env, "record": cmd_record,
     "status": cmd_status, "halt": cmd_halt, "resume": cmd_halt, "restore": cmd_restore, "limit": cmd_limit,
     "consolidate": cmd_consolidate}[a.cmd](a)


if __name__ == "__main__":
    main()
