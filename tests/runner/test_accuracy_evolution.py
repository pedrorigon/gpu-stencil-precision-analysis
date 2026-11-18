#!/usr/bin/env python3
"""accuracy_evolution.py no experimento unificado (DEC-039), sem GPU: as execuções e comparações são trocadas por falsas.

  python3 -m pytest tests/runner -q        (ou: python3 tests/runner/test_accuracy_evolution.py)

Confere: o catálogo inteiro é aceito (estratégias novas, como tc16); --rounding-seed vai para as candidatas e não para a
referência FP64; uma estratégia sem o domínio (código 6) ou que falha não interrompe as demais, e cada uma tem o seu
resultado em strategies.csv; o código de saída é 1 só quando alguma falhou de fato.
"""
import csv
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "applications", "shared", "stencil"))
import accuracy_evolution as A  # noqa: E402
import common as C  # noqa: E402

CATALOG = os.path.join(ROOT, "applications", "hotspot3d", "workloads", "workloads_smoke.csv")  # hs3d-unified-smoke: 24³, 16 passos
STEPS = [0, 8, 16]


def fake_runs(codes, calls):
    """run_process falso: grava checkpoints e result.json como o binário; o código de saída vem de codes[estratégia]."""
    def run_process(cmd, outdir, timeout, env, cpus=None):
        precision = cmd[cmd.index("--precision") + 1]
        calls.append(cmd)
        code = codes.get(precision, 0)
        os.makedirs(os.path.join(outdir, "checkpoints"), exist_ok=True)
        for s in STEPS:
            with open(os.path.join(outdir, "checkpoints", f"step_{s:08d}.bin"), "wb") as f:
                f.write(f"{precision}:{s}".encode())
        if code == 0:
            with open(os.path.join(outdir, "result.json"), "w") as f:
                json.dump({"output": {"checkpoint_steps": STEPS}}, f)
        return {"exit_code": code}
    return run_process


def run_main(precisions, codes):
    calls = []
    with tempfile.TemporaryDirectory() as d:
        build, out = os.path.join(d, "build"), os.path.join(d, "out")
        os.makedirs(build)
        with open(os.path.join(build, "hotspot3d"), "w") as f:
            f.write("binário falso")
        argv = ["accuracy_evolution.py", "--build-dir", build, "--workload-id", "hs3d-unified-smoke", "--workloads", CATALOG,
                "--precisions", precisions, "--checkpoint-every", "8", "--keep-final", "--output-root", out,
                "--campaign-id", "a2", "--device", "0", "--rounding-seed", "260723312"]
        patches = [mock.patch.object(sys, "argv", argv),
                   mock.patch.object(C, "run_process", fake_runs(codes, calls)),
                   mock.patch.object(C, "compare_states", lambda *a: {"relative_l2_error": 0.5, "max_abs_error": 0.1}),
                   mock.patch.object(C, "collect_environment", lambda *a: None),
                   mock.patch.object(C, "device_uuid", lambda *a: "GPU-teste"),
                   mock.patch.object(C, "git_state", lambda *a: {}),
                   mock.patch.object(C, "build_git_info", lambda *a: {}),
                   mock.patch.object(C, "environment_identity", lambda *a: {})]
        for p in patches:
            p.start()
        try:
            code = A.main()
        finally:
            for p in patches:
                p.stop()
        camp = os.path.join(out, "a2")
        with open(os.path.join(camp, "strategies.csv")) as f:
            outcomes = {r["precision"]: r for r in csv.DictReader(f)}
        with open(os.path.join(camp, "accuracy_evolution.csv")) as f:
            compared = sorted({r["precision"] for r in csv.DictReader(f)})
        meta = C.load_json(os.path.join(camp, "campaign.json"))
        fields = sorted(os.listdir(os.path.join(camp, "fields")))
        leftovers = os.path.exists(os.path.join(camp, "tc16", "checkpoints"))
    return code, calls, outcomes, compared, meta, fields, leftovers


class UnifiedAccuracyEvolution(unittest.TestCase):
    def test_new_strategies_seed_and_an_unsupported_domain(self):
        code, calls, outcomes, compared, meta, fields, leftovers = run_main("fp32,tc16,fp16dsr", {"tc16": 6})
        self.assertEqual(code, 0)  # domínio fora do alcance é resultado, não falha
        self.assertEqual({p: o["status"] for p, o in outcomes.items()},
                         {"fp32": "ok", "tc16": "domain_unsupported", "fp16dsr": "ok"})
        self.assertEqual(compared, ["fp16dsr", "fp32"])
        self.assertEqual(meta["rounding_seed"], 260723312)
        reference, *candidates = calls
        self.assertNotIn("--rounding-seed", reference)
        for cmd in candidates:
            self.assertEqual(cmd[cmd.index("--rounding-seed") + 1], "260723312")
        self.assertEqual(fields, ["fp16dsr.bin", "fp32.bin", "fp64.bin"])  # --keep-final, sem a que não rodou
        self.assertFalse(leftovers, "checkpoints de uma execução incompleta não podem ficar no disco")

    def test_a_failure_is_reported_and_does_not_stop_the_others(self):
        code, calls, outcomes, compared, *_ = run_main("tc16,fp32,q8dsr", {"tc16": 1})
        self.assertEqual(code, 1)
        self.assertEqual(outcomes["tc16"]["status"], "failed")
        self.assertEqual(compared, ["fp32", "q8dsr"])
        self.assertEqual(len(calls), 4)  # referência e as três candidatas

    def test_reference_in_the_list_is_not_run_again(self):
        """A lista do experimento unificado inclui fp64: rodá-lo como candidata apagava os checkpoints da referência."""
        code, calls, outcomes, compared, _, fields, _ = run_main("fp64,fp32,q8dsr", {})
        self.assertEqual(code, 0)
        self.assertEqual(sorted(outcomes), ["fp32", "q8dsr"])
        self.assertEqual([c[c.index("--precision") + 1] for c in calls], ["fp64", "fp32", "q8dsr"])
        self.assertEqual(fields, ["fp32.bin", "fp64.bin", "q8dsr.bin"])

    def test_unknown_strategy_is_refused(self):
        with self.assertRaises(SystemExit):
            run_main("fp32,naoexiste", {})


if __name__ == "__main__":
    unittest.main()
