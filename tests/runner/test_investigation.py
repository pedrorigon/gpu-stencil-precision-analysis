#!/usr/bin/env python3
"""Investigação dirigida (DEC-041; docs/09, seção 9), sem GPU: o desenho a partir da lista da análise e o executor.

  python3 -m pytest tests/runner -q
"""
import contextlib
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "applications", "shared", "stencil"))
sys.path.insert(0, os.path.join(ROOT, "research-logbook", "artifacts", "designs"))
import common as C  # noqa: E402
import investigation_design as D  # noqa: E402
import run_investigation as I  # noqa: E402

LIST = [{"papel": "investigar", "node": "tupi5", "application": "hotspot3d", "precision": "fp16dsr",
         "workload_id": "hs3d-1024x1024x32-s5000", "gatilhos": "atipico", "detalhe": "x"},
        {"papel": "controle", "node": "tupi5", "application": "fletcher", "precision": "fp32",
         "workload_id": "fl-tti-c120-a16-t0.5", "gatilhos": "", "detalhe": "controle sorteado"},
        {"papel": "investigar", "node": "grace1", "application": "fletcher", "precision": "tc16",
         "workload_id": "fl-tti-c120-a16-t0.5", "gatilhos": "cv_alto", "detalhe": "y"}]


def write_list(tmp):
    path = os.path.join(tmp, "lista_investigacao.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(LIST[0]))
        w.writeheader()
        w.writerows(LIST)
    return path


def dry_run_inputs(tmp):
    """Desenho de investigação de 4 linhas (profile 2, evolution 2) e uma pasta de build vazia."""
    design = os.path.join(tmp, "investigation_t.csv")
    D.main(["--list", write_list(tmp), "--node", "tupi5", "--modes", "profile,evolution", "--output", design])
    build = os.path.join(tmp, "build")
    os.makedirs(build)
    return design, build


class Design(unittest.TestCase):
    def test_rows_per_mode_for_one_node_with_the_replicate_one_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "investigation_t.csv")
            D.main(["--list", write_list(tmp), "--node", "tupi5", "--modes", "profile,fields,temporal_limits",
                    "--output", out])
            rows = C.read_csv(out)
            self.assertEqual(sorted(r["run_order"] for r in rows), [str(i) for i in range(1, len(rows) + 1)])
            self.assertEqual(len(rows), 2 * 2 + 2)  # 2 combinações x 2 modos + 1 limite temporal por carga
            self.assertEqual({r["node"] for r in rows}, {"tupi5"})
            limits = [r for r in rows if r["mode"] == "temporal_limits"]
            self.assertEqual(sorted(r["workload_id"] for r in limits), ["fl-tti-c120-a16-t0.5", "hs3d-1024x1024x32-s5000"])
            self.assertTrue(all(r["precision"] == "fp64" for r in limits))
            design = C.read_csv(os.path.join(ROOT, "research-logbook", "artifacts", "designs", "precision_factorial.csv"))
            seed = next(r["rounding_seed"] for r in design if r["replicate"] == "1" and r["precision"] == "fp16dsr"
                        and r["workload_id"] == "hs3d-1024x1024x32-s5000")
            self.assertEqual({r["rounding_seed"] for r in rows if r["precision"] == "fp16dsr"}, {seed})
            meta = json.load(open(os.path.splitext(out)[0] + ".meta.json"))
            self.assertEqual((meta["schema"], meta["experiment"], meta["n_runs"]), ("stencil_investigation/1", "investigation", 6))
            self.assertEqual(meta["source_list_sha256"], C.sha256(os.path.join(tmp, "lista_investigacao.csv")))
            self.assertTrue(C.design_runner(out).endswith("run_investigation.py"))

    def test_invalid_modes_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                D.main(["--list", write_list(tmp), "--modes", "timing", "--output", os.path.join(tmp, "x.csv")])


class Runner(unittest.TestCase):
    def test_dry_run_lists_every_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            design, build = dry_run_inputs(tmp)
            p = subprocess.run([sys.executable, os.path.join(ROOT, "applications", "shared", "stencil", "run_investigation.py"),
                                "--design", design, "--build-dir", build, "--dry-run"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("4 linhas de investigação: profile 2, fields 0, evolution 2, temporal_limits 0", p.stdout)

    def test_dry_run_never_resolves_the_measured_cpus(self):
        # DIFF-50: o --dry-run só lista as linhas; sem descobrir as CPUs de medição, roda também no macOS.
        printed = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            design, build = dry_run_inputs(tmp)
            with mock.patch.object(C, "resolve_cpus", side_effect=AssertionError("CPUs descobertas no dry-run")), \
                    contextlib.redirect_stdout(printed):
                self.assertEqual(I.main(["--design", design, "--build-dir", build, "--dry-run"]), 0)
        self.assertIn("4 linhas de investigação", printed.getvalue())

    def test_measured_cpus_are_resolved_once_on_first_use(self):
        inv = object.__new__(I.Investigation)
        inv.plat, inv.device = {"cpu_affinity": "auto"}, "0"
        with mock.patch.object(C, "resolve_cpus", return_value=[13, 15]) as resolve:
            self.assertEqual((inv.cpus, inv.cpus), ([13, 15], [13, 15]))
        resolve.assert_called_once_with("auto", "0")

    def test_a_factorial_design_is_refused(self):
        args = types.SimpleNamespace(design=os.path.join(ROOT, "research-logbook", "artifacts", "designs", "precision_factorial_smoke.csv"),
                                     select=[], platform=None, workloads=None, build_dir="/b", campaign_id=None,
                                     output_root=None)
        with self.assertRaises(SystemExit):
            I.Investigation(args)


if __name__ == "__main__":
    unittest.main()
