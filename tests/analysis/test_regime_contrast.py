#!/usr/bin/env python3
"""Contraste entre regimes da análise secundária do X6 (DEC-081, DEC-091), antes de qualquer coleta da secundária.

  python3 -m pytest tests/analysis/test_regime_contrast.py -q

Verifica a combinação dos dois ajustes com razões conhecidas e recupera, a partir de dados sintéticos analisados pelo
pipeline completo, um efeito de regime injetado numa só estratégia.
"""
import csv
import hashlib
import json
import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RSCRIPT = shutil.which("Rscript")
SCRIPT = ROOT / "analysis/factorial/regime_contrast.R"
RUN = ROOT / "analysis/factorial/run.R"
SIMULATE = ROOT / "tests/analysis/fixtures/simulate_runs.R"
PLAN_X6 = ROOT / "experiments/precision-tradeoff/analysis-plan.json"
PLAN_FIXED = ROOT / "experiments/precision-tradeoff-fixed-lock/analysis-plan.json"
KEY = ("node", "application", "workload_id", "precision", "referencia")
FIELDS = [*KEY, "razao", "log_razao", "ep_log", "gl", "modelo", "classificacao"]


def rscript(*args, timeout=900):
    return subprocess.run([RSCRIPT, *map(str, args)], capture_output=True, text=True, timeout=timeout, cwd=ROOT)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def ratios(directory, rows):
    (directory / "tables").mkdir(parents=True)
    full = [{**dict(zip(KEY, key)), "razao": math.exp(log), "log_razao": log, "ep_log": ep, "gl": df,
             "modelo": "sessao_interacao", "classificacao": "indeterminada"} for key, log, ep, df in rows]
    write_csv(directory / "tables/t1_razoes_tempo.csv", full, FIELDS)
    return directory


def t_quantile(probability, df):
    return float(rscript("-e", f"cat(sprintf('%.12f', qt({probability}, {df})))").stdout)


@unittest.skipUnless(RSCRIPT, "Rscript ausente")
class RegimeContrast(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="contraste_")
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def contrast(self, budget, fixed, plan=PLAN_FIXED):
        out = self.base / "contraste"
        result = rscript(SCRIPT, "--budget", budget, "--fixed", fixed, "--plan", plan, "--output", out)
        return result, (read_csv(out / "contraste_regimes.csv") if result.returncode == 0 else None)

    def test_contrast_combines_two_independent_fits(self):
        fp16 = ("tupi2", "hotspot3d", "hs3d-512x512x8-s5000", "fp16", "fp64")
        fp32 = ("tupi2", "hotspot3d", "hs3d-512x512x8-s5000", "fp32", "fp64")
        only_budget = ("tupi2", "hotspot3d", "hs3d-512x512x8-s5000", "bf16", "fp64")
        only_fixed = ("grace2", "fletcher", "fl-tti-c184-a16-t0.5", "fp8e4m3s", "fp64")
        budget = ratios(self.base / "orcamento", [(fp16, -0.30, 0.004, 18), (fp32, -0.10, 0.003, 18),
                                                  (only_budget, -0.25, 0.004, 18)])
        fixed = ratios(self.base / "trava", [(fp16, -0.20, 0.003, 9), (fp32, -0.10, 0.003, 9),
                                             (only_fixed, -0.40, 0.005, 14)])
        result, rows = self.contrast(budget, fixed)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        by_key = {tuple(row[k] for k in KEY): row for row in rows}
        self.assertEqual(set(by_key), {fp16, fp32, only_budget, only_fixed})
        row = by_key[fp16]
        ep = math.hypot(0.004, 0.003)
        df = ep**4 / (0.004**4 / 18 + 0.003**4 / 9)
        self.assertAlmostEqual(float(row["log_contraste"]), -0.10, places=12)
        self.assertAlmostEqual(float(row["ep_log"]), ep, places=12)
        self.assertAlmostEqual(float(row["gl"]), df, places=9)
        self.assertAlmostEqual(float(row["razao_regimes"]), math.exp(-0.10), places=12)
        quantile = t_quantile(0.975, df)
        self.assertAlmostEqual(math.log(float(row["ic_sup"])) + 0.10, quantile * ep, places=9)
        self.assertAlmostEqual(-0.10 - math.log(float(row["ic_inf"])), quantile * ep, places=9)
        self.assertEqual(row["nivel_ic"], "0.95")
        self.assertAlmostEqual(float(by_key[fp32]["razao_regimes"]), 1.0, places=12)
        self.assertEqual(by_key[only_budget]["motivo"], "sem_razao_na_trava")
        self.assertEqual(by_key[only_fixed]["motivo"], "sem_razao_no_orcamento")
        self.assertEqual(by_key[only_budget]["log_contraste"], "")
        recorded = {item["papel"]: item for item in json.loads((self.base / "contraste/contraste_regimes.inputs.json").read_text())}
        self.assertEqual(recorded["orcamento"]["sha256"],
                         hashlib.sha256((budget / "tables/t1_razoes_tempo.csv").read_bytes()).hexdigest())
        self.assertEqual(recorded["plano"]["sha256"], hashlib.sha256(PLAN_FIXED.read_bytes()).hexdigest())

    def test_refuses_a_plan_without_the_secondary(self):
        budget = ratios(self.base / "orcamento", [(("tupi2", "hotspot3d", "w", "fp16", "fp64"), -0.3, 0.004, 18)])
        fixed = ratios(self.base / "trava", [(("tupi2", "hotspot3d", "w", "fp16", "fp64"), -0.2, 0.003, 9)])
        result, _ = self.contrast(budget, fixed, plan=PLAN_X6)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("secondary.regime = fixed_clock", result.stderr)

    def test_recovers_a_regime_effect_from_synthetic_runs(self):
        # The fixed lock slows HotSpot3D FP16 storage by 10% and leaves every other strategy alone, so the contrast of
        # that strategy is exactly -log(1.10) against every reference and zero elsewhere.
        budget_data, fixed_data = self.base / "dados-orcamento", self.base / "dados-trava"
        generated = rscript(SIMULATE, "--output", budget_data, "--seed", "7", "--blocks", "6")
        self.assertEqual(generated.returncode, 0, generated.stderr)
        shutil.copytree(budget_data, fixed_data)
        runs = read_csv(fixed_data / "runs_all.csv")
        slowed = 0
        for row in runs:
            if row["application"] == "hotspot3d" and row["precision"] == "fp16s" and row["kernel_time_per_sim_s"]:
                for column in ("kernel_time_per_sim_s", "kernel_time_per_sim_min_s", "kernel_time_per_sim_max_s"):
                    row[column] = repr(float(row[column]) * 1.10)
                slowed += 1
        self.assertGreater(slowed, 0)
        write_csv(fixed_data / "runs_all.csv", runs, list(runs[0]))
        analyses = self.base / "analises"
        for label, data in (("orcamento", budget_data), ("trava", fixed_data)):
            run = rscript(RUN, "--input", data, "--output", analyses, "--id", label, "--plan", PLAN_X6, "--no-figures")
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        result, rows = self.contrast(analyses / "orcamento", analyses / "trava")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        compared = [row for row in rows if row["motivo"] == ""]
        self.assertTrue(compared)
        for row in compared:
            changed = row["application"] == "hotspot3d" and (row["precision"] == "fp16s") != (row["referencia"] == "fp16s")
            expected = (-math.log(1.10) if row["precision"] == "fp16s" else math.log(1.10)) if changed else 0.0
            self.assertAlmostEqual(float(row["log_contraste"]), expected, places=6, msg=row)
            self.assertLess(float(row["ic_inf"]), float(row["razao_regimes"]))
            self.assertGreater(float(row["ic_sup"]), float(row["razao_regimes"]))
        self.assertTrue(any(row["precision"] == "fp16s" for row in compared))


if __name__ == "__main__":
    unittest.main()
