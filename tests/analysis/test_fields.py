"""Check field formats, coordinate matching and paired quantiles without a GPU."""
import json
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "analysis"))
from numerical.fields import compare_samples, read_values


@pytest.mark.parametrize(("dtype", "packed", "expected"), [
    ("bf16", bytes.fromhex("803f00c0"), [1, -2]),
    ("e4m3", bytes([56, 192, 126, 127]), [1, -2, 448, np.nan]),
    ("e5m2", bytes([60, 192, 124, 125]), [1, -2, np.inf, np.nan]),
    ("f16", bytes.fromhex("003c00c0"), [1, -2]),
])
def test_decode_native_formats(tmp_path, dtype, packed, expected):
    path = tmp_path / "field"
    path.write_bytes(packed)
    np.testing.assert_allclose(read_values(path, dtype), expected, equal_nan=True)


def test_matched_volume_uses_only_finite_pairs_and_rejects_changed_coordinates(tmp_path):
    ref, cand = tmp_path / "ref", tmp_path / "cand"
    desc = {"schema": "fletcher_field_samples/1", "field": "q", "layout": "xy,xz,yz,volume",
            "endianness": "little", "dtype": "f64", "nx": 2, "ny": 1, "nz": 1,
            "mx": 2, "my": 1, "mz": 1, "stride": 1, "steps": [3], "dt": 0.125, "every": 3,
            "dx": 1.0, "dy": 1.0, "dz": 1.0}
    for directory, values in ((ref, [4, 8]), (cand, [6, np.inf])):
        directory.mkdir()
        (directory / "manifest.json").write_text(json.dumps(desc))
        np.asarray([0]*5 + values, dtype="<f8").tofile(directory / "step_00000003.bin")
    row, = compare_samples(ref, cand)
    assert row["compared"] == 1 and row["nonfinite_candidate"] == 1 and row["p50"] == 2 and row["time_s"] == 0.375
    (cand / "manifest.json").write_text(json.dumps(dict(desc, dt=0.25)))
    with pytest.raises(ValueError, match="incompatíveis"):
        compare_samples(ref, cand)
