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
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "experiments", "runner"))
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


def campaign(rows, log, tmp):
    """Executor sem __init__ (nada de desenho, binários ou GPU), com as dependências trocadas por registros."""
    camp = E.UnifiedCampaign.__new__(E.UnifiedCampaign)
    camp.rows = rows
    camp.pending = lambda: list(rows)
    camp.should_stop = lambda budget=0: False
    camp.timeout = 1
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


ROWS = [{"run_order": "1", "replicate": "1"}, {"run_order": "2", "replicate": "1"},
        {"run_order": "3", "replicate": "2"}, {"run_order": "4", "replicate": "2"}]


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


if __name__ == "__main__":
    unittest.main()
