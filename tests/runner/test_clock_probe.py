#!/usr/bin/env python3
"""Sonda de clock do desenho v2 (DEC-041; achados C1 e C2), sem GPU: janela de leitura pela estabilidade do clock e
amostra estratificada da verificação curta de cada job.

  python3 -m pytest tests/runner -q
"""
import csv
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "experiments", "runner"))
import clock_probe as P  # noqa: E402
import common as C  # noqa: E402


def samples(directory, rows):
    with open(os.path.join(directory, "nvml_samples.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "sm_clock_mhz", "clock_event_reasons"])
        w.writerows(rows)


class Window(unittest.TestCase):
    def test_settle_index_is_the_start_of_the_final_band(self):
        self.assertEqual(P.settle_index([2520, 2505, 2475, 2460, 2475, 2460], 30), 2)
        self.assertEqual(P.settle_index([1275] * 4, 0), 0)
        self.assertIsNone(P.settle_index([], 30))

    def test_window_starts_where_the_clock_settles(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Região de 0 a 5 s: rampa até 1,2 s e clock constante desde 1,4 s; a leitura atrasada do início fica de fora.
            rows = [(0.1, 210, 0)] + [(0.6 + 0.2 * i, 2520 - 15 * i, 4) for i in range(4)] + \
                   [(1.4 + 0.2 * i, 2460, 4) for i in range(18)]
            samples(tmp, rows)
            ws = P.window_stats(tmp, {"region_start_s": 0.0, "region_end_s": 5.0}, band_mhz=0)
            self.assertTrue(ws["stable"])
            self.assertEqual((ws["min"], ws["max"], ws["reasons"]), (2460, 2460, 4))
            self.assertAlmostEqual(ws["settle_s"], 1.4)

    def test_unsettled_region_uses_its_second_half(self):
        with tempfile.TemporaryDirectory() as tmp:
            samples(tmp, [(0.5 + 0.25 * i, 2400 + (60 if i % 2 else 0), 0) for i in range(18)])
            ws = P.window_stats(tmp, {"region_start_s": 0.0, "region_end_s": 5.0}, band_mhz=30)
            self.assertFalse(ws["stable"])
            self.assertEqual((ws["min"], ws["max"]), (2400, 2460))
            self.assertGreaterEqual(ws["settle_s"], 2.5)


class Stratified(unittest.TestCase):
    def test_tensor_kernels_and_the_highest_power_strategies(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "runs.csv")
            with open(path, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["application", "precision", "nvml_power_max_mw"])
                w.writeheader()
                w.writerows([{"application": "hotspot3d", "precision": p, "nvml_power_max_mw": v}
                             for p, v in (("fp64", 300000), ("fp32", 250000), ("fp16s", 260000), ("tc16", 340000),
                                          ("fp64", 310000), ("q8d", ""))])
                w.writerow({"application": "fletcher", "precision": "fp64", "nvml_power_max_mw": 999999})
            chosen = P.stratified_precisions("hotspot3d", path, 2)
            tensor = [p for p in C.active_precisions("hotspot3d") if C.strategy_info("hotspot3d", p)["family"] in ("tensor", "dp4a")]
            self.assertEqual(chosen, tensor + ["fp64", "fp16s"])
            self.assertEqual(P.stratified_precisions("hotspot3d", None, 2), tensor)

    def test_verification_pairs_follow_the_calibration_scan(self):
        # DIFF-43: a verificação usa os pares carga x estratégia que limitaram ou chegaram perto do limite na varredura.
        catalog = C.load_workloads(C.workload_catalogs())
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "probe.csv")
            with open(path, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["workload_id", "precision", "power_max_mw", "power_limit_mw", "limiting_reasons"])
                w.writeheader()
                w.writerows([
                    {"workload_id": "hs3d-1024x1024x32-s5000", "precision": "fp16s", "power_max_mw": 455000, "power_limit_mw": 450000,
                     "limiting_reasons": "limite de potência (SW)"},
                    {"workload_id": "hs3d-1024x1024x64-s5000", "precision": "fp16", "power_max_mw": 420000, "power_limit_mw": 450000,
                     "limiting_reasons": ""},
                    {"workload_id": "hs3d-512x512x8-s5000", "precision": "fp32", "power_max_mw": 200000, "power_limit_mw": 450000,
                     "limiting_reasons": ""},
                    {"workload_id": "fl-tti-c376-a16-t0.5", "precision": "fp64", "power_max_mw": 230000, "power_limit_mw": 450000,
                     "limiting_reasons": ""}])
            pairs = P.stratified_pairs(path, 1, P.STRATIFIED_WORKLOADS, catalog)
            self.assertEqual(pairs[0], ("hs3d-1024x1024x32-s5000", "fp16s"))       # maior potência primeiro (aquecimento)
            self.assertIn(("hs3d-1024x1024x64-s5000", "fp16"), pairs)              # acima de 90% do limite
            self.assertIn(("fl-tti-c376-a16-t0.5", "fp64"), pairs)                  # a de maior potência do Fletcher
            self.assertNotIn(("hs3d-512x512x8-s5000", "fp32"), pairs)               # abaixo do limite e fora do topo
            self.assertIn(("hs3d-1024x1024x32-s5000", "tc16"), pairs)               # Tensor Core sempre
            self.assertIn(("fl-tti-c120-a16-t0.5", "dp4afp64"), pairs)              # na carga rápida do Fletcher

    def test_lock_cache_is_keyed_by_node_and_configuration(self):
        # Pedido do usuário (10/11): a trava estável de um nó fica salva; no mesmo nó e na mesma configuração, não se
        # recalibra. Qualquer mudança que altere a potência (GPU, driver, limite, kernels, imagem, catálogo) é outra chave.
        fields = {"node": "tupi5", "gpu_uuid": "GPU-1", "gpu_model": "NVIDIA GeForce RTX 4090", "driver": "580.1",
                  "power_limit_w": "450.00", "src_tree": "abc", "image_id": "sha256:1", "registry_sha256": "r",
                  "recipe": C.CALIBRATION_RECIPE}
        with tempfile.TemporaryDirectory() as tmp:
            probe = os.path.join(tmp, "probe.csv")
            with open(probe, "w") as f:
                f.write("workload_id,precision,power_max_mw\n")
            self.assertIsNone(C.lock_cache_get(fields, tmp))
            path = C.lock_cache_put(fields, 2175, "10501", probe, "results/raw/s", tmp)
            entry = C.lock_cache_get(fields, tmp)
            self.assertEqual((entry["lock_mhz"], entry["memory_clock_mhz"]), (2175, 10501))
            self.assertTrue(os.path.exists(entry["probe_csv"]) and path.endswith(".json"))
            for key, other in (("src_tree", "def"), ("power_limit_w", "495.00"), ("gpu_uuid", "GPU-2"), ("node", "tupi6")):
                self.assertIsNone(C.lock_cache_get(dict(fields, **{key: other}), tmp), key)
            self.assertIsNone(C.lock_cache_key(dict(fields, gpu_uuid=None)))  # sem identidade completa: sem cache

    def test_calibration_uses_the_workloads_of_the_design_being_run(self):
        catalog = C.load_workloads(C.workload_catalogs())
        design = os.path.join(ROOT, "experiments", "design")
        full = {r["workload_id"] for r in C.read_csv(os.path.join(design, "precision_factorial.csv"))}
        smoke = {r["workload_id"] for r in C.read_csv(os.path.join(design, "precision_factorial_smoke.csv"))}
        self.assertEqual(P.calibration_workloads(P.DEFAULT_WORKLOADS, full, catalog), P.DEFAULT_WORKLOADS)
        self.assertEqual(P.calibration_workloads(P.STRATIFIED_WORKLOADS, smoke, catalog),
                         ["hs3d-unified-smoke", "fl-tti-unified-smoke"])
        self.assertEqual(P.calibration_workloads(P.DEFAULT_WORKLOADS, set(), catalog), P.DEFAULT_WORKLOADS)
        only_hs = {"hs3d-512x512x8-s5000", "hs3d-1024x1024x256-s5000"}
        self.assertEqual(P.calibration_workloads(P.DEFAULT_WORKLOADS, only_hs, catalog), ["hs3d-1024x1024x256-s5000"])

    def test_default_workloads_exist_in_the_catalogs(self):
        catalog = C.load_workloads(C.workload_catalogs())
        for wid in P.DEFAULT_WORKLOADS + P.STRATIFIED_WORKLOADS:
            self.assertIn(wid, catalog)


if __name__ == "__main__":
    unittest.main()
