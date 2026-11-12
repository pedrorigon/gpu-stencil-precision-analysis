#!/usr/bin/env python3
"""Desenho da validação das estratégias (DEC-045), sem GPU.

  python3 -m pytest tests/runner/test_validation_design.py -q

Todas as estratégias ativas do catálogo, uma carga por aplicação, blocos completos em sequência; as mesmas sementes de
arredondamento do desenho completo; 25 amostras do campo por linha de acurácia; o conjunto conhecido pelo factorial.sbatch,
pela verificação prévia e pela cadeia de jobs; e o CSV versionado igual ao que o gerador produz.
"""
import collections
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "experiments", "runner"))
import common as C  # noqa: E402
import preflight as P  # noqa: E402
import unified_evidence as U  # noqa: E402

DESIGN_DIR = os.path.join(ROOT, "experiments", "design")
DESIGN = os.path.join(DESIGN_DIR, "precision_factorial_validation.csv")
META = os.path.join(DESIGN_DIR, "precision_factorial_validation.meta.json")
WORKLOADS = {"hotspot3d": "hs3d-512x512x8-s5000", "fletcher": "fl-tti-c248-a16-t0.5"}


def active_strategies():
    with open(os.path.join(ROOT, "experiments", "strategies.json")) as f:
        registry = json.load(f)["applications"]
    return {app: {s["id"]: s["stochastic"] for s in items if s["active"]} for app, items in registry.items()}


class ValidationDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = C.read_csv(DESIGN)
        with open(META) as f:
            cls.meta = json.load(f)

    def test_every_block_runs_every_active_strategy_once_in_one_workload_per_application(self):
        strategies = active_strategies()
        blocks = collections.defaultdict(list)
        for r in self.rows:
            self.assertEqual(r["workload_id"], WORKLOADS[r["application"]])
            blocks[int(r["replicate"])].append((r["application"], r["precision"]))
        expected = sorted((app, s) for app, ids in strategies.items() for s in ids)
        self.assertEqual(sorted(blocks), list(range(1, 11)))
        for block in blocks.values():
            self.assertEqual(sorted(block), expected)
        self.assertEqual([int(r["run_order"]) for r in self.rows], list(range(1, len(self.rows) + 1)))
        self.assertEqual([int(r["replicate"]) for r in self.rows], sorted(int(r["replicate"]) for r in self.rows))

    def test_accuracy_rows_are_the_first_block_and_every_stochastic_seed(self):
        strategies = active_strategies()
        for r in self.rows:
            stochastic = strategies[r["application"]][r["precision"]]
            self.assertEqual(r["stochastic"], "TRUE" if stochastic else "FALSE")
            self.assertEqual(r["accuracy"], "1" if r["replicate"] == "1" or stochastic else "0", r)
        self.assertEqual(self.meta["n_accuracy_runs"], sum(r["accuracy"] == "1" for r in self.rows))

    def test_rounding_seeds_are_those_of_the_full_design(self):
        full = {r["replicate"]: r["rounding_seed"] for r in C.read_csv(os.path.join(DESIGN_DIR, "precision_factorial.csv"))}
        for r in self.rows:
            self.assertEqual(r["rounding_seed"], full[r["replicate"]])

    def test_metadata_declare_the_set_the_videos_and_the_registry(self):
        m = self.meta
        self.assertEqual((m["set"], m["experiment"], m["decision"], m["measurement_use"]),
                         ("validation", "factorial-validation", "DEC-045", "strategy_validation"))
        self.assertEqual((m["replicates"], m["n_runs"], m["min_region_s"]), (10, len(self.rows), 2))
        self.assertEqual(m["field_samples"]["retain"], "first_replicate")
        self.assertEqual(m["sentinel"], {"workload_id": WORKLOADS["hotspot3d"], "precision": "fp32"})
        self.assertEqual(m["output_sha256"], C.sha256(DESIGN))
        self.assertEqual(m["registry_sha256"], C.sha256(os.path.join(ROOT, "experiments", "strategies.json")))
        self.assertEqual(m["phases"], ["references", "randomized_performance"])

    def test_accuracy_rows_sample_the_fields_25_times(self):
        catalog = C.load_workloads(C.workload_catalogs())
        camp = types.SimpleNamespace(v2=True, design_meta=self.meta, args=types.SimpleNamespace(evidence_grid=32))
        evidence = U.Evidence.__new__(U.Evidence)
        evidence.camp = camp
        for wid in WORKLOADS.values():
            every, _ = evidence.sample_spec(catalog[wid])
            self.assertEqual(C.workload_steps(catalog[wid]) // every, 25, wid)

    def test_the_set_is_known_to_the_sbatch_and_the_preflight(self):
        self.assertEqual(os.path.join(ROOT, P.DESIGNS["validation"]), DESIGN)
        with open(os.path.join(ROOT, "experiments", "runner", "slurm", "factorial.sbatch")) as f:
            self.assertIn("  validation) DESIGN=experiments/design/precision_factorial_validation.csv ;;", f.read())

    @unittest.skipUnless(shutil.which("Rscript"), "Rscript ausente")
    def test_the_generator_reproduces_the_versioned_design(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "validation.csv")
            p = subprocess.run(["Rscript", os.path.join(DESIGN_DIR, "precision_factorial.R"), "--set", "validation", out],
                               capture_output=True, text=True, timeout=300)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertEqual(C.sha256(out), C.sha256(DESIGN))


if __name__ == "__main__":
    unittest.main()
