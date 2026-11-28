#!/usr/bin/env bash
# V14 pilot · NVML energy counter against the integral of sampled power on tupi2, under the paired 10,251/2,490 MHz
# lock (DEC-080, docs/05 section 2.2.2). Three steady loads (Fletcher FP32 and FP64 on 184^3, HotSpot3D FP32 on
# 1024x1024x8) run for measured regions of 0.1 to 60 s, three times each in shuffled order, with 20 ms NVML sampling.
# Each run already records the counter difference (energy_region_mj) and the power integral
# (energy_integrated_region_mj). This pilot describes their agreement by duration. V14's acceptance criterion is not
# defined yet, so nothing here declares the counter reliable. Mounts avoid /build, the image's HOME.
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
out="$stage/energy-pilot-$SLURM_STEP_ID"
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
    --volume "$native:/fletcher-bin:ro" --volume "$stage/tensor-binaries:/hotspot-bin:ro" --volume "$out:/field" \
    --workdir /field "$image" python3 - <<'PY' > "$out/run.stdout" 2> "$out/run.stderr"
import csv
import json
from pathlib import Path
from random import Random
import subprocess

root = Path('/field')
loads = ('fletcher-fp32', 'fletcher-fp64', 'hotspot3d-fp32')
durations = (0.1, 0.2, 0.5, 1, 2, 5, 10, 30, 60)
design = [(load, seconds, repeat) for load in loads for seconds in durations for repeat in (1, 2, 3)]
Random(20261129).shuffle(design)


def command(load, seconds, directory, label):
    if load.startswith('fletcher'):
        program = '/fletcher-bin/' + ('fletcher' if load.endswith('fp32') else 'fletcher_fp64') + '/fletcher_CUDA'
        return [program, 'TTI', 184, 184, 184, 16, 12.5, 12.5, 12.5, '0.001', '0.012', 32, 8, '--device', '0',
                '--output-dir', directory, '--run-id', label, '--nvml-interval-ms', '20', '--mode', 'benchmark',
                '--no-save-final', '--warmup-ms', '500', '--min-region-s', seconds, '--max-repetitions', '100000000']
    return ['/hotspot-bin/hotspot3d', '--precision', 'fp32', '--nx', 1024, '--ny', 1024, '--nz', 8, '--block-x', 64,
            '--block-y', 4, '--steps', 32, '--seed', 55670, '--run-id', label, '--output-dir', directory,
            '--warmup-ms', '500', '--min-region-s', seconds, '--nvml-interval-ms', '20', '--no-save-final']


rows = []
for index, (load, seconds, repeat) in enumerate(design, start=1):
    label = f'{index:03d}-{load}-{seconds}s-r{repeat}'
    directory = root / label
    directory.mkdir()
    with (directory / 'stdout.txt').open('x') as output, (directory / 'stderr.txt').open('x') as errors:
        subprocess.run(list(map(str, command(load, seconds, directory, label))), stdout=output, stderr=errors,
                       timeout=900, check=True)
    result = json.loads((directory / 'result.json').read_text())
    assert result['status'] == 'ok', label
    nvml = result['nvml']
    rows.append(dict(run_order=index, load=load, requested_s=seconds, repeat=repeat,
                     region_s=result['timing']['kernel_region_total_s'], energy_region_s=nvml.get('energy_region_s'),
                     counter_mj=nvml.get('energy_region_mj'), integral_mj=nvml.get('energy_integrated_region_mj'),
                     samples=nvml.get('n_samples_in_region'), power_mean_mw=nvml.get('power_instant_mean_mw'),
                     mem_clock_min=nvml.get('mem_clock_min_mhz'), mem_clock_max=nvml.get('mem_clock_max_mhz'),
                     events=nvml.get('clock_event_reasons_union')))
with (root / 'energy.csv').open('x') as stream:
    writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
PY
