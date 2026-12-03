#!/usr/bin/env bash
# V14 under the power budget (DEC-084) · NVML energy counter against the integral of sampled power on the grace2
# L40S, where the 350 W cap makes power oscillate. It runs after the power budget smoke (submit with
# --dependency=afterok:JOB) and applies the lock that smoke registered: memory locked and graphics as a ceiling at the
# board's default power limit (DEC-081). Fletcher FP32 and HotSpot3D FP32 reach the cap; Fletcher FP64 stays below it.
# Each load runs measured regions of 5, 10, 30 and 60 s, three times, in shuffled order, with 20 ms sampling. DEC-084
# accepts energy from regions of at least 30 s when counter and integral agree within 2%; this pilot checks that rule
# under the cap. Inputs are the hash-checked ARM64 build, image and command builder of sweep 841760. Diagnostic only.
#SBATCH --job-name=paper1-grace-energy-budget
#SBATCH --partition=grace
#SBATCH --nodelist=grace2
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --qos=short
#SBATCH --time=01:00:00
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
test -n "${SLURM_JOB_ID:-}"
test "$(hostname -s)" = grace2
stage="$HOME/.reprohpc/validations/paper1-grace-energy-budget"
registry="$HOME/.reprohpc/validations/paper1-grace-power-budget/raw/power-budget-smoke/.reprohpc-calibration/power-budget--nvidia-l40s.json"
run="$HOME/gpu-stencil-precision-analysis/.reprohpc/validations/raw/native-stencil-smoke/grace2/20261128T184539Z_3af5f6e16f79_d1b618f8910a_03929ca8b3594137b78fbb0c1c131bd8"
build="$run/sessions/0001/attempt-0001/artifacts/prepared-artifacts/source/build/aarch64-sm89-nix-oci"
framework="$HOME/.reprohpc/validations/paper1-tupi2-841694/reprohpc-3af5f6e16f7908dbf0d1aecdfc47543b82d2766f.pyz"
image=0b00c806175d2a3a745f47d0ae253591254603f91025f98f4bb2c7d0d85e05ba
archive="$HOME/gpu-stencil-images/gpu-stencil-env-nixpkgs-6f06d20-aarch64.tar.gz"
revision=fafd49f4b6aaa6a5b3d69b676ea364c5627e3a78
out="$stage/energy-budget-$SLURM_JOB_ID"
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
    nvidia-smi --query-gpu=clocks.gr,clocks.mem,pstate,power.limit,power.default_limit --format=csv > "$out/gpu-after.csv" || status=1
    (cd "$out" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$out/MANIFEST.sha256"
    exit "$status"
}
trap finish EXIT
printf '%s\n' automation_validation_only > "$out/measurement-use.txt"
cp "$0" "$out/diagnostic.sh"
cp "$registry" "$out/power-budget-registry.json"
read -r memory_mhz graphics_mhz < <(python3 -c '
import json, sys
entry = json.load(open(sys.argv[1]))
assert entry["conditions"].get("regime") == "power_budget", entry["conditions"]
print(entry["memory_mhz"], entry["graphics_mhz"])' "$registry")
[[ $memory_mhz =~ ^[0-9]+$ && $graphics_mhz =~ ^[0-9]+$ ]]
grep -E '  (fletcher/fletcher_CUDA|hotspot3d)$' "$build/tested-binaries.sha256" > "$out/expected-binaries.sha256"
test "$(wc -l < "$out/expected-binaries.sha256")" = 2
(cd "$build" && sha256sum -c "$out/expected-binaries.sha256") > "$out/binary-check.log"
test "$(sha256sum "$framework" | cut -d' ' -f1)" = eeafa72e3deaea90130ff42a047a124469d3e1d86312063d634986dfebaf0967
work=$(mktemp -d "/scratch/$USER/paper1-grace-energy.XXXXXXXX")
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
nvidia-smi -i "$device" --query-gpu=name,uuid,driver_version,clocks.gr,clocks.mem,pstate,power.limit,power.default_limit \
    --format=csv > "$out/gpu-before.csv"
limits=$(nvidia-smi -i "$device" --query-gpu=power.limit,power.default_limit --format=csv,noheader,nounits)
python3 -c 'import sys; enforced, default = map(float, sys.argv[1].split(",")); assert abs(enforced - default) < 0.5' "$limits"
grep -q "^$memory_mhz MHz, $graphics_mhz MHz$" <(nvidia-smi -i "$device" --query-supported-clocks=memory,graphics --format=csv)
restore=1
gpu_control "$memory_mhz" "$graphics_mhz" > "$out/control.stdout" 2> "$out/control.stderr"
podman run --interactive --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
    --env "PYTHONPATH=/framework.pyz:/study/applications/integration" --env "GRAPHICS_MHZ=$graphics_mhz" \
    --env "MEMORY_MHZ=$memory_mhz" --volume "$framework:/framework.pyz:ro" --volume "$work/source:/study:ro" \
    --volume "$build:/binaries:ro" --volume "$out:/field" --workdir /field "$image" python3 - \
    <<'PY' > "$out/run.stdout" 2> "$out/run.stderr"
import csv
import json
import os
from pathlib import Path
from random import Random
import subprocess

import common as C

root = Path('/field')
graphics, memory = int(os.environ['GRAPHICS_MHZ']), int(os.environ['MEMORY_MHZ'])
catalogue = C.load_workloads(C.workload_catalogs())
loads = (('fl-tti-c376-a16-t0.5', 'fp32'), ('fl-tti-c376-a16-t0.5', 'fp64'), ('hs3d-1024x1024x8-s5000', 'fp32'))
durations = (5, 10, 30, 60)
design = [(load, seconds, repeat) for load in loads for seconds in durations for repeat in (1, 2, 3)]
Random(20261203).shuffle(design)
rows = []
for index, ((workload_id, kind), seconds, repeat) in enumerate(design, start=1):
    label = f'{index:03d}-{workload_id}-{kind}-{seconds}s-r{repeat}'
    directory = root / label
    directory.mkdir()
    argv = C.command('/binaries', catalogue[workload_id], kind, directory, label, 0, nvml_ms=20, warmup_ms=500,
                     host_memory='pinned' if workload_id.startswith('hs3d') else None,
                     extra=('--min-region-s', seconds, '--max-repetitions', 100000000, '--no-save-final'))
    with (directory / 'stdout.txt').open('x') as output, (directory / 'stderr.txt').open('x') as errors:
        code = subprocess.run(list(map(str, argv)), env=C.run_env(), stdout=output, stderr=errors, timeout=900).returncode
    result = json.loads((directory / 'result.json').read_text()) if (directory / 'result.json').exists() else {}
    nvml = result.get('nvml') or {}
    rows.append(dict(run_order=index, workload_id=workload_id, precision=kind, requested_s=seconds, repeat=repeat,
                     status=result.get('status', f'exit-{code}'),
                     region_s=(result.get('timing') or {}).get('kernel_region_total_s'),
                     energy_region_s=nvml.get('energy_region_s'), counter_mj=nvml.get('energy_region_mj'),
                     integral_mj=nvml.get('energy_integrated_region_mj'), samples=nvml.get('n_samples_in_region'),
                     power_mean_mw=nvml.get('power_mean_mw'), sm_clock_min=nvml.get('sm_clock_min_mhz'),
                     sm_clock_max=nvml.get('sm_clock_max_mhz'), mem_clock_min=nvml.get('mem_clock_min_mhz'),
                     mem_clock_max=nvml.get('mem_clock_max_mhz'), events=nvml.get('clock_event_reasons_union'),
                     ceiling_mhz=graphics, memory_lock_mhz=memory))
with (root / 'energy.csv').open('x') as stream:
    writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
PY
