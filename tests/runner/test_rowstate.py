#!/usr/bin/env python3
"""Regra única de validade e estado das linhas do desenho (applications/integration/rowstate.py; DEC-041).

  python3 -m pytest tests/runner -q

Reproduz os defeitos da auditoria de 10/11: falhas que voltavam à fila sem teto (R1), resultados legítimos contados
como falha sob a trava (R2) e execução sem amostra NVML tratada como "fora da trava" (M6).
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "applications", "integration"))
import rowstate as S  # noqa: E402

NV = {"n_samples_in_region": 40, "sm_clock_min_mhz": 2535, "sm_clock_max_mhz": 2535,
      "mem_clock_min_mhz": 10501, "mem_clock_max_mhz": 10501}


class Validity(unittest.TestCase):
    def test_clean_run_is_valid(self):
        self.assertEqual(S.validity("ok", nvml=NV, expect_sm_clock=2535), (True, []))

    def test_clock_off_lock_is_invalid(self):
        nv = dict(NV, sm_clock_min_mhz=2400)
        self.assertEqual(S.validity("ok", nvml=nv, expect_sm_clock=2535), (False, ["sm_clock"]))

    def test_no_samples_is_unknown_not_off_lock(self):
        valid, reasons = S.validity("ok", nvml={"n_samples_in_region": 0}, expect_sm_clock=2535)
        self.assertIsNone(valid)
        self.assertEqual(reasons, ["no_samples"])

    def test_memory_clock_change_is_invalid(self):
        nv = dict(NV, mem_clock_min_mhz=9001)
        self.assertEqual(S.validity("ok", nvml=nv, expect_sm_clock=2535), (False, ["mem_clock"]))

    def test_required_memory_clock_rejects_missing_readback_or_stable_wrong_value(self):
        self.assertEqual(S.validity("ok", nvml=NV, expect_mem_clock=10501), (True, []))
        self.assertEqual(S.validity("ok", nvml=NV, expect_mem_clock=9000), (False, ["mem_clock"]))
        self.assertEqual(S.validity("ok", nvml=dict(NV, mem_clock_min_mhz=None), expect_mem_clock=10501),
                         (False, ["mem_clock"]))

    def test_calibration_tolerance_applies_to_both_clocks(self):
        nv = dict(NV, sm_clock_min_mhz=2520, mem_clock_min_mhz=10486)
        self.assertEqual(S.validity("ok", nvml=nv, expect_sm_clock=2535, expect_mem_clock=10501,
                                    sm_clock_tolerance=15, mem_clock_tolerance=15), (True, []))
        nv.update(sm_clock_min_mhz=2519, mem_clock_min_mhz=10485)
        self.assertEqual(S.validity("ok", nvml=nv, expect_sm_clock=2535, expect_mem_clock=10501,
                                    sm_clock_tolerance=15, mem_clock_tolerance=15), (False, ["sm_clock", "mem_clock"]))

    def test_memory_clock_readout_jitter_is_tolerated(self):
        # grace2, 12/11 (DEC-045): 9.000 e 9.001 MHz na mesma região, com o mesmo tempo da tentativa refeita.
        nv = dict(NV, mem_clock_min_mhz=9000, mem_clock_max_mhz=9001)
        self.assertEqual(S.validity("ok", nvml=nv, expect_sm_clock=2535), (True, []))
        at_limit = dict(NV, mem_clock_min_mhz=10501 - 0.005 * 10501)
        self.assertEqual(S.validity("ok", nvml=at_limit, expect_sm_clock=2535), (True, []))
        beyond = dict(NV, mem_clock_min_mhz=10400)
        self.assertEqual(S.validity("ok", nvml=beyond, expect_sm_clock=2535), (False, ["mem_clock"]))

    def test_short_region_is_invalid(self):
        self.assertEqual(S.validity("ok", nvml=NV, region_s=0.5, min_region_s=2.0), (False, ["region_short"]))
        self.assertEqual(S.validity("ok", nvml=NV, region_s=1.95, min_region_s=2.0), (True, []))

    def test_unknown_concurrency_and_contamination(self):
        self.assertEqual(S.validity("ok", nvml=NV, concurrency_unknown=True), (None, ["concurrency_unknown"]))
        self.assertEqual(S.validity("ok", contaminated=True, concurrency_unknown=True, nvml=NV),
                         (False, ["contaminated", "concurrency_unknown"]))

    def test_outcome_without_nvml_section_is_not_a_clock_failure(self):
        # R2: memória insuficiente devolve result.json sem seção NVML; não é "clock fora da trava".
        valid, reasons = S.validity("resource_unavailable", nvml={}, expect_sm_clock=2535)
        self.assertEqual((valid, reasons), (False, ["status"]))
        self.assertTrue(S.row_done([{"status": "resource_unavailable", "valid": valid}]))


class PowerBudget(unittest.TestCase):
    """DEC-081 (proposta): trava gráfica como teto sob o limite de potência padrão da placa."""
    CAPPED = dict(NV, sm_clock_min_mhz=870, sm_clock_max_mhz=2490, mem_clock_min_mhz=9001, mem_clock_max_mhz=9001,
                  clock_event_reasons_union=0x5, enforced_power_limit_mw=350000)

    def budget(self, nv, **kwargs):
        return S.validity("ok", nvml=nv, expect_sm_clock=2490, expect_mem_clock=9001, sm_clock_tolerance=15,
                          mem_clock_tolerance=15, expect_power_limit_mw=350000, power_budget=True, **kwargs)

    def test_power_capped_region_is_valid_only_under_the_budget(self):
        self.assertEqual(self.budget(self.CAPPED), (True, []))
        self.assertEqual(S.validity("ok", nvml=self.CAPPED, expect_sm_clock=2490, sm_clock_tolerance=15),
                         (False, ["sm_clock"]))

    def test_clock_below_the_ceiling_needs_the_power_cap(self):
        self.assertEqual(self.budget(dict(self.CAPPED, clock_event_reasons_union=0x1)), (False, ["sm_clock"]))
        # tupi2 842898: a dip can outlast the cap's flag while the draw is at the limit.
        self.assertEqual(self.budget(dict(self.CAPPED, clock_event_reasons_union=0x1, power_max_mw=349500)), (True, []))
        self.assertEqual(self.budget(dict(self.CAPPED, clock_event_reasons_union=0x1, power_max_mw=300000)),
                         (False, ["sm_clock"]))
        self.assertEqual(self.budget(dict(self.CAPPED, clock_event_reasons_union=None)),
                         (False, ["sm_clock", "clock_event"]))

    def test_clock_above_the_ceiling_is_invalid(self):
        self.assertEqual(self.budget(dict(self.CAPPED, sm_clock_max_mhz=2520)), (False, ["sm_clock"]))

    def test_thermal_slowdown_and_power_brake_are_invalid(self):
        for mask in (0x24, 0xC, 0x44, 0x84):
            self.assertEqual(self.budget(dict(self.CAPPED, clock_event_reasons_union=mask)), (False, ["clock_event"]))

    def test_budget_holds_only_at_the_calibrated_power_limit(self):
        self.assertEqual(self.budget(dict(self.CAPPED, enforced_power_limit_mw=300000)), (False, ["power_limit"]))

    def test_region_at_the_ceiling_without_events_is_valid(self):
        held = dict(self.CAPPED, sm_clock_min_mhz=2490, clock_event_reasons_union=0)
        self.assertEqual(self.budget(held), (True, []))
        self.assertTrue(S.within_budget(held, 2490, 15))


class Status(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(S.normalize_status("ok"), ("ok", ""))
        self.assertEqual(S.normalize_status("cuda_error", exit_code=3), ("failed", "cuda_error"))
        self.assertEqual(S.normalize_status("ok", exit_code=5), ("resource_unavailable", ""))
        self.assertEqual(S.normalize_status("", exit_code=6), ("domain_unsupported", ""))
        self.assertEqual(S.normalize_status("", timed_out=True), ("timeout", ""))
        # DEC-046: o executor nem lançou o programa; o motivo vai para o detalhe, em vez de só "código None".
        self.assertEqual(S.normalize_status("no_result", launch_error="[Errno 2] No such file or directory: 'x'"),
                         ("failed", "launch_error: [Errno 2] No such file or directory: 'x'"))

    def test_second_treatment_failure_is_final(self):
        prior = [{"status": "timeout", "session": "first"}]
        self.assertEqual(S.finalize_status("timeout", prior), "censored")
        self.assertEqual(S.finalize_status("failed", prior), "failed_final")
        self.assertEqual(S.finalize_status("timeout", [{"status": "ok", "session": "first"}]), "timeout")


class RowDone(unittest.TestCase):
    def test_valid_ok_and_outcomes_close_the_row(self):
        self.assertTrue(S.row_done([{"status": "ok", "valid": True}]))
        self.assertTrue(S.row_done([{"status": "resource_unavailable"}]))
        self.assertFalse(S.attempt_valid({"status": "ok"}))

    def test_instrument_failures_retry_in_two_sessions_at_most(self):
        invalid = {"status": "ok", "valid": False, "session": "first"}
        self.assertFalse(S.row_done([invalid] * 6))
        self.assertTrue(S.row_done([invalid, dict(invalid, session="second")]))


if __name__ == "__main__":
    unittest.main()
