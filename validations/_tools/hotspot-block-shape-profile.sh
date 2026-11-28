#!/usr/bin/env bash
# V11 · Nsight Compute counters behind the HotSpot3D block-shape triage (step 841694.26), on tupi2 under the paired
# 10,251/2,490 MHz lock (DEC-080). For FP32 and FP64 on 128x128x16 and 768x768x16, it profiles three hotspot_opt1_kernel
# launches of each triage shape (64x4, 32x4, 32x8, 64x2, 128x2, 128x1): grid and block size, registers, occupancy
# limits, theoretical and achieved occupancy, SM activity balance, duration and memory bytes. Diagnostic only: it tests
# whether the distribution of FP64 work over the SMs explains the 128x1 gain on the small mesh. The binary is the one the
# triage ran, checked against tensor-inputs-v2.sha256.
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
stage="$HOME/.reprohpc/validations/paper1-tupi2-841694"
test "$SLURM_JOB_ID" = 841694
test "$(hostname -s)" = tupi2
image=b50453877805b468653084eae0e366cd8a11c9f5937b354f917a744cb1809fce
memory_mhz=10251
graphics_mhz=2490
out="$stage/hotspot-profile-$SLURM_STEP_ID"
mkdir "$out"
restore=0
finish() {
    status=$?
    trap - EXIT
    if [[ $restore = 1 ]]; then
        gpu_control auto > "$out/restore.stdout" 2> "$out/restore.stderr" || status=1
    fi
    nvidia-smi --query-gpu=clocks.gr,clocks.mem,pstate --format=csv > "$out/gpu-after.csv" || status=1
    (cd "$out" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$out/MANIFEST.sha256"
    exit "$status"
}
trap finish EXIT
printf '%s\n' automation_validation_only > "$out/measurement-use.txt"
cp "$0" "$out/diagnostic.sh"
expected=$(awk '$2 == "tensor-binaries/hotspot3d" {print $1}' "$stage/tensor-inputs-v2.sha256")
test -n "$expected"
printf '%s  %s\n' "$expected" "$stage/tensor-binaries/hotspot3d" | sha256sum -c > "$out/binary-check.log"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test "$(printf '%s\n' "$device" | wc -l)" = 1
test -z "$(nvidia-smi -i "$device" --query-compute-apps=pid --format=csv,noheader)"
nvidia-smi -i "$device" --query-gpu=uuid,driver_version,clocks.gr,clocks.mem,pstate --format=csv > "$out/gpu-before.csv"
restore=1
gpu_control "$memory_mhz" "$graphics_mhz" > "$out/control.stdout" 2> "$out/control.stderr"
podman run --interactive --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
    --volume "$stage/tensor-binaries:/binaries:ro" --volume "$out:/field" --workdir /field "$image" python3 - <<'PY' > "$out/run.stdout" 2> "$out/run.stderr"
import csv
from itertools import product
from pathlib import Path
import statistics
import subprocess

root = Path('/field')
metrics = [
    'launch__grid_size', 'launch__block_size', 'launch__registers_per_thread',
    'launch__occupancy_limit_registers', 'launch__occupancy_limit_warps', 'launch__occupancy_limit_blocks',
    'sm__maximum_warps_per_active_cycle_pct', 'sm__warps_active.avg.pct_of_peak_sustained_active',
    'sm__cycles_active.avg', 'sm__cycles_active.max', 'gpu__time_duration.sum',
    'dram__bytes_read.sum', 'dram__bytes_write.sum', 'lts__t_bytes.sum',
]
(root / 'ncu-version.txt').write_text(subprocess.run(['ncu', '--version'], capture_output=True, text=True, check=True).stdout)
summary = []
for kind, edge, shape in product(('fp32', 'fp64'), (128, 768), ((64, 4), (32, 4), (32, 8), (64, 2), (128, 2), (128, 1))):
    label = f'{kind}-{edge}-{shape[0]}x{shape[1]}'
    directory = root / label
    directory.mkdir()
    app = ['/binaries/hotspot3d', '--precision', kind, '--nx', edge, '--ny', edge, '--nz', 16, '--block-x', shape[0],
           '--block-y', shape[1], '--steps', 12, '--seed', 55670, '--warmup-launches', 0, '--no-save-final',
           '--nvml-interval-ms', 0, '--run-id', label, '--output-dir', directory / 'app']
    cmd = ['ncu', '--target-processes', 'all', '--kernel-name', 'regex:hotspot_opt1_kernel', '--cache-control', 'none',
           '--replay-mode', 'application', '--clock-control', 'none', '--launch-skip', '5', '--launch-count', '3',
           '--metrics', ','.join(metrics), '--export', directory / 'profile', *app]
    with (directory / 'ncu.stdout').open('x') as output, (directory / 'ncu.stderr').open('x') as errors:
        subprocess.run(list(map(str, cmd)), stdout=output, stderr=errors, timeout=900, check=True)
    raw = subprocess.run(['ncu', '--import', str(directory / 'profile.ncu-rep'), '--csv', '--page', 'raw',
                          '--print-units', 'base'], capture_output=True, text=True, check=True).stdout
    (directory / 'counters.csv').write_text(raw)
    rows = list(csv.DictReader(raw.splitlines()))
    rows = [row for row in rows if 'hotspot_opt1_kernel' in row.get('Kernel Name', '')]
    assert len(rows) == 3, (label, len(rows))
    entry = {'precision': kind, 'edge': edge, 'block_x': shape[0], 'block_y': shape[1], 'launches': len(rows)}
    for name in metrics:
        values = [float(row[name].replace(',', '')) for row in rows]
        entry[name] = statistics.median(values)
    entry['sm_active_balance'] = entry['sm__cycles_active.avg'] / entry['sm__cycles_active.max']
    summary.append(entry)
with (root / 'profile-summary.csv').open('x') as stream:
    writer = csv.DictWriter(stream, fieldnames=summary[0].keys(), lineterminator='\n')
    writer.writeheader()
    writer.writerows(summary)
PY
