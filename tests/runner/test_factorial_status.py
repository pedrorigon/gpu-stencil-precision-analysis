#!/usr/bin/env python3
"""Situação da campanha (STATUS.txt) escrita pelo factorial.sbatch, sem Slurm nem GPU.

  python3 -m pytest tests/runner/test_factorial_status.py -q        (ou: python3 tests/runner/test_factorial_status.py)

Roda o programa em Python da função status() do factorial.sbatch, tirado do próprio arquivo, sobre um desenho e um
runs.csv sintéticos. Fora da trava conta só o veredito da regra de validade (sm_clock em invalid_reasons), na última
tentativa de cada linha: as recusas (códigos 5 e 6) terminam antes da primeira amostra do NVML e não contam (DEC-046,
conferência na tupi4).
"""
import csv
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FACTORIAL = os.path.join(ROOT, "experiments", "runner", "slurm", "factorial.sbatch")


def status_program():
    """O programa entre <<'PY' e PY na função status() do factorial.sbatch."""
    with open(FACTORIAL) as f:
        text = f.read()
    body = text[text.index("status() {"):]
    start = body.index("\n", body.index("<<'PY'")) + 1
    return body[start:body.index("\nPY\n", start)]


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def attempt(order, precision, status, reasons="", clock="True"):
    return {"run_order": str(order), "replicate": "1", "precision": precision, "workload_id": "fl-tti-c248-a16-t0.5",
            "status": status, "contaminated": "False", "sm_clock_as_expected": clock, "invalid_reasons": reasons}


def status_text(design_rows, runs):
    with tempfile.TemporaryDirectory() as tmp:
        design, runs_csv = os.path.join(tmp, "design.csv"), os.path.join(tmp, "runs.csv")
        write_csv(design, [{"run_order": str(i), "replicate": "1"} for i in range(1, design_rows + 1)])
        write_csv(runs_csv, runs)
        p = subprocess.run([sys.executable, "-", design, runs_csv, "837807", "b4c0439"], input=status_program(),
                           capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise AssertionError(p.stderr)
    return p.stdout


class StatusFile(unittest.TestCase):
    def test_refusals_without_nvml_samples_are_not_off_lock(self):
        # Conferência na tupi4 (13/11): as duas recusas (código 6) apareciam como "clock fora da trava 2".
        out = status_text(6, [attempt(1, "fp64", "ok"), attempt(2, "emufp6", "domain_unsupported", "status", "False"),
                              attempt(3, "q32", "ok"), attempt(4, "fp32", "ok"), attempt(5, "fp16nd", "ok"),
                              attempt(6, "emufp4", "domain_unsupported", "status", "False")])
        self.assertIn("linhas: 6 de 6; ok 4; falhas 0", out)
        self.assertIn("réplicas completas: 1 de 1; contaminadas 0; clock fora da trava 0; tentativas refeitas 0", out)
        self.assertIn("última linha: emufp4 fl-tti-c248-a16-t0.5 réplica 1: domain_unsupported", out)

    def test_the_last_attempt_of_each_row_decides_whether_it_is_off_lock(self):
        out = status_text(3, [attempt(1, "fp32", "ok", "sm_clock", "False"),
                              attempt(2, "fp16nd", "ok", "sm_clock;mem_clock", "False"),
                              attempt(3, "q32", "resource_unavailable", "status", "False"),
                              attempt(1, "fp32", "ok")])  # a linha 1 refeita dentro da trava
        self.assertIn("clock fora da trava 1; tentativas refeitas 1", out)


if __name__ == "__main__":
    unittest.main()
