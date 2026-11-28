#!/usr/bin/env bash
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
test "$SLURM_JOB_ID" = 841694
test "$(hostname -s)" = tupi2
stage="$HOME/.reprohpc/validations/paper1-tupi2-841694"
image=b50453877805b468653084eae0e366cd8a11c9f5937b354f917a744cb1809fce
evidence="$stage/baseline-launch-technical-$SLURM_STEP_ID"
mkdir "$evidence"
printf '%s\n' automation_validation_only > "$evidence/measurement-use.txt"
printf '%s\n' d66032adad47affe048de62802660b18dd906708 > "$evidence/revision.txt"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test -n "$device"
test -z "$(nvidia-smi -i "$device" --query-compute-apps=pid --format=csv,noheader)"
expected=$(awk '$2 == "tensor-binaries/hotspot3d" {print $1}' "$stage/tensor-inputs-v2.sha256")
printf '%s  %s\n' "$expected" "$stage/tensor-binaries/hotspot3d" | sha256sum -c > "$evidence/binary.sha256"
printf 'capturing\n' > "$evidence/phase.txt"
trap '(cd "$evidence" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$evidence/MANIFEST.sha256"' EXIT

podman run --interactive --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
    --volume "$stage/tensor-binaries:/validation:ro" --volume "$evidence:/field" --workdir /field "$image" \
    python3 - <<'PY' > "$evidence/run.stdout" 2> "$evidence/run.stderr"
import csv
import hashlib
from itertools import product
from pathlib import Path
from random import Random
import subprocess

root = Path("/field")
seed = 55670
shapes = [(64, 4), (32, 4), (32, 8), (64, 2), (128, 2), (128, 1)]
precisions = ("fp32", "fp64")


def run(label, grid, precision, block, flags):
    out = root / label
    out.mkdir()
    cmd = ["/validation/hotspot3d", "--precision", precision, "--nx", grid[0], "--ny", grid[1],
           "--nz", grid[2], "--block-x", block[0], "--block-y", block[1], "--steps", "32",
           "--seed", str(seed), "--run-id", label, "--output-dir", str(out), *flags]
    with (out / "stdout.txt").open("w") as stream, (out / "stderr.txt").open("w") as errors:
        subprocess.run(list(map(str, cmd)), stdout=stream, stderr=errors, check=True)
    return out


for grid, precision in product([(128, 128, 16), (129, 73, 7)], precisions):
    hashes = set()
    for bx, by in shapes:
        label = f"correctness-{grid[0]}-{precision}-{bx}x{by}"
        out = run(label, grid, precision, (bx, by), ["--mode", "validate"])
        hashes.add(hashlib.sha256((out / "final_state.bin").read_bytes()).hexdigest())
    if len(hashes) != 1:
        raise SystemExit(f"State mismatch for {grid}, {precision}")

design = []
random = Random(seed)
for repeat in (1, 2, 3):
    block = list(product((128, 768), precisions, shapes))
    random.shuffle(block)
    design.extend((repeat, edge, p, bx, by) for edge, p, (bx, by) in block)
with (root / "design.csv").open("w", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(("block", "edge", "precision", "block_x", "block_y"))
    writer.writerows(design)
for number, edge, p, bx, by in design:
    run(f"timing-{number}-{edge}-{p}-{bx}x{by}", (edge, edge, 16), p, (bx, by),
        ["--warmup-ms", "175", "--min-region-s", "0.2", "--nvml-interval-ms", "50", "--no-save-final"])
print(f"{len(design)} timing rows and 24 correctness runs completed")
PY
printf 'finished\n' > "$evidence/phase.txt"
