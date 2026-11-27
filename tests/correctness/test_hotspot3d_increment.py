"""Check that the E4a observation kernel preserves the ordinary GPU trajectory."""
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from testlib import Test, same_bytes  # noqa: E402


t = Test("test_hotspot3d_increment")
grid = ["--nx", "31", "--ny", "21", "--nz", "5", "--steps", "11", "--mode", "validate", "--rounding-seed", "19"]
for variant in ("fp16d", "fp16dsr", "bf16d", "bf16dsr"):
    plain = Path(t.hotspot(variant, "--precision", variant, *grid)["_dir"])
    observed = Path(t.hotspot(f"{variant}-observed", "--precision", variant, *grid, "--increment-diagnostics")["_dir"])
    t.check(same_bytes(plain / "final_state.bin", observed / "final_state.bin"), f"{variant}: mesma trajetória final")
    with (observed / "increment_samples.csv").open(newline="") as handle:
        samples = list(csv.DictReader(handle))
    expected = {(step, cell) for step in (1, 11) for cell in range(0, 31 * 21 * 5, 127)}
    t.check(len(samples) == len(expected) and {(int(s["step"]), int(s["cell"])) for s in samples} == expected,
            f"{variant}: cobertura das duas janelas e de blocos parciais")
    policy = "sr" if variant.endswith("sr") else "rn"
    t.check(all(float(s["stored"]) == float(s[policy]) for s in samples), f"{variant}: escrita corresponde à política")
t.finish()
