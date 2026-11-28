#!/usr/bin/env bash
# V12 · Paired memory and graphics lock on tupi2 after the PCAD gpu_control fix of 28/11/2026 (DEC-080).
# Usage: paired-lock-check.sh [MEMORY_MHZ [GRAPHICS_MHZ]], by default 10,251 and 2,490 MHz, the graphics clock
# ReproHPC calibrated on this node. It locks the pair and runs the scalar Fletcher FP32 kernel for at least 8 s with
# NVML sampling. Every loaded sample must show both clocks. Then it sets the power limit to its current value through
# gpu_powerlimit, restores both controls and records the idle state. Step 841694.48 showed that the driver accepts
# 10,501 MHz but runs CUDA work at 10,251 MHz, the P2 memory clock of this GeForce board.
# Diagnostic only. The binaries mount at /binaries: the image's HOME is /build, where its entrypoint links the driver.
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
stage="$HOME/.reprohpc/validations/paper1-tupi2-841694"
test "$SLURM_JOB_ID" = 841694
test "$(hostname -s)" = tupi2
image=b50453877805b468653084eae0e366cd8a11c9f5937b354f917a744cb1809fce
native="$stage/native-raw/native-stencil-smoke/tupi2/20261127T232435Z_7b69f6515f27_0d30f5ceb3c7_aa5f230a77204c279427363749aac562/sessions/0001/attempt-0001/artifacts/prepared-artifacts/source/build/x86_64-sm89-nix-oci"
memory_mhz=${1:-10251}
graphics_mhz=${2:-2490}
[[ $memory_mhz =~ ^[0-9]+$ && $graphics_mhz =~ ^[0-9]+$ ]]
out="$stage/paired-lock-$SLURM_STEP_ID"
mkdir "$out"
restore_clocks=0
restore_power=0
finish() {
    status=$?
    trap - EXIT
    if [[ $restore_clocks = 1 ]]; then
        gpu_control auto > "$out/restore-clocks.stdout" 2> "$out/restore-clocks.stderr" || status=1
    fi
    if [[ $restore_power = 1 ]]; then
        gpu_powerlimit auto > "$out/restore-power.stdout" 2> "$out/restore-power.stderr" || status=1
    fi
    sleep 5
    nvidia-smi --query-gpu=clocks.gr,clocks.mem,pstate,power.limit,power.default_limit,clocks_event_reasons.active \
        --format=csv > "$out/gpu-after.csv" || status=1
    (cd "$out" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$out/MANIFEST.sha256"
    exit "$status"
}
trap finish EXIT
printf '%s\n' automation_validation_only > "$out/measurement-use.txt"
cp "$0" "$out/diagnostic.sh"
id > "$out/identity.txt"
awk '$2 == "fletcher/fletcher_CUDA"' "$native/tested-binaries.sha256" > "$out/expected-binaries.sha256"
test "$(wc -l < "$out/expected-binaries.sha256")" = 1
(cd "$native" && sha256sum -c "$out/expected-binaries.sha256") > "$out/binary-check.log"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test "$(printf '%s\n' "$device" | wc -l)" = 1
test -z "$(nvidia-smi -i "$device" --query-compute-apps=pid --format=csv,noheader)"
nvidia-smi -i "$device" --query-gpu=uuid,driver_version,clocks.gr,clocks.mem,pstate,power.limit,power.default_limit \
    --format=csv > "$out/gpu-before.csv"
nvidia-smi -i "$device" --query-supported-clocks=memory,graphics --format=csv > "$out/supported-clocks.csv"
grep -q "^$memory_mhz MHz, $graphics_mhz MHz$" "$out/supported-clocks.csv"
gpu_control > "$out/gpu-control-usage.txt" 2>&1 || true
restore_clocks=1
gpu_control "$memory_mhz" "$graphics_mhz" > "$out/control.stdout" 2> "$out/control.stderr"
podman run --interactive --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
    --env "MEMORY_MHZ=$memory_mhz" --env "GRAPHICS_MHZ=$graphics_mhz" \
    --volume "$native:/binaries:ro" --volume "$out:/field" --workdir /field "$image" python3 - <<'PY' > "$out/run.stdout" 2> "$out/run.stderr"
import csv
import json
import os
from pathlib import Path
import subprocess

root = Path('/field')
memory, graphics = int(os.environ['MEMORY_MHZ']), int(os.environ['GRAPHICS_MHZ'])
directory = root / 'load'
directory.mkdir()
cmd = ['/binaries/fletcher/fletcher_CUDA', 'TTI', 184, 184, 184, 16, 12.5, 12.5, 12.5, '0.001', '0.012', 32, 8,
       '--device', '0', '--output-dir', directory, '--run-id', 'paired-lock', '--nvml-interval-ms', '50',
       '--mode', 'benchmark', '--no-save-final', '--warmup-ms', '500', '--min-region-s', '8', '--max-repetitions', '1000000']
with (directory / 'stdout.txt').open('x') as output, (directory / 'stderr.txt').open('x') as errors:
    subprocess.run(list(map(str, cmd)), stdout=output, stderr=errors, timeout=300, check=True)
result = json.loads((directory / 'result.json').read_text())
nvml = result['nvml']
with (directory / 'nvml_samples.csv').open() as stream:
    region = [row for row in csv.DictReader(stream)
              if nvml['energy_region_start_s'] <= float(row['t_s']) <= nvml['energy_region_end_s']]
loaded = [row for row in region if int(row['util_gpu_pct']) >= 80]
summary = {
    'status': result['status'], 'kernel_region_s': result['timing']['kernel_region_total_s'],
    'region_samples': len(region), 'loaded_samples': len(loaded),
    'graphics_locked': sum(int(row['sm_clock_mhz']) == graphics for row in loaded),
    'memory_locked': sum(int(row['mem_clock_mhz']) == memory for row in loaded),
    'graphics_observed': sorted({int(row['sm_clock_mhz']) for row in loaded}),
    'memory_observed': sorted({int(row['mem_clock_mhz']) for row in loaded}),
    'event_samples': sum(int(row['clock_event_reasons'], 0) != 0 for row in loaded),
}
(root / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
assert summary['status'] == 'ok' and summary['kernel_region_s'] >= 8 and summary['loaded_samples'] >= 100, summary
assert summary['graphics_locked'] == summary['loaded_samples'] == summary['memory_locked'], summary
PY
# The power-limit wrapper is checked without changing the limit; a refusal is evidence, not a failed clock check.
nvidia-smi -i "$device" --query-gpu=power.limit --format=csv,noheader,nounits > "$out/power-limit-before.txt"
restore_power=1
rc=0
gpu_powerlimit "$(cut -d. -f1 < "$out/power-limit-before.txt")" > "$out/powerlimit.stdout" 2> "$out/powerlimit.stderr" || rc=$?
printf '%s\n' "$rc" > "$out/powerlimit.rc"
[[ $rc = 0 ]] || restore_power=0
nvidia-smi -i "$device" --query-gpu=power.limit --format=csv,noheader,nounits > "$out/power-limit-set.txt"
