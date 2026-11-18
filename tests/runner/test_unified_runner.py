#!/usr/bin/env python3
"""Ordem das fases do executor unificado (run_experiment.py; DEC-039), sem GPU nem binários.

  python3 -m pytest tests/runner -q        (ou: python3 tests/runner/test_unified_runner.py)

Em cada bloco de réplica, as validações e os perfis das linhas vêm antes das execuções cronometradas do bloco, e a
execução cronometrada usa a evidência já coletada, sem validar de novo logo antes da medição (decisão do usuário: nenhuma
medição vem logo depois da validação do próprio tratamento, nem na réplica 1 nem nas sementes SR).
"""
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "applications", "shared", "stencil"))
import run_campaign as R  # noqa: E402
import run_experiment as E  # noqa: E402


class FakeEvidence:
    def __init__(self, log):
        self.log = log

    def validate(self, row):
        self.log.append(("validate", row["run_order"]))
        return {"status": "ok", "run_dir": "v", "criterion_pass": True, "errors": {}}

    def profile(self, row, validation):
        self.log.append(("profile", row["run_order"]))
        return {"status": "ncu_unavailable", "run_dir": "p"}

    def validation_needs_run(self, row):
        return True

    def profile_needs_run(self, row, validation):
        return True


def campaign(rows, log, tmp):
    """Executor sem __init__ (nada de desenho, binários ou GPU), com as dependências trocadas por registros."""
    camp = E.UnifiedCampaign.__new__(E.UnifiedCampaign)
    camp.rows = rows
    camp.pending = lambda: list(rows)
    camp.should_stop = lambda budget=0: False
    camp.timeout = 1
    camp.until = None
    camp.costs = {}
    camp.args = types.SimpleNamespace(until=None)
    camp.design = rows
    camp.plat = {"max_attempts": 3, "sleep_between_runs_s": 0, "max_consecutive_failures": 5}
    camp.evidence = FakeEvidence(log)
    camp.block_evidence = {}
    camp.dir = tmp
    camp.run_dir = lambda row, attempt: os.path.join(tmp, "runs", f"{row['run_order']}_a{attempt}")
    camp.append_row = lambda result: None
    return camp


def timed_runs(camp, log, test):
    def attempt(row, number):
        test.assertIn(row["run_order"], camp.block_evidence, "medição antes da evidência do bloco")
        log.append(("timed", row["run_order"]))
        return {"status": "ok", "contaminated": False, "sm_clock_as_expected": True}
    return attempt


ROWS = [{"run_order": str(i), "replicate": "1" if i <= 2 else "2", "application": "hotspot3d", "precision": "fp32",
         "workload_id": "w"} for i in range(1, 5)]


class EvidenceBeforeTimedRuns(unittest.TestCase):
    def test_each_block_collects_its_evidence_before_its_timed_runs(self):
        log = []
        with tempfile.TemporaryDirectory() as tmp:
            camp = campaign(ROWS, log, tmp)
            camp.attempt = timed_runs(camp, log, self)
            self.assertEqual(camp.run_design(), (4, 0))
        self.assertEqual(log, [("validate", "1"), ("profile", "1"), ("validate", "2"), ("profile", "2"),
                               ("timed", "1"), ("timed", "2"),
                               ("validate", "3"), ("profile", "3"), ("validate", "4"), ("profile", "4"),
                               ("timed", "3"), ("timed", "4")])

    def test_timed_run_reuses_the_block_evidence(self):
        class Measured(Exception):
            pass

        def base_attempt(self, row, attempt):  # a medição do executor base: aqui, só um marcador
            raise Measured

        log = []
        row = {"run_order": "7", "replicate": "1", "application": "hotspot3d", "precision": "fp32"}
        with tempfile.TemporaryDirectory() as tmp:
            camp = campaign([row], log, tmp)
            camp.block_evidence = {"7": ({"status": "ok"}, {"status": "ncu_unavailable"})}
            with mock.patch.object(R.Campaign, "attempt", base_attempt), self.assertRaises(Measured):
                camp.attempt(row, 1)
        self.assertEqual(log, [], "a execução cronometrada não pode validar de novo logo antes de medir")

    def test_stop_during_the_evidence_pass_measures_nothing(self):
        log = []
        checks = []

        def stop(budget=0):  # parada pedida logo depois da primeira validação
            checks.append(budget)
            return len(checks) > 2

        with tempfile.TemporaryDirectory() as tmp:
            camp = campaign(ROWS, log, tmp)
            camp.should_stop = stop
            camp.attempt = timed_runs(camp, log, self)
            self.assertEqual(camp.run_design(), (0, 0))
        self.assertEqual(log, [("validate", "1")])
        self.assertIn("Job budget exhausted after validation", camp.stop_reason)


ROWS6 = [{"run_order": str(i), "replicate": "1" if i <= 3 else "2", "application": "hotspot3d", "precision": "fp32",
          "workload_id": "w"} for i in range(1, 7)]


class StepLimit(unittest.TestCase):
    """--until (DEC-040): a mesma sequência de etapas da execução completa, interrompida depois de uma delas."""

    def run_until(self, until, done=()):
        log = []
        with tempfile.TemporaryDirectory() as tmp:
            rows = [r for r in ROWS6 if r["run_order"] not in done]
            camp = campaign(rows, log, tmp)
            camp.design = ROWS6
            camp.until = E.parse_until(until, ROWS6)
            camp.args = types.SimpleNamespace(until=until)
            camp.attempt = timed_runs(camp, log, self)
            result = camp.run_design()
        return log, result, camp.stop_reason

    def test_parse(self):
        self.assertIsNone(E.parse_until(None, ROWS6))
        self.assertEqual(E.parse_until("setup", ROWS6), ("setup", 0))
        self.assertEqual(E.parse_until("evidence:2", ROWS6), ("evidence", 2))
        self.assertEqual(E.parse_until("timed:6", ROWS6), ("timed", 6))
        for bad in ("timed", "timed:0", "timed:7", "other:1", "evidence:x"):
            with self.assertRaises(SystemExit):
                E.parse_until(bad, ROWS6)

    def test_evidence_limit_stops_inside_the_pass_and_measures_nothing(self):
        log, result, reason = self.run_until("evidence:2")
        self.assertEqual(log, [("validate", "1"), ("profile", "1"), ("validate", "2"), ("profile", "2")])
        self.assertEqual(result, (0, 0))
        self.assertIn("Step limit", reason)

    def test_timed_limit_inside_a_block_keeps_the_whole_evidence_pass_first(self):
        log, result, _ = self.run_until("timed:2")
        self.assertEqual(log, [("validate", "1"), ("profile", "1"), ("validate", "2"), ("profile", "2"),
                               ("validate", "3"), ("profile", "3"), ("timed", "1"), ("timed", "2")])
        self.assertEqual(result, (2, 0))

    def test_pending_earlier_steps_run_first_in_the_same_order(self):
        # O fragmento anterior parou na linha 2: este, com limite na evidência do bloco 2, completa o bloco 1 antes.
        log, result, _ = self.run_until("evidence:6", done=("1", "2"))
        self.assertEqual(log, [("validate", "3"), ("profile", "3"), ("timed", "3"),
                               ("validate", "4"), ("profile", "4"), ("validate", "5"), ("profile", "5"),
                               ("validate", "6"), ("profile", "6")])
        self.assertEqual(result, (1, 0))

    def test_jobs_cut_at_any_step_reproduce_the_full_sequence(self):
        full, _, _ = self.run_until(None)
        pieces, done = [], set()
        for until in ("evidence:2", "evidence:3", "timed:1", "timed:3", "evidence:5", "timed:4", "timed:6"):
            log, _, _ = self.run_until(until, done=tuple(done))
            done |= {n for kind, n in log if kind == "timed"}
            pieces += log
        # Evidência já feita é reaproveitada pelo recibo (aqui, o registro repete a consulta): compare o que mede e a
        # primeira validação de cada linha.
        first = lambda entries: [e for i, e in enumerate(entries) if e not in entries[:i]]
        self.assertEqual(first(pieces), first(full))
        self.assertEqual([e for e in pieces if e[0] == "timed"], [e for e in full if e[0] == "timed"])


class JobBudget(unittest.TestCase):
    def test_known_duration_replaces_the_run_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = campaign(ROWS6, [], tmp)
            camp.timeout = 1800
            row = ROWS6[0]
            self.assertEqual(camp.budget(row), 1800)  # desconhecida: o tempo limite inteiro
            camp.costs = {("hotspot3d", "fp32", "w"): 20.0}
            self.assertEqual(camp.budget(row), 90.0)   # 1,5 x a duração + 60 s
            camp.costs = {("hotspot3d", "fp32", "w"): 5000.0}
            self.assertEqual(camp.budget(row), 1800)  # nunca mais que o tempo limite
            os.makedirs(os.path.join(tmp, "v"))
            with open(os.path.join(tmp, "v", "execution.json"), "w") as f:
                f.write('{"runner_wall_s": 100.0}')
            camp.costs = {}
            self.assertEqual(camp.budget(row, {"status": "ok", "run_dir": "v"}), 210.0)

    def test_costs_file_keeps_the_longest_known_duration(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "c.csv")
            with open(path, "w") as f:
                f.write("application,precision,workload_id,seconds,evidence_seconds\nhotspot3d,fp32,w,20,31\nfletcher,tc16,x,7,\n")
            self.assertEqual(E.load_costs(path), {("hotspot3d", "fp32", "w"): 31.0, ("fletcher", "tc16", "x"): 7.0})
            with open(path, "w") as f:
                f.write("application,precision,workload_id,seconds\nhotspot3d,fp32,w,abc\n")
            with self.assertRaises(SystemExit):
                E.load_costs(path)

    def test_stop_margin_comes_from_the_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = campaign(ROWS6, [], tmp)
            del camp.should_stop
            camp.args = types.SimpleNamespace(stop_file=None)
            camp.stop_margin = 600
            with mock.patch.dict(os.environ, {"STENCIL_JOB_END_EPOCH": str(E.time.time() + 1000)}):
                self.assertFalse(camp.should_stop(300))
                self.assertTrue(camp.should_stop(500))

    def test_a_repetition_needs_budget_too(self):
        log = []
        with tempfile.TemporaryDirectory() as tmp:
            camp = campaign(ROWS6[:1], log, tmp)
            calls = []
            camp.should_stop = lambda budget=0: calls.append(budget) or len(calls) > 4
            camp.attempt = lambda row, n: log.append(("timed", n)) or {"status": "ok", "contaminated": True,
                                                                       "sm_clock_as_expected": True}
            self.assertEqual(camp.run_design(), (0, 0))
        self.assertEqual(log[-1], ("timed", 1), "a segunda tentativa não cabia no job")
        self.assertIn("repeating a contaminated run", camp.stop_reason)


class SetupPhases(unittest.TestCase):
    def test_a_failing_phase_is_not_repeated_forever(self):
        import unified_evidence as U
        with tempfile.TemporaryDirectory() as tmp:
            ev = U.Evidence.__new__(U.Evidence)
            ev.root = U.Path(tmp)
            base = ev.root / "validation" / "full_temperature_evolution" / "hs3d-c120"
            self.assertTrue(ev.setup_step_pending(base, "x"))
            for n in (1, 2):
                (base / f"a{n}").mkdir(parents=True)
                (base / f"a{n}" / "receipt.json").write_text('{"status": "failed"}')
            self.assertFalse(ev.setup_step_pending(base, "x"), "duas falhas: não repete sozinha")
            ev.force_setup = True  # rerun_evidence.py, depois da correção
            self.assertTrue(ev.setup_step_pending(base, "x"))
            ev.force_setup = False
            self.assertEqual(ev.setup_failures(), ["full_temperature_evolution/hs3d-c120"])
            (base / "a3").mkdir()
            (base / "a3" / "receipt.json").write_text('{"status": "ok"}')  # refeita por rerun_evidence.py
            self.assertFalse(ev.setup_step_pending(base, "x"))
            self.assertEqual(ev.setup_failures(), [])


class ProfilerKernelFilter(unittest.TestCase):
    def test_every_time_step_kernel_is_profiled(self):
        import glob
        import re
        import kernel_profile as K
        sources = {"hotspot3d": glob.glob(os.path.join(ROOT, "src", "hotspot3d", "*.cu*")),
                   "fletcher": glob.glob(os.path.join(ROOT, "src", "fletcher", "kernels", "kernel_propagate*.hpp"))}
        for app, files in sources.items():
            names = set()
            for path in files:
                with open(path) as f:
                    names |= set(re.findall(
                        r"__global__\s+(?:inline\s+)?void\s+(?:__launch_bounds__\([^)]*\)\s+)?(\w+)\s*\(",
                        f.read()))
            self.assertTrue(names, app)
            for name in names:
                self.assertRegex(name, K.KERNEL[app], f"{app}: o kernel {name} não seria perfilado")
        for helper in ("kernel_insert_source", "kernel_extract_output", "initialize"):
            self.assertNotRegex(helper, K.KERNEL["fletcher"])


class SetupBudget(unittest.TestCase):
    def test_reference_phases_reserve_their_known_duration(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = campaign(ROWS6, [], tmp)
            camp.workloads = {"w": {"application": "hotspot3d"}}
            camp.timeout = 1800
            self.assertEqual(camp.reference_budget("w", 7), 1800)  # sem duração conhecida: o tempo limite
            camp.costs = {("hotspot3d", "fp64", "w"): 10.0}
            self.assertEqual(camp.reference_budget("w", 7), 1.5 * 7 * 10 + 60)

    def test_a_phase_with_nothing_pending_neither_reserves_time_nor_stops_the_session(self):
        import unified_evidence as U
        with tempfile.TemporaryDirectory() as tmp:
            ev = U.Evidence.__new__(U.Evidence)
            ev.root = U.Path(tmp)
            checks = []
            ev.camp = types.SimpleNamespace(rows=[{"workload_id": "w1"}, {"workload_id": "w2"}], timeout=1800,
                                            args=types.SimpleNamespace(stop_file=None),
                                            reference_budget=lambda wid, runs=1: 1800 if wid == "w2" else 0,
                                            should_stop=lambda budget=0: checks.append(budget) or True)
            for wid in ("w1", "w2"):
                base = ev.root / "validation" / "temporal_limits" / wid / "a1"
                base.mkdir(parents=True)
                (base / "receipt.json").write_text('{"status": "ok"}')
            ev.temporal_limits()
            self.assertEqual(checks, [], "fase já feita: nenhuma reserva, nenhum arquivo de parada")
            (ev.root / "validation" / "temporal_limits" / "w2" / "a1" / "receipt.json").write_text('{"status": "failed"}')
            ev.temporal_limits()  # pendente e sem tempo: para antes de começar a carga
            self.assertEqual(checks, [1800])
            self.assertFalse((ev.root / "validation" / "temporal_limits" / "w2" / "a2").exists())


class Selection(unittest.TestCase):
    def test_exact_value_and_integer_range(self):
        self.assertTrue(R.selected("3", "3"))
        self.assertFalse(R.selected("13", "3"))
        self.assertTrue(R.selected("7", "6..10"))
        self.assertFalse(R.selected("11", "6..10"))
        with self.assertRaises(SystemExit):
            R.selected("1", "a..b")


if __name__ == "__main__":
    unittest.main()
