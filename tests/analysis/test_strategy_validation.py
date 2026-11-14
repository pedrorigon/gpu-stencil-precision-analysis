#!/usr/bin/env python3
"""Análise da validação das estratégias (DEC-045) sobre uma consolidação sintética, sem GPU.

  python3 -m pytest tests/analysis/test_strategy_validation.py -q

A consolidação imita a de shards.py consolidate (runs_all.csv, evolution_all.csv e a campanha do nó, com referências,
result.json e amostras guardadas da réplica 1), com um caso para cada achado: tentativa refeita, estado não determinístico,
SR sem variação, simulação extra diferente, valores não finitos, critério reprovado, dois grupos de tempos, variação alta,
estratégia mais lenta que o FP64, contaminação, evolução incompleta e uma estratégia sem execução válida.
"""
import collections
import csv
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis"))
import strategy_validation as V  # noqa: E402

NODE, CAMPAIGN = "tupi9", "abc1234-factorial-validation-tupi9-20261112T000000Z"
WL = {"hotspot3d": "hs3d-512x512x8-s5000", "fletcher": "fl-tti-c248-a16-t0.5"}
GRID = {"hotspot3d": (6, 5, 4), "fletcher": (5, 5, 5)}
STEPS = [10, 20, 30]
REPLICATES = 6
# estratégia -> (tempo base, padrão dos tempos, determinística?)
HOTSPOT = {"fp64": 4.0, "fp32": 1.0, "fp16s": 0.8, "fp16dsr": 0.9, "fp8e4m3s": 0.7, "fp32dsr": 1.2}
FLETCHER = {"fp64": 4.0, "fp32": 1.0, "q16sr": 1.5, "emue4m3": 6.0, "bf16": 0.9}


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)


def write_samples(directory, app, dtype, field_value):
    """Pasta de amostras no layout do solver: xy, xz, yz e volume, em cada passo de STEPS."""
    nx, ny, nz = GRID[app]
    directory.mkdir(parents=True, exist_ok=True)
    size = nx * ny + nx * nz + ny * nz + nx * ny * nz
    for step in STEPS:
        values = np.linspace(0.5, 1.5, size) * step * field_value(step)
        values.astype(np.float64 if dtype == "f64" else np.float32).tofile(directory / f"step_{step:08d}.bin")
    (directory / "manifest.json").write_text(json.dumps({"dtype": dtype, "nx": nx, "ny": ny, "nz": nz, "dt": 0.001,
                                                         "steps": STEPS, "every": 10}))


def times(precision, replicate):
    """Tempos de kernel por simulação: dois grupos no fp16dsr, variação de 5% no emue4m3, estáveis nas demais."""
    base = {**HOTSPOT, **FLETCHER}[precision]
    if precision == "fp16dsr":
        return base * (1.0 if replicate <= 3 else 1.05) * (1 + 0.0002 * replicate)
    if precision == "emue4m3":
        return base * (1 + 0.05 * math.sin(replicate * 1.7))
    return base * (1 + 0.0001 * replicate)


class Fixture:
    def __init__(self, base):
        self.base = base
        self.campaign = base / NODE / CAMPAIGN
        self.runs, self.evolution = [], []
        self.order = 0

    def reference(self, app):
        ref = self.campaign / "references" / WL[app] / "a1"
        ref.mkdir(parents=True)
        (ref / "receipt.json").write_text(json.dumps({"status": "ok"}))
        for name in ("states", "states_q") if app == "fletcher" else ("states",):
            write_samples(ref / "fields" / name, app, "f64", lambda s: 1.0)
        failed = self.campaign / "references" / WL[app] / "a2"
        failed.mkdir()
        (failed / "receipt.json").write_text(json.dumps({"status": "failed"}))

    def run(self, app, precision, replicate, stochastic, **extra):
        self.order += 1
        run_dir = f"runs/{self.order:04d}_a1_{precision}_{WL[app]}"
        accuracy = replicate == 1 or stochastic
        row = {"node": NODE, "campaign": CAMPAIGN, "run_dir": run_dir, "run_order": str(self.order),
               "replicate": str(replicate), "application": app, "precision": precision, "workload_id": WL[app],
               "rounding_seed": str(1000 + replicate), "stochastic": str(stochastic).upper(),
               "accuracy": "1" if accuracy else "0", "status": "ok", "valid": "True", "invalid_reasons": "",
               "attempt": "1", "start_utc": f"2026-11-12T00:{self.order // 60:02d}:{self.order % 60:02d}Z",
               "contaminated": "False", "sm_clock_as_expected": "True",
               "kernel_time_per_sim_s": repr(times(precision, replicate)), "time_total_s": "2.0", "runner_wall_s": "5.0",
               "final_checksum": f"{precision}-{replicate}" if stochastic else f"{precision}",
               "acc_checksum_match": "True" if accuracy else "", "evolution_status": "ok" if accuracy else "",
               "acc_criterion_pass": "True" if accuracy else "", "acc_relative_l2_error": "1e-6" if accuracy else "",
               "acc_q_relative_l2_error": "2e-6" if accuracy and app == "fletcher" else "",
               "acc_max_abs_error": "1e-7" if accuracy else "", "acc_max_abs_error_rel_reference_max": "1e-6" if accuracy else "",
               "acc_max_abs_error_rel_running_plane_max": "1e-5" if accuracy else "", "output_nonfinite_count": "0",
               "acc_nonfinite_candidate": "0" if accuracy else ""}
        row.update(extra)
        self.runs.append(row)
        d = self.campaign / row["run_dir"]
        d.mkdir(parents=True)
        t = V.number(row["kernel_time_per_sim_s"])
        if t is not None:  # uma execução que falhou não tem tempos
            reps = [t * (1 + 0.001 * (i % 3)) for i in range(40)] if precision != "fp32dsr" else \
                [t * (1.0 if i % 2 else 1.08) for i in range(40)]
            (d / "result.json").write_text(json.dumps({"timing": {"kernel_region_repetitions_s": reps}}))
        if accuracy and row["valid"] == "True":
            for field in ("p", "q") if app == "fletcher" else ("temperature",):
                for step in STEPS:
                    self.evolution.append({"run_order": row["run_order"], "replicate": row["replicate"], "application": app,
                                           "precision": precision, "workload_id": WL[app],
                                           "rounding_seed": row["rounding_seed"], "field": field, "step": str(step),
                                           "time_s": str(step * 0.001), "relative_l2_error": str(1e-6 * step),
                                           "max_abs_error": "1e-7", "max_abs_error_rel_reference_max": "1e-6",
                                           "nonfinite_candidate": "0", "bitwise_equal": "False", "node": NODE,
                                           "campaign": CAMPAIGN, "run_dir": row["run_dir"]})
        return row, d

    def keep_samples(self, app, precision, d, broken=False):
        for name in ("states", "states_q") if app == "fletcher" else ("states",):
            write_samples(d / "fields" / name, app, "f32", lambda s: 1.0 + 1e-4 * s)
        if precision == "fp8e4m3s":  # um ponto não finito, que o vídeo mostra em magenta
            path = d / "fields" / "states" / "step_00000020.bin"
            values = np.fromfile(path, dtype=np.float32)
            values[0] = np.nan
            values.tofile(path)
        if broken:  # malha diferente da referência: o vídeo falha e vira achado
            manifest = json.loads((d / "fields" / "states" / "manifest.json").read_text())
            (d / "fields" / "states" / "manifest.json").write_text(json.dumps(dict(manifest, nx=manifest["nx"] + 1)))

    def build(self):
        info = V.registry()
        for app in ("hotspot3d", "fletcher"):
            self.reference(app)
        for app, strategies in (("hotspot3d", HOTSPOT), ("fletcher", FLETCHER)):
            for precision in strategies:
                stochastic = info[(app, precision)]["stochastic"]
                for replicate in range(1, REPLICATES + 1):
                    self.design_row(app, precision, replicate, stochastic)
        write_csv(self.base / "runs_all.csv", self.runs)
        write_csv(self.base / "evolution_all.csv", self.evolution)

    def design_row(self, app, precision, replicate, stochastic):
        extra = {}
        if precision == "fp8e4m3s":
            extra = {"final_checksum": f"x{replicate % 2}", "output_nonfinite_count": "3", "acc_criterion_pass":
                     "False" if replicate == 1 else ""}
        if precision == "q16sr":
            extra = {"final_checksum": "igual"}
        if precision == "fp32" and app == "fletcher" and replicate == 1:
            extra = {"acc_checksum_match": "False"}
        if precision == "fp32dsr" and replicate == 2:
            extra = {"evolution_status": "reference_missing", "contaminated": "True"}
        if precision == "bf16":
            extra = {"status": "failed", "valid": "", "invalid_reasons": "", "kernel_time_per_sim_s": ""}
        if precision == "fp16s" and replicate == 2:  # primeira tentativa inválida, refeita na mesma linha do desenho
            first, _ = self.run(app, precision, replicate, stochastic, valid="", invalid_reasons="no_samples",
                                start_utc="2026-11-11T23:59:59Z")
            self.order -= 1
            self.run(app, precision, replicate, stochastic, attempt="2", run_dir=first["run_dir"].replace("_a1_", "_a2_"))
            return
        row, d = self.run(app, precision, replicate, stochastic, **extra)
        if replicate == 1 and row["valid"] == "True":
            self.keep_samples(app, precision, d, broken=(app, precision) == ("hotspot3d", "fp32dsr"))


class Analysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="validacao_")
        cls.cons = Path(cls.tmp.name) / "consolidado"
        Fixture(cls.cons).build()
        cls.out = Path(cls.tmp.name) / "saida"
        assert V.main([str(cls.cons), "--output", str(cls.out), "--no-figures"]) == 0
        cls.summary = {(r["application"], r["precision"]): r for r in V.read_csv(cls.out / "estrategias.csv")}
        cls.found = {(r["precision"], r["tipo"]) for r in V.read_csv(cls.out / "achados.csv")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_each_design_row_keeps_one_attempt_the_first_valid_one(self):
        runs = V.read_csv(self.out / "execucoes.csv")
        self.assertEqual(len(runs), (len(HOTSPOT) + len(FLETCHER)) * REPLICATES)
        retried = [r for r in runs if r["precision"] == "fp16s" and r["replicate"] == "2"]
        self.assertEqual([(r["attempt"], r["valid"], r["attempts"]) for r in retried], [("2", "True", "2")])
        s = self.summary[("hotspot3d", "fp16s")]
        self.assertEqual((s["linhas"], s["validas"], s["tentativas"], s["motivos_invalidos"]),
                         (str(REPLICATES), str(REPLICATES), str(REPLICATES + 1), "no_samples: 1"))

    def test_repetitions_and_evolution_come_only_from_valid_runs(self):
        reps = V.read_csv(self.out / "repeticoes.csv")
        valid_runs = (len(HOTSPOT) + len(FLETCHER) - 1) * REPLICATES  # bf16 do Fletcher não tem execução válida
        self.assertEqual(len(reps), 40 * valid_runs)
        evolution = V.read_csv(self.out / "evolucao.csv")
        self.assertFalse([e for e in evolution if e["precision"] == "bf16"])
        self.assertEqual({e["field"] for e in evolution if e["application"] == "fletcher"}, {"p", "q"})

    def test_checksum_patterns_follow_determinism_and_seeds(self):
        self.assertEqual(self.summary[("hotspot3d", "fp32")]["checksum_esperado"], "True")
        self.assertEqual(self.summary[("hotspot3d", "fp16dsr")]["checksums_distintos"], str(REPLICATES))
        self.assertEqual(self.summary[("hotspot3d", "fp16dsr")]["checksum_esperado"], "True")
        self.assertIn(("fp8e4m3s", "estado final não determinístico"), self.found)
        self.assertIn(("q16sr", "SR sem o padrão esperado entre sementes"), self.found)

    def test_accuracy_failures_and_anomalies_become_findings(self):
        expected = {("fp32", "simulação extra difere da medida"), ("fp8e4m3s", "valores não finitos"),
                    ("fp8e4m3s", "acima do critério de aceitação"), ("fp32dsr", "evolução do erro incompleta"),
                    ("fp32dsr", "contaminação ou clock fora da trava"), ("bf16", "sem execução válida"),
                    ("fp16s", "tentativas inválidas")}
        self.assertTrue(expected <= self.found, expected - self.found)
        actions = [r["acao"] for r in V.read_csv(self.out / "achados.csv")]
        self.assertEqual(actions, sorted(actions, key=["corrigir", "inspecionar", "registrar"].index))

    def test_timing_flags_bimodality_dispersion_and_slowness(self):
        self.assertIn(("fp16dsr", "suspeita de bimodalidade entre execuções"), self.found)
        self.assertIn(("fp32dsr", "suspeita de bimodalidade nas repetições"), self.found)
        self.assertIn(("emue4m3", "variação alta do tempo"), self.found)
        self.assertIn(("emue4m3", "mais lenta que o FP64"), self.found)
        stable = self.summary[("hotspot3d", "fp32")]
        self.assertEqual((stable["bimodal_execucoes"], stable["bimodal_repeticoes"]), ("False", "False"))
        self.assertAlmostEqual(float(self.summary[("hotspot3d", "fp16s")]["razao_fp32"]), 0.8, places=3)
        self.assertAlmostEqual(float(self.summary[("fletcher", "emue4m3")]["razao_fp64"]), 1.5, delta=0.1)
        self.assertEqual(float(self.summary[("hotspot3d", "fp32")]["repeticoes_por_execucao"]), 40)

    def test_videos_show_fp64_strategy_and_difference_for_the_first_replicate(self):
        videos = sorted(p.relative_to(self.out / "videos").as_posix() for p in (self.out / "videos").rglob("*.gif"))
        expected = [f"{NODE}/fletcher/{p}-{f}.gif" for p in FLETCHER if p != "bf16" for f in ("p", "q")]
        expected += [f"{NODE}/hotspot3d/{p}-temperature.gif" for p in HOTSPOT if p != "fp32dsr"]
        self.assertEqual(videos, sorted(expected))
        gif = Image.open(self.out / "videos" / NODE / "hotspot3d" / "fp8e4m3s-temperature.gif")
        self.assertEqual((gif.n_frames, gif.size[1]), (len(STEPS), 350))
        self.assertGreater(gif.size[0], 1000)  # três painéis lado a lado
        self.assertIn(("fp32dsr", "vídeo não gerado"), self.found)
        failed = [r for r in V.read_csv(self.out / "achados.csv") if r["tipo"] == "vídeo não gerado"]
        self.assertEqual([(r["node"], r["application"]) for r in failed], [(NODE, "hotspot3d")])
        self.assertIn("malhas diferentes", failed[0]["evidencia"])

    def test_page_links_tables_and_videos(self):
        page = (self.out / "index.html").read_text()
        self.assertIn("Validação das estratégias (DEC-045)", page)
        self.assertIn(f'src="videos/{NODE}/hotspot3d/fp32-temperature.gif"', page)
        self.assertIn("sem execução válida", page)
        self.assertIn("Sem gráficos.", page)


class DeclaredOutcomes(unittest.TestCase):
    """DEC-046: uma política que o programa recusa (domain_unsupported, resource_unavailable) é resultado, não falha."""

    @staticmethod
    def summary(status, validas):
        return {"node": "n", "application": "fletcher", "precision": "emufp4", "linhas": 10, "validas": validas,
                "tentativas": 10, "resultados_declarados": 10 if status in V.DECLARED_OUTCOMES else 0,
                "situacoes": f"{status} 10", "motivos_invalidos": "", "checksum_esperado": None, "estocastica": False,
                "simulacao_extra_igual": None, "evolucao_ok": None, "nao_finitos_max": None, "criterio_avaliadas": 0,
                "criterio_aprovadas": 0, "bimodal_execucoes": False, "bimodal_repeticoes": False, "tempo_cv": None,
                "razao_fp64": None, "contaminadas": 0, "fora_da_trava": 0}

    def test_a_declared_outcome_is_recorded_not_corrected(self):
        found = {(f["tipo"], f["acao"]) for f in V.findings([self.summary("domain_unsupported", 0)])}
        self.assertEqual(found, {("resultado declarado pela estratégia", "registrar")})

    def test_failed_runs_still_ask_for_a_correction(self):
        found = {(f["tipo"], f["acao"]) for f in V.findings([self.summary("failed_final", 0)])}
        self.assertEqual(found, {("sem execução válida", "corrigir")})


class CriterionMetric(unittest.TestCase):
    def test_fletcher_prefers_the_physical_domain_and_falls_back_to_the_whole_grid(self):
        row = {"application": "fletcher", "acc_max_abs_error_rel_running_plane_max": "1.0",
               "acc_q_max_abs_error_rel_running_plane_max": "1.0",
               "acc_max_abs_error_rel_running_plane_max_interior": "0.02",
               "acc_q_max_abs_error_rel_running_plane_max_interior": "0.05"}
        self.assertEqual(V.accuracy_values(row)[2], 0.05)  # DEC-046: o pior de p e q, no domínio físico
        old = {k: v for k, v in row.items() if not k.endswith("_interior")}
        self.assertEqual(V.accuracy_values(old)[2], 1.0)  # dados anteriores: a malha inteira
        self.assertEqual(V.accuracy_values({"application": "hotspot3d", "acc_max_abs_error": "0.5"})[2], 0.5)


class Statistics(unittest.TestCase):
    def test_bimodality_coefficient_of_known_shapes(self):
        self.assertAlmostEqual(V.bimodality_coefficient([0] * 5 + [1] * 5), 0.5657, places=3)
        self.assertLess(V.bimodality_coefficient(list(range(1, 11))), 0.4)
        self.assertIsNone(V.bimodality_coefficient([1, 2, 3]))
        self.assertIsNone(V.bimodality_coefficient([2.0] * 6))

    def test_largest_gap_ignores_a_single_outlier_and_handles_ties(self):
        rel, separation = V.largest_gap([1.0] * 9 + [2.0])
        self.assertEqual((rel, separation), (0.0, 0.0))  # o 2,0 sozinho na ponta não forma grupo: nenhum salto interior
        rel, separation = V.largest_gap([1.0] * 5 + [1.1] * 5)
        self.assertAlmostEqual(rel, 0.1 / 1.05)
        self.assertEqual(separation, math.inf)
        self.assertEqual(V.largest_gap([1.0, 2.0, 3.0]), (None, None))
        self.assertEqual(V.largest_gap([0.0] * 4)[0], None)

    def test_describe_and_small_helpers(self):
        self.assertEqual(V.describe([None]), {})
        d = V.describe([2.0])
        self.assertEqual((d["n"], d["sd"], d["cv"]), (1, 0.0, 0.0))
        self.assertIsNone(V.describe([0.0, 0.0])["cv"])
        self.assertEqual((V.number("x"), V.number("inf"), V.number("2.5")), (None, None, 2.5))
        self.assertEqual((V.fmt(None), V.fmt(0.123456), V.fmt(3)), ("-", "0.123", "3"))
        self.assertIsNone(V.worst(None, None))
        self.assertEqual(V.checksum_summary([], False), (0, 0, None))


class Runner(unittest.TestCase):
    def test_videos_in_parallel_and_restricted_to_nodes(self):
        with tempfile.TemporaryDirectory() as tmp:
            cons = Path(tmp) / "c"
            Fixture(cons).build()
            out = Path(tmp) / "o"
            self.assertEqual(V.main([str(cons), "--output", str(out), "--no-figures", "--workers", "2"]), 0)
            self.assertEqual(len(list((out / "videos").rglob("*.gif"))), 13)
            other = Path(tmp) / "o2"
            V.main([str(cons), "--output", str(other), "--no-figures", "--video-nodes", "outro"])
            self.assertFalse((other / "videos").exists())
            again = Path(tmp) / "o3"
            V.main([str(cons), "--output", str(again), "--no-figures", "--no-videos"])
            self.assertIn("Sem vídeos.", (again / "index.html").read_text())

    def test_empty_consolidation_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_csv(Path(tmp) / "runs_all.csv", [])
            (Path(tmp) / "runs_all.csv").write_text("node,campaign\n")
            with self.assertRaises(SystemExit):
                V.load_runs([tmp])

    def test_missing_rscript_and_failing_figures_are_reported_on_the_page(self):
        with mock.patch.object(V.shutil, "which", return_value=None):
            self.assertEqual(V.run_figures(Path("/nao/existe")), "Rscript ausente: gráficos não gerados")
        failed = mock.Mock(returncode=1, stderr="erro de teste")
        with mock.patch.object(V.shutil, "which", return_value="/bin/Rscript"), \
                mock.patch.object(V.subprocess, "run", return_value=failed):
            self.assertIn("erro de teste", V.run_figures(Path("/nao/existe")))

    def test_video_errors_are_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            for side, steps in (("ref", [10]), ("run", [20])):
                write_samples(Path(tmp) / side, "hotspot3d", "f64", lambda s: 1.0)
                manifest = json.loads((Path(tmp) / side / "manifest.json").read_text())
                (Path(tmp) / side / "manifest.json").write_text(json.dumps(dict(manifest, steps=steps)))
            with self.assertRaisesRegex(ValueError, "nenhum passo"):
                V.render_video((str(Path(tmp) / "ref"), str(Path(tmp) / "run"), "hotspot3d", "temperature", "fp32",
                                str(Path(tmp) / "x.gif")))


class ColourBars(unittest.TestCase):
    def test_symmetric_scale_marks_skip_the_linear_band_and_keep_four_decades(self):
        norm = V.SymLogNorm(linthresh=3e-5, vmin=-0.3, vmax=0.3)
        expected = [-1e-1, -1e-2, -1e-3, -1e-4, 0.0, 1e-4, 1e-3, 1e-2, 1e-1]
        np.testing.assert_allclose(V.symlog_ticks(norm), expected, rtol=1e-12)
        wide = V.SymLogNorm(linthresh=1e-20, vmin=-2e3, vmax=2e3)
        np.testing.assert_allclose(V.symlog_ticks(wide), [-1e3, -1e2, -1e1, -1.0, 0.0, 1.0, 1e1, 1e2, 1e3], rtol=1e-12)

    def test_a_scale_narrower_than_one_decade_keeps_only_zero(self):
        self.assertEqual(V.symlog_ticks(V.SymLogNorm(linthresh=0.5, vmin=-0.9, vmax=0.9)), [0.0])


@unittest.skipUnless(shutil.which("Rscript"), "Rscript ausente")
class StrategyNames(unittest.TestCase):
    def test_each_strategy_of_an_application_keeps_its_own_label(self):
        """As figuras facetam pelo nome: dois identificadores com o mesmo rótulo (i16q12 e i16q12sr) virariam um painel."""
        by_app = collections.defaultdict(list)
        for app, strategy in V.registry():
            by_app[app].append(strategy)
        code = 'suppressMessages(source("analysis/theme_article.R")); cat(strategy_name(readLines(file("stdin"))), sep = "\\n")'
        for app, ids in sorted(by_app.items()):
            p = subprocess.run(["Rscript", "-e", code], input="\n".join(ids) + "\n", capture_output=True, text=True,
                               cwd=ROOT, check=True)
            names = p.stdout.splitlines()
            self.assertEqual(len(names), len(ids), p.stderr)
            repeated = sorted(n for n, k in collections.Counter(names).items() if k > 1)
            self.assertEqual(repeated, [], f"{app}: rótulos repetidos")


@unittest.skipUnless(shutil.which("Rscript"), "Rscript ausente")
class Figures(unittest.TestCase):
    def test_figures_are_written_and_linked(self):
        with tempfile.TemporaryDirectory() as tmp:
            cons = Path(tmp) / "c"
            Fixture(cons).build()
            out = Path(tmp) / "o"
            self.assertEqual(V.main([str(cons), "--output", str(out), "--no-videos"]), 0)
            names = sorted(p.name for p in (out / "figuras").glob("*.pdf"))
            expected = [f"{kind}-{app}.pdf" for app in ("fletcher", "hotspot3d")
                        for kind in ("evolucao-erro", "tempo-kernel-por-estrategia")]
            expected += [f"histograma-tempo-{kind}-{app}-{NODE}.pdf" for app in ("fletcher", "hotspot3d")
                         for kind in ("execucoes", "repeticoes")]
            self.assertEqual(names, sorted(expected))
            page = (out / "index.html").read_text()
            self.assertIn('src="figuras/tempo-kernel-por-estrategia-hotspot3d.png"', page)
            self.assertNotIn("gráficos com erro", page)


if __name__ == "__main__":
    unittest.main()
