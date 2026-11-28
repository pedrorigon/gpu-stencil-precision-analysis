#!/usr/bin/env bash
# V11 · Nsight Compute counters behind the Fletcher block-shape triage (step 841694.44), on tupi2 under the paired
# 10,251/2,490 MHz lock (DEC-080). For FP32 and FP64 on cubes of 40 and 184 physical points, it profiles three
# kernel_propagate launches of the original 32x8 block and of 16x8, 32x4, 16x16 and 64x2: grid and block size,
# registers, occupancy limits, theoretical and achieved occupancy, SM activity balance, duration and memory bytes.
# Diagnostic only: it tests the candidate explanations (CTA distribution, register-limited occupancy, X width).
# The binaries mount at /binaries: the image's HOME is /build, where its entrypoint links the driver.
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
stage="$HOME/.reprohpc/validations/paper1-tupi2-841694"
test "$SLURM_JOB_ID" = 841694
test "$(hostname -s)" = tupi2
image=b50453877805b468653084eae0e366cd8a11c9f5937b354f917a744cb1809fce
native="$stage/native-raw/native-stencil-smoke/tupi2/20261127T232435Z_7b69f6515f27_0d30f5ceb3c7_aa5f230a77204c279427363749aac562/sessions/0001/attempt-0001/artifacts/prepared-artifacts/source/build/x86_64-sm89-nix-oci"
memory_mhz=10251
graphics_mhz=2490
out="$stage/fletcher-profile-$SLURM_STEP_ID"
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
printf '%s\n' 0d30f5ceb3c7a856db74d0b833fca8ff62e57cfd > "$out/binary-revision.txt"
cp "$0" "$out/diagnostic.sh"
awk '$2 == "fletcher/fletcher_CUDA" || $2 == "fletcher_fp64/fletcher_CUDA"' "$native/tested-binaries.sha256" > "$out/expected-binaries.sha256"
test "$(wc -l < "$out/expected-binaries.sha256")" = 2
(cd "$native" && sha256sum -c "$out/expected-binaries.sha256") > "$out/binary-check.log"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test "$(printf '%s\n' "$device" | wc -l)" = 1
test -z "$(nvidia-smi -i "$device" --query-compute-apps=pid --format=csv,noheader)"
nvidia-smi -i "$device" --query-gpu=uuid,driver_version,clocks.gr,clocks.mem,pstate --format=csv > "$out/gpu-before.csv"
restore=1
gpu_control "$memory_mhz" "$graphics_mhz" > "$out/control.stdout" 2> "$out/control.stderr"
podman run --interactive --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
    --volume "$native:/binaries:ro" --volume "$out:/field" --workdir /field "$image" python3 - <<'PY' > "$out/run.stdout" 2> "$out/run.stderr"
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
for kind, edge, shape in product(('fp32', 'fp64'), (40, 184), ((32, 8), (16, 8), (32, 4), (16, 16), (64, 2))):
    label = f'{kind}-{edge}-{shape[0]}x{shape[1]}'
    directory = root / label
    directory.mkdir()
    program = '/binaries/' + ('fletcher' if kind == 'fp32' else 'fletcher_fp64') + '/fletcher_CUDA'
    app = [program, 'TTI', edge, edge, edge, 16, 12.5, 12.5, 12.5, '0.001', '0.012', *shape, '--device', '0',
           '--output-dir', directory / 'app', '--run-id', label, '--mode', 'benchmark', '--no-save-final',
           '--warmup-ms', '0', '--min-region-s', '0.01', '--max-repetitions', '1', '--nvml-interval-ms', '0']
    cmd = ['ncu', '--target-processes', 'all', '--kernel-name', 'regex:kernel_propagate', '--cache-control', 'none',
           '--replay-mode', 'application', '--clock-control', 'none', '--launch-skip', '5', '--launch-count', '3',
           '--metrics', ','.join(metrics), '--export', directory / 'profile', *app]
    with (directory / 'ncu.stdout').open('x') as output, (directory / 'ncu.stderr').open('x') as errors:
        subprocess.run(list(map(str, cmd)), stdout=output, stderr=errors, timeout=900, check=True)
    raw = subprocess.run(['ncu', '--import', str(directory / 'profile.ncu-rep'), '--csv', '--page', 'raw',
                          '--print-units', 'base'], capture_output=True, text=True, check=True).stdout
    (directory / 'counters.csv').write_text(raw)
    rows = list(csv.DictReader(raw.splitlines()))
    rows = [row for row in rows if row.get('Kernel Name', '').startswith('kernel_propagate') or 'kernel_propagate' in row.get('Kernel Name', '')]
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
