#!/usr/bin/env python3
"""Defeitos do executor apontados na auditoria de 10/11 e corrigidos no desenho v2 (DEC-041), sem GPU nem binários.

  python3 -m pytest tests/runner -q

R1: falhas sem teto; R2: resultados legítimos contados como falha; R3: recibo "ok" sem comparação; R4: referências
refeitas em todo job; R5: escrita sem proteção contra queda; P5: recibos ordenados como texto; M5: critério do Fletcher.
"""
import contextlib
import csv
import io
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "applications", "shared", "stencil"))
import common as C  # noqa: E402
import rowstate as S  # noqa: E402
import run_campaign as R  # noqa: E402
import run_experiment as E  # noqa: E402
import unified_evidence as U  # noqa: E402


def row(order, replicate="1"):
    return {"run_order": str(order), "replicate": replicate, "application": "hotspot3d", "precision": "fp32",
            "workload_id": "w", "rounding_seed": "0", "cuda_graph": "0"}


def unified(tmp, rows, results):
    """Executor v2 sem __init__; cada tentativa devolve o próximo resultado da lista."""
    camp = E.UnifiedCampaign.__new__(E.UnifiedCampaign)
    camp.v2, camp.with_evidence = True, False
    camp.rows = camp.design = rows
    camp.plat = {"max_attempts": 3, "sleep_between_runs_s": 0, "max_consecutive_failures": 5}
    camp.dir = tmp
    camp.until = None
    camp.args = types.SimpleNamespace(until=None, retry_failed=True)
    camp.should_stop = lambda budget=0: False
    camp.budget = lambda row, validation=None: 0
    camp.block_evidence = {}
    camp.run_dir = lambda r, a: os.path.join(tmp, "runs", f"{r['run_order']}_a{a}")
    camp.appended = []
    camp.append_row = camp.appended.append
    feed = iter(results)
    camp.attempt = lambda r, a: dict(next(feed), run_order=r["run_order"], attempt=a)
    return camp


class TimedRowRetries(unittest.TestCase):
    def test_instrument_failure_is_retried_with_its_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = {"status": "ok", "valid": False, "invalid_reasons": "sm_clock"}
            good = {"status": "ok", "valid": True, "invalid_reasons": ""}
            camp = unified(tmp, [row(1)], [bad, good])
            self.assertFalse(camp.timed_row(row(1)))
            self.assertEqual([a["retry_reason"] for a in camp.appended], ["sm_clock", ""])

    def test_treatment_failure_waits_for_the_next_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = unified(tmp, [row(1)], [{"status": "timeout", "valid": False, "invalid_reasons": "status"}])
            self.assertTrue(camp.timed_row(row(1)))
            self.assertEqual(len(camp.appended), 1)

    def test_outcomes_and_final_failures_do_not_count(self):
        # R2: memória insuficiente sob a trava contava como falha e cinco seguidas encerravam a sessão.
        with tempfile.TemporaryDirectory() as tmp:
            results = [{"status": "resource_unavailable", "valid": False, "invalid_reasons": "status"}] * 6
            camp = unified(tmp, [row(i) for i in range(1, 7)], results)
            camp.pending = lambda: camp.rows
            executed, failures = camp.run_design()
            self.assertEqual((executed, failures), (6, 0))
            self.assertFalse(S.new_failure("censored", False))


class PendingRows(unittest.TestCase):
    def campaign(self, tmp, attempts):
        camp = E.UnifiedCampaign.__new__(E.UnifiedCampaign)
        camp.rows = [row(1)]
        camp.plat = {"max_attempts": 3}
        camp.args = types.SimpleNamespace(retry_failed=True)
        camp.runs_csv = os.path.join(tmp, "runs.csv")
        for a in attempts:
            C.append_csv_row(camp.runs_csv, dict(row(1), **a))
        return camp

    def test_failure_is_retried_once_then_final(self):
        # R1: tempo-limite voltava à fila em toda sessão.
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(len(self.campaign(tmp, [{"status": "timeout", "valid": "False"}]).pending()), 1)
        with tempfile.TemporaryDirectory() as tmp:
            camp = self.campaign(tmp, [{"status": "timeout", "valid": "False"}, {"status": "censored", "valid": "False"}])
            self.assertEqual(camp.pending(), [])


class ReferencesKept(unittest.TestCase):
    def test_keep_references_survives_the_base_finish(self):
        # R4: o fim da campanha base apagava as referências mesmo com --keep-references.
        with tempfile.TemporaryDirectory() as tmp:
            ref_dir = Path(tmp, "references", "w", "a1")
            ref_dir.mkdir(parents=True)
            (ref_dir / "final_state.bin").write_bytes(b"x" * 16)
            camp = R.Campaign.__new__(R.Campaign)
            camp.dir, camp.build, camp.session, camp.keep_max = tmp, tmp, 1, 0
            camp.plat = {}
            camp.refs = {"w": str(ref_dir / "final_state.bin")}
            camp.meta_path = os.path.join(tmp, "campaign.json")
            C.write_json(camp.meta_path, {"sessions": [{}]})
            camp.stop_reason = ""
            camp.pending = lambda: [row(1)]
            camp.controls = lambda: ({}, [])
            camp.record_controls = lambda *a: None
            camp.drop_reference_states = False
            with mock.patch.object(C, "collect_environment"):
                camp.finish(0, 0)
            self.assertTrue((ref_dir / "final_state.bin").exists())
            camp.drop_reference_states = True
            with mock.patch.object(C, "collect_environment"):
                camp.finish(0, 0)
            self.assertFalse((ref_dir / "final_state.bin").exists())


class SafeWrites(unittest.TestCase):
    def test_truncated_last_line_is_set_aside(self):
        # R5: uma queda no meio do acréscimo deixava a última linha pela metade.
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "runs.csv")
            C.append_csv_row(path, {"run_order": "1", "status": "ok"})
            with open(path, "a") as f:
                f.write("2,o")
            self.assertTrue(C.repair_csv_tail(path, log=lambda m: None))
            with open(path, newline="") as f:
                self.assertEqual(list(csv.DictReader(f)), [{"run_order": "1", "status": "ok"}])
            kept = [n for n in os.listdir(tmp) if n.startswith("runs.csv.truncated-")]
            self.assertEqual(len(kept), 1)
            self.assertFalse(C.repair_csv_tail(path, log=lambda m: None))


class ReproHPCControls(unittest.TestCase):
    def test_campaign_uses_the_worker_record_without_calling_control_scripts(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            record = directory / "controls.json"
            worker_status = {"controls": {"governor": {"requested": {"value": "performance"}, "status": "verified"}}}
            C.write_json(record, worker_status)
            campaign = R.Campaign.__new__(R.Campaign)
            campaign.dir, campaign.build, campaign.session, campaign.uuid = tmp, tmp, 1, "GPU-test"
            campaign.plat = {"controls": {"reprohpc_record": str(record)}}
            campaign.meta_path = str(directory / "campaign.json")
            C.write_json(campaign.meta_path, {"sessions": [{}]})
            with mock.patch.object(C, "collect_environment") as old_environment, mock.patch.object(C, "controls_status") as old_status:
                with mock.patch.object(R.os, "sched_getaffinity", create=True, return_value={3, 7}):
                    campaign.record_environment("start")
                campaign.record_controls("start", *campaign.controls())
                old_environment.assert_not_called()
                old_status.assert_not_called()
            self.assertEqual(C.load_json(directory / "environment/controls_start_1.json"), worker_status)
            self.assertEqual(C.load_json(directory / "environment/start_1/container.json")["affinity"], [3, 7])
            session = C.load_json(campaign.meta_path)["sessions"][0]
            self.assertIsNone(session["controls_start"]["ok"])
            self.assertEqual(session["controls_start"]["provider"], "reprohpc")


class Receipts(unittest.TestCase):
    def test_numeric_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n in (1, 2, 10):
                Path(tmp, f"a{n}").mkdir()
                Path(tmp, f"a{n}", "receipt.json").write_text("{}")
            self.assertEqual([p.parent.name for p in U.receipts(tmp)], ["a1", "a2", "a10"])

    def test_validation_without_comparison_is_not_final(self):
        # R3: referência indisponível deixava o recibo "ok" para sempre.
        with tempfile.TemporaryDirectory() as tmp:
            ev = U.Evidence.__new__(U.Evidence)
            ev.root = Path(tmp)
            ev.camp = types.SimpleNamespace(workloads={"w": {"application": "hotspot3d", "workload_id": "w"}},
                                            build=tmp, keep_max=0)
            ev.reference = lambda workload: {"status": "failed", "run_dir": ""}
            ev.sample_options = lambda workload: []

            def execute(workload, precision, directory, extra=()):
                Path(directory).mkdir(parents=True, exist_ok=True)
                (Path(directory) / "final_state.bin").write_bytes(b"x")
                return {"exit_code": 0}
            ev.execute = execute
            with mock.patch.object(C, "strategy_info", return_value={"stochastic": False}):
                receipt = ev.validate(row(1))
            self.assertEqual(receipt["status"], "compare_missing")
            self.assertNotIn("compare_missing", U.Evidence.VALIDATION_FINAL)


class Acceptance(unittest.TestCase):
    def test_fletcher_uses_the_running_plane_metric_of_the_physical_domain(self):
        # M5: o critério aplicado usava o máximo global, mais permissivo que o do comparador original. DEC-046: o do
        # comparador original, no domínio físico; o da malha inteira (borda zerada dá 1) só fica registrado.
        metrics = {"n_compared": 10, "max_abs_error_rel_reference_max": 0.05, "max_abs_error_rel_running_plane_max": 1.0,
                   "max_abs_error_rel_running_plane_max_interior": 0.2}
        self.assertFalse(S.acceptance("fletcher", metrics))
        self.assertTrue(S.acceptance("fletcher", dict(metrics, max_abs_error_rel_running_plane_max_interior=0.09)))
        without_interior = {k: v for k, v in metrics.items() if not k.endswith("_interior")}
        self.assertFalse(S.acceptance("fletcher", dict(without_interior, max_abs_error_rel_running_plane_max=0.01)))
        self.assertFalse(S.acceptance("hotspot3d", {"n_compared": 0, "max_abs_error": 0.0}))


class InteriorBorder(unittest.TestCase):
    """compare_states passa a borda do descritor do candidato ao stencil_compare (DEC-046)."""

    def compare(self, ref_desc, cand_desc):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name, desc in (("ref", ref_desc), ("cand", cand_desc)):
                Path(tmp, f"{name}.json").write_text(C.json.dumps(dict(desc, dtype="f64", nx=8, ny=8, nz=8)))
                paths.append(str(Path(tmp, f"{name}.bin")))
            out = Path(tmp, "out.json")
            out.write_text("{}")
            done = types.SimpleNamespace(returncode=0, stdout="", stderr="")
            with mock.patch.object(C.subprocess, "run", return_value=done) as run:
                result = C.compare_states(tmp, paths[0], paths[1], str(out))
            return result, (run.call_args[0][0] if run.called else None)

    def test_the_candidate_border_reaches_the_comparator(self):
        result, cmd = self.compare({"interior_border": 2}, {"interior_border": 2})
        self.assertNotIn("error", result)
        self.assertEqual(cmd[cmd.index("--interior-border") + 1], "2")

    def test_an_old_reference_without_border_takes_the_candidate_one(self):
        _, cmd = self.compare({}, {"interior_border": 3})
        self.assertEqual(cmd[cmd.index("--interior-border") + 1], "3")

    def test_without_border_the_comparator_gets_no_option(self):
        _, cmd = self.compare({}, {})
        self.assertNotIn("--interior-border", cmd)

    def test_different_borders_are_an_error(self):
        result, cmd = self.compare({"interior_border": 2}, {"interior_border": 3})
        self.assertIn("bordas diferentes", result["error"])
        self.assertIsNone(cmd)


def fake_build(build, design):
    """Executáveis vazios para os pares aplicação x estratégia do desenho: o dry-run só confere que existem."""
    for r in C.read_csv(design):
        exe = Path(C.executable(build, r["application"], r["precision"]))
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text("#!/bin/sh\n")
        exe.chmod(0o755)


class DryRunWithoutCpuAffinity(unittest.TestCase):
    """DIFF-50: o --dry-run não descobre as CPUs de medição e roda também onde não há os.sched_getaffinity (macOS); a
    execução real as descobre no primeiro uso, com os mesmos argumentos de antes."""

    def dry_run(self, runner, design):
        printed = io.StringIO()
        with tempfile.TemporaryDirectory() as build:
            fake_build(build, design)
            argv = [runner.__file__, "--design", design, "--build-dir", build, "--dry-run"]
            with mock.patch.object(C, "resolve_cpus", side_effect=AssertionError("CPUs descobertas no dry-run")), \
                    mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(printed):
                self.assertEqual(runner.main(), 0)
        return printed.getvalue().splitlines()

    def test_v2_runner_dry_run(self):
        lines = self.dry_run(E, os.path.join(ROOT, "research-logbook", "artifacts", "designs", "precision_factorial_smoke.csv"))
        self.assertTrue(lines[0].startswith("256 performance rows"), lines[0])
        self.assertEqual(len(lines), 1 + 256)

    def test_campaign_runner_dry_run(self):
        design = os.path.join(ROOT, "research-logbook", "artifacts", "designs", "hotspot3d_pilot_v2.csv")
        self.assertEqual(len(self.dry_run(R, design)), len(C.read_csv(design)))

    def test_measured_cpus_are_resolved_once_on_first_use(self):
        camp = E.UnifiedCampaign.__new__(E.UnifiedCampaign)
        camp.plat, camp.device = {"cpu_affinity": "auto"}, "0"
        with mock.patch.object(C, "resolve_cpus", return_value=[13, 15]) as resolve:
            self.assertEqual((camp.cpus, camp.cpus), ([13, 15], [13, 15]))
        resolve.assert_called_once_with("auto", "0")


if __name__ == "__main__":
    unittest.main()
