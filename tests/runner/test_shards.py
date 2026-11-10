#!/usr/bin/env python3
"""Coleta fragmentada (DEC-040): plano, cadeia de jobs, cópia incremental e consolidação, sem GPU nem Slurm.

  python3 -m pytest tests/runner -q        (ou: python3 tests/runner/test_shards.py)

O Slurm é trocado por programas de mentira no PATH (sbatch, squeue, sacctmgr, scancel), que registram o que receberam.
"""
import csv
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "experiments", "runner", "slurm"))
import shards as S  # noqa: E402

COPY = os.path.join(ROOT, "experiments", "runner", "slurm", "copy_raw.sh")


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


class Limits(unittest.TestCase):
    """O trecho de cada job: as etapas pendentes, na ordem da coleta, até a última que cabe no tempo útil."""

    def test_steps_follow_the_sequence_of_a_full_run(self):
        steps = [(k, r["run_order"]) for k, r in S.pending_steps(design(), NOTHING)]
        # Bloco 1: as 6 validações e as 6 medições; bloco 2: só o estocástico tem validação nova (outra semente).
        self.assertEqual(steps, [("evidence", str(i)) for i in range(1, 7)] + [("timed", str(i)) for i in range(1, 7)]
                         + [("evidence", "11"), ("evidence", "12")] + [("timed", str(i)) for i in range(7, 13)])

    def test_job_takes_whole_steps_while_they_fit(self):
        self.assertEqual(S.job_limit(design(), NOTHING, COST, 450, 0), ("evidence:2", 400.0, 2))
        self.assertEqual(S.job_limit(design(), NOTHING, COST, 1500, 0), ("timed:3", 1500.0, 9))  # 6 x 200 + 3 x 100
        # Uma etapa maior que o tempo útil entra sozinha: o executor confere de novo antes de começá-la.
        self.assertEqual(S.job_limit(design(), NOTHING, COST, 10, 0), ("evidence:1", 200.0, 1))

    def test_setup_comes_first_and_alone_if_nothing_else_fits(self):
        fresh = dict(NOTHING, setup_done=False)
        self.assertEqual(S.job_limit(design(), fresh, COST, 500, 300), ("evidence:1", 500.0, 1))
        self.assertEqual(S.job_limit(design(), fresh, COST, 450, 300), ("setup", 300.0, 0))

    def test_pending_rows_of_earlier_blocks_come_first_and_nothing_left_is_none(self):
        half = {"setup_done": True, "done": {"1", "2", "3"}, "validated": {S.evidence_key(r) for r in design()[:6]}}
        steps = [(k, r["run_order"]) for k, r in S.pending_steps(design(), half)]
        self.assertEqual(steps[:3], [("timed", "4"), ("timed", "5"), ("timed", "6")])
        every = {"setup_done": True, "done": {str(i) for i in range(1, 13)}, "validated": set()}
        self.assertIsNone(S.job_limit(design(), every, COST, 10 ** 6, 0))

    def test_measured_costs_replace_the_file(self):
        measured = {("hotspot3d", "fp32", "w1"): {"seconds": 1.0, "evidence_seconds": 2.0}}
        cost = S.step_cost_function(COSTS, measured, step_s=5)
        row = design()[0]
        self.assertEqual((cost(row, "timed"), cost(row, "evidence")), (6.0, 7.0))
        with self.assertRaises(SystemExit):
            S.step_cost_function({}, step_s=0)(row, "timed")
        self.assertEqual(S.step_cost_function({}, default_cost=30, step_s=0)(row, "timed"), 30)

    def test_simulation_estimates_the_chain(self):
        jobs = S.simulate(design(), COST, first_capacity=800, capacity=900, setup_s=300)
        # 1º: preparo (300) + 2 validações; 2º: 4 validações + 1 medição; 3º: 5 medições + 2 validações do bloco 2; 4º: o resto.
        self.assertEqual([j["until"] for j in jobs], ["evidence:2", "timed:1", "evidence:12", "timed:12"])
        self.assertEqual([j["estimated_s"] for j in jobs], [700, 900, 900, 600])
        self.assertEqual(sum(j["steps"] for j in jobs), len(S.pending_steps(design(), NOTHING)))
        # Preparo maior que um job: continua nos seguintes; depois, uma etapa por job (cada uma passa do tempo útil).
        jobs = S.simulate(design(), COST, first_capacity=100, capacity=100, setup_s=300)
        self.assertEqual([j["until"] for j in jobs[:4]], ["setup", "setup", "setup", "evidence:1"])
        self.assertEqual(len(jobs), 3 + len(S.pending_steps(design(), NOTHING)))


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
        self.assertEqual(S.job_limit(design(), prog, COST, 10 ** 6, 0)[0], "timed:12")
        self.assertEqual([k for k, _ in S.pending_steps(design(), prog)][:3], ["evidence"] * 3)

    def test_contaminated_run_is_not_done_and_complete_needs_every_row(self):
        every = tuple(str(i) for i in range(1, 13))
        prog = self.progress(validated=every, timed=every, contaminated=("12",))
        self.assertFalse(prog["complete"])
        self.assertEqual(S.job_limit(design(), prog, COST, 10 ** 6, 0)[0], "timed:12")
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
json.dump(data, open(state, "w"))
'''


class Chain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.state = os.path.join(t, "slurm.json")
        os.makedirs(os.path.join(t, "bin"))
        for name in ("sbatch", "squeue", "sacctmgr", "scancel", "sinfo"):
            path = os.path.join(t, "bin", name)
            with open(path, "w") as f:
                f.write(FAKE)
            os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        self.old = dict(os.environ)
        os.environ.update(PATH=os.path.join(t, "bin") + os.pathsep + os.environ["PATH"], FAKE_SLURM=self.state, USER="u")
        os.environ.pop("SLURM_JOB_ID", None)
        costs = os.path.join(t, "costs.csv")
        write_csv(costs, [{"application": k[0], "precision": k[1], "workload_id": k[2], "seconds": v["seconds"],
                           "evidence_seconds": v["evidence_seconds"]} for k, v in COSTS.items()])
        write_csv(os.path.join(t, "experiments", "design", "precision_factorial.csv"), design())
        self.ledger = {"schema": S.LEDGER_SCHEMA, "path": os.path.join(t, "backup", "shards.json"), "repo": t, "node": "tupi9",
                       "partition": "tupi", "qos": "short", "job_time": "04:00:00", "job_time_s": 14400, "set": "full",
                       "commit": "abc1234def", "depth": 3, "replicates": "", "costs": costs, "max_jobs": 6, "env": {},
                       "limits": {"startup_s": 100, "resume_startup_s": 50, "fill": 1.0, "setup_s": 300, "default_cost": None},
                       "plan": {"design": "experiments/design/precision_factorial.csv", "estimated_jobs": 2, "estimated_s": 4000},
                       "jobs": [], "progress": {}, "halted": ""}

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.old)
        self.tmp.cleanup()

    def slurm(self):
        return json.load(open(self.state))

    def sbatch_calls(self):
        return [c for c in self.slurm()["calls"] if c[0] == "sbatch"]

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

    def test_job_longer_than_the_qos_limit_or_a_full_queue_submits_nothing(self):
        json.dump({"next": 1000, "jobs": {}, "calls": [], "qos": "short|10000|02:00:00|10|25"}, open(self.state, "w"))
        self.assertIn("passa do limite", S.submit_more(self.ledger)[0])
        json.dump({"next": 1000, "jobs": {str(i): "PENDING" for i in range(24)}, "calls": [], "qos": "short|10000|04:00:00|10|25"},
                  open(self.state, "w"))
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

    def limit(self, left, **kw):
        camp = campaign(os.path.join(self.tmp.name, "node"), **kw)
        S.write_json(self.ledger["path"], self.ledger)
        tool = [sys.executable, os.path.join(ROOT, "experiments", "runner", "slurm", "shards.py"), "limit", "--ledger",
                self.ledger["path"], "--campaign", camp, "--left-s", str(left), "--margin-s", "100"]
        p = subprocess.run(tool, capture_output=True, text=True, env={**os.environ, "SLURM_JOB_ID": "1001"})
        self.ledger = S.load_json(self.ledger["path"])
        return p

    def test_limit_decides_the_stretch_from_the_time_left_and_records_it(self):
        os.makedirs(os.path.dirname(self.ledger["path"]))
        S.submit_more(self.ledger)                      # jobs 1001-1003
        p = self.limit(650, validated=("1",))         # 650 - 50 (retomada) - 100 de margem = 500 s úteis
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.strip(), "evidence:3")  # duas validações de 200 s (a da linha 1 já está feita)
        job = self.ledger["jobs"][0]
        self.assertEqual((job["until"], job["estimated_s"], job["steps"], job["capacity_s"]), ("evidence:3", 410, 2, 500))
        every = tuple(str(i) for i in range(1, 13))
        self.assertEqual(self.limit(650, validated=every, timed=every).returncode, 3)  # nada pendente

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


def tree(root):
    out = {}
    for d, _, files in os.walk(root):
        for name in files:
            path = os.path.join(d, name)
            out[os.path.relpath(path, root)] = hashlib.sha256(open(path, "rb").read()).hexdigest()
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
