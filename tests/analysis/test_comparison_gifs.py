#!/usr/bin/env python3
"""Check decoded values and synchronized GIF evidence without a GPU or remote deck."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis"))
import render_comparison_gifs as G


class ComparisonGifs(unittest.TestCase):
    def fixture(self, root):
        campaign = root / "data/raw/samples"
        manifest = dict(dtype="f32", field="p", nx=2, ny=2, nz=2,
                        source_x=1, source_y=1, source_z=1, dx=1, dy=1, dz=1,
                        dt=.01, steps=[1, 2])
        for precision in ("fp64", "dw32", "fp32", "q32"):
            d = campaign / precision / "states"
            d.mkdir(parents=True)
            (d / "manifest.json").write_text(json.dumps(manifest))
            for step in manifest["steps"]:
                a = np.zeros(20, dtype=np.float32)
                a[4:8] = [step * .01, 0, -.01, .02]
                if precision == "q32":
                    a[4] = np.nan
                a.tofile(d / f"step_{step:08d}.bin")
        d = root / "results/samples"
        d.mkdir(parents=True)
        (d / "videos_manifest.json").write_text(json.dumps({"value_scale": {"vmax": 1, "linear": .001}}))
        return campaign

    def invoke(self, campaign, out, *extra):
        return subprocess.run([sys.executable, str(ROOT / "analysis/render_comparison_gifs.py"),
                               str(campaign), str(out), "--panel", "32", "--stride", "1",
                               "--only", "comparison_64_32_bits", *extra],
                              capture_output=True, text=True, timeout=30)

    def test_native_formats_include_subnormals_and_specials(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "values.bin"
            np.array([0, 1, 0x3C00], dtype=np.uint16).tofile(p)
            np.testing.assert_array_equal(G.read_values(p, "f16", 2, 1), [2**-24, 1])
            np.array([1, 0x3F80], dtype=np.uint16).tofile(p)
            np.testing.assert_array_equal(G.read_values(p, "bf16", 2, 0), [2**-133, 1])
            np.array([0x7F], dtype=np.uint8).tofile(p)
            self.assertTrue(np.isnan(G.read_values(p, "e4m3", 1, 0)[0]))
            np.array([0x7C], dtype=np.uint8).tofile(p)
            self.assertTrue(np.isinf(G.read_values(p, "e5m2", 1, 0)[0]))

    def test_animation_keeps_frames_palette_nonfinites_and_panel_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = self.invoke(self.fixture(root), root / "out")
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            with Image.open(root / "out/comparison_64_32_bits.gif") as im:
                self.assertEqual((im.n_frames, im.size), (2, (152, 96)))
                self.assertIn(3, np.unique(np.asarray(im)))  # magenta nonfinite marker
                self.assertEqual(tuple(im.getpalette()[9:12]), (255, 0, 255))
                im.seek(1)
                self.assertEqual(im.info["duration"], 1800)
            groups = json.loads((root / "out/groups.json").read_text())
            self.assertEqual(groups["groups"]["comparison_64_32_bits"]["ids"], ["fp64", "dw32", "fp32", "q32"])

    def test_mismatched_physical_times_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); campaign = self.fixture(root)
            p = campaign / "fp32/states/manifest.json"
            m = json.loads(p.read_text());m["dt"] = .02;p.write_text(json.dumps(m))
            result = self.invoke(campaign, root / "out")
            self.assertEqual(result.returncode, 2)
            self.assertIn("difere da referência", result.stderr)

    def test_invalid_palette_and_stride_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            for option, value in (("--levels", "126"), ("--levels", "40"), ("--stride", "0"), ("--fps", "0")):
                result = self.invoke(Path(d) / "missing", Path(d) / "out", option, value)
                self.assertEqual(result.returncode, 2, result.stderr)


if __name__ == "__main__":
    unittest.main()
