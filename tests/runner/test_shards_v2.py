#!/usr/bin/env python3
"""Cadeia de jobs com o desenho v2 (DEC-041): sem passadas de evidência e consolidação pela união das colunas.

  python3 -m pytest tests/runner -q
"""
import csv
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "experiments", "runner", "slurm"))
import shards as S  # noqa: E402

_spec = importlib.util.spec_from_file_location("test_shards_base", os.path.join(os.path.dirname(__file__), "test_shards.py"))
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)


class V2Steps(unittest.TestCase):
    def test_v2_design_has_no_evidence_steps(self):
        rows = base.design(blocks=1)
        progress = {"setup_done": True, "done": set(), "validated": set(), "evidence": False}
        self.assertEqual({k for k, _ in S.pending_steps(rows, progress)}, {"timed"})
        progress["evidence"] = True
        self.assertIn("evidence", {k for k, _ in S.pending_steps(rows, progress)})

    def test_phases_come_from_the_design_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "d.csv")
            open(path, "w").close()
            self.assertIsNone(S.design_phases(path))
            with open(os.path.join(tmp, "d.meta.json"), "w") as f:
                json.dump({"schema": "unified_stencil_experiment/2", "phases": ["references", "randomized_performance"]}, f)
            self.assertEqual(S.design_phases(path), {"references", "randomized_performance"})
            with open(os.path.join(tmp, "d.meta.json"), "w") as f:
                json.dump({"schema": "unified_stencil_experiment/1"}, f)
            self.assertIsNone(S.design_phases(path))


class V2Consolidate(unittest.TestCase):
    def test_columns_sentinels_and_error_evolution_are_merged(self):
        with tempfile.TemporaryDirectory() as tmp:
            backups = []
            for node, extra in (("n1", True), ("n2", False)):
                raw = os.path.join(tmp, node, "work", "results", "raw")
                camp = base.campaign(raw, timed=("1", "2"), validated=("1", "2"))
                runs = os.path.join(camp, "runs.csv")
                rows = S.read_csv(runs)
                if extra:  # uma campanha com uma coluna a mais: P5, a coluna não pode sumir na consolidação
                    with open(runs, "w", newline="") as f:
                        w = csv.DictWriter(f, fieldnames=[*rows[0], "valid"])
                        w.writeheader()
                        w.writerows(dict(r, valid="True") for r in rows)
                    with open(os.path.join(camp, "sentinels.csv"), "w") as f:
                        f.write("session,tag,kernel_time_per_sim_s\n1,start,0.5\n")
                    os.makedirs(os.path.join(camp, "runs", "0001_a1_fp32_w1"), exist_ok=True)
                    with open(os.path.join(camp, "runs", "0001_a1_fp32_w1", "evolution.csv"), "w") as f:
                        f.write("step,relative_l2_error\n500,1e-6\n1000,2e-6\n")
                S.write_json(os.path.join(camp, "campaign.json"), {
                    "design_file": "experiments/design/precision_factorial.csv", "design_sha256": "d", "hostname": node,
                    "git": {"commit": "c"}, "sessions": [{"start_utc": "s", "end_utc": "e"}]})
                # Registro de outra ferramenta no mesmo results/raw (diagnóstico de interferência): fica fora das campanhas.
                other = os.path.join(raw, "abc1234-interference-" + node + "-20261111T000000Z")
                os.makedirs(other, exist_ok=True)
                S.write_json(os.path.join(other, "campaign.json"), {"campaign_id": "x", "kind": "interference"})
                with open(os.path.join(camp, "MANIFEST.sha256"), "w") as f:
                    for rel, digest in sorted(base.tree(camp).items()):
                        if rel != "MANIFEST.sha256":
                            f.write(f"{digest}  {rel}\n")
                backup = os.path.join(tmp, "home", node)
                p = subprocess.run(["bash", base.COPY, "part", raw, os.path.join(backup, "parts"),
                                    os.path.join(backup, "m"), "t"], capture_output=True, text=True)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                backups.append(backup)
            into = os.path.join(tmp, "merged")
            with self.assertRaises(SystemExit) as end:
                S.main(["consolidate", *backups, "--into", into])
            self.assertEqual(end.exception.code, 0)
            merged = S.read_csv(os.path.join(into, "runs_all.csv"))
            self.assertIn("valid", merged[0])
            self.assertEqual(sorted({r["node"] for r in merged}), ["n1", "n2"])
            self.assertEqual(len(S.read_csv(os.path.join(into, "sentinels_all.csv"))), 1)
            evolution = S.read_csv(os.path.join(into, "evolution_all.csv"))
            self.assertEqual([e["step"] for e in evolution], ["500", "1000"])
            self.assertEqual(evolution[0]["run_dir"], os.path.join("runs", "0001_a1_fp32_w1"))
            report = S.load_json(os.path.join(into, "consolidation.json"))
            self.assertTrue(all(len(n["other_records"]) == 1 for n in report["nodes"].values()))
            # Produto processado (DEC-041): inputs.json com as origens de cada nó.
            inputs = S.load_json(os.path.join(into, "inputs.json"))
            self.assertEqual(sorted(x["node"] for x in inputs["sources"]), ["n1", "n2"])
            self.assertTrue(all(x["campaigns"] for x in inputs["sources"]))


if __name__ == "__main__":
    unittest.main()
