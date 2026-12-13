#!/usr/bin/env python3
"""Análise do fatorial v2 (docs/09, analysis/factorial/) sobre dados sintéticos com efeitos conhecidos, sem GPU.

  python3 -m pytest tests/analysis/test_factorial_analysis.py -q

Os dados vêm de tests/analysis/fixtures/simulate_runs.R (efeitos multiplicativos, blocos e sessões conhecidos, mais
tentativas inválidas, falhas, censuras, atípicos e não finitos). Os limites dos testes foram fixados antes de rodar:
cobertura dos IC de 95% do modelo misto em pelo menos 85% dos contrastes (e de 34 em 40 intervalos independentes);
para o bootstrap percentil de blocos, que com 10 blocos tem cobertura teórica perto de 90% (erro-padrão encolhido
por sqrt((B-1)/B) e quantil normal no lugar do t), pelo menos 30 de 40.
"""
import csv
import hashlib
import json
import math
import shutil
import statistics
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FACTORIAL = ROOT / "analysis" / "factorial"
RSCRIPT = shutil.which("Rscript")
PLAN = ROOT / "experiments/precision-tradeoff/analysis-plan.json"
SIMULATE = ROOT / "tests/analysis/fixtures/simulate_runs.R"
CELL = ("node", "application", "workload_id")


def rscript(*args, timeout=600):
    return subprocess.run([RSCRIPT, *map(str, args)], capture_output=True, text=True, timeout=timeout, cwd=ROOT)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@unittest.skipUnless(RSCRIPT, "Rscript ausente")
class FactorialAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="fatorial_")
        base = Path(cls.tmp.name)
        cls.data = base / "dados"
        p = rscript(SIMULATE, "--output", cls.data, "--seed", "7", "--blocks", "6")
        assert p.returncode == 0, p.stdout + p.stderr
        cls.out = base / "saida"
        cls.first = cls.analyse(cls.data, "primeira")
        cls.dir = cls.out / "primeira"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def analyse(cls, data, ident, *extra):
        return rscript(FACTORIAL / "run.R", "--input", data, "--output", cls.out, "--id", ident, "--plan", PLAN, *extra)

    def table(self, name, run="primeira"):
        return read_csv(self.out / run / "tables" / f"{name}.csv")

    def test_clean_design_writes_an_empty_failure_table(self):
        source = Path(self.tmp.name) / "clean"
        generated = rscript(SIMULATE, "--output", source, "--blocks", "3", "--clean")
        self.assertEqual(generated.returncode, 0, generated.stdout + generated.stderr)
        analysis = self.analyse(source, "clean", "--no-figures")
        self.assertEqual(analysis.returncode, 0, analysis.stdout + analysis.stderr)
        with (self.out / "clean" / "tables" / "t3_falhas_resultados.csv").open() as stream:
            failures = csv.DictReader(stream)
            self.assertIn("resultado", failures.fieldnames)
            self.assertEqual(list(failures), [])

    # (a) a análise roda de ponta a ponta e grava as saídas esperadas
    def test_end_to_end_writes_expected_outputs(self):
        self.assertEqual(self.first.returncode, 0, self.first.stdout + self.first.stderr)
        for name in ("t1_razoes_tempo", "t2_aprovacao", "t3_falhas_resultados", "qc_resumo_invariantes", "qc_violacoes",
                     "qc_validade_motivos", "selecao_linhas_desenho", "linhas_usadas", "modelo_ajustes",
                     "modelo_componentes_variancia", "hipoteses", "sensibilidade_razoes", "exploratorios_bh",
                     "acuracia_resumo", "evolucao_erro_inclinacoes", "pareto_custo_erro", "h3_interacao_carga",
                     "h4_concordancia_nos", "contrastes_uma_dimensao", "lista_investigacao", "criterios_conclusao",
                     "atipicos", "avisos", "figuras"):
            self.assertTrue((self.dir / "tables" / f"{name}.csv").exists(), name)
        for name in ("inputs.json", "outputs.sha256"):
            self.assertTrue((self.dir / name).exists(), name)
        figures = self.table("figuras")
        self.assertTrue({f["figura"] for f in figures} >= {"F1", "F2", "F3", "F4", "F5", "F6", "F7"}, figures)
        for f in figures:
            for ext in ("pdf", "png"):
                self.assertTrue((self.dir / "figures" / f"{f['arquivo']}.{ext}").stat().st_size > 0, f["arquivo"])
        inputs = json.loads((self.dir / "inputs.json").read_text())
        files = {f["name"]: f["sha256"] for f in inputs["files"]}
        for name in ("runs_all.csv", "evolution_all.csv", "planned.csv"):
            self.assertEqual(files[name], sha256(self.data / name))
        methodology = ROOT / "docs" / "09-plano-de-analise.md"
        self.assertEqual(inputs["plan"]["methodology"], sha256(methodology) if methodology.is_file() else None)
        self.assertEqual(inputs["plan"]["analysis_plan"], sha256(PLAN))
        git = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True)
        if git.returncode == 0:
            self.assertEqual(inputs["analysis"]["commit"], git.stdout.strip())
        listed = dict(reversed(line.split("  ")) for line in (self.dir / "outputs.sha256").read_text().splitlines())
        self.assertEqual(listed["tables/t1_razoes_tempo.csv"], sha256(self.dir / "tables" / "t1_razoes_tempo.csv"))
        t3 = {r["resultado"] for r in self.table("t3_falhas_resultados")}
        self.assertTrue({"failed_final", "censored", "resource_unavailable", "domain_unsupported", "nao_finito"} <= t3, t3)

    def test_native_attempts_and_the_all_valid_sensitivity_reach_the_tables(self):
        # Cada linha do desenho mostra quantas tentativas nativas teve; a taxa de inválidas sai por tratamento; a
        # sensibilidade repete as razões com todas as tentativas válidas (docs/09 §4 e §8).
        selection = self.table("selecao_linhas_desenho")
        self.assertTrue(any(int(row["attempts"]) > 1 for row in selection), "nenhuma linha com nova tentativa")
        self.assertTrue({row["situacao"] for row in selection} <= {"medida_valida", "resultado_declarado", "pendente"})
        invalid = self.table("qc_invalidas_por_tratamento")
        self.assertTrue(invalid and all(0 <= float(row["taxa_invalidas"]) <= 1 for row in invalid))
        self.assertTrue(any(float(row["taxa_invalidas"]) > 0 for row in invalid))
        variants = {row["variante"] for row in self.table("sensibilidade_razoes")}
        self.assertEqual(variants, {"primaria", "todas_validas", "primaria_sem_atipicos", "primaria_sem_bloco_1"})

    # (b) as razões estimadas recuperam os efeitos verdadeiros dentro dos IC
    def test_ratios_recover_true_effects(self):
        truth = {(r["node"], r["application"], r["workload_id"], r["precision"], r["referencia"]): float(r["razao_verdadeira"])
                 for r in read_csv(self.data / "verdade_razoes.csv")}
        # Atípicos injetados de propósito (e não removidos, como manda o plano) desviam as razões da sua carga.
        injected = {tuple(r[k] for k in CELL) for r in read_csv(self.data / "verdade_anomalias.csv") if r["kind"] == "atipica"}
        t1 = self.table("t1_razoes_tempo")
        self.assertGreater(len(t1), 150)
        clean = [r for r in t1 if tuple(r[k] for k in CELL) not in injected]
        covered = [float(r["ic95_inf"]) <= truth[(r["node"], r["application"], r["workload_id"], r["precision"], r["referencia"])]
                   <= float(r["ic95_sup"]) for r in clean]
        self.assertGreaterEqual(sum(covered) / len(covered), 0.85, f"{sum(covered)} de {len(covered)}")
        errors = sorted(abs(float(r["log_razao"]) - math.log(
            truth[(r["node"], r["application"], r["workload_id"], r["precision"], r["referencia"])])) for r in t1)
        self.assertLess(errors[len(errors) // 2], 0.005)
        # FP32 custa cerca de 0,55 do FP64 no HotSpot3D: o IC inteiro abaixo de 1 − SESOI.
        fp32 = [r for r in t1 if r["application"] == "hotspot3d" and r["precision"] == "fp32" and r["referencia"] == "fp64"]
        self.assertTrue(fp32 and all(r["classificacao"] == "mais_rapida" for r in fp32), fp32)

    def test_ci_coverage_over_independent_simulations(self):
        p = rscript(ROOT / "tests" / "analysis" / "factorial_coverage.R", ROOT, 40, 10)
        self.assertEqual(p.returncode, 0, p.stderr)
        result = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(result["n"], 40)
        self.assertGreaterEqual(result["modelo"], 34, result)
        self.assertGreaterEqual(result["bootstrap"], 30, result)

    def test_ci_coverage_when_atomic_blocks_nest_in_sessions(self):
        # Blocos atômicos: a sessão contém blocos inteiros e uma interação estratégia × sessão comum a eles. O modelo usa
        # a interação sessão × célula e seus gl ((5 − 1)(6 − 1) = 20); o bootstrap reamostra sessões. Limites fixados pela
        # teoria antes desta bateria: modelo com 95% nominais, pelo menos 34 de 40 (P ≈ 1,4% de falhar); bootstrap
        # percentil com 5 conglomerados (cobertura perto de 83% em 400 conjuntos), pelo menos 28 de 40.
        p = rscript(ROOT / "tests" / "analysis" / "factorial_session_coverage.R", ROOT, 40, 5, 3)
        self.assertEqual(p.returncode, 0, p.stderr)
        result = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual((result["estruturas"], result["modelos"], result["gl"]),
                         ({"blocos_na_sessao": 40}, {"sessao_interacao": 40}, {"20": 40}), result)
        self.assertGreaterEqual(result["modelo"], 34, result)
        self.assertGreaterEqual(result["bootstrap"], 28, result)
        # Regra de sessões: o erro-padrão previsto com as componentes verdadeiras (0,003) e a dispersão observada das 40
        # estimativas (erro relativo do desvio-padrão de cerca de 11%), e as componentes recuperadas pelo modelo.
        self.assertTrue(0.7 <= result["ep_previsto"] / result["dp_estimativas"] <= 1.4, result)
        for key in ("dp_interacao_medio", "dp_residuo_medio"):
            self.assertAlmostEqual(result[key], 0.003, delta=0.00075, msg=result)

    # (c) o QC marca as violações de invariantes e nenhuma linha com valid diferente de true é usada
    def test_qc_flags_violations_and_never_uses_invalid_rows(self):
        rows = read_csv(self.data / "runs_all.csv")
        fields = list(rows[0])
        valid = [i for i, r in enumerate(rows) if r["valid"] == "True" and r["status"] == "ok"]
        a, b, c = valid[10], valid[20], valid[30]
        d = next(i for i in valid if rows[i]["acc_n_compared"] and i not in (a, b, c))
        timed = {int(u["row_id"]) - 1 for u in self.table("linhas_usadas") if u["uso"].startswith("tempo")}
        e = next(i for i in valid[40:] if i != d and i in timed)
        rows[a]["kernel_region_s"] = str(2 * float(rows[a]["time_total_s"]))
        # DEC-086: a mediana das repetições acima do total não viola a invariante quando a região de kernels da mesma
        # simulação (a primeira repetição) cabe no total.
        median = float(rows[e]["kernel_time_per_sim_s"])
        rows[e]["kernel_region_s"], rows[e]["time_total_s"] = str(0.9 * median), str(0.95 * median)
        rows[b]["repetitions"] = "0"
        rows[c]["kernel_time_per_sim_s"] = "-1"
        rows[d]["acc_n_compared"] = "0"
        invalid = [i for i, r in enumerate(rows) if r["valid"] != "True"]
        self.assertTrue(any(rows[i]["valid"] == "" for i in invalid) and any(rows[i]["valid"] == "False" for i in invalid))
        for i in invalid:  # tempos absurdos: se alguma inválida entrasse, as razões mudariam muito
            if rows[i]["kernel_time_per_sim_s"]:
                rows[i]["kernel_time_per_sim_s"] = str(1000 * float(rows[i]["kernel_time_per_sim_s"]))
        dropped = ("power_instant_max_mw", "retry_reason")  # colunas opcionais ausentes: NA e aviso
        data = Path(self.tmp.name) / "dados_qc"
        shutil.copytree(self.data, data)
        write_csv(data / "runs_all.csv", [{k: v for k, v in r.items() if k not in dropped} for r in rows],
                  [f for f in fields if f not in dropped])
        p = self.analyse(data, "qc", "--no-figures")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        violations = {(int(v["row_id"]), v["verificacao"]) for v in self.table("qc_violacoes", "qc")}
        for row, check in ((a, "kernel_ate_total"), (b, "repeticoes_minimas"), (c, "tempo_kernel_positivo"),
                           (d, "n_comparado_positivo")):
            self.assertIn((row + 1, check), violations)  # row_id = linha de dados, a partir de 1
        self.assertNotIn(e + 1, {row for row, _ in violations})
        used = self.table("linhas_usadas", "qc")
        used_ids = {int(u["row_id"]) for u in used}
        self.assertTrue(used_ids)
        self.assertFalse({i + 1 for i in invalid} & used_ids)
        self.assertTrue(all(rows[i - 1]["valid"] == "True" for i in used_ids))
        time_ids = {int(u["row_id"]) for u in used if u["uso"].startswith("tempo")}
        self.assertFalse({a + 1, b + 1, c + 1} & time_ids)
        self.assertIn(e + 1, time_ids)
        self.assertNotIn(d + 1, {int(u["row_id"]) for u in used if u["uso"] == "acuracia"})
        # Nas cargas sem linha alterada, a razão das médias geométricas é a mesma da análise original.
        touched = {tuple(rows[i][k] for k in CELL) for i in (a, b, c)}
        key = lambda r: (r["node"], r["application"], r["workload_id"], r["precision"], r["referencia"])
        before = {key(r): r["razao_mg"] for r in self.table("t1_razoes_tempo")}
        after = {key(r): r["razao_mg"] for r in self.table("t1_razoes_tempo", "qc")}
        same = [k for k in before if k[:3] not in touched]
        self.assertGreater(len(same), 100)
        self.assertEqual([before[k] for k in same], [after.get(k) for k in same])
        warnings = " ".join(w["aviso"] for w in self.table("avisos", "qc"))
        self.assertTrue(all(col in warnings for col in dropped), warnings)

    def test_unattempted_rows_and_incomplete_scope_leave_hypotheses_indeterminate(self):
        data = Path(self.tmp.name) / "planned-only"
        data.mkdir()
        plan = read_csv(self.data / "planned.csv")
        for row in plan:
            row.update(state="not_attempted", attempts=0, reprohpc_status="", status_final="")
        write_csv(data / "planned.csv", plan, list(plan[0]))
        analysis = self.analyse(data, "partial", "--no-figures")
        self.assertEqual(analysis.returncode, 0, analysis.stderr)
        coverage = self.table("selecao_linhas_desenho", "partial")
        self.assertEqual(len(coverage), len(plan))
        self.assertEqual({r["situacao"] for r in coverage}, {"pendente"})
        indicators = self.table("hipoteses", "partial")
        self.assertEqual({r["indicador"] for r in indicators}, {"indeterminado"})
        self.assertEqual({r["application"] for r in indicators if r["hipotese"] == "P9-H3"}, {"hotspot3d"})

    def test_pilot_requires_paired_clocks_and_diagnoses_each_allocation(self):
        data = Path(self.tmp.name) / "pilot"
        generated = rscript(SIMULATE, "--output", data, "--blocks", "6", "--blocks-per-session", "2",
                            "--nodes", "tupi5", "--clean")
        self.assertEqual(generated.returncode, 0, generated.stderr)
        complete = self.analyse(data, "pilot-complete", "--replicate-rule-only")
        self.assertEqual(complete.returncode, 0, complete.stderr)
        self.assertTrue(self.table("regra_sessoes", "pilot-complete"))
        stability = self.table("sensibilidade_sessoes_piloto", "pilot-complete")
        self.assertEqual(len(stability), 6)
        self.assertEqual({(r["sessoes_retidas"], r["blocos_retidos"]) for r in stability}, {("2", "4")})
        self.assertTrue(all(math.isfinite(float(r["meia_largura_projetada"])) for r in stability))
        figure = self.out / "pilot-complete" / "figures" / "piloto-meia-largura"
        self.assertTrue(figure.with_suffix(".pdf").read_bytes().startswith(b"%PDF-"))
        self.assertGreater(figure.with_suffix(".png").stat().st_size, 100)

        runs = read_csv(data / "runs_all.csv")
        reused = [dict(row, job=runs[0]["job"]) for row in runs]
        write_csv(data / "runs_all.csv", reused, list(reused[0]))
        same_job = self.analyse(data, "pilot-reused-job", "--no-figures", "--replicate-rule-only")
        self.assertEqual(same_job.returncode, 0, same_job.stderr)
        self.assertFalse((self.out / "pilot-reused-job" / "tables" / "regra_sessoes.csv").exists())

        for row in runs:
            if row["session"] == "1":
                row["gpu_memory_lock_mhz"] = ""
        write_csv(data / "runs_all.csv", runs, list(runs[0]))
        incomplete = self.analyse(data, "pilot-missing-lock", "--no-figures", "--replicate-rule-only")
        self.assertEqual(incomplete.returncode, 0, incomplete.stderr)
        self.assertFalse((self.out / "pilot-missing-lock" / "tables" / "regra_sessoes.csv").exists())
        self.assertFalse((self.out / "pilot-missing-lock" / "tables" / "sensibilidade_sessoes_piloto.csv").exists())
        # Regiões de 2 s não sustentam energia (DEC-084): o piloto não dimensiona a energia.
        self.assertFalse((self.out / "pilot-complete" / "tables" / "regra_sessoes_energia.csv").exists())
        eligibility = self.table("energia_elegibilidade", "pilot-complete")
        self.assertTrue(eligibility and all(r["elegiveis"] == "0" and r["regiao_curta"] == r["linhas"] for r in eligibility))

    def test_pilot_sizes_energy_only_from_eligible_regions(self):
        data = Path(self.tmp.name) / "pilot-energy"
        generated = rscript(SIMULATE, "--output", data, "--blocks", "6", "--blocks-per-session", "2",
                            "--nodes", "tupi5", "--clean", "--region-s", "30")
        self.assertEqual(generated.returncode, 0, generated.stderr)
        complete = self.analyse(data, "pilot-energy", "--no-figures", "--replicate-rule-only")
        self.assertEqual(complete.returncode, 0, complete.stderr)
        eligibility = self.table("energia_elegibilidade", "pilot-energy")
        self.assertTrue(eligibility and all(r["elegiveis"] == r["linhas"] for r in eligibility))
        # DEC-090: a conferência usa a integral instantânea (até 0,2% na fixture), não a da média de 1 s (até 0,4%).
        self.assertTrue(all(float(r["discordancia_max_abs"]) <= 0.002 + 1e-9 for r in eligibility))
        self.assertTrue(all(r["conferidas_instantanea"] == r["linhas"] for r in eligibility))
        self.assertTrue(self.table("regra_sessoes", "pilot-energy"))
        rules = self.table("regra_sessoes_energia", "pilot-energy")
        self.assertEqual({r["application"] for r in rules}, {"fletcher", "hotspot3d"})
        self.assertTrue(all(math.isfinite(float(r["meia_largura"])) for r in rules))
        self.assertEqual(len(self.table("sensibilidade_sessoes_piloto_energia", "pilot-energy")), 6)
        self.assertEqual({r["metrica"] for r in self.table("modelo_ajustes_energia", "pilot-energy")},
                         {"energia_por_simulacao_mj"})
        # Descritivo do protocolo do R5: medianas por célula e alocação do clock alcançado e da potência pelo contador.
        cells = {}
        for row in read_csv(data / "runs_all.csv"):
            if row["valid"] == "True":
                key = (row["node"], row["application"], row["precision"], row["workload_id"], row["session"])
                cells.setdefault(key, []).append(row)
        clock_power = self.table("clock_potencia_alocacao", "pilot-energy")
        self.assertEqual(len(clock_power), len(cells))
        for r in clock_power:
            rows = cells[(r["node"], r["application"], r["precision"], r["workload_id"], r["session"])]
            self.assertEqual(int(r["ensaios"]), len(rows))
            self.assertAlmostEqual(float(r["clock_sm_alcancado_mediana_mhz"]),
                                   statistics.median(float(x["nvml_sm_clock_mean_mhz"]) for x in rows), places=6)
            self.assertAlmostEqual(float(r["potencia_media_mediana_w"]), statistics.median(
                float(x["energy_region_mj"]) / float(x["energy_region_s"]) / 1000 for x in rows), places=6)

        # Uma região com 3% entre contador e integral sai da energia. Pela DEC-088, a cobertura exigida é a do tempo: o
        # bloco incompleto na energia continua no ajuste com as linhas elegíveis, e a aplicação mantém a regra.
        runs = read_csv(data / "runs_all.csv")
        first = next(row for row in runs if row["valid"] == "True")
        first["nvml_energy_integrated_instant_region_mj"] = str(float(first["energy_region_mj"]) / 1.03)
        write_csv(data / "runs_all.csv", runs, list(runs[0]))
        gap = self.analyse(data, "pilot-energy-gap", "--no-figures", "--replicate-rule-only")
        self.assertEqual(gap.returncode, 0, gap.stderr)
        eligibility = self.table("energia_elegibilidade", "pilot-energy-gap")
        self.assertEqual(sum(int(r["discordancia_integral"]) for r in eligibility), 1)
        self.assertTrue(self.table("regra_sessoes", "pilot-energy-gap"))
        rules = self.table("regra_sessoes_energia", "pilot-energy-gap")
        self.assertEqual({r["application"] for r in rules}, {"fletcher", "hotspot3d"})
        self.assertTrue(all(math.isfinite(float(r["meia_largura"])) for r in rules))
        before = {r["application"]: int(r["n_obs"]) for r in self.table("modelo_ajustes_energia", "pilot-energy")}
        after = {r["application"]: int(r["n_obs"]) for r in self.table("modelo_ajustes_energia", "pilot-energy-gap")}
        self.assertEqual(after, {app: n - (app == first["application"]) for app, n in before.items()})
        self.assertEqual(len(self.table("sensibilidade_sessoes_piloto_energia", "pilot-energy-gap")), 6)

    def test_energy_check_uses_the_instant_power_integral(self):
        # DEC-090: a média de 1 s da NVML atrasa e subestima a integral; a conferência dos 2% usa a instantânea e, sem
        # ela, volta à integral do executor.
        data = Path(self.tmp.name) / "energy-instant"
        generated = rscript(SIMULATE, "--output", data, "--blocks", "6", "--blocks-per-session", "2",
                            "--nodes", "tupi5", "--clean", "--region-s", "30")
        self.assertEqual(generated.returncode, 0, generated.stderr)
        runs = read_csv(data / "runs_all.csv")
        valid = [row for row in runs if row["valid"] == "True"]
        lagged, fallback = valid[0], valid[1]
        lagged["nvml_energy_integrated_region_mj"] = str(float(lagged["energy_region_mj"]) / 1.03)
        fallback["nvml_energy_integrated_region_mj"] = str(float(fallback["energy_region_mj"]) / 1.03)
        fallback["nvml_energy_integrated_instant_region_mj"] = ""
        write_csv(data / "runs_all.csv", runs, list(runs[0]))
        result = self.analyse(data, "energy-instant", "--no-figures", "--replicate-rule-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        eligibility = {(r["application"], r["precision"], r["workload_id"]): r
                       for r in self.table("energia_elegibilidade", "energy-instant")}
        cell = lambda row: eligibility[(row["application"], row["precision"], row["workload_id"])]
        self.assertEqual(sum(int(r["discordancia_integral"]) for r in eligibility.values()), 1)
        self.assertEqual(int(cell(fallback)["discordancia_integral"]), 1)
        self.assertEqual(int(cell(fallback)["conferidas_instantanea"]), int(cell(fallback)["linhas"]) - 1)
        if cell(lagged) is not cell(fallback):
            self.assertEqual(cell(lagged)["elegiveis"], cell(lagged)["linhas"])

    def test_missing_required_column_is_an_error(self):
        rows = read_csv(self.data / "runs_all.csv")
        data = Path(self.tmp.name) / "dados_sem_valid"
        data.mkdir()
        for name in ("planned.csv", "consolidation.json"):
            shutil.copyfile(self.data / name, data / name)
        fields = [f for f in rows[0] if f != "valid"]
        write_csv(data / "runs_all.csv", [{k: r[k] for k in fields} for r in rows], fields)
        p = self.analyse(data, "sem_valid", "--no-figures")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("colunas obrigatórias ausentes: valid", p.stderr)

    # (d) duas execuções gravam tabelas idênticas
    def test_two_runs_write_identical_tables(self):
        p = self.analyse(self.data, "segunda")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        first = sorted((self.dir / "tables").glob("*.csv"))
        second = sorted((self.out / "segunda" / "tables").glob("*.csv"))
        self.assertEqual([f.name for f in first], [f.name for f in second])
        for f, g in zip(first, second):
            self.assertEqual(f.read_bytes(), g.read_bytes(), f.name)
        self.assertEqual((self.dir / "outputs.sha256").read_text(), (self.out / "segunda" / "outputs.sha256").read_text())

    # (e) o construtor dos contrastes de uma dimensão recusa pares que diferem em duas dimensões
    def test_dimension_contrast_builder_refuses_multi_dimension_pairs(self):
        code = r"""
        source("analysis/factorial/modules.R"); load_factorial_modules(".")
        source("tests/analysis/fixtures/simulate_runs.R")
        # Como a análise (pipeline.R): no locale C do shell Nix, o R do macOS escaparia os acentos da mensagem (DIFF-49).
        fix_locale()
        plan <- load_plan("experiments/precision-tradeoff/analysis-plan.json")
        dims <- plan$dimensions
        attrs <- SIM_STRATEGIES %>% select(application, precision, all_of(dims)) %>%
          mutate(across(all_of(dims), ~ ifelse(is.na(.x), "NA", as.character(.x))))
        auto <- dimension_pairs(attrs, dims)
        diffs <- pair_differences(auto %>% select(application, a, b), attrs, dims)
        refuse <- function(a, b, app) tryCatch({dimension_pairs(attrs, dims, tibble(application = app, a = a, b = b)); ""},
                                               error = function(e) conditionMessage(e))
        cat(jsonlite::toJSON(list(pairs = paste(auto$application, auto$a, auto$b), n_diff = diffs$n_dimensoes,
                                  two = refuse("fp16s", "fp16d", "hotspot3d"), zero = refuse("fp32", "fp32mbf16", "fletcher"),
                                  one = refuse("fp32", "fp16s", "hotspot3d")), auto_unbox = TRUE))
        """
        p = rscript("-e", code)
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertTrue(r["pairs"] and all(n == 1 for n in r["n_diff"]))
        self.assertNotIn("hotspot3d fp16d fp16s", r["pairs"])
        self.assertNotIn("hotspot3d fp16s fp16d", r["pairs"])
        self.assertIn("recusado", r["two"])
        self.assertIn("2 dimensões", r["two"])
        self.assertIn("0 dimensões", r["zero"])
        self.assertEqual(r["one"], "")


if __name__ == "__main__":
    unittest.main()
