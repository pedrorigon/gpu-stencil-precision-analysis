#!/usr/bin/env python3
"""Coleta fragmentada (DEC-040, DEC-044): distribuição prévia, cadeia de jobs, cópia incremental e consolidação, sem GPU
nem Slurm.

  python3 -m pytest tests/runner -q        (ou: python3 tests/runner/test_shards.py)

O Slurm é trocado por programas de mentira no PATH (sbatch, squeue, sacctmgr, scancel), que registram o que receberam.
"""
import contextlib
import csv
import errno
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

from reprohpc import __file__ as reprohpc_file

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "experiments", "runner", "slurm"))
import shards as S  # noqa: E402

COPY = os.path.join(ROOT, "experiments", "runner", "slurm", "copy_raw.sh")
FACTORIAL = os.path.join(ROOT, "experiments", "runner", "slurm", "factorial.sbatch")


def design(blocks=2):
    """Dois tratamentos determinísticos e um estocástico em duas cargas: 6 linhas por bloco, ordem fixa."""
    rows, order = [], 0
    for b in range(1, blocks + 1):
        for precision, stochastic in (("fp32", "FALSE"), ("tc16", "FALSE"), ("q8sr", "TRUE")):
            for workload in ("w1", "w2"):
                order += 1
                rows.append({"run_order": str(order), "application": "hotspot3d", "precision": precision,
                             "workload_id": workload, "replicate": str(b), "stochastic": stochastic,
                             "rounding_seed": str(100 + b)})
    return rows


COSTS = {("hotspot3d", p, w): {"seconds": 100.0, "evidence_seconds": 200.0}
         for p in ("fp32", "tc16", "q8sr") for w in ("w1", "w2")}


def write_csv(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


COST = S.step_cost_function(COSTS, step_s=0)
NOTHING = {"setup_done": True, "done": set(), "validated": set()}


def ids(steps):
    return [S.step_id(kind, row) for kind, row in steps]


class Distribution(unittest.TestCase):
    """A divisão prévia em jobs (DEC-044): linhas alinhadas aos blocos, decididas antes e gravadas em CSV. Custos do
    teste: validação 200 s e medição 100 s; o bloco 1 tem 6 validações e 6 medições (1.800 s), cada bloco seguinte 2
    validações (o estocástico, com outra semente) e 6 medições (1.000 s)."""

    def test_steps_follow_the_sequence_of_a_full_run(self):
        steps = [(k, r["run_order"]) for k, r in S.pending_steps(design(), NOTHING)]
        self.assertEqual(steps, [("evidence", str(i)) for i in range(1, 7)] + [("timed", str(i)) for i in range(1, 7)]
                         + [("evidence", "11"), ("evidence", "12")] + [("timed", str(i)) for i in range(7, 13)])
        self.assertEqual(ids(S.full_sequence(design())), ids(S.pending_steps(design(), NOTHING)))

    def test_each_block_is_one_line_when_it_fits(self):
        lines = S.distribute(S.full_sequence(design()), COST, first_capacity=2500, capacity=2000, setup_s=300)
        self.assertEqual([(l["block"], l["part"], l["until"]) for l in lines], [("1", "1/1", "timed:6"), ("2", "1/1", "timed:12")])
        self.assertEqual([l["estimated_s"] for l in lines], [2100, 1000])  # o preparo vai na primeira linha
        self.assertEqual([l["with_setup"] for l in lines], [True, False])
        self.assertEqual({l["state"] for l in lines}, {"pending"})

    def test_blocks_that_do_not_fit_are_split_in_the_same_number_of_equal_parts(self):
        lines = S.distribute(S.full_sequence(design(blocks=3)), COST, first_capacity=2500, capacity=600, setup_s=300)
        later = [l for l in lines if l["block"] != "1"]
        self.assertEqual([(l["block"], l["part"]) for l in later], [("2", "1/2"), ("2", "2/2"), ("3", "1/2"), ("3", "2/2")])
        self.assertEqual([l["estimated_s"] for l in later], [500, 500, 500, 500])
        # O bloco 1 tem regra própria: divide o primeiro job com o preparo, em partes iguais que cabem no tempo útil.
        first = [l for l in lines if l["block"] == "1"]
        self.assertEqual([(l["part"], l["estimated_s"]) for l in first], [("1/3", 900), ("2/3", 600), ("3/3", 600)])

    def test_every_step_is_assigned_once_in_the_drawn_order(self):
        sequence = S.full_sequence(design(blocks=3))
        index = S.sequence_index(sequence)
        lines = S.distribute(sequence, COST, 2500, 600, 300)
        self.assertEqual(ids(s for l in lines for s in S.line_steps(l, sequence, index)), ids(sequence))
        rows = S.row_map(lines, sequence, index)
        self.assertEqual([r["step"] for r in rows], ids(sequence))
        self.assertEqual([r["line"] for r in rows if r["step"] == "timed:12"], [lines[-3]["line"]])

    def test_setup_goes_alone_when_it_leaves_less_than_half_of_the_first_job(self):
        sequence = S.full_sequence(design())
        lines = S.distribute(sequence, COST, first_capacity=1000, capacity=2000, setup_s=900)
        self.assertEqual((lines[0]["until"], lines[0]["part"], lines[0]["estimated_s"], lines[0]["steps"]),
                         ("setup", "preparo", 900, 0))
        self.assertEqual([l["block"] for l in lines[1:]], ["1", "2"])
        index = S.sequence_index(sequence)
        self.assertEqual(S.line_steps(lines[0], sequence, index), [])           # a linha do preparo não tem etapas
        self.assertEqual({r["line"] for r in S.row_map(lines, sequence, index)}, {2, 3})

    def test_a_part_that_still_does_not_fit_gets_one_more_part(self):
        times = [150, 150, 150, 50]
        steps = [("timed", {"run_order": str(i)}) for i in range(1, 5)]

        def cost(row, kind):
            return times[int(row["run_order"]) - 1]
        # 500 s em 250 s úteis pediriam 2 partes, mas a divisão em 2 dá 300 e 200 s: são precisas 3 (150, 150 e 200 s).
        self.assertEqual(S.parts_needed(steps, cost, 250), 3)
        self.assertEqual([S.part_time(p, cost) for p in S.split_equal(steps, cost, 3)], [150, 150, 200])
        self.assertEqual(S.parts_needed([], cost, 250), 1)
        self.assertEqual(S.parts_needed(steps, cost, 0), 4)                     # sem tempo útil: uma etapa por parte

    def test_equal_parts_balance_the_estimated_time(self):
        times = [300, 100, 100, 100, 100, 100]
        steps = [("timed", {"run_order": str(i)}) for i in range(1, 7)]

        def cost(row, kind):
            return times[int(row["run_order"]) - 1]
        self.assertEqual([S.part_time(p, cost) for p in S.split_equal(steps, cost, 2)], [400, 400])
        self.assertEqual(S.parts_needed(steps, cost, 450), 2)
        # A etapa de 300 s fica sozinha, acima do tempo útil; as demais, em partes que cabem nele: 300, 100, 200 e 200 s.
        self.assertEqual(S.parts_needed(steps, cost, 200), 4)
        self.assertEqual([S.part_time(p, cost) for p in S.split_equal(steps, cost, 4)], [300, 100, 200, 200])

    def test_setup_estimate_comes_from_the_fp64_references_in_the_v2_design(self):
        costs = {("hotspot3d", "fp64", "w1"): {"seconds": 40.0}, ("hotspot3d", "fp64", "w2"): {"seconds": 60.0}}
        cost = S.step_cost_function(costs, step_s=0)
        v2 = {"references", "randomized_performance"}
        self.assertEqual(S.estimate_setup(design(), "", v2, cost), (100.0, "referências FP64 de 2 cargas"))
        self.assertEqual(S.estimate_setup(design(), "", None, cost)[0], S.V1_SETUP_S)
        self.assertEqual(S.estimate_setup(design(), "", v2 | {"temporal_discretization"}, cost)[0], S.V1_SETUP_S)

    def test_measured_costs_replace_the_file(self):
        measured = {("hotspot3d", "fp32", "w1"): {"seconds": 1.0, "evidence_seconds": 2.0}}
        cost = S.step_cost_function(COSTS, measured, step_s=5)
        row = design()[0]
        self.assertEqual((cost(row, "timed"), cost(row, "evidence")), (6.0, 7.0))
        with self.assertRaises(SystemExit):
            S.step_cost_function({}, step_s=0)(row, "timed")
        self.assertEqual(S.step_cost_function({}, default_cost=30, step_s=0)(row, "timed"), 30)


def campaign(tmp, timed=(), validated=(), setup=True, contaminated=()):
    """Campanha de mentira com as medições e validações dadas (run_order e chaves de evidência)."""
    d = design()
    camp = os.path.join(tmp, "factorial_full_n_abc")
    rows = [{"run_order": r["run_order"], "application": r["application"], "precision": r["precision"],
             "workload_id": r["workload_id"], "replicate": r["replicate"], "status": "ok",
             "contaminated": str(r["run_order"] in contaminated), "sm_clock_as_expected": "True", "runner_wall_s": "50"}
            for r in d if r["run_order"] in timed]
    if rows:
        write_csv(os.path.join(camp, "runs.csv"), rows)
    keys = [S.evidence_key(r) for r in d if r["run_order"] in validated]
    if keys:
        write_csv(os.path.join(camp, "validation.csv"), [{"application": k[0], "precision": k[1], "workload_id": k[2],
                                                       "rounding_seed": k[3], "status": "ok", "run_dir": "v"} for k in keys])
    for w in ("w1", "w2"):
        base = os.path.join(camp, "validation", "temporal_limits", w, "a1")
        os.makedirs(base, exist_ok=True)
        with open(os.path.join(base, "receipt.json"), "w") as f:
            json.dump({"status": "ok" if setup else "failed"}, f)
    write_csv(os.path.join(camp, "inputs", "precision_factorial.csv"), d)
    return camp


class Progress(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def progress(self, **kw):
        return S.campaign_progress(design(), campaign(self.tmp.name, **kw))

    def test_setup_and_steps_read_from_the_campaign(self):
        self.assertFalse(self.progress(setup=False)["setup_done"])
        prog = self.progress(validated=("1", "2", "3"), timed=("1",))
        self.assertTrue(prog["setup_done"])
        self.assertEqual((prog["timed_done"], prog["validations"]), (1, 3))
        self.assertEqual(ids(S.pending_steps(design(), prog))[-1], "timed:12")
        self.assertEqual([k for k, _ in S.pending_steps(design(), prog)][:3], ["evidence"] * 3)

    def test_contaminated_run_is_not_done_and_complete_needs_every_row(self):
        every = tuple(str(i) for i in range(1, 13))
        prog = self.progress(validated=every, timed=every, contaminated=("12",))
        self.assertFalse(prog["complete"])
        self.assertEqual(ids(S.pending_steps(design(), prog)), ["timed:12"])
        prog = self.progress(validated=every, timed=every)
        self.assertTrue(prog["complete"])


FAKE = r'''#!/usr/bin/env python3
import json, os, sys
state = os.environ["FAKE_SLURM"]
name = os.path.basename(sys.argv[0])
data = json.load(open(state)) if os.path.exists(state) else {"next": 1000, "jobs": {}, "calls": []}
data["calls"].append([name, *sys.argv[1:]])
if name == "sbatch":
    if data.get("refuse"):
        json.dump(data, open(state, "w")); sys.stderr.write("sbatch: error: QOSMaxSubmitJobPerUserLimit\n"); sys.exit(1)
    data["next"] += 1
    data["jobs"][str(data["next"])] = "PENDING"
    print(data["next"])
elif name == "squeue":
    ids = None
    if "-j" in sys.argv:
        ids = sys.argv[sys.argv.index("-j") + 1].split(",")
    for j, st in data["jobs"].items():
        if ids is None or j in ids:
            print(j, st)
elif name == "sacctmgr":
    print(data.get("qos", "short|10000|04:00:00|10|25"))
elif name == "scancel":
    for j in sys.argv[1:]:
        data["jobs"].pop(j, None)
elif name == "sinfo":
    print("tupi")
elif name == "scontrol":
    print(data.get("assoc_mgr", ""))
json.dump(data, open(state, "w"))
'''


def cli(argv):
    """shards.py pela linha de comando, no mesmo processo: código (ou mensagem) de saída, saída e mensagens."""
    out, err, code = io.StringIO(), io.StringIO(), 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            S.main(argv)
        except SystemExit as end:
            code = end.code or 0
    return types.SimpleNamespace(code=code, stdout=out.getvalue(), stderr=err.getvalue())


class FakeCluster(unittest.TestCase):
    """Slurm de mentira no PATH, custos, desenho e o livro de uma cadeia com a distribuição de 2 linhas (uma por bloco)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.state = os.path.join(t, "slurm.json")
        os.makedirs(os.path.join(t, "bin"))
        for name in ("sbatch", "squeue", "sacctmgr", "scancel", "sinfo", "scontrol"):
            path = os.path.join(t, "bin", name)
            with open(path, "w") as f:
                f.write(FAKE)
            os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        self.old = dict(os.environ)
        os.environ.update(PATH=os.path.join(t, "bin") + os.pathsep + os.environ["PATH"], FAKE_SLURM=self.state, USER="u")
        for key in [k for k in os.environ if k.startswith(("SLURM_", "STENCIL_"))]:
            del os.environ[key]
        costs = os.path.join(t, "costs.csv")
        write_csv(costs, [{"application": k[0], "precision": k[1], "workload_id": k[2], "seconds": v["seconds"],
                           "evidence_seconds": v["evidence_seconds"]} for k, v in COSTS.items()])
        self.design_csv = os.path.join(t, "experiments", "design", "precision_factorial.csv")
        write_csv(self.design_csv, design())
        lines = S.distribute(S.full_sequence(design()), COST, first_capacity=2500, capacity=2000, setup_s=300)
        self.ledger = {"schema": S.LEDGER_SCHEMA, "path": os.path.join(t, "backup", "shards.json"), "repo": t, "node": "tupi9",
                       "partition": "tupi", "qos": "short", "job_time": "04:00:00", "job_time_s": 14400, "set": "full",
                       "commit": "abc1234def", "depth": 3, "replicates": "", "costs": costs, "max_jobs": 6, "env": {},
                       "limits": {"startup_s": 100, "resume_startup_s": 50, "fill": 1.0, "setup_s": 300, "default_cost": None,
                                  "revise": False},
                       "plan": {"design": "experiments/design/precision_factorial.csv", "estimated_jobs": 2, "estimated_s": 3100,
                                "job_time_s": 14400, "capacity_s": {"first": 2500, "later": 2000}},
                       "assignments": lines, "version": 1, "revision": None, "jobs": [], "progress": {}, "halted": ""}

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.old)
        self.tmp.cleanup()

    def slurm(self):
        return S.load_json(self.state)

    def sbatch_calls(self):
        return [c for c in self.slurm()["calls"] if c[0] == "sbatch"]

    def qos(self, wall, jobs=None):
        S.write_json(self.state, {"next": 1000, "jobs": jobs or {}, "calls": [], "qos": f"short|10000|{wall}|10|25"})

    def no_qos(self):
        """O cluster não informa a QoS: nem sacctmgr nem scontrol respondem."""
        S.write_json(self.state, {"next": 1000, "jobs": {}, "calls": [], "qos": ""})

    def plan_cli(self, *extra, setup_s="300", output="plano.json"):
        """shards.py plan sobre o desenho e os custos do teste, como se rodasse na raiz do repositório (o temporário)."""
        setup = ["--setup-s", setup_s] if setup_s else []
        with mock.patch.object(S, "ROOT", self.tmp.name):
            return cli(["plan", "--design", self.design_csv, "--costs", self.ledger["costs"], *setup,
                        "--output", os.path.join(self.tmp.name, output), *extra])

    def plan(self, *extra, setup_s="300", output="plano.json"):
        p = self.plan_cli(*extra, setup_s=setup_s, output=output)
        self.assertEqual(p.code, 0, p.stderr)
        return S.load_json(os.path.join(self.tmp.name, output)), p.stderr


class Chain(FakeCluster):
    def test_first_submission_respects_the_qos_and_chains_the_jobs(self):
        notes = S.submit_more(self.ledger)
        calls = self.sbatch_calls()
        self.assertEqual(len(calls), 3, notes)
        for c in calls:
            self.assertIn("--qos=short", c)
            self.assertIn("--time=04:00:00", c)
            self.assertEqual(c[c.index("-w") + 1], "tupi9")
            self.assertEqual(c[-1], os.path.join("experiments", "runner", "slurm", "shard.sbatch"))
        self.assertFalse(any(a.startswith("--dependency") for a in calls[0]))
        self.assertIn("--dependency=afterany:1001", calls[1])
        self.assertIn("--dependency=afterany:1002", calls[2])
        exported = next(a for a in calls[0] if a.startswith("--export="))
        self.assertTrue(exported.startswith("--export=ALL,"))  # sem ALL, nem HOME, USER e PATH chegariam ao job
        self.assertIn("STENCIL_SHARD=1", exported)
        self.assertIn("STENCIL_COMMIT=abc1234def", exported)
        self.assertEqual([j["shard"] for j in self.ledger["jobs"]], [1, 2, 3])
        self.assertEqual(S.submit_more(self.ledger), [])  # fila já na profundidade pedida

    def test_the_next_job_gets_nothing_from_the_job_that_submits_it(self):
        env = S.submit_environment({"HOME": "/home/u", "PATH": "/bin", "USER": "u", "SLURM_JOB_ID": "77",
                                    "SLURM_SUBMIT_DIR": "/scratch/w", "SBATCH_TIMELIMIT": "1", "STENCIL_UNTIL": "timed:5",
                                    "STENCIL_COSTS": "/c", "TMPDIR": "/tmp/job77", "XDG_RUNTIME_DIR": "/run/user/1"})
        self.assertEqual(env, {"HOME": "/home/u", "PATH": "/bin", "USER": "u", "XDG_RUNTIME_DIR": "/run/user/1"})
        self.assertEqual(S.submit_environment({"TMPDIR": "/scratch/tmp"})["TMPDIR"], "/scratch/tmp")

    def test_jobs_always_request_the_current_qos_maximum(self):
        self.qos("06:00:00")                             # a QoS aumentou depois do plano (feito com 4 h)
        S.submit_more(self.ledger)
        self.assertTrue(all("--time=06:00:00" in c for c in self.sbatch_calls()))
        self.assertEqual((self.ledger["job_time"], self.ledger["job_time_s"]), ("06:00:00", 21600))

    def test_a_qos_maximum_below_the_plan_halts_the_chain_and_a_full_queue_submits_nothing(self):
        self.qos("02:00:00")                             # menor que as 4 h do plano: a distribuição deixa de caber
        self.assertIn("cadeia interrompida", S.submit_more(self.ledger)[0])
        self.assertIn("menor que o do plano (04:00:00): refaça a distribuição", self.ledger["halted"])
        self.ledger["halted"] = ""
        self.qos("04:00:00", jobs={str(i): "PENDING" for i in range(24)})
        self.assertIn("nada submetido agora", S.submit_more(self.ledger)[0])
        self.assertEqual(self.sbatch_calls(), [])

    def test_the_chain_stops_submitting_at_its_maximum_of_jobs(self):
        self.ledger["jobs"] = [{"shard": i, "job_id": str(i), "state": "finished"} for i in range(1, 6)]
        S.submit_more(self.ledger)
        self.assertEqual([j["shard"] for j in self.ledger["jobs"]][-1], 6)  # um ainda cabia
        notes = S.submit_more(self.ledger)
        self.assertIn("máximo de 6 jobs", notes[-1])
        self.assertEqual(len(self.sbatch_calls()), 1)

    def test_job_env_says_when_there_is_nothing_to_do(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.write_json(self.ledger["path"], self.ledger)
        tool = [sys.executable, os.path.join(ROOT, "experiments", "runner", "slurm", "shards.py"), "job-env", "--ledger", self.ledger["path"]]
        p = subprocess.run(tool, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)
        self.assertNotIn("STENCIL_UNTIL", p.stdout)  # o trecho é decidido no início da sessão (limit)
        self.assertIn(f"export STENCIL_COSTS={self.ledger['costs']}", p.stdout)
        for change in ({"halted": "pedido"}, {"progress": {"complete": True}}):
            S.write_json(self.ledger["path"], {**self.ledger, **change})
            self.assertEqual(subprocess.run(tool, capture_output=True).returncode, 3, change)

    def limit(self, job, left=14000, **kw):
        """shards.py limit no job `job`, sobre uma campanha com o que já foi feito (kw, como em campaign)."""
        camp = campaign(os.path.join(self.tmp.name, "node"), **kw)
        S.write_json(self.ledger["path"], self.ledger)
        with mock.patch.dict(os.environ, {"SLURM_JOB_ID": job}):
            p = cli(["limit", "--ledger", self.ledger["path"], "--campaign", camp, "--left-s", str(left), "--margin-s", "100"])
        self.ledger = S.load_json(self.ledger["path"])
        return p

    def states(self):
        return [(l["line"], l["kind"], l["state"]) for l in self.ledger["assignments"]]

    def test_each_job_executes_its_own_line(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.submit_more(self.ledger)                       # jobs 1001-1003
        p = self.limit("1001")                           # nada feito: a linha 1 (bloco 1, com o preparo)
        self.assertEqual((p.code, p.stdout.strip()), (0, "timed:6"), p.stderr)
        self.assertIn("linha 1 da distribuição (bloco 1, parte 1/1)", p.stderr)
        self.assertEqual((self.ledger["jobs"][0]["line"], self.ledger["jobs"][0]["until"]), (1, "timed:6"))
        block1 = tuple(str(i) for i in range(1, 7))
        self.record("1001", validated=block1, timed=block1)
        self.assertEqual(self.states(), [(1, "plan", "done"), (2, "plan", "pending")])
        self.assertEqual(self.limit("1002", validated=block1, timed=block1).stdout.strip(), "timed:12")
        every = tuple(str(i) for i in range(1, 13))
        self.assertEqual(self.limit("1003", validated=every, timed=every).code, 3)  # nada pendente
        rows = S.read_csv(os.path.join(os.path.dirname(self.ledger["path"]), "distribuicao.csv"))
        self.assertEqual([(r["line"], r["state"], r["job_id"]) for r in rows], [("1", "done", "1001"), ("2", "done", "1002")])

    def test_an_unfinished_line_becomes_a_leftover_for_the_next_job_and_the_rest_does_not_change(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.submit_more(self.ledger)
        self.limit("1001")                               # a linha 1 no job 1001, que cai sem registrar o fim
        block1 = tuple(str(i) for i in range(1, 7))
        p = self.limit("1002", validated=block1, timed=("1", "2", "3"))
        self.assertEqual(p.stdout.strip(), "timed:6", p.stderr)      # só a sobra: as medições 4 a 6
        self.assertIn("sobra da linha 1", p.stderr)
        self.assertEqual(self.states(), [(1, "plan", "partial"), (3, "leftover", "running"), (2, "plan", "pending")])
        leftover = self.ledger["assignments"][1]
        self.assertEqual((leftover["of_line"], leftover["first"], leftover["steps"]), (1, "timed:4", 3))
        self.assertIn("job 1001 sem registro de fim", leftover["reason"])
        p = self.limit("1003", validated=block1, timed=block1)      # a sobra terminou: segue a linha 2, igual
        self.assertEqual(p.stdout.strip(), "timed:12")
        self.assertEqual(self.states(), [(1, "plan", "done"), (3, "leftover", "done"), (2, "plan", "running")])

    def test_the_distribution_is_revised_once_after_the_first_block_with_the_measured_times(self):
        # Plano com 600 s úteis: o bloco 1 em 3 partes e o bloco 2 em 2. No nó, cada execução levou 50 s (mais 5 s entre
        # execuções): o bloco 2 passa a caber numa linha só.
        self.ledger["assignments"] = S.distribute(S.full_sequence(design()), COST, first_capacity=2500, capacity=600, setup_s=300)
        self.ledger["plan"]["capacity_s"] = {"first": 2500, "later": 600}
        self.ledger["limits"]["revise"] = True
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.submit_more(self.ledger)
        self.limit("1001")
        block1 = tuple(str(i) for i in range(1, 7))
        p = self.limit("1002", validated=block1, timed=block1)
        self.assertEqual(p.stdout.strip(), "timed:12", p.stderr)
        self.assertIn("distribuição revista com as durações medidas no nó (versão 2)", p.stderr)
        self.assertEqual(self.states(), [(1, "plan", "done"), (2, "plan", "done"), (3, "plan", "done"),
                                         (4, "plan", "replaced"), (5, "plan", "replaced"), (6, "plan", "running")])
        self.assertEqual((self.ledger["version"], self.ledger["revision"]["replaced"], self.ledger["revision"]["new"]),
                         (2, [4, 5], [6]))
        folder = os.path.dirname(self.ledger["path"])
        self.assertEqual([r["line"] for r in S.read_csv(os.path.join(folder, "distribuicao-linhas-v2.csv"))], ["6"] * 8)
        self.assertTrue(os.path.exists(os.path.join(folder, "distribuicao-v2.csv")))
        every = tuple(str(i) for i in range(1, 13))
        self.assertEqual(self.limit("1003", validated=every, timed=every).code, 3)
        self.assertEqual(self.ledger["version"], 2)      # uma revisão só

    def record(self, job, **kw):
        camp = campaign(os.path.join(self.tmp.name, "node"), **kw)
        S.write_json(self.ledger["path"], self.ledger)
        S.cmd_record(type("A", (), {"ledger": self.ledger["path"], "job": job, "rc": 0, "campaign": camp}))
        self.ledger = S.load_json(self.ledger["path"])

    def test_record_keeps_the_queue_full_and_stops_a_chain_without_progress(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.submit_more(self.ledger)                       # jobs 1001-1003 (fragmentos 1-3)
        self.record("1001", validated=("1", "2"))        # fez o preparo e duas validações
        self.assertEqual((self.ledger["progress"]["validations"], self.ledger["progress"]["setup_done"]), (2, True))
        self.assertEqual([j["shard"] for j in self.ledger["jobs"]], [1, 2, 3, 4])  # repôs a fila, depois do 1003
        self.assertIn("--dependency=afterany:1003", self.sbatch_calls()[-1])
        self.record("1002", validated=("1", "2"))        # nada novo
        self.assertEqual(self.ledger["halted"], "")
        self.record("1003", validated=("1", "2"))        # de novo nada: a cadeia para, e a fila é cancelada
        self.assertIn("2 jobs seguidos sem progresso", self.ledger["halted"])
        self.assertTrue(any(c[0] == "scancel" for c in self.slurm()["calls"]))
        self.assertIn("cadeia interrompida", S.submit_more(self.ledger)[0])

    def test_record_ends_the_chain_when_the_campaign_is_complete(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.submit_more(self.ledger)
        every = tuple(str(i) for i in range(1, 13))
        self.record("1001", validated=every, timed=every)
        self.assertTrue(self.ledger["progress"]["complete"])
        self.assertEqual([j["state"] for j in self.ledger["jobs"]], ["finished", "cancelled", "cancelled"])
        self.assertEqual(S.submit_more(self.ledger), ["campanha completa: nada a submeter"])

    def test_a_job_killed_before_its_session_is_recorded_and_the_queue_refilled(self):
        # Achado R6 (DEC-041): um job encerrado pelo Slurm ficava "queued" no livro e ocupava a vaga na fila.
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.submit_more(self.ledger)                       # jobs 1001-1003
        S.write_json(self.ledger["path"], self.ledger)
        S.cmd_record(type("A", (), {"ledger": self.ledger["path"], "job": "1001", "rc": 143, "killed": True}))
        self.ledger = S.load_json(self.ledger["path"])
        self.assertEqual([j["state"] for j in self.ledger["jobs"]][:1], ["killed"])
        self.assertEqual(len(self.ledger["jobs"]), 4)    # a fila foi reposta
        self.assertNotIn("stalled_jobs", self.ledger.get("progress", {}))  # sem a campanha, nada conta como parado

    def early_exit(self, job, reason):
        S.write_json(self.ledger["path"], self.ledger)
        S.cmd_record(type("A", (), {"ledger": self.ledger["path"], "job": job, "rc": 1, "early_exit": True, "reason": reason}))
        self.ledger = S.load_json(self.ledger["path"])

    def test_early_exits_are_recorded_and_two_in_a_row_halt_the_chain(self):
        # Antes (DEC-044), um job que parava antes da sessão não deixava nada no livro, e a cadeia se esgotava sem motivo.
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.submit_more(self.ledger)                       # jobs 1001-1003
        self.early_exit("1001", "verificação prévia com bloqueio")
        job = self.ledger["jobs"][0]
        self.assertEqual((job["state"], job["reason"], job["exit_code"]), ("early_exit", "verificação prévia com bloqueio", 1))
        self.assertEqual((self.ledger["halted"], len(self.ledger["jobs"])), ("", 4))  # uma tentativa a mais, fila reposta
        self.early_exit("1002", "imagem ausente")
        self.assertIn("2 jobs seguidos sem progresso", self.ledger["halted"])
        self.assertIn("saída antecipada: imagem ausente", self.ledger["halted"])
        self.assertTrue(any(c[0] == "scancel" for c in self.slurm()["calls"]))

    def test_factorial_records_the_early_exit_of_a_chain_job(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.write_json(self.ledger["path"], {**self.ledger, "commit": "naoexiste",
                                           "jobs": [{"shard": 1, "job_id": "1001", "state": "queued"}]})
        env = {k: v for k, v in os.environ.items() if not k.startswith(("SLURM_", "STENCIL_"))}
        runtime = os.path.dirname(os.path.dirname(reprohpc_file))
        env.update(SLURM_JOB_ID="1001", STENCIL_SHARD_LEDGER=self.ledger["path"], HOME=self.tmp.name,
                   PYTHONPATH=os.pathsep.join(filter(None, (runtime, env.get("PYTHONPATH")))))
        p = subprocess.run(["bash", FACTORIAL], capture_output=True, text=True, env=env, cwd=ROOT, timeout=120)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("commit naoexiste inexistente", p.stdout + p.stderr)
        ledger = S.load_json(self.ledger["path"])
        self.assertEqual(ledger["jobs"][0]["state"], "early_exit")
        self.assertIn("commit naoexiste inexistente", ledger["jobs"][0]["reason"])
        self.assertEqual(ledger["progress"]["stalled_jobs"], 1)

    def test_status_only_reads_the_ledger(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.submit_more(self.ledger)
        S.write_json(self.ledger["path"], self.ledger)
        before = S.sha256(self.ledger["path"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            S.main(["status", "--ledger", self.ledger["path"]])
        self.assertEqual(S.sha256(self.ledger["path"]), before)
        self.assertFalse(os.path.exists(self.ledger["path"] + ".lock"))  # nem a trava é pedida
        self.assertIn("distribuição (versão 1): 2 linhas; pending 2", out.getvalue())
        self.assertIn("linha   1: bloco 1 parte 1/1, até timed:6", out.getvalue())

    def test_plan_reads_the_qos_maximum_and_writes_the_distribution(self):
        self.qos("06:00:00")
        plan, warning = self.plan()
        self.assertEqual((plan["job_time"], plan["job_time_s"], plan["qos_limits"]["source"]), ("06:00:00", 21600, "sacctmgr"))
        self.assertEqual([l["block"] for l in plan["assignments"]], ["1", "2"])   # sem --replicates: todos os blocos
        self.assertEqual([r["until"] for r in S.read_csv(plan["distribution_csv"])], ["timed:6", "timed:12"])
        self.assertEqual(len(S.read_csv(plan["rows_csv"])), len(S.full_sequence(design())))
        self.assertEqual(plan["distribution_sha256"], S.sha256(plan["distribution_csv"]))
        self.assertEqual(warning, "")
        plan, warning = self.plan("--replicates", "2..2")                       # só com a opção, e com aviso
        self.assertEqual([l["block"] for l in plan["assignments"]], ["2"])
        self.assertIn("AVISO: --replicates divide os blocos do desenho entre nós", warning)

    def test_plan_refuses_without_the_qos_maximum(self):
        self.qos("")                                      # QoS sem máximo por job informado
        self.assertIn("máximo por job da QoS short não foi informado", str(self.plan_cli().code))

    def test_plan_uses_assumed_limits_only_when_the_cluster_does_not_answer(self):
        self.no_qos()
        plan, _ = self.plan("--assume-limits", "03:00:00,10,25")
        self.assertEqual((plan["job_time"], plan["qos_limits"]["source"]), ("03:00:00", "--assume-limits"))
        self.qos("04:00:00")
        plan, _ = self.plan("--assume-limits", "03:00:00,10,25")
        self.assertEqual((plan["job_time"], plan["qos_limits"]["source"]), ("04:00:00", "sacctmgr"))

    def test_plan_estimates_the_setup_when_it_is_not_given(self):
        plan, _ = self.plan(setup_s=None)                # desenho v1 (sem .meta.json): o preparo medido na tupi5
        self.assertEqual((plan["parameters"]["setup_s"], plan["parameters"]["setup_source"]),
                         (S.V1_SETUP_S, "fases de preparo do desenho v1 (medidas na tupi5)"))
        # 5.400 s deixariam 4.860 s dos 10.260 s úteis do primeiro job, menos da metade dos 11.502 s dos seguintes.
        self.assertEqual([l["part"] for l in plan["assignments"]], ["preparo", "1/1", "1/1"])

    def test_plan_refuses_a_job_without_useful_time(self):
        self.assertIn("o job não tem tempo útil no máximo da QoS", str(self.plan_cli("--startup-s", "20000").code))

    def test_without_qos_limits_nothing_is_submitted_unless_they_are_assumed(self):
        self.no_qos()
        self.assertEqual(S.submit_more(self.ledger),
                         ["limites da QoS short indisponíveis (sacctmgr e scontrol): nada submetido; use --assume-limits"])
        self.assertEqual(self.sbatch_calls(), [])
        self.ledger["assumed_limits"] = S.parse_assumed("04:00:00,10,25")
        S.submit_more(self.ledger)
        self.assertEqual([c for c in self.sbatch_calls() if "--time=04:00:00" in c], self.sbatch_calls())
        self.assertEqual(len(self.sbatch_calls()), 3)

    def test_a_running_job_submits_the_next_one_after_itself(self):
        S.submit_more(self.ledger, exclude_job="999")    # nenhum job da cadeia na fila: o 999 é quem está rodando
        self.assertIn("--dependency=afterany:999", self.sbatch_calls()[0])

    def test_a_dry_run_and_a_refused_submission_record_no_job(self):
        notes = S.submit_more(self.ledger, dry_run=True)
        self.assertEqual(len(notes), 3)
        self.assertTrue(all(n.startswith("[dry-run] sbatch --parsable -p tupi -w tupi9 --qos=short") for n in notes), notes)
        self.assertEqual((self.sbatch_calls(), self.ledger["jobs"]), ([], []))
        S.write_json(self.state, {**self.slurm(), "refuse": True})
        self.assertEqual(S.submit_more(self.ledger),
                         ["sbatch recusou o job 1 da cadeia: sbatch: error: QOSMaxSubmitJobPerUserLimit"])
        self.assertEqual(self.ledger["jobs"], [])

    def test_a_manual_session_of_the_chain_gets_its_own_entry(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        p = self.limit("777")                            # um salloc à mão, fora dos jobs submetidos pela cadeia
        self.assertEqual(p.stdout.strip(), "timed:6", p.stderr)
        entry = self.ledger["jobs"][-1]
        self.assertEqual((entry["shard"], entry["job_id"], entry["manual"], entry["line"]), (1, "777", True, 1))

    def test_a_line_longer_than_the_useful_time_is_announced(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        p = self.limit("1001", left=1000)                # 850 s úteis para os 2.100 s estimados da linha 1
        self.assertEqual((p.stdout.strip(), self.ledger["assignments"][0]["estimated_s"]), ("timed:6", 2100))
        self.assertIn("aviso: a estimativa passa do tempo útil", p.stderr)

    def test_a_recorded_unfinished_line_passes_its_reason_to_the_leftover(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.submit_more(self.ledger)
        self.limit("1001")
        block1 = tuple(str(i) for i in range(1, 7))
        self.record("1001", validated=block1, timed=("1", "2", "3"))   # o job 1001 terminou sem fazer a linha toda
        line = self.ledger["assignments"][0]
        self.assertEqual((line["state"], line["reason"]), ("partial", "linha não concluída no job 1001 (código 0)"))
        p = self.limit("1002", validated=block1, timed=("1", "2", "3"))
        self.assertEqual(p.stdout.strip(), "timed:6")
        self.assertEqual(self.ledger["assignments"][1]["reason"], "linha não concluída no job 1001 (código 0)")

    def test_a_job_that_falls_during_the_setup_leaves_the_setup_in_the_leftover(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.submit_more(self.ledger)
        self.limit("1001", setup=False)                  # cai no preparo, sem registrar o fim
        self.limit("1002", setup=False)
        leftover = self.ledger["assignments"][1]
        # Toda a linha 1 e o preparo: 6 validações de 200 s, 6 medições de 100 s, 5 s entre as 12 etapas, e 300 s de preparo.
        self.assertEqual((leftover["kind"], leftover["with_setup"], leftover["first"], leftover["estimated_s"]),
                         ("leftover", True, "evidence:1", 2160))

    def test_a_revision_with_nothing_left_is_recorded_once_without_a_new_version(self):
        lines = S.distribute(S.full_sequence(design(), "1..1"), COST, first_capacity=2500, capacity=2000, setup_s=300)
        self.ledger.update(replicates="1..1", assignments=lines)
        self.ledger["limits"]["revise"] = True
        os.makedirs(os.path.dirname(self.ledger["path"]))
        self.limit("1001")
        block1 = tuple(str(i) for i in range(1, 7))
        self.assertEqual(self.limit("1002", validated=block1, timed=block1).code, 3)   # o único bloco está feito
        revision = self.ledger["revision"]
        self.assertEqual((self.ledger["version"], revision["version"], revision["replaced"], revision["new"]), (1, 1, [], []))

    def test_record_needs_the_campaign_of_the_session(self):
        p = cli(["record", "--ledger", self.ledger["path"], "--job", "1001", "--rc", "0"])
        self.assertIn("--campaign é obrigatório", str(p.code))

    def test_status_shows_progress_halts_replicates_and_the_status_file(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        self.ledger.update(replicates="1..1", halted="pedido do usuário", progress={
            "updated": "agora", "job": "1001", "timed_done": 6, "rows": 12, "validations": 8, "complete": False})
        S.write_json(self.ledger["path"], self.ledger)
        with open(os.path.join(os.path.dirname(self.ledger["path"]), "STATUS.txt"), "w") as f:
            f.write("bloco 1 completo\nbloco 2 pendente\n")
        out = cli(["status", "--ledger", self.ledger["path"]]).stdout
        self.assertIn(S.REPLICATES_WARNING, out)
        self.assertIn("progresso (agora, job 1001): 6 de 12 medições, 8 validações", out)
        self.assertIn("CADEIA INTERROMPIDA: pedido do usuário", out)
        self.assertIn("STATUS.txt:\n  bloco 1 completo\n  bloco 2 pendente", out)


COMMIT = "c0ffee1234567890c0ffee1234567890c0ffee12"


class Submit(FakeCluster):
    """shards.py submit pela linha de comando: o plano conferido antes de tudo, o livro novo com cópias dos arquivos do
    plano, os jobs ao máximo da QoS e a retomada da fila pelos jobs (--continue)."""

    def setUp(self):
        super().setUp()
        os.environ["HOME"] = self.tmp.name

    def submit(self, *extra, plan="plano.json"):
        with mock.patch.object(S, "git_commit", return_value=COMMIT):
            return cli(["submit", "--plan", os.path.join(self.tmp.name, plan), "--node", "tupi9", "--repo", self.tmp.name,
                        *extra])

    def chain_folder(self):
        return os.path.join(self.tmp.name, "stencil-factorial-full", COMMIT[:7], "tupi9")

    def chain_ledger(self):
        return S.load_json(os.path.join(self.chain_folder(), "shards.json"))

    def test_a_new_chain_keeps_copies_of_the_plan_files_and_requests_the_qos_maximum(self):
        plan, _ = self.plan()
        p = self.submit()
        self.assertEqual(p.code, 0, p.stdout + p.stderr)
        folder = self.chain_folder()
        self.assertIn("QoS short (sacctmgr): prioridade 10000, até 04:00:00 por job, 10 jobs rodando e 25 submetidos", p.stdout)
        self.assertIn(f"livro da cadeia: {os.path.join(folder, 'shards.json')}", p.stdout)
        ledger = self.chain_ledger()
        self.assertEqual((ledger["commit"], ledger["version"], ledger["assignments"]), (COMMIT, 1, plan["assignments"]))
        for _, digest, name in S.PLAN_FILES:
            self.assertEqual(S.sha256(os.path.join(folder, name)), plan[digest], name)
        self.assertEqual(ledger["costs"], os.path.join(folder, "costs.csv"))
        self.assertEqual([r["line"] for r in S.read_csv(os.path.join(folder, "distribuicao.csv"))], ["1", "2"])
        self.assertEqual([c for c in self.sbatch_calls() if "--time=04:00:00" in c], self.sbatch_calls())
        self.assertEqual(len(self.sbatch_calls()), 3)

    def test_submitting_again_continues_the_same_chain_and_refuses_another_plan(self):
        self.plan()
        self.submit()
        self.assertEqual(self.submit().code, 0)
        self.assertEqual(len(self.sbatch_calls()), 3)    # a fila já estava na profundidade pedida
        self.plan("--replicates", "2..2", output="outro.json")
        self.assertIn("já tem outra cadeia", str(self.submit(plan="outro.json").code))

    def test_a_dry_run_shows_the_jobs_and_writes_nothing(self):
        self.plan()
        p = self.submit("--dry-run")
        self.assertEqual(p.code, 0, p.stderr)
        self.assertEqual(p.stdout.count("[dry-run] sbatch"), 3)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "stencil-factorial-full")))
        self.assertEqual(self.sbatch_calls(), [])

    def test_the_plan_is_checked_before_anything_is_copied_or_submitted(self):
        self.plan()
        self.assertIn("o plano foi feito para a QoS short, não medium", str(self.submit("--qos", "medium").code))
        self.assertIn("--env espera NOME=VALOR, sem vírgulas: lower=1", str(self.submit("--env", "lower=1").code))
        for changed, message in ((self.design_csv, "o desenho experiments/design/precision_factorial.csv mudou"),
                                 (self.ledger["costs"], f"{self.ledger['costs']} mudou desde o plano")):
            self.plan()
            with open(changed, "a") as f:
                f.write("\n")                            # o arquivo mudou depois do plano
            self.assertIn(message, str(self.submit().code))
        plan, _ = self.plan()
        S.write_json(os.path.join(self.tmp.name, "plano.json"), {**plan, "schema": "stencil_shard_plan/1"})
        self.assertIn("não é um plano de distribuição (stencil_shard_plan/2)", str(self.submit().code))
        self.assertFalse(os.path.exists(os.path.join(self.chain_folder(), "costs.csv")))
        self.assertEqual(self.sbatch_calls(), [])
        self.assertIn("submit exige --plan e --node", str(cli(["submit", "--node", "tupi9"]).code))

    def test_the_jobs_receive_the_environment_of_the_chain(self):
        self.plan()
        with mock.patch.dict(os.environ, {"STENCIL_CLOCK_MHZ": "1275"}):
            self.submit("--env", "STENCIL_LOCK_CACHE=/home/u/locks")
        self.assertEqual(self.chain_ledger()["env"], {"STENCIL_LOCK_CACHE": "/home/u/locks", "STENCIL_CLOCK_MHZ": "1275"})
        exported = next(a for a in self.sbatch_calls()[0] if a.startswith("--export="))
        self.assertIn("STENCIL_LOCK_CACHE=/home/u/locks", exported)
        self.assertIn("STENCIL_CLOCK_MHZ=1275", exported)

    def test_a_validation_design_runs_as_its_own_set(self):
        # DEC-045: o conjunto vem dos metadados do desenho. Tomado por full, como antes, os jobs da cadeia receberiam
        # STENCIL_SET=full, e o factorial.sbatch rodaria o desenho da campanha completa.
        self.design_csv = os.path.join(self.tmp.name, "experiments", "design", "precision_factorial_validation.csv")
        write_csv(self.design_csv, design())
        S.write_json(os.path.splitext(self.design_csv)[0] + ".meta.json", {"set": "validation"})
        self.plan()
        p = self.submit()
        self.assertEqual(p.code, 0, p.stdout + p.stderr)
        folder = os.path.join(self.tmp.name, "stencil-factorial-validation", COMMIT[:7], "tupi9")
        self.assertEqual(S.load_json(os.path.join(folder, "shards.json"))["set"], "validation")
        calls = [" ".join(c) for c in self.sbatch_calls()]
        self.assertEqual(len(calls), 3)
        for i, call in enumerate(calls, 1):
            self.assertIn(f"--job-name=stencil-validation-tupi9-{i}", call)
            self.assertIn("STENCIL_SET=validation,", call)

    def test_the_set_falls_back_to_the_file_name_without_metadata(self):
        base = os.path.join(self.tmp.name, "d")
        os.makedirs(base)
        self.assertEqual(S.design_set(self.tmp.name, "d/precision_factorial_smoke.csv"), "smoke")
        self.assertEqual(S.design_set(self.tmp.name, "d/precision_factorial.csv"), "full")
        S.write_json(os.path.join(base, "precision_factorial.meta.json"), {"schema": "sem conjunto"})
        self.assertEqual(S.design_set(self.tmp.name, "d/precision_factorial.csv"), "full")

    def test_a_chain_with_replicates_is_submitted_with_the_warning(self):
        self.plan("--replicates", "2..2")
        p = self.submit()
        self.assertIn("AVISO: --replicates divide os blocos do desenho entre nós", p.stderr)
        self.assertIn("Réplicas desta cadeia: 2..2", p.stderr)

    def test_assumed_limits_are_kept_for_a_cluster_that_does_not_answer(self):
        self.plan()
        self.no_qos()
        p = self.submit("--assume-limits", "04:00:00,10,25")
        self.assertIn("QoS short (--assume-limits): prioridade ?, até 04:00:00 por job", p.stdout)
        self.assertEqual(self.chain_ledger()["assumed_limits"]["max_wall_s"], 14400)
        self.assertEqual(len(self.sbatch_calls()), 3)

    def test_continue_refills_the_queue_after_the_jobs_of_the_chain(self):
        self.plan()
        self.submit()
        path = os.path.join(self.chain_folder(), "shards.json")
        S.write_json(self.state, {**self.slurm(), "jobs": {"1002": "RUNNING", "1003": "PENDING"}})   # o 1001 terminou
        before = S.sha256(path)
        with mock.patch.dict(os.environ, {"SLURM_JOB_ID": "1002"}):
            dry = cli(["submit", "--continue", "--ledger", path, "--dry-run"])
            self.assertEqual(S.sha256(path), before)
            p = cli(["submit", "--continue", "--ledger", path])
        self.assertIn("[dry-run] sbatch", dry.stdout)
        self.assertEqual(p.stdout.strip(), "job 4 da cadeia: 1004, depois do 1003")
        self.assertIn("--dependency=afterany:1003", self.sbatch_calls()[-1])
        self.assertIn("--continue exige --ledger", str(cli(["submit", "--continue"]).code))
        self.assertIn("livro inexistente", str(cli(["submit", "--continue", "--ledger", path + ".outro"]).code))


ASSOC_MGR = """Current Association Manager state

QOS Records

QOS=short(28)
    UsageRaw=13775338.618574
    GrpJobs=N(0) GrpJobsAccrue=N(0) GrpSubmitJobs=N(1) GrpWall=N(10313.65)
    MaxWallPJ=240
    MaxTRESPJ=
    PreemptMode=OFF
    Priority=10000
    Account Limits
      gppd
        MaxJobsPA=N(0) MaxJobsAccruePA=N(0) MaxSubmitJobsPA=N(1)
    User Limits
      phcrigon(1158)
        MaxJobsPU=10(0) MaxJobsAccruePU=N(0) MaxSubmitJobsPU=25(0)
"""


class ClusterLimits(unittest.TestCase):
    def test_limits_as_scontrol_prints_them_on_a_pcad_node(self):  # saída da tupi1 em 10/11/2026
        self.assertEqual(S.parse_assoc_mgr(ASSOC_MGR, "short"), {
            "priority": "10000", "max_wall_s": 4 * 3600, "max_jobs": 10, "max_submit": 25, "source": "scontrol assoc_mgr"})
        self.assertEqual(S.parse_assoc_mgr(ASSOC_MGR, "medium"), {})
        unlimited = ASSOC_MGR.replace("MaxJobsPU=10(0)", "MaxJobsPU=N(0)").replace("MaxWallPJ=240", "MaxWallPJ=")
        self.assertEqual((S.parse_assoc_mgr(unlimited, "short")["max_jobs"], S.parse_assoc_mgr(unlimited, "short")["max_wall_s"]),
                         (None, None))

    def test_durations(self):
        self.assertEqual([S.seconds(t) for t in ("04:00:00", "1-00:00:00", "30:00", "90")], [14400, 86400, 1800, 5400])
        self.assertEqual(S.clock(14400), "04:00:00")

    def test_missing_slurm_tools_do_not_crash_the_queries(self):
        with mock.patch.dict(os.environ, {"PATH": tempfile.gettempdir()}):
            self.assertEqual(S.qos_limits("short"), {})
            self.assertEqual(S.queued(job_ids=["1"]), {})

    def test_a_required_command_that_fails_or_is_missing_stops_with_its_message(self):
        with self.assertRaises(SystemExit) as end:
            S.run([sys.executable, "-c", "import sys; sys.exit('recusado')"])
        self.assertTrue(str(end.exception.code).endswith(": recusado"), end.exception.code)
        missing = ["comando-que-nao-existe-em-lugar-algum"]
        with self.assertRaises(SystemExit) as end:
            S.run(missing)
        self.assertIn("comando não encontrado", str(end.exception.code))
        self.assertEqual(S.run(missing, check=False).returncode, 127)


HOLD = """import fcntl, sys, time
f = open(sys.argv[1], "w")
fcntl.lockf(f, fcntl.LOCK_EX)
print("held", flush=True)
time.sleep(float(sys.argv[2]))
"""


class LedgerLock(unittest.TestCase):
    """O livro fica no /home (NFS): só travas POSIX (lockf) excluem um processo do frontend e um job de um nó."""

    def test_the_ledger_takes_a_posix_lock(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(S.fcntl, "lockf") as lockf, \
                mock.patch.object(S.fcntl, "flock") as flock:
            with S.Ledger(os.path.join(tmp, "shards.json")):
                pass
        self.assertEqual(lockf.call_args[0][1], S.fcntl.LOCK_EX)
        flock.assert_not_called()

    def test_a_second_process_waits_for_the_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "shards.json")
            with subprocess.Popen([sys.executable, "-c", HOLD, path + ".lock", "1.0"], stdout=subprocess.PIPE,
                                  text=True) as holder:
                self.assertEqual(holder.stdout.readline().strip(), "held")
                start = time.monotonic()
                with S.Ledger(path):
                    waited = time.monotonic() - start
                holder.wait(timeout=10)
        self.assertGreater(waited, 0.5)

    def test_a_filesystem_without_locks_still_opens_the_ledger(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(S.fcntl, "lockf", side_effect=OSError(errno.ENOLCK, "No locks available")):
            path = os.path.join(tmp, "shards.json")
            S.write_json(path, {"jobs": []})
            with S.Ledger(path) as book:
                self.assertEqual(book.data, {"jobs": []})

    def test_a_read_only_ledger_creates_nothing_and_refuses_to_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "chain", "shards.json")
            with S.Ledger(path, read_only=True) as book:
                self.assertIsNone(book.data)
                with self.assertRaises(RuntimeError):
                    book.save()
            self.assertFalse(os.path.exists(os.path.dirname(path)))


class CostsLayout(unittest.TestCase):
    def test_costs_read_the_campaigns_of_the_results_raw_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = os.path.join(tmp, "results", "raw")
            camp = os.path.join(raw, "abc1234-factorial-smoke-n-20261111T000000Z")
            os.rename(campaign(raw, timed=("1", "2")), camp)
            S.write_json(os.path.join(camp, "campaign.json"), {"design_file": "experiments/design/precision_factorial.csv"})
            probe = os.path.join(raw, "abc1234-session-n-20261111T000000Z")   # registro de outra ferramenta: fica de fora
            os.makedirs(probe)
            S.write_json(os.path.join(probe, "campaign.json"), {"kind": "probe"})
            out = os.path.join(tmp, "custos.csv")
            with contextlib.redirect_stdout(io.StringIO()):
                S.main(["costs", raw, "--output", out])
            self.assertEqual([(r["precision"], r["workload_id"], r["seconds"]) for r in S.read_csv(out)],
                             [("fp32", "w1", "50.000"), ("fp32", "w2", "50.000")])

    def test_a_campaign_is_used_as_is_and_a_copy_area_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = campaign(tmp)
            S.write_json(os.path.join(camp, "campaign.json"), {"design_file": "experiments/design/precision_factorial.csv"})
            self.assertEqual(S.campaign_dirs(camp), [camp])
            copy_area = os.path.join(tmp, "home", "tupi9")
            os.makedirs(copy_area)
            open(os.path.join(copy_area, "raw.tar"), "w").close()
            with self.assertRaises(SystemExit) as end:
                S.campaign_dirs(copy_area)
            self.assertIn("área de cópia: use a campanha no disco do nó", str(end.exception.code))


def tree(root):
    out = {}
    for d, _, files in os.walk(root):
        for name in files:
            path = os.path.join(d, name)
            out[os.path.relpath(path, root)] = S.sha256(path)
    return out


class IncrementalCopy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raw = os.path.join(self.tmp.name, "work", "data", "raw")
        self.dst = os.path.join(self.tmp.name, "home", "parts")
        self.put("camp/runs.csv", "a\n1\n")
        self.put("camp/runs/0001/result.json", "{}")
        self.put("camp/runs/0001/final_state.bin", "x" * 100)        # estado binário: nunca vai
        self.put("camp/validation/w/fields/states/f1.bin", "campo")   # amostra de campo: vai

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, text):
        path = os.path.join(self.raw, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def part(self, env=None):
        mark = os.path.join(self.tmp.name, "home", "COPIA_FINAL.txt")
        return subprocess.run(["bash", COPY, "part", self.raw, self.dst, mark, "teste"], capture_output=True, text=True,
                              env={**os.environ, **(env or {})})

    def members(self, name):
        p = subprocess.run(["tar", "-tf", os.path.join(self.dst, name)], capture_output=True, text=True)
        return sorted(p.stdout.split())

    def test_parts_carry_only_what_changed_and_rebuild_the_copy(self):
        p = self.part()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.members("part-0001.tar"), ["./LEFT_ON_NODE.sha256", "./camp/runs.csv", "./camp/runs/0001/result.json",
                                                         "./camp/validation/w/fields/states/f1.bin"])
        time.sleep(1.1)  # as datas dos arquivos têm de passar do carimbo da parte anterior
        self.put("camp/runs.csv", "a\n1\n2\n")
        self.put("camp/runs/0002/result.json", "{}")
        self.assertEqual(self.part().returncode, 0)
        self.assertEqual(self.members("part-0002.tar"), ["./camp/runs.csv", "./camp/runs/0002/result.json"])
        time.sleep(1.1)
        p = self.part()
        self.assertEqual(p.returncode, 0)
        self.assertIn("nada novo", p.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.dst, "part-0003.tar")))
        restored = os.path.join(self.tmp.name, "restored")
        S.restore(os.path.join(self.tmp.name, "home"), restored)
        expected = {k: v for k, v in tree(self.raw).items() if not k.endswith("final_state.bin")}
        self.assertEqual(tree(restored), expected)

    def test_restore_command_rebuilds_the_node_copy(self):
        self.assertEqual(self.part().returncode, 0)
        dest = os.path.join(self.tmp.name, "node", "data", "raw")
        p = subprocess.run([sys.executable, os.path.join(ROOT, "experiments", "runner", "slurm", "shards.py"), "restore",
                            os.path.join(self.tmp.name, "home"), dest], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sorted(tree(dest)), ["LEFT_ON_NODE.sha256", "camp/runs.csv", "camp/runs/0001/result.json",
                                              "camp/validation/w/fields/states/f1.bin"])
        with open(os.path.join(self.dst, "part-0001.tar"), "ab") as f:
            f.write(b"x")  # uma parte alterada depois da cópia não é aplicada
        p = subprocess.run([sys.executable, os.path.join(ROOT, "experiments", "runner", "slurm", "shards.py"), "restore",
                            os.path.join(self.tmp.name, "home"), dest + "2"], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("não confere", p.stderr)

    def test_a_part_that_fails_goes_whole_in_the_next_one(self):
        os.makedirs(self.dst)
        os.chmod(self.dst, 0o500)  # destino sem escrita: a cópia falha
        try:
            self.assertNotEqual(self.part().returncode, 0)
        finally:
            os.chmod(self.dst, 0o700)
        self.assertEqual(self.part().returncode, 0)
        self.assertIn("./camp/runs.csv", self.members("part-0001.tar"))

    def test_large_field_states_stay_on_the_node_and_are_listed_once(self):
        self.put("camp/validation/w/fields/big.bin", "g" * (2 << 20))
        env = {"STENCIL_COPY_MAX_FIELD_MIB": "1"}
        self.assertEqual(self.part(env).returncode, 0)
        self.assertNotIn("./camp/validation/w/fields/big.bin", self.members("part-0001.tar"))
        time.sleep(1.1)
        self.put("camp/validation/w/fields/big2.bin", "h" * (2 << 20))
        self.assertEqual(self.part(env).returncode, 0)
        with open(os.path.join(self.dst, "LEFT_ON_NODE.sha256")) as f:
            listed = [line.split()[1] for line in f]
        self.assertEqual(listed, ["./camp/validation/w/fields/big.bin", "./camp/validation/w/fields/big2.bin"])

    def test_copy_time_is_estimated_from_what_would_go(self):
        self.put("camp/validation/w/fields/states/f2.bin", "c" * (3 << 20))
        whole = subprocess.run(["bash", COPY, "estimate", self.raw], capture_output=True, text=True,
                               env={**os.environ, "STENCIL_COPY_RATE_MIB_S": "1"})
        self.assertEqual(whole.stdout.strip(), str(3 * 5 // 4 + 120))  # 3 MiB a 1 MiB/s, com 25% de folga e 120 s
        self.assertEqual(self.part().returncode, 0)
        after = subprocess.run(["bash", COPY, "estimate", self.raw, "part"], capture_output=True, text=True,
                               env={**os.environ, "STENCIL_COPY_RATE_MIB_S": "1"})
        self.assertEqual(after.stdout.strip(), "120")  # nada novo desde a parte


class Consolidate(unittest.TestCase):
    def test_two_nodes_are_restored_checked_and_merged(self):
        with tempfile.TemporaryDirectory() as tmp:
            backups = []
            for node, timed in (("n1", tuple(str(i) for i in range(1, 7))), ("n2", ("1", "2", "3"))):
                raw = os.path.join(tmp, node, "work", "data", "raw")
                camp = campaign(raw, timed=timed, validated=timed)
                S.write_json(os.path.join(camp, "campaign.json"), {
                    "design_file": "experiments/design/precision_factorial.csv", "design_sha256": "d", "hostname": node,
                    "git": {"commit": "c"}, "sessions": [{"start_utc": "s", "end_utc": "e"}]})
                with open(os.path.join(camp, "MANIFEST.sha256"), "w") as f:
                    for rel, digest in sorted(tree(camp).items()):
                        if rel != "MANIFEST.sha256":
                            f.write(f"{digest}  {rel}\n")
                backup = os.path.join(tmp, "home", node)
                p = subprocess.run(["bash", COPY, "part", raw, os.path.join(backup, "parts"), os.path.join(backup, "m"), "t"],
                                   capture_output=True, text=True)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                backups.append(backup)
            into = os.path.join(tmp, "merged")
            with self.assertRaises(SystemExit) as end:
                S.main(["consolidate", *backups, "--into", into])
            self.assertEqual(end.exception.code, 0)
            report = S.load_json(os.path.join(into, "consolidation.json"))
            self.assertEqual(report["problems"], [])
            info = report["nodes"]["n1"]["campaigns"]["factorial_full_n_abc"]
            self.assertEqual((info["rows_valid"], info["complete_blocks"], info["manifest"]["mismatched"]), (6, ["1"], []))
            self.assertEqual(report["nodes"]["n2"]["campaigns"]["factorial_full_n_abc"]["partial_blocks"], {"1": "3/6"})
            merged = S.read_csv(os.path.join(into, "runs_all.csv"))
            self.assertEqual(sorted({r["node"] for r in merged}), ["n1", "n2"])
            self.assertEqual(len(merged), 9)
            # Um arquivo alterado depois da cópia aparece na conferência do manifesto, e nada é sobrescrito sem pedir.
            with self.assertRaises(SystemExit) as end:
                S.main(["consolidate", *backups, "--into", into])
            self.assertNotEqual(end.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
