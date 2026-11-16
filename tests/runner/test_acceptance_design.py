#!/usr/bin/env python3
"""Desenho da conferência das regras da DEC-046 na GPU (conjunto acceptance), sem GPU.

  python3 -m pytest tests/runner/test_acceptance_design.py -q

Só o Fletcher, na carga da validação das estratégias: a referência FP64, as três estratégias do critério do domínio
físico (fp32, fp16nd, q32) e as duas emulações que o programa recusa com código 6 (emufp4, emufp6). Uma réplica, toda de
acurácia, com a semente do desenho completo, as regras de medição e de amostragem da validação e uma sentinela do
Fletcher; o conjunto conhecido pelo
factorial.sbatch e pela verificação prévia; o executor aceita o desenho; e o CSV versionado é o que o gerador produz.
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "experiments", "runner"))
import common as C  # noqa: E402
import preflight as P  # noqa: E402
import run_experiment as E  # noqa: E402

DESIGN_DIR = os.path.join(ROOT, "experiments", "design")
DESIGN = os.path.join(DESIGN_DIR, "precision_factorial_acceptance.csv")
META = os.path.join(DESIGN_DIR, "precision_factorial_acceptance.meta.json")
WORKLOAD = "fl-tti-c248-a16-t0.5"
STRATEGIES = ["emufp4", "emufp6", "fp16nd", "fp32", "fp64", "q32"]


class AcceptanceDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = C.read_csv(DESIGN)
        with open(META) as f:
            cls.meta = json.load(f)

    def test_one_fletcher_block_with_the_reference_and_the_five_strategies(self):
        self.assertEqual(sorted(r["precision"] for r in self.rows), STRATEGIES)
        for r in self.rows:
            self.assertEqual((r["application"], r["workload_id"], r["replicate"], r["cuda_graph"]),
                             ("fletcher", WORKLOAD, "1", "0"))
            self.assertIn(r["precision"], C.active_precisions("fletcher"))
        self.assertEqual([int(r["run_order"]) for r in self.rows], list(range(1, len(self.rows) + 1)))

    def test_every_row_is_an_accuracy_row_with_the_seed_of_the_full_design(self):
        full = {r["rounding_seed"] for r in C.read_csv(os.path.join(DESIGN_DIR, "precision_factorial.csv"))
                if r["replicate"] == "1"}
        self.assertEqual(len(full), 1)
        for r in self.rows:
            self.assertEqual((r["stochastic"], r["accuracy"]), ("FALSE", "1"), r)
            self.assertIn(r["rounding_seed"], full)

    def test_metadata_declare_the_set_and_keep_the_rules_of_the_validation(self):
        m = self.meta
        self.assertEqual((m["set"], m["experiment"], m["decision"], m["measurement_use"]),
                         ("acceptance", "factorial-acceptance", "DEC-046", "strategy_validation"))
        self.assertEqual((m["replicates"], m["n_runs"], m["n_accuracy_runs"], m["min_region_s"]), (1, 6, 6, 2))
        self.assertEqual(m["factors"], {"application": ["fletcher"],
                                        "strategy": {"fletcher": ["fp64", "fp32", "fp16nd", "q32", "emufp4", "emufp6"]},
                                        "workload": {"fletcher": WORKLOAD}})
        with open(os.path.join(DESIGN_DIR, "precision_factorial_validation.meta.json")) as f:
            validation = json.load(f)
        for key in ("schema", "accuracy_evolution", "field_samples", "phases", "constants", "registry_sha256"):
            self.assertEqual(m[key], validation[key], key)
        # A sentinela é do Fletcher, a aplicação do desenho, na mesma carga (DEC-046: a do HotSpot3D, herdada da
        # validação, não foi lançada na conferência na tupi4).
        self.assertEqual(m["sentinel"], {"workload_id": WORKLOAD, "precision": "fp32"})
        self.assertEqual(m["output_sha256"], C.sha256(DESIGN))
        self.assertEqual(m["registry_sha256"], C.sha256(os.path.join(ROOT, "experiments", "strategies.json")))

    def test_the_set_is_known_to_the_sbatch_and_the_preflight(self):
        self.assertEqual(os.path.join(ROOT, P.DESIGNS["acceptance"]), DESIGN)
        with open(os.path.join(ROOT, "experiments", "runner", "slurm", "factorial.sbatch")) as f:
            self.assertIn("  acceptance) DESIGN=experiments/design/precision_factorial_acceptance.csv ;;", f.read())

    def test_the_unified_runner_accepts_the_design(self):
        printed = io.StringIO()
        with tempfile.TemporaryDirectory() as build:
            for r in self.rows:  # executáveis vazios: o dry-run só confere que existem
                exe = Path(C.executable(build, r["application"], r["precision"]))
                exe.parent.mkdir(parents=True, exist_ok=True)
                exe.write_text("#!/bin/sh\n")
                exe.chmod(0o755)
            argv = [E.__file__, "--design", DESIGN, "--build-dir", build, "--dry-run"]
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(printed):
                self.assertEqual(E.main(), 0)
        lines = printed.getvalue().splitlines()
        self.assertTrue(lines[0].startswith("6 performance rows"), lines[0])
        self.assertEqual(len(lines), 1 + 6)

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript ausente")
    def test_the_generator_reproduces_the_versioned_design(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "acceptance.csv")
            p = subprocess.run(["Rscript", os.path.join(DESIGN_DIR, "precision_factorial.R"), "--set", "acceptance", out],
                               capture_output=True, text=True, timeout=300)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertEqual(C.sha256(out), C.sha256(DESIGN))
            with open(os.path.join(tmp, "acceptance.meta.json")) as f:
                fresh = json.load(f)
        for key in ("decision", "status", "factors", "n_runs", "sentinel"):
            self.assertEqual(fresh[key], self.meta[key], key)


if __name__ == "__main__":
    unittest.main()
