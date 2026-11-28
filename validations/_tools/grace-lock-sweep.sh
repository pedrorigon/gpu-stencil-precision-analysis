#!/usr/bin/env bash
# V18 follow-up · Which paired locks hold on the Grace L40S (350 W) for the workloads that reach its power cap?
# The native smoke calibrated 885 MHz from a transient dip of HotSpot3D FP32 on 1024x1024x8. With memory locked at
# 9,001 MHz, this job locks graphics at 2,490 down to 1,050 MHz and runs, at each level, the seven workloads whose
# unlocked scout showed the power-cap event: HotSpot3D FP32, BF16, FP16 and E4M3 on hs3d-1024x1024x8-s5000 and Fletcher
# FP32, BF16 and E4M3 on fl-tti-c376-a16-t0.5. Each run records whether the loaded samples held the lock and whether
# the cap fired. Diagnostic only, submitted with sbatch to grace2. Commands come from the study's own builder, the
# binaries are the hash-checked ARM64 build of job 841752, and mounts avoid /build, the image's HOME.
#SBATCH --job-name=paper1-grace-lock-sweep
#SBATCH --partition=grace
#SBATCH --nodelist=grace2
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --qos=short
#SBATCH --time=00:45:00
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
test -n "${SLURM_JOB_ID:-}"
test "$(hostname -s)" = grace2
stage="$HOME/.reprohpc/validations/paper1-grace-locks"
run="$HOME/gpu-stencil-precision-analysis/.reprohpc/validations/raw/native-stencil-smoke/grace2/20261128T184539Z_3af5f6e16f79_d1b618f8910a_03929ca8b3594137b78fbb0c1c131bd8"
build="$run/sessions/0001/attempt-0001/artifacts/prepared-artifacts/source/build/aarch64-sm89-nix-oci"
framework="$HOME/.reprohpc/validations/paper1-tupi2-841694/reprohpc-3af5f6e16f7908dbf0d1aecdfc47543b82d2766f.pyz"
image=0b00c806175d2a3a745f47d0ae253591254603f91025f98f4bb2c7d0d85e05ba
archive="$HOME/gpu-stencil-images/gpu-stencil-env-nixpkgs-6f06d20-aarch64.tar.gz"
revision=fafd49f4b6aaa6a5b3d69b676ea364c5627e3a78
memory_mhz=9001
out="$stage/lock-sweep-$SLURM_JOB_ID"
mkdir -p "$stage"
mkdir "$out"
restore=0
finish() {
    status=$?
    trap - EXIT
    if [[ $restore = 1 ]]; then
        gpu_control auto > "$out/restore.stdout" 2> "$out/restore.stderr" || status=1
    fi
    sleep 5
    nvidia-smi --query-gpu=clocks.gr,clocks.mem,pstate,power.limit --format=csv > "$out/gpu-after.csv" || status=1
    (cd "$out" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$out/MANIFEST.sha256"
    exit "$status"
}
trap finish EXIT
printf '%s\n' automation_validation_only > "$out/measurement-use.txt"
cp "$0" "$out/diagnostic.sh"
grep -E '  (fletcher/fletcher_CUDA|fletcher_bf16/fletcher_CUDA|fletcher_fp8e4m3s/fletcher_CUDA|hotspot3d)$' \
    "$build/tested-binaries.sha256" > "$out/expected-binaries.sha256"
(cd "$build" && sha256sum -c "$out/expected-binaries.sha256") > "$out/binary-check.log"
test "$(sha256sum "$framework" | cut -d' ' -f1)" = eeafa72e3deaea90130ff42a047a124469d3e1d86312063d634986dfebaf0967
work=$(mktemp -d "/scratch/$USER/paper1-grace-locks.XXXXXXXX")
export GIT_LFS_SKIP_SMUDGE=1
git clone --quiet --no-checkout -- "$HOME/gpu-stencil-precision-analysis" "$work/source"
git -C "$work/source" switch --quiet --detach "$revision"
if ! podman image exists "$image"; then
    (cd "$(dirname "$archive")" && sha256sum -c "$(basename "$archive").sha256") > "$out/image-check.log"
    podman load -q -i "$archive" > "$out/image-load.log"
fi
podman image exists "$image"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test "$(printf '%s\n' "$device" | wc -l)" = 1
test -z "$(nvidia-smi -i "$device" --query-compute-apps=pid --format=csv,noheader)"
nvidia-smi -i "$device" --query-gpu=name,uuid,driver_version,clocks.gr,clocks.mem,pstate,power.limit,power.default_limit,power.min_limit,power.max_limit \
    --format=csv > "$out/gpu-before.csv"
nvidia-smi -i "$device" --query-supported-clocks=memory,graphics --format=csv > "$out/supported-clocks.csv"
gpu_control > "$out/gpu-control-usage.txt" 2>&1 || true
restore=1
for graphics_mhz in 2490 2100 1800 1500 1200 1050; do
    grep -q "^$memory_mhz MHz, $graphics_mhz MHz$" "$out/supported-clocks.csv"
    gpu_control "$memory_mhz" "$graphics_mhz" > "$out/control-$graphics_mhz.stdout" 2> "$out/control-$graphics_mhz.stderr"
    podman run --interactive --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
        --env "PYTHONPATH=/framework.pyz:/study/applications/integration" --env "GRAPHICS_MHZ=$graphics_mhz" \
        --env "MEMORY_MHZ=$memory_mhz" --volume "$framework:/framework.pyz:ro" --volume "$work/source:/study:ro" \
        --volume "$build:/binaries:ro" --volume "$out:/field" --workdir /field "$image" python3 - \
        <<'PY' >> "$out/run.stdout" 2>> "$out/run.stderr"
import csv
import json
import os
from pathlib import Path
import subprocess

import common as C

root = Path('/field')
graphics, memory = int(os.environ['GRAPHICS_MHZ']), int(os.environ['MEMORY_MHZ'])
catalogue = C.load_workloads(C.workload_catalogs())
cases = [('hs3d-1024x1024x8-s5000', kind) for kind in ('fp32', 'bf16', 'fp16', 'fp8e4m3s')]
cases += [('fl-tti-c376-a16-t0.5', kind) for kind in ('fp32', 'bf16', 'fp8e4m3s')]
summary = root / 'sweep.csv'
fresh = not summary.exists()
with summary.open('a') as stream:
    writer = csv.writer(stream, lineterminator='\n')
    if fresh:
        writer.writerow(('graphics_mhz', 'workload_id', 'implementation', 'status', 'kernel_s', 'loaded_samples',
                         'graphics_held', 'memory_held', 'power_cap_samples', 'other_event_samples',
                         'power_mean_w', 'power_max_w', 'sm_min_mhz', 'sm_max_mhz'))
    for workload_id, kind in cases:
        label = f'{graphics}-{workload_id}-{kind}'
        directory = root / label
        directory.mkdir()
        argv = C.command('/binaries', catalogue[workload_id], kind, directory, label, 0, nvml_ms=50, warmup_ms=500,
                         host_memory='pinned' if workload_id.startswith('hs3d') else None,
                         extra=('--min-region-s', 6, '--max-repetitions', 100000000, '--no-save-final'))
        with (directory / 'stdout.txt').open('x') as output, (directory / 'stderr.txt').open('x') as errors:
            code = subprocess.run(list(map(str, argv)), env=C.run_env(), stdout=output, stderr=errors,
                                  timeout=900).returncode
        result = json.loads((directory / 'result.json').read_text()) if (directory / 'result.json').exists() else {}
        nvml = result.get('nvml', {})
        loaded = []
        if (directory / 'nvml_samples.csv').exists() and nvml:
            with (directory / 'nvml_samples.csv').open() as samples:
                loaded = [row for row in csv.DictReader(samples)
                          if nvml['energy_region_start_s'] <= float(row['t_s']) <= nvml['energy_region_end_s']
                          and int(row['util_gpu_pct']) >= 80]
        reasons = [int(row['clock_event_reasons'], 0) for row in loaded]
        power = [float(row['power_mw']) / 1000 for row in loaded if row.get('power_mw')]
        sm = [int(row['sm_clock_mhz']) for row in loaded]
        writer.writerow((graphics, workload_id, kind, result.get('status', f'exit-{code}'),
                         (result.get('timing') or {}).get('kernel_time_per_sim_s'), len(loaded),
                         sum(value == graphics for value in sm),
                         sum(int(row['mem_clock_mhz']) == memory for row in loaded),
                         sum(bool(value & 0x4) for value in reasons), sum(bool(value & ~0x5) for value in reasons),
                         round(sum(power) / len(power), 1) if power else None, max(power) if power else None,
                         min(sm) if sm else None, max(sm) if sm else None))
        stream.flush()
PY
done
