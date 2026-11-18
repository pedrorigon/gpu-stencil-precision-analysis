#!/usr/bin/env python3
"""Medição e acurácia do desenho v2 (DEC-041) no executor, sem GPU nem binários.

  python3 -m pytest tests/runner -q

Repetições internas até a região mínima em toda medição; nas linhas de acurácia, simulação extra depois da região medida
com amostras do campo no mesmo intervalo e stride da referência FP64; evolução do erro por passo; amostras removidas
depois da comparação, com os hashes.
"""
import csv
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "applications", "shared", "stencil"))
import common as C  # noqa: E402
import run_experiment as E  # noqa: E402
import unified_evidence as U  # noqa: E402

HS = {"workload_id": "hs3d-1024x1024x32-s5000", "application": "hotspot3d", "nx": "1024", "ny": "1024", "nz": "32",
      "steps": "5000", "input": "synthetic", "seed": "1", "temp_file": "", "power_file": "", "dt_scale": ""}
FL = {"workload_id": "fl-tti-c120-a16-t0.5", "application": "fletcher", "nx": "120", "ny": "120", "nz": "120",
      "absorb": "16", "dx": "12.5", "dy": "12.5", "dz": "12.5", "dt": "0.001", "tmax": "0.5", "block_x": "32",
      "block_y": "8", "medium": "", "snapshot_copies": "0"}


def campaign(tmp):
    camp = E.UnifiedCampaign.__new__(E.UnifiedCampaign)
    camp.v2 = True
    camp.min_region_s = 2.0
    camp.current_row = None
    camp.build = tmp
    camp.workloads = {HS["workload_id"]: HS, FL["workload_id"]: FL}
    camp.device = "0"
    camp.plat = {"nvml_interval_ms": 20}
    camp.warmup_ms = 0
    camp.host_memory = None
    camp.design_meta = {"accuracy_evolution": {"fraction": 0.1}}
    camp.args = types.SimpleNamespace(evidence_grid=32)
    camp.evidence = U.Evidence.__new__(U.Evidence)
    camp.evidence.camp = camp
    return camp


class StepsAndOptions(unittest.TestCase):
    def test_auto_affinity_uses_allowed_cpus_when_gpu_local_cpu_is_zero(self):
        with mock.patch.object(C, "available_affinity", return_value={0, 2, 3}), \
             mock.patch.object(C, "gpu_local_cpus", return_value={0}), \
             mock.patch.object(C, "performance_cpus", return_value=set()):
            self.assertEqual(C.resolve_cpus("auto", 0), [2, 3])

    def test_fletcher_steps_follow_the_float_division_of_the_binary(self):
        self.assertEqual(C.workload_steps(FL), 500)
        self.assertEqual(C.workload_steps(dict(FL, tmax="0.016")), 16)
        self.assertEqual(C.workload_steps(HS), 5000)

    def test_accuracy_rows_sample_every_tenth_of_the_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = campaign(tmp)
            self.assertEqual(camp.accuracy_options({"workload_id": HS["workload_id"], "application": "hotspot3d"}),
                             ("--post-sample-every", "500", "--state-stride", "32"))
            self.assertEqual(camp.accuracy_options({"workload_id": FL["workload_id"], "application": "fletcher"}),
                             ("--post-sample-every", "50", "--state-stride", "4", "--save-q"))
            # A referência FP64 amostra no mesmo intervalo e stride, no modo validate.
            self.assertEqual(camp.evidence.sample_options(HS), ["--state-every", 500, "--state-stride", 32])

    def test_every_benchmark_run_repeats_up_to_the_minimum_region(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = campaign(tmp)
            with mock.patch.object(C, "executable", return_value="/bin/hotspot3d"):
                cmd = camp.command(HS["workload_id"], "fp32", "out", "id")
                self.assertEqual(cmd[cmd.index("--min-region-s") + 1], "2")
                self.assertNotIn("--max-repetitions", cmd)
                camp.design_meta["max_repetitions"] = 100000
                expanded = camp.command(HS["workload_id"], "fp32", "out", "id")
                self.assertEqual(expanded[expanded.index("--max-repetitions") + 1], "100000")
                validation = camp.command(HS["workload_id"], "fp64", "out", "id", mode="validate")
                self.assertNotIn("--min-region-s", validation)
                self.assertNotIn("--max-repetitions", validation)
                camp.v2 = False
                self.assertNotIn("--min-region-s", camp.command(HS["workload_id"], "fp32", "out", "id"))


def write_samples(directory, name, steps, values, dtype="f64", every=500, stride=32):
    d = Path(directory) / name
    d.mkdir(parents=True)
    for step in steps:
        (d / f"step_{step:08d}.bin").write_bytes(bytes([values.get(step, 0)]) * 8)
    (d / "manifest.json").write_text(json.dumps({"nx": 4, "ny": 4, "nz": 4, "stride": stride, "every": every,
                                                 "steps": steps, "dtype": dtype, "dt": 0.5}))


def fake_compare(build, ref, ref_dtype, cand, cand_dtype, out):
    a, b = Path(ref).read_bytes()[0], Path(cand).read_bytes()[0]
    Path(out).write_text("{}")
    return {"n": 1, "n_compared": 1, "max_abs_error": abs(a - b), "bitwise_equal": a == b}


class ErrorEvolution(unittest.TestCase):
    def test_each_sample_is_compared_with_the_reference_at_the_same_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_samples(Path(tmp, "ref"), "states", [0, 500, 1000], {})
            write_samples(Path(tmp, "cand"), "states", [0, 500, 1000], {500: 1, 1000: 3})
            status, rows = U.error_evolution(tmp, "hotspot3d", Path(tmp, "ref"), Path(tmp, "cand"), fake_compare)
            self.assertEqual(status, "ok")
            self.assertEqual([(r["step"], r["max_abs_error"], r["time_s"]) for r in rows],
                             [(0, 0, 0.0), (500, 1, 250.0), (1000, 3, 500.0)])
            self.assertEqual({r["field"] for r in rows}, {"temperature"})
            self.assertFalse(list(Path(tmp, "cand", "states").glob("compare_*.json")))

    def test_fletcher_compares_p_and_q(self):
        with tempfile.TemporaryDirectory() as tmp:
            for side in ("ref", "cand"):
                write_samples(Path(tmp, side), "states", [50, 100], {}, every=50)
                write_samples(Path(tmp, side), "states_q", [50, 100], {}, every=50)
            status, rows = U.error_evolution(tmp, "fletcher", Path(tmp, "ref"), Path(tmp, "cand"), fake_compare)
            self.assertEqual((status, [r["field"] for r in rows]), ("ok", ["p", "p", "q", "q"]))

    def test_mismatches_and_missing_references_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_samples(Path(tmp, "cand"), "states", [0, 500], {})
            self.assertEqual(U.error_evolution(tmp, "hotspot3d", Path(tmp, "ref"), Path(tmp, "cand"), fake_compare)[0],
                             "reference_missing")
            write_samples(Path(tmp, "ref"), "states", [0, 500], {}, stride=16)
            self.assertEqual(U.error_evolution(tmp, "hotspot3d", Path(tmp, "ref"), Path(tmp, "cand"), fake_compare)[0],
                             "manifest_mismatch")

    def test_samples_leave_their_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_samples(tmp, "states", [0, 500], {500: 2})
            U.drop_samples(tmp)
            self.assertEqual(sorted(p.name for p in Path(tmp, "states").iterdir()), ["manifest.json"])
            lines = Path(tmp, "states.sha256").read_text().splitlines()
            self.assertEqual([line.split()[1] for line in lines], ["states/step_00000000.bin", "states/step_00000500.bin"])


class EvolutionFile(unittest.TestCase):
    def test_accuracy_row_writes_evolution_csv_and_checksum_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = campaign(tmp)
            camp.dir = tmp
            camp.evidence.refs = {HS["workload_id"]: {"status": "ok", "run_dir": "references/hs/a1"}}
            write_samples(Path(tmp, "references/hs/a1"), "states", [0, 500], {})
            run = Path(tmp, "runs", "0001")
            write_samples(run, "states", [0, 500], {500: 1})
            row = {"run_order": "1", "replicate": "1", "application": "hotspot3d", "precision": "fp16",
                   "workload_id": HS["workload_id"], "rounding_seed": "7", "accuracy": "1"}
            original = C.compare_flat
            C.compare_flat = fake_compare
            try:
                fields = camp.evolution(row, {"status": "ok"}, run, {"output": {"post_checksum_equal": True}})
            finally:
                C.compare_flat = original
            self.assertEqual(fields, {"evolution_status": "ok", "evolution_rows": 2, "acc_checksum_match": True})
            with open(run / "evolution.csv", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([(r["step"], r["max_abs_error"], r["precision"]) for r in rows],
                             [("0", "0", "fp16"), ("500", "1", "fp16")])
            self.assertTrue((run / "states.sha256").exists())
            # Linha sem acurácia: as mesmas colunas, vazias (runs.csv tem cabeçalho fixo).
            self.assertEqual(camp.evolution(dict(row, accuracy="0"), {"status": "ok"}, run, {}),
                             {"evolution_status": "", "evolution_rows": "", "acc_checksum_match": ""})


class KeptSamples(unittest.TestCase):
    """Desenho de validação das estratégias (DEC-045): as amostras da réplica 1 ficam em fields/, que a cópia final leva,
    para os vídeos; as das outras réplicas e as dos demais desenhos são removidas, como antes (só os hashes ficam)."""

    ROW = {"run_order": "1", "replicate": "1", "application": "fletcher", "precision": "fp16s",
           "workload_id": FL["workload_id"], "rounding_seed": "7", "accuracy": "1"}

    def evolve(self, tmp, replicate, policy):
        camp = campaign(tmp)
        camp.dir = tmp
        if policy is not None:
            camp.design_meta = dict(camp.design_meta, field_samples={"retain": policy})
        camp.evidence.refs = {FL["workload_id"]: {"status": "ok", "run_dir": "references/fl/a1"}}
        for name in ("states", "states_q"):
            write_samples(Path(tmp, "references/fl/a1"), name, [50, 100], {}, every=50)
        run = Path(tmp, "runs", f"000{replicate}")
        for name in ("states", "states_q"):
            write_samples(run, name, [50, 100], {100: 2}, every=50)
        with mock.patch.object(C, "compare_flat", fake_compare):
            fields = camp.evolution(dict(self.ROW, replicate=str(replicate)), {"status": "ok"}, run, {})
        self.assertEqual(fields["evolution_rows"], 4)
        return run

    def test_first_replicate_samples_stay_in_fields_with_their_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = self.evolve(tmp, 1, "first_replicate")
            for name in ("states", "states_q"):
                kept = run / "fields" / name
                self.assertEqual(sorted(p.name for p in kept.iterdir()),
                                 ["manifest.json", "step_00000050.bin", "step_00000100.bin"])
                self.assertTrue((run / name).is_symlink())
                self.assertEqual(os.readlink(run / name), os.path.join("fields", name))
                hashes = dict(reversed(line.split("  ")) for line in (run / f"{name}.sha256").read_text().splitlines())
                self.assertEqual(hashes[f"{name}/step_00000100.bin"], C.sha256(str(kept / "step_00000100.bin")))
            self.assertTrue((run / "evolution.csv").exists())

    def test_other_replicates_and_other_designs_keep_only_the_hashes(self):
        for replicate, policy in ((2, "first_replicate"), (1, None), (1, "")):
            with tempfile.TemporaryDirectory() as tmp:
                run = self.evolve(tmp, replicate, policy)
                self.assertFalse((run / "fields").exists(), (replicate, policy))
                self.assertEqual(sorted(p.name for p in (run / "states").iterdir()), ["manifest.json"])
                self.assertEqual(len((run / "states_q.sha256").read_text().splitlines()), 2)

    def test_keep_and_drop_record_the_same_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for side in ("drop", "keep"):
                write_samples(Path(tmp, side), "states", [0, 500], {500: 2})
            U.drop_samples(Path(tmp, "drop"))
            U.keep_samples(Path(tmp, "keep"))
            self.assertEqual(Path(tmp, "drop", "states.sha256").read_text(), Path(tmp, "keep", "states.sha256").read_text())
            self.assertEqual(U.hash_samples(Path(tmp, "keep")), {})  # pasta já movida: o link não é amostra nova


class OptionalSteps(unittest.TestCase):
    def test_sentinel_reserves_its_known_duration_and_never_stops_the_session(self):
        # Defeito da validação na tupi1 (10/11): a sentinela reservava o tempo-limite inteiro (1.800 s) e, numa sessão de
        # retomada curta, a checagem criava o arquivo de parada: a sessão terminava sem medir nada.
        with tempfile.TemporaryDirectory() as tmp:
            camp = E.UnifiedCampaign.__new__(E.UnifiedCampaign)
            camp.args = types.SimpleNamespace(stop_file=os.path.join(tmp, "STOP"))
            camp.stop_margin = 120
            camp.timeout = 1800
            camp.costs = {("hotspot3d", "fp32", "hs3d-unified-smoke"): 0.5}
            camp.workloads = {"hs3d-unified-smoke": {"application": "hotspot3d"}}
            camp.sentinel_spec = {"workload_id": "hs3d-unified-smoke", "precision": "fp32"}
            self.assertAlmostEqual(camp.sentinel_budget(), 1.5 * 0.5 + 60)
            with mock.patch.dict(os.environ, {"STENCIL_JOB_END_EPOCH": str(E.time.time() + 600)}):
                self.assertTrue(camp.fits(camp.sentinel_budget()))
                self.assertFalse(camp.fits(camp.timeout))              # não cabe, mas...
                self.assertFalse(os.path.exists(camp.args.stop_file))  # ...nada pede a parada


class StopRequest(unittest.TestCase):
    """Defeito da validação na tupi1 (10/11): uma cópia de trabalho nova não tem data/, e o pedido de parada por falta de
    tempo derrubava a sessão com FileNotFoundError em data/STOP, antes de medir."""

    @staticmethod
    def campaign(stop_file):
        camp = E.UnifiedCampaign.__new__(E.UnifiedCampaign)
        camp.args = types.SimpleNamespace(stop_file=stop_file)
        camp.stop_margin = 120
        return camp

    def test_the_missing_folder_of_the_stop_file_is_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = self.campaign(os.path.join(tmp, "data", "STOP"))
            with mock.patch.dict(os.environ, {"STENCIL_JOB_END_EPOCH": str(E.time.time() + 600)}):
                self.assertTrue(camp.should_stop(1800))
            self.assertTrue(os.path.exists(camp.args.stop_file))

    def test_a_stop_file_that_cannot_be_created_still_stops_without_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "bloqueio"), "w").close()  # um arquivo no lugar da pasta
            camp = self.campaign(os.path.join(tmp, "bloqueio", "STOP"))
            with mock.patch.dict(os.environ, {"STENCIL_JOB_END_EPOCH": str(E.time.time() + 600)}), \
                    mock.patch.object(E.R, "log") as log:
                self.assertTrue(camp.should_stop(1800))
            self.assertIn("não criado", log.call_args[0][0])


class TestedBinaries(unittest.TestCase):
    def test_measured_binaries_must_be_the_tested_ones(self):
        # Achado P1 (DEC-041): o executor compara os binários que congela com o SHA-256 gravado logo depois da suíte.
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp, "build")
            (build / "fletcher_fp16s").mkdir(parents=True)
            (build / "hotspot3d").write_bytes(b"hs")
            (build / "fletcher_fp16s" / "fletcher_CUDA").write_bytes(b"fl")
            hashes = {"hotspot3d:fp32": C.sha256(str(build / "hotspot3d")),
                      "fletcher:fp16s": C.sha256(str(build / "fletcher_fp16s" / "fletcher_CUDA"))}
            listing = Path(tmp, "tested_binaries.sha256")
            listing.write_text(f"{hashes['hotspot3d:fp32']}  ./hotspot3d\n{hashes['fletcher:fp16s']}  ./fletcher_fp16s/fletcher_CUDA\n")
            with mock.patch.dict(os.environ, {"STENCIL_TESTED_BINARIES": str(listing)}):
                self.assertEqual(E.UnifiedCampaign.tested_binaries(build, hashes)["checked"], 2)
                listing.write_text(f"{'0' * 64}  ./hotspot3d\n")
                with self.assertRaises(SystemExit):
                    E.UnifiedCampaign.tested_binaries(build, hashes)
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("STENCIL_TESTED_BINARIES", None)
                self.assertEqual(E.UnifiedCampaign.tested_binaries(build, hashes)["checked"], 0)


if __name__ == "__main__":
    unittest.main()
