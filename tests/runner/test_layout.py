#!/usr/bin/env python3
"""Layout dos dados (DEC-041, decisão do usuário): results/raw/<commit7>-<experimento>-<nó>-<UTC>, sem GPU.

  python3 -m pytest tests/runner -q
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "applications", "shared", "stencil"))
import common as C  # noqa: E402

ID = re.compile(r"^[0-9a-f]{7}-[A-Za-z0-9.-]+-[A-Za-z0-9.-]+-\d{8}T\d{6}Z$")


class RawId(unittest.TestCase):
    def test_identifier_has_commit_experiment_node_and_utc(self):
        rid = C.raw_id("factorial-full", node="tupi1", commit="abc1234", stamp="20261110T150203Z")
        self.assertEqual(rid, "abc1234-factorial-full-tupi1-20261110T150203Z")
        self.assertEqual(C.raw_id("error limits/x", node="n", commit="abc1234", stamp="20261110T150203Z"),
                         "abc1234-error-limits-x-n-20261110T150203Z")
        self.assertRegex(C.raw_id("smoke"), r"-smoke-.+-\d{8}T\d{6}Z$")
        self.assertRegex(C.utc_stamp(), r"^\d{8}T\d{6}Z$")

    def test_resume_finds_the_latest_folder_of_the_same_commit_experiment_and_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("abc1234-factorial-full-tupi1-20261110T150203Z", "abc1234-factorial-full-tupi1-20261111T010000Z",
                         "abc1234-factorial-full-tupi10-20261112T000000Z", "abc1234-factorial-full-smoke-tupi1-20261112T000000Z",
                         "abc1234-session-tupi1-20261112T000000Z", "def5678-factorial-full-tupi1-20261112T000000Z"):
                os.makedirs(os.path.join(tmp, name))
            self.assertEqual(C.find_raw(tmp, "abc1234", "factorial-full", "tupi1"),
                             "abc1234-factorial-full-tupi1-20261111T010000Z")
            self.assertIsNone(C.find_raw(tmp, "abc1234", "factorial-smoke", "tupi1"))
            self.assertIsNone(C.find_raw(os.path.join(tmp, "absent"), "abc1234", "factorial-full", "tupi1"))
            out = subprocess.run([sys.executable, os.path.join(ROOT, "applications", "shared", "stencil", "common.py"), "find-raw", tmp,
                                  "abc1234", "factorial-full", "tupi1"], capture_output=True, text=True)
            self.assertEqual(out.stdout.strip(), "abc1234-factorial-full-tupi1-20261111T010000Z")

    def test_design_experiment_comes_from_the_metadata(self):
        self.assertEqual(C.design_experiment(os.path.join(ROOT, "research-logbook", "artifacts", "designs", "precision_factorial.csv")),
                         "factorial-full")
        self.assertEqual(C.design_experiment(os.path.join(ROOT, "research-logbook", "artifacts", "designs", "precision_factorial_smoke.csv")),
                         "factorial-smoke")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(C.design_experiment(os.path.join(tmp, "pilot.csv")), "pilot")

    def test_raw_and_processed_roots(self):
        self.assertEqual(C.RAW_ROOT, os.path.join(ROOT, "results", "raw"))
        self.assertEqual(C.PROCESSED_ROOT, os.path.join(ROOT, "results", "processed"))


if __name__ == "__main__":
    unittest.main()
