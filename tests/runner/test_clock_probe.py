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

    def test_default_workloads_exist_in_the_catalogs(self):
        catalog = C.load_workloads(C.workload_catalogs())
        for wid in P.DEFAULT_WORKLOADS + P.STRATIFIED_WORKLOADS:
            self.assertIn(wid, catalog)


if __name__ == "__main__":
    unittest.main()
