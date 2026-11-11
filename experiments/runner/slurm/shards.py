#!/usr/bin/env python3
"""Coleta fragmentada em jobs curtos do Slurm (DEC-040): plano, submissão, acompanhamento e consolidação.

A coleta de um nó é uma sequência fixa de etapas, a mesma da execução completa (factorial.sbatch): as fases anteriores aos
blocos (limites temporais, passos fixos, referências FP64) e, para cada bloco de réplica, a passada de evidência e depois as
medições, na ordem sorteada do desenho. Cada job roda um trecho contíguo dessa sequência: as etapas pendentes, a partir da
primeira, até a última que cabe no tempo que resta ao job pelos custos estimados (run_experiment.py --until). O trecho é
decidido no início do job (shards.py limit), com as durações já medidas naquele nó e naquela campanha, e fica registrado no
livro da cadeia, na sessão da campanha e em cada medição (run_until): a divisão em jobs não muda a ordem, os tratamentos, as
sementes nem as condições de medição, e acompanha a velocidade real do nó. Os jobs de um nó formam uma cadeia (um depois
do outro: a campanha fica no disco local do nó), e cadeias de nós diferentes rodam em paralelo.

  shards.py costs CAMPANHA|PASTA_DE_CAMPANHAS [--output custos.csv]          (num nó, onde a campanha está)
      duração medida de cada tratamento numa campanha já feita (runs.csv e as validações), para a primeira estimativa
  shards.py plan --costs custos.csv [--design D] [--replicates A..B] [--job-time 04:00:00] --output plano.json
      estimativa: quantos jobs a coleta leva e como a sequência se divide, com os custos dados (informativo)
  shards.py submit --plan plano.json --node NÓ [--qos short] [--depth 3] [--dry-run]
      inicia (ou retoma) a cadeia do nó: confere os limites da QoS no cluster e submete os próximos jobs; cada job repõe
      a fila ao começar e ao terminar (submit --continue), sem intervenção, até a campanha terminar
  shards.py status [--ledger L | --node NÓ]        situação da cadeia, dos jobs e da campanha
  shards.py halt|resume --ledger L                 interrompe a cadeia (cancela os jobs na fila) ou a libera
  shards.py consolidate ÁREA_DE_CÓPIA... --into DIR
      reconstrói a campanha de cada nó (raw.tar e parts/), confere os SHA-256 e junta as tabelas dos nós
Usados pelos jobs (factorial.sbatch): job-env, limit, record e restore (o disco do nó perdeu a campanha).

Somente biblioteca padrão. Nada aqui mede: os custos só decidem até onde vai cada job.
"""
import argparse
import collections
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
import statistics
import subprocess
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
PLAN_SCHEMA = "stencil_shard_plan/1"
LEDGER_SCHEMA = "stencil_shard_ledger/1"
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


def campaign_dirs(path):
    """As campanhas de um caminho: a própria campanha ou uma pasta com campanhas (data/raw de um nó, ou uma consolidação).
    Uma área de cópia (raw.tar, parts/) não serve: extraí-la leria dezenas de GB, e o comando roda num nó, não no frontend."""
    if os.path.exists(os.path.join(path, "campaign.json")):
        return [path]
    found = [d for d in sorted(glob.glob(os.path.join(path, "factorial_*"))) if os.path.exists(os.path.join(d, "campaign.json"))]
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


def simulate(design, cost, first_capacity, capacity, setup_s, replicates="", phases=None):
    """Os jobs que a cadeia faria se os custos fossem exatos: o mesmo cálculo de shards.py limit, job a job, a partir de
    nada feito. Só uma estimativa: os custos medidos no nó substituem os dados, job a job."""
    progress = {"setup_done": False, "done": set(), "validated": set(),
                "evidence": phases is None or "field_and_full_state_validation" in phases}
    jobs = []
    setup_left = float(setup_s)
    while True:
        now_capacity = first_capacity if not jobs else capacity
        if not progress["setup_done"] and setup_left > now_capacity:
            # O preparo continua no job seguinte (as fases param entre duas cargas, pelo arquivo de parada).
            jobs.append({"index": len(jobs) + 1, "until": "setup", "steps": 0, "estimated_s": round(now_capacity)})
            setup_left -= now_capacity
            continue
        result = job_limit(design, progress, cost, now_capacity, setup_left, replicates)
        if result is None:
            return jobs
        until, used, count = result
        for kind, row in pending_steps(design, progress, replicates)[:count]:
            if kind == "evidence":
                progress["validated"].add(evidence_key(row))
            else:
                progress["done"].add(row["run_order"])
        progress["setup_done"] = True
        jobs.append({"index": len(jobs) + 1, "until": until, "steps": count, "estimated_s": round(used)})
        if len(jobs) > 100000:
            raise SystemExit("estimativa sem fim: confira os custos")


def cmd_plan(a):
    design = read_csv(a.design)
    job = seconds(a.job_time)
    params = {"startup_s": a.startup_s, "resume_startup_s": a.resume_startup_s, "margin_s": a.margin_s, "fill": a.fill,
              "setup_s": a.setup_s, "default_cost": a.default_cost}
    first = (job - a.startup_s - a.margin_s) * a.fill
    later = (job - a.resume_startup_s - a.margin_s) * a.fill
    if min(first, later) <= 0:
        sys.exit("o job não tem tempo útil: reveja --job-time, --startup-s e --margin-s")
    cost = step_cost_function(load_costs(a.costs), default_cost=a.default_cost)
    jobs = simulate(design, cost, first, later, a.setup_s, a.replicates, design_phases(a.design))
    total = sum(j["estimated_s"] for j in jobs)
    plan = {"schema": PLAN_SCHEMA, "created": now(), "design": os.path.relpath(os.path.abspath(a.design), ROOT),
            "design_sha256": sha256(a.design), "costs": os.path.abspath(a.costs), "costs_sha256": sha256(a.costs),
            "replicates": a.replicates, "job_time": a.job_time, "job_time_s": job, "parameters": params,
            "capacity_s": {"first": round(first), "later": round(later)}, "estimated_jobs": len(jobs),
            "estimated_s": total, "jobs": jobs}
    write_json(a.output, plan)
    print(f"{len(jobs)} jobs de até {a.job_time} (estimativa), {total / 3600:.1f} h de etapas, {round(later / 60)} min úteis "
          f"por job -> {a.output}")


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


def job_limit(design, progress, cost, capacity, setup_s, replicates=""):
    """O trecho de um job: (limite para --until, segundos estimados, etapas) ou None se nada está pendente. As fases
    anteriores aos blocos vêm primeiro (setup_s); depois, etapas inteiras enquanto couberem. Com o preparo feito, a primeira
    etapa sempre entra: o executor confere de novo, antes de cada etapa, se ela cabe no que resta do job."""
    steps = pending_steps(design, progress, replicates)
    if progress["setup_done"] and not steps:
        return None
    used = 0.0 if progress["setup_done"] else float(setup_s)
    last, count = None, 0
    for kind, row in steps:
        secs = cost(row, kind)
        if used + secs > capacity and (last is not None or not progress["setup_done"]):
            break
        used += secs
        last, count = (kind, row), count + 1
    if last is None:
        return "setup", used, 0
    return f"{last[0]}:{last[1]['run_order']}", used, count


# ---------------------------------------------------------------- livro da cadeia e Slurm
class Ledger:
    """O livro da cadeia de um nó (<área de cópia>/shards.json): plano, parâmetros da submissão, jobs e progresso."""

    def __init__(self, path):
        self.path = path
        self.lock = None

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.lock = open(self.path + ".lock", "w")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX)
        except OSError:
            pass  # sem trava neste sistema de arquivos: os jobs de um nó são sequenciais
        self.data = load_json(self.path) if os.path.exists(self.path) else None
        return self

    def __exit__(self, *exc):
        self.lock.close()

    def save(self):
        write_json(self.path, self.data)


def run(cmd, check=True):
    p = subprocess.run(cmd, capture_output=True, text=True)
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


def submit_more(ledger, dry_run=False, exclude_job=None):
    """Submete jobs até a profundidade da fila, respeitando os limites da QoS e o máximo de jobs da cadeia. Devolve as
    linhas do relato."""
    if ledger.get("halted"):
        return [f"cadeia interrompida ({ledger['halted']}): nada submetido; shards.py resume a libera"]
    if ledger.get("progress", {}).get("complete"):
        return ["campanha completa: nada a submeter"]
    states = refresh_jobs(ledger)
    limits = qos_limits(ledger["qos"]) or ledger.get("assumed_limits") or {}
    if not limits:
        return [f"limites da QoS {ledger['qos']} indisponíveis (sacctmgr e scontrol): nada submetido; use --assume-limits"]
    if limits.get("max_wall_s") and ledger["job_time_s"] > limits["max_wall_s"]:
        return [f"o job de {clock(ledger['job_time_s'])} passa do limite da QoS {ledger['qos']} ({clock(limits['max_wall_s'])}): nada submetido"]
    notes = []
    in_system = len(queued(qos=ledger["qos"]))
    room = (limits.get("max_submit") or 10 ** 6) - in_system - 1  # um de folga para o usuário
    mine = [j for j in ledger["jobs"] if j.get("state") == "queued"]
    want = ledger["depth"] - len(mine)
    left = ledger["max_jobs"] - len(ledger["jobs"])
    count = max(0, min(want, room, left))
    if want > 0 and room <= 0:
        notes.append(f"QoS {ledger['qos']}: {in_system} jobs seus no sistema, limite de {limits.get('max_submit')}; nada submetido agora")
    if want > 0 and left <= 0:
        notes.append(f"a cadeia chegou ao máximo de {ledger['max_jobs']} jobs sem terminar a campanha: confira (status) e "
                     f"libere mais com shards.py resume --ledger {ledger['path']} --more-jobs N")
    previous = max((int(j["job_id"]) for j in mine if str(j["job_id"]) in states), default=None)
    if previous is None and exclude_job:
        previous = int(exclude_job)  # o job que está rodando esta chamada: o próximo só depois dele
    index = next_index(ledger)
    for index in range(index, index + count):
        # O job recebe o ambiente de quem submete (--export=ALL: sem ele, nem HOME, USER e PATH chegam ao job), menos o
        # que é de um job ou da coleta: a partir do segundo, quem submete é o job anterior, e nada dele (identificação do
        # Slurm, pasta temporária, variáveis da coleta) pode passar para o seguinte. A cadeia define o que vale.
        env = {**ledger.get("env", {}), "STENCIL_SHARD": index, "STENCIL_SHARD_LEDGER": ledger["path"],
               "STENCIL_SET": ledger["set"], "STENCIL_COMMIT": ledger["commit"], "STENCIL_BACKUP": os.path.dirname(ledger["path"])}
        cmd = ["sbatch", "--parsable", "-p", ledger["partition"], "-w", ledger["node"], f"--qos={ledger['qos']}",
               f"--time={ledger['job_time']}", f"--job-name=stencil-{ledger['set']}-{ledger['node']}-{index}",
               f"--output={os.path.join(os.path.dirname(ledger['path']), 'shard-%j.out')}",
               "--export=ALL," + ",".join(f"{k}={v}" for k, v in env.items())]
        if previous:
            cmd.append(f"--dependency=afterany:{previous}")
        cmd.append(os.path.join("experiments", "runner", "slurm", "shard.sbatch"))
        if dry_run:
            notes.append("[dry-run] " + " ".join(shlex.quote(c) for c in cmd))
            previous = (previous or 0) + 1
            continue
        p = subprocess.run(cmd, capture_output=True, text=True, cwd=ledger["repo"], env=submit_environment())
        if p.returncode != 0:
            notes.append(f"sbatch recusou o job {index} da cadeia: {p.stderr.strip()}")
            break
        job_id = p.stdout.strip().split(";")[0]
        ledger["jobs"].append({"shard": index, "job_id": job_id, "submitted": now(), "state": "queued", "after": previous})
        notes.append(f"job {index} da cadeia: {job_id}" + (f", depois do {previous}" if previous else ""))
        previous = int(job_id)
    return notes


def cmd_submit(a):
    if a.cont:
        path = a.ledger or sys.exit("--continue exige --ledger")
        with Ledger(path) as book:
            if book.data is None:
                sys.exit(f"livro inexistente: {path}")
            notes = submit_more(book.data, a.dry_run, exclude_job=os.environ.get("SLURM_JOB_ID"))
            if not a.dry_run:
                book.save()
        if notes:
            print("\n".join(notes))
        return
    if not (a.plan and a.node):
        sys.exit("submit exige --plan e --node (ou --continue --ledger)")
    plan = load_json(a.plan)
    if plan.get("schema") != PLAN_SCHEMA:
        sys.exit(f"{a.plan} não é um plano de fragmentos")
    repo = os.path.abspath(a.repo)
    design = os.path.join(repo, plan["design"])
    if sha256(design) != plan["design_sha256"]:
        sys.exit(f"o desenho {plan['design']} mudou desde o plano: refaça o plano")
    commit = git_commit(repo, a.commit)
    set_name = "smoke" if "smoke" in os.path.basename(plan["design"]) else "full"
    path = os.path.abspath(a.ledger or os.path.join(backup_dir(set_name, commit, a.node), "shards.json"))
    env = {}
    for item in a.env:
        key, eq, value = item.partition("=")
        if not eq or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key) or "," in value:
            sys.exit(f"--env espera NOME=VALOR, sem vírgulas: {item}")
        env[key] = value
    for key in ("STENCIL_CLOCK_MHZ", "STENCIL_PLATFORM"):  # o que a execução completa lê do ambiente de quem submete
        if os.environ.get(key) and key not in env:
            env[key] = os.environ[key]
    with Ledger(path) as book:
        if book.data is None:
            costs = os.path.join(os.path.dirname(path), "costs.csv")
            if not a.dry_run:
                with open(plan["costs"], "rb") as src, open(costs, "wb") as dst:
                    dst.write(src.read())
                if sha256(costs) != plan["costs_sha256"]:
                    sys.exit(f"{plan['costs']} mudou desde o plano: refaça o plano")
            book.data = {"schema": LEDGER_SCHEMA, "created": now(), "path": path, "repo": repo, "node": a.node,
                         "partition": a.partition or partition_of(a.node), "qos": a.qos, "job_time": plan["job_time"],
                         "job_time_s": plan["job_time_s"], "set": set_name, "commit": commit, "depth": a.depth,
                         "replicates": plan.get("replicates", ""), "costs": costs, "plan": plan, "jobs": [],
                         "max_jobs": a.max_jobs or 2 * plan["estimated_jobs"] + 5,
                         "limits": {k: plan["parameters"][k] for k in ("startup_s", "resume_startup_s", "fill", "setup_s",
                                                                      "default_cost")},
                         "env": env, "progress": {}, "halted": ""}
        elif book.data["plan"]["design_sha256"] != plan["design_sha256"] or book.data.get("replicates", "") != plan.get("replicates", ""):
            sys.exit(f"{path} já tem outra cadeia (outro desenho ou outras réplicas) para este nó e commit: use shards.py "
                     f"status, ou outro --ledger")
        if a.assume_limits:
            wall, jobs, submit = a.assume_limits.split(",")
            book.data["assumed_limits"] = {"max_wall_s": seconds(wall), "max_jobs": int(jobs), "max_submit": int(submit),
                                           "source": "--assume-limits"}
        limits = qos_limits(book.data["qos"]) or book.data.get("assumed_limits") or {}
        if limits:
            print(f"QoS {book.data['qos']} ({limits['source']}): prioridade {limits.get('priority', '?')}, até "
                  f"{clock(limits['max_wall_s']) if limits.get('max_wall_s') else 'sem limite'} por job, "
                  f"{limits.get('max_jobs')} jobs rodando e {limits.get('max_submit')} submetidos por usuário")
        notes = submit_more(book.data, a.dry_run)
        if not a.dry_run:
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


def cmd_limit(a):
    """Início de um job: o trecho da sequência que cabe no tempo que resta a ele (código 0, o limite na saída), ou código
    3 se nada está pendente. Registra o trecho no livro da cadeia."""
    with Ledger(a.ledger) as book:
        ledger = book.data
        params = ledger["limits"]
        design = ledger_design(ledger, a.campaign)
        progress = campaign_progress(design, a.campaign, ledger.get("replicates", ""), ledger_phases(ledger, a.campaign))
        measured = costs_from_campaign(a.campaign) if os.path.isdir(a.campaign) else {}
        cost = step_cost_function(load_costs(ledger["costs"]), measured, params.get("default_cost"))
        startup = params["resume_startup_s"] if os.path.isdir(a.campaign) else params["startup_s"]
        capacity = (a.left_s - startup - a.margin_s) * params["fill"]
        result = job_limit(design, progress, cost, capacity, params["setup_s"], ledger.get("replicates", ""))
        job = os.environ.get("SLURM_JOB_ID", "")
        entry = next((j for j in ledger["jobs"] if str(j["job_id"]) == job and j.get("state") == "queued"), None)
        if entry is None:  # uma sessão da cadeia lançada à mão (por exemplo, dentro de um salloc)
            entry = {"shard": int(os.environ.get("STENCIL_SHARD") or next_index(ledger)), "job_id": job, "state": "queued",
                     "submitted": now(), "after": None, "manual": True}
            ledger["jobs"].append(entry)
        entry.update(started=now(), left_s=round(a.left_s), capacity_s=round(capacity))
        if result is None:
            entry.update(until="", estimated_s=0, steps=0)
            book.save()
            print("nada pendente", file=sys.stderr)
            sys.exit(3)
        until, used, count = result
        entry.update(until=until, estimated_s=round(used), steps=count)
        book.save()
    print(f"trecho: até {until}, {count} etapas, {used / 60:.0f} min estimados de {max(capacity, 0) / 60:.0f} min úteis "
          f"({'custos medidos nesta campanha' if measured else 'custos do arquivo'})", file=sys.stderr)
    print(until)


def cmd_record(a):
    """Fim de um job: registra o progresso da campanha (lido no disco do nó), encerra a cadeia se ela terminou ou parou
    de progredir, e repõe a fila. Com --killed (o Slurm encerrou o job antes da sessão; DEC-041, achado R6), só o estado
    do job muda, e a fila é reposta: sem a campanha, o progresso não é lido nem conta como parado."""
    if getattr(a, "killed", False):
        with Ledger(a.ledger) as book:
            ledger = book.data
            for j in ledger["jobs"]:
                if str(j["job_id"]) == str(a.job) and j.get("state") == "queued":
                    j.update(state="killed", ended=now(), exit_code=a.rc)
            notes = [f"job {a.job} encerrado pelo Slurm antes da sessão (código {a.rc})"] + submit_more(ledger, exclude_job=a.job)
            book.save()
        print("\n".join(notes))
        return
    if not getattr(a, "campaign", None):
        sys.exit("record: --campaign é obrigatório (salvo com --killed)")
    with Ledger(a.ledger) as book:
        ledger = book.data
        design = ledger_design(ledger, a.campaign)
        prog = campaign_progress(design, a.campaign, ledger.get("replicates", ""), ledger_phases(ledger, a.campaign))
        before = ledger.get("progress", {})
        counters = {k: prog[k] for k in ("rows", "timed_done", "validations", "setup_done", "complete")}
        moved = any(counters[k] != before.get(k) for k in ("timed_done", "validations", "setup_done"))
        stalled = 0 if moved else before.get("stalled_jobs", 0) + 1
        ledger["progress"] = {**counters, "updated": now(), "job": a.job, "exit_code": a.rc, "stalled_jobs": stalled}
        for j in ledger["jobs"]:
            if str(j["job_id"]) == str(a.job) and j.get("state") == "queued":
                j.update(state="finished", ended=now(), exit_code=a.rc, timed_done=prog["timed_done"],
                         validations=prog["validations"])
        notes = [f"progresso: {prog['timed_done']} de {prog['rows']} medições, {prog['validations']} validações"
                 + ("; preparo feito" if prog["setup_done"] else "; preparo pendente")]
        if not prog["complete"] and stalled >= 2 and not ledger.get("halted"):
            ledger["halted"] = f"{stalled} jobs seguidos sem progresso (último: {a.job}, código {a.rc})"
        if prog["complete"] or ledger.get("halted"):
            pending = [str(j["job_id"]) for j in ledger["jobs"] if j.get("state") == "queued" and str(j["job_id"]) != str(a.job)]
            if pending:
                run(["scancel", *pending], check=False)
                for j in ledger["jobs"]:
                    if str(j["job_id"]) in pending:
                        j["state"] = "cancelled"
            notes.append("campanha completa: cadeia encerrada" if prog["complete"]
                         else f"cadeia interrompida: {ledger['halted']}")
        else:
            notes += submit_more(ledger, exclude_job=a.job)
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


def cmd_status(a):
    path = find_ledger(a)
    with Ledger(path) as book:
        ledger = book.data
        states = refresh_jobs(ledger)
        book.save()
    plan = ledger["plan"]
    prog = ledger.get("progress", {})
    print(f"{path}\nnó {ledger['node']} ({ledger['partition']}), QoS {ledger['qos']}, jobs de {ledger['job_time']}, conjunto "
          f"{ledger['set']}, commit {ledger['commit'][:7]}" + (f", réplicas {ledger['replicates']}" if ledger.get("replicates") else ""))
    print(f"estimativa do plano: {plan['estimated_jobs']} jobs, {plan['estimated_s'] / 3600:.1f} h de etapas; "
          f"{len(ledger['jobs'])} jobs na cadeia até agora (máximo {ledger['max_jobs']})")
    if prog:
        print(f"progresso ({prog.get('updated')}, job {prog.get('job')}): {prog.get('timed_done')} de {prog.get('rows')} medições, "
              f"{prog.get('validations')} validações" + ("; CAMPANHA COMPLETA" if prog.get("complete") else ""))
    else:
        print("nenhum job terminou ainda")
    if ledger.get("halted"):
        print(f"CADEIA INTERROMPIDA: {ledger['halted']} (shards.py resume --ledger {path} a libera)")
    for j in ledger["jobs"][-a.last:]:
        state = states.get(str(j["job_id"]), j.get("state", "?"))
        planned = f", até {j['until']} ({j.get('estimated_s', 0) // 60} min estimados)" if j.get("until") else ""
        extra = f", código {j['exit_code']}, {j.get('timed_done')} medições" if "exit_code" in j else ""
        print(f"  job {j['shard']:>3} da cadeia: {j['job_id']} {state}{planned}{extra}")
    status = os.path.join(os.path.dirname(path), "STATUS.txt")
    if os.path.exists(status):
        print("STATUS.txt:")
        with open(status) as f:
            print("  " + f.read().strip().replace("\n", "\n  "))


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
    s.add_argument("--replicates", default="", help="A..B: só esses blocos de réplica (um nó entre vários do mesmo modelo)")
    s.add_argument("--job-time", default="04:00:00")
    s.add_argument("--startup-s", type=float, default=1800,
                   help="início do primeiro job: verificação, build, suíte de testes, diagnóstico, trava, aquecimento")
    s.add_argument("--resume-startup-s", type=float, default=420,
                   help="início dos jobs seguintes (retomada: build conferido, sem suíte de testes, trava, aquecimento)")
    s.add_argument("--margin-s", type=float, default=1200, help="fim de cada job: margem da parada, manifesto e cópia da parte")
    s.add_argument("--fill", type=float, default=0.9, help="fração do tempo útil ocupada pelas etapas estimadas")
    s.add_argument("--setup-s", type=float, default=5400, help="fases anteriores aos blocos (medido na tupi5: cerca de 1,5 h)")
    s.add_argument("--default-cost", type=float, help="segundos para um tratamento sem duração medida")
    s.add_argument("--output", required=True)
    s = sub.add_parser("submit")
    s.add_argument("--plan")
    s.add_argument("--node")
    s.add_argument("--partition")
    s.add_argument("--qos", default="short")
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
