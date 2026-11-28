#!/usr/bin/env bash
# V11 · Block-shape candidates on the X anchor workloads, a condition the triages did not use, on tupi2 under the paired
# 10,251/2,490 MHz lock (DEC-080). Fletcher fl-tti-c376 (376^3) compares 32x8, the original, with 16x8, 32x4, 16x16, 64x4
# and 64x2. HotSpot3D 512x512x8 and 1024x1024x8 compare 64x4, the triage denominator, with 32x4, 32x8, 64x2, 128x2 and
# 128x1. FP32 and FP64 run in three shuffled blocks, and every run must hold both clocks in all loaded NVML samples.
# Diagnostic only: it informs the baseline choice and does not make it. Bits across shapes were checked by the triages
# on other sizes, so this step does not repeat them. Mounts avoid /build, the image's HOME.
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
out="$stage/block-shape-anchor-$SLURM_STEP_ID"
mkdir "$out"
restore=0
finish() {
    status=$?
    trap - EXIT
    if [[ $restore = 1 ]]; then
        gpu_control auto > "$out/restore.stdout" 2> "$out/restore.stderr" || status=1
    fi
    sleep 5
    nvidia-smi --query-gpu=clocks.gr,clocks.mem,pstate --format=csv > "$out/gpu-after.csv" || status=1
    (cd "$out" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$out/MANIFEST.sha256"
    exit "$status"
}
trap finish EXIT
printf '%s\n' automation_validation_only > "$out/measurement-use.txt"
cp "$0" "$out/diagnostic.sh"
awk '$2 == "fletcher/fletcher_CUDA" || $2 == "fletcher_fp64/fletcher_CUDA"' "$native/tested-binaries.sha256" > "$out/expected-fletcher.sha256"
test "$(wc -l < "$out/expected-fletcher.sha256")" = 2
(cd "$native" && sha256sum -c "$out/expected-fletcher.sha256") > "$out/binary-check.log"
expected=$(awk '$2 == "tensor-binaries/hotspot3d" {print $1}' "$stage/tensor-inputs-v2.sha256")
test -n "$expected"
printf '%s  %s\n' "$expected" "$stage/tensor-binaries/hotspot3d" | sha256sum -c >> "$out/binary-check.log"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test "$(printf '%s\n' "$device" | wc -l)" = 1
test -z "$(nvidia-smi -i "$device" --query-compute-apps=pid --format=csv,noheader)"
nvidia-smi -i "$device" --query-gpu=uuid,driver_version,clocks.gr,clocks.mem,pstate,power.limit --format=csv > "$out/gpu-before.csv"
restore=1
gpu_control "$memory_mhz" "$graphics_mhz" > "$out/control.stdout" 2> "$out/control.stderr"
podman run --interactive --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
    --env "MEMORY_MHZ=$memory_mhz" --env "GRAPHICS_MHZ=$graphics_mhz" \
    --volume "$native:/fletcher-bin:ro" --volume "$stage/tensor-binaries:/hotspot-bin:ro" --volume "$out:/field" \
    --workdir /field "$image" python3 - <<'PY' > "$out/run.stdout" 2> "$out/run.stderr"
import csv
import json
import os
from pathlib import Path
from random import Random
import statistics
import subprocess

root = Path('/field')
memory, graphics = int(os.environ['MEMORY_MHZ']), int(os.environ['GRAPHICS_MHZ'])
fletcher_shapes = ((32, 8), (16, 8), (32, 4), (16, 16), (64, 4), (64, 2))
hotspot_shapes = ((64, 4), (32, 4), (32, 8), (64, 2), (128, 2), (128, 1))
treatments = [('fletcher', '376', kind, shape) for kind in ('fp32', 'fp64') for shape in fletcher_shapes]
treatments += [('hotspot3d', size, kind, shape) for size in ('512', '1024') for kind in ('fp32', 'fp64')
               for shape in hotspot_shapes]
reference = {'fletcher': (32, 8), 'hotspot3d': (64, 4)}
rng = Random(20261128)
design = []
for block in (1, 2, 3):
    order = list(treatments)
    rng.shuffle(order)
    design.extend((block, *item) for item in order)


def run(index, block, app, size, kind, shape):
    label = f'{index:03d}-{app}-{size}-{kind}-{shape[0]}x{shape[1]}'
    directory = root / label
    directory.mkdir()
    if app == 'fletcher':
        program = '/fletcher-bin/' + ('fletcher' if kind == 'fp32' else 'fletcher_fp64') + '/fletcher_CUDA'
        cmd = [program, 'TTI', size, size, size, 16, 12.5, 12.5, 12.5, '0.001', '0.012', *shape, '--device', '0',
               '--output-dir', directory, '--run-id', label, '--nvml-interval-ms', '50', '--mode', 'benchmark',
               '--no-save-final', '--warmup-ms', '200', '--min-region-s', '0.4', '--max-repetitions', '100000']
    else:
        cmd = ['/hotspot-bin/hotspot3d', '--precision', kind, '--nx', size, '--ny', size, '--nz', 8,
               '--block-x', shape[0], '--block-y', shape[1], '--steps', 32, '--seed', 55670, '--run-id', label,
               '--output-dir', directory, '--warmup-ms', '175', '--min-region-s', '0.2', '--nvml-interval-ms', '50',
               '--no-save-final']
    with (directory / 'stdout.txt').open('x') as output, (directory / 'stderr.txt').open('x') as errors:
        subprocess.run(list(map(str, cmd)), stdout=output, stderr=errors, timeout=600, check=True)
    result = json.loads((directory / 'result.json').read_text())
    assert result['status'] == 'ok', label
    nvml = result['nvml']
    with (directory / 'nvml_samples.csv').open() as stream:
        loaded = [row for row in csv.DictReader(stream)
                  if nvml['energy_region_start_s'] <= float(row['t_s']) <= nvml['energy_region_end_s']
                  and int(row['util_gpu_pct']) >= 80]
    row = dict(run_order=index, block=block, application=app, size=size, precision=kind, block_x=shape[0],
               block_y=shape[1], kernel_s=result['timing']['kernel_time_per_sim_s'],
               region_s=result['timing']['kernel_region_total_s'], loaded_samples=len(loaded),
               graphics_locked=sum(int(r['sm_clock_mhz']) == graphics for r in loaded),
               memory_locked=sum(int(r['mem_clock_mhz']) == memory for r in loaded),
               event_samples=sum(int(r['clock_event_reasons'], 0) != 0 for r in loaded))
    # Short kernels can leave no sample above 80% utilization; the count is kept, and loaded samples must hold the lock.
    assert row['graphics_locked'] == row['memory_locked'] == row['loaded_samples'], row
    return row


rows = [run(index, *item) for index, item in enumerate(design, start=1)]
with (root / 'timing.csv').open('x') as stream:
    writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
summary = []
for app, size, kind, shape in treatments:
    ratios = []
    for block in (1, 2, 3):
        pick = lambda s: next(r['kernel_s'] for r in rows if (r['block'], r['application'], r['size'], r['precision'],
                                                                (r['block_x'], r['block_y'])) == (block, app, size, kind, s))
        ratios.append(pick(shape) / pick(reference[app]))
    summary.append(dict(application=app, size=size, precision=kind, block_x=shape[0], block_y=shape[1],
                        median_ratio=statistics.median(ratios), min_ratio=min(ratios), max_ratio=max(ratios)))
with (root / 'ratios.csv').open('x') as stream:
    writer = csv.DictWriter(stream, fieldnames=summary[0].keys(), lineterminator='\n')
    writer.writeheader()
    writer.writerows(summary)
PY
