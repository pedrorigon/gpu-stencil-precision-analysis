#!/usr/bin/env python3
"""Sentinela do desenho v2 e falhas de lançamento no executor, sem GPU (DEC-046: desvios da conferência na tupi4).

  python3 -m pytest tests/runner/test_sentinel.py -q        (ou: python3 tests/runner/test_sentinel.py)

O binário da sentinela entra nos binários da campanha (conferidos contra os testados, congelados e medidos de lá) mesmo
quando nenhuma linha selecionada é da aplicação dela, e um binário ausente para a campanha antes de medir. Um lançamento
que falha grava o motivo na linha da sentinela, no log e nas linhas do desenho, em vez de só "código None". A sentinela
de cada desenho versionado é de uma aplicação do próprio desenho.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "applications", "shared", "stencil"))
import common as C  # noqa: E402
import run_campaign as R  # noqa: E402
import run_experiment as E  # noqa: E402

DESIGN_DIR = os.path.join(ROOT, "research-logbook", "artifacts", "designs")
ACCEPTANCE = "precision_factorial_acceptance"
VERSIONED = ("precision_factorial", "precision_factorial_smoke", "precision_factorial_validation", ACCEPTANCE)
HOTSPOT_SENTINEL = {"workload_id": "hs3d-512x512x8-s5000", "precision": "fp32"}
FLETCHER_SENTINEL = {"workload_id": "fl-tti-c248-a16-t0.5", "precision": "fp32"}
LAUNCH_ERROR = "[Errno 2] No such file or directory: '/work/results/raw/c/binaries/hotspot3d'"


def fletcher_only_design(tmp, sentinel):
    """O desenho da conferência (só Fletcher) com a sentinela dada, numa pasta temporária."""
    design = os.path.join(tmp, ACCEPTANCE + ".csv")
    shutil.copy2(os.path.join(DESIGN_DIR, ACCEPTANCE + ".csv"), design)
    with open(os.path.join(DESIGN_DIR, ACCEPTANCE + ".meta.json")) as f:
        meta = json.load(f)
    meta["sentinel"] = sentinel
    with open(os.path.join(tmp, ACCEPTANCE + ".meta.json"), "w") as f:
        json.dump(meta, f)
    return design


def fake_build(tmp, pairs):
    """Build com executáveis vazios para os pares (aplicação, estratégia): o executor só confere que existem."""
    build = os.path.join(tmp, "build")
    for app, precision in pairs:
        exe = Path(C.executable(build, app, precision))
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text("#!/bin/sh\n")
        exe.chmod(0o755)
    return build


def design_pairs(design):
    return {(r["application"], r["precision"]) for r in C.read_csv(design)}


def unified_campaign(design, build):
    return E.UnifiedCampaign(R.argument_parser().parse_args(["--design", design, "--build-dir", build, "--dry-run"]))


def launch_failure(cmd, run_dir, timeout_s, env, cpus=None):
    """O que C.run_process devolve quando o executável não existe (OSError no lançamento)."""
    os.makedirs(run_dir, exist_ok=True)
    return {"command": cmd, "exit_code": None, "timed_out": False, "launch_error": LAUNCH_ERROR, "cpus": cpus,
            "start_utc": "2026-11-14T01:47:36.723+00:00", "end_utc": "2026-11-14T01:47:36.726+00:00",
            "runner_wall_s": 0.002}


class SentinelBinary(unittest.TestCase):
    def test_the_sentinel_binary_joins_the_campaign_binaries_without_rows_of_its_application(self):
        # Conferência na tupi4 (13/11): desenho só com Fletcher e sentinela do HotSpot3D, que não entrava na cópia.
        with tempfile.TemporaryDirectory() as tmp:
            design = fletcher_only_design(tmp, HOTSPOT_SENTINEL)
            build = fake_build(tmp, design_pairs(design) | {("hotspot3d", "fp32")})
            camp = unified_campaign(design, build)
            self.assertEqual({r["application"] for r in camp.rows}, {"fletcher"})
            self.assertEqual(camp.exes["hotspot3d:fp32"], os.path.join(build, "hotspot3d"))

    def test_a_missing_sentinel_binary_stops_the_campaign_before_measuring(self):
        with tempfile.TemporaryDirectory() as tmp:
            design = fletcher_only_design(tmp, HOTSPOT_SENTINEL)
            build = fake_build(tmp, design_pairs(design))
            with self.assertRaises(SystemExit) as stop:
                unified_campaign(design, build)
        self.assertIn("binário da sentinela não encontrado: " + os.path.join(build, "hotspot3d"), str(stop.exception))

    def test_a_sentinel_of_a_design_application_adds_no_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            design = fletcher_only_design(tmp, FLETCHER_SENTINEL)
            pairs = design_pairs(design)
            camp = unified_campaign(design, fake_build(tmp, pairs))
        self.assertEqual(set(camp.exes), {f"{app}:{precision}" for app, precision in pairs})

    def test_a_sentinel_outside_the_catalog_adds_no_binary(self):
        # Fora do catálogo, a sentinela não roda (sentinel() devolve None): não há binário a congelar.
        with tempfile.TemporaryDirectory() as tmp:
            design = fletcher_only_design(tmp, {"workload_id": "fora-do-catalogo", "precision": "fp32"})
            pairs = design_pairs(design)
            camp = unified_campaign(design, fake_build(tmp, pairs))
        self.assertEqual(set(camp.exes), {f"{app}:{precision}" for app, precision in pairs})


class LaunchFailures(unittest.TestCase):
    @staticmethod
    def sentinel_campaign(tmp):
        camp = E.UnifiedCampaign.__new__(E.UnifiedCampaign)
        camp.sentinel_spec = HOTSPOT_SENTINEL
        camp.workloads = C.load_workloads(C.workload_catalogs())
        camp.dir, camp.session, camp.id = tmp, 1, "c"
        camp.uuid, camp.timeout, camp.env, camp.cpus = None, 1800, {}, None
        camp.plat, camp.min_region_s = {}, 2.0
        camp.command = lambda *args, **kwargs: ["/work/results/raw/c/binaries/hotspot3d"]
        return camp

    def test_the_sentinel_records_why_it_was_not_launched(self):
        printed = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            camp = self.sentinel_campaign(tmp)
            with mock.patch.object(C, "run_process", launch_failure), \
                    mock.patch.object(C, "compute_apps", return_value=[]), contextlib.redirect_stdout(printed):
                row = camp.sentinel("start")
            saved = C.read_csv(os.path.join(tmp, "sentinels.csv"))
        detail = "launch_error: " + LAUNCH_ERROR
        self.assertEqual((row["status"], row["failure_detail"], row["exit_code"]), ("failed", detail, None))
        self.assertEqual([(s["status"], s["failure_detail"]) for s in saved], [("failed", detail)])
        self.assertIn(f"sentinela s1 start: código None ({detail}), por simulação", printed.getvalue())

    def test_a_design_row_records_why_it_was_not_launched(self):
        row = {"run_order": "3", "replicate": "1", "application": "hotspot3d", "precision": "fp32",
               "workload_id": HOTSPOT_SENTINEL["workload_id"], "accuracy": "0"}
        with tempfile.TemporaryDirectory() as tmp:
            camp = R.Campaign.__new__(R.Campaign)
            camp.id, camp.dir, camp.uuid, camp.host = "c", tmp, None, "tupi4"
            camp.plat, camp.timeout, camp.env, camp.cpus = {}, 1800, {}, None
            camp.refs, camp.keep_max = {}, 0
            camp.command = lambda *args, **kwargs: ["/work/results/raw/c/binaries/hotspot3d"]
            with mock.patch.object(C, "wait_for_exclusive_gpu", return_value=([], 0.0)), \
                    mock.patch.object(C, "wait_for_temperature", return_value=(None, 0.0)), \
                    mock.patch.object(C, "load_average_1m", return_value=""), \
                    mock.patch.object(C, "compute_apps", return_value=[]), \
                    mock.patch.object(C, "run_process", launch_failure), contextlib.redirect_stdout(io.StringIO()):
                out = camp.attempt(row, 1)
        self.assertEqual((out["status"], out["failure_detail"], out["exit_code"]),
                         ("failed", "launch_error: " + LAUNCH_ERROR, None))


class VersionedDesigns(unittest.TestCase):
    def test_the_sentinel_of_every_versioned_design_is_of_one_of_its_applications(self):
        workloads = C.load_workloads(C.workload_catalogs())
        for name in VERSIONED:
            with self.subTest(name):
                with open(os.path.join(DESIGN_DIR, name + ".meta.json")) as f:
                    sentinel = json.load(f)["sentinel"]
                applications = {app for app, _ in design_pairs(os.path.join(DESIGN_DIR, name + ".csv"))}
                self.assertIn(workloads[sentinel["workload_id"]]["application"], applications)


if __name__ == "__main__":
    unittest.main()
