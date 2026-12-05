#!/usr/bin/env bash
# G2 (DEC-080) · Nsight Compute counters of the ten HotSpot3D cells of X6 on an RTX 4090 node, under the X6 power
# budget: the graphics ceiling of 2,790 MHz and memory at 10,251 MHz locked with gpu_control, at the default power
# limit, with the RTX 4090 tuned block shapes (DEC-083). For each strategy and workload it profiles three stencil
# launches and records DRAM and L2 traffic, unit throughput as a fraction of peak, issue-slot and ALU, FMA and FP64
# pipe activity, executed instructions, occupancy limits and duration. Diagnostic only: it tells whether a cell below
# 70% of its L2 ceiling is bound by instructions, such as the format conversions, or by latency. The binaries are the hash-checked tested build of the R5 execution
# fb90c22b, the source is the cluster checkout at the bundle base (same applications/ code), and the image is the
# pinned profiling image. Submit with sbatch from the stage directory that holds this script; NODE selects another
# RTX 4090 node of the tupi partition (default tupi2), with the matching --nodelist.
#SBATCH --job-name=paper1-hotspot-g2
#SBATCH --partition=tupi
#SBATCH --nodelist=tupi2
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --qos=short
#SBATCH --time=01:30:00
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
test -n "${SLURM_JOB_ID:-}"
node=${NODE:-tupi2}
test "$(hostname -s)" = "$node"
stage="$HOME/.reprohpc/validations/g2-ceilings"
run="$HOME/gpu-stencil-precision-analysis/.reprohpc/validations/raw/precision-replication-pilot/tupi2/20261204T200833Z_dfdc23a36d3d_9d8438fcd2fa_fb90c22bf3b3483eb7083de954b7d412"
build="$run/sessions/0001/attempt-0001/artifacts/prepared-artifacts/source/build/x86_64-sm89-nix-oci"
framework="$HOME/.reprohpc/validations/r5-tupi-dec087/reprohpc-dfdc23a36d3d18568f6cfaf917823536c4e0cd8e.pyz"
image=b50453877805b468653084eae0e366cd8a11c9f5937b354f917a744cb1809fce
archive="$HOME/gpu-stencil-images/gpu-stencil-env-nixpkgs-6f06d20-profiling.tar"
archive_sha256=f8d84cfe5207851ff41e8f66b3b07a756fc9e93b3ca1513a96b3dc373b93f0be
revision=8f82c54d0e9dcb8372d938658916be023d6e3d66
memory_mhz=10251
graphics_mhz=2790
out="$stage/hotspot-profile-$node-$SLURM_JOB_ID"
mkdir "$out"
restore=0
work=
finish() {
    status=$?
    trap - EXIT
    if [[ $restore = 1 ]]; then
        gpu_control auto > "$out/restore.stdout" 2> "$out/restore.stderr" || status=1
    fi
    nvidia-smi --query-gpu=clocks.gr,clocks.mem,pstate,power.limit --format=csv > "$out/gpu-after.csv" || status=1
    [[ -n $work ]] && rm -rf "$work"
    (cd "$out" && find . -type f ! -name MANIFEST.sha256 ! -name '*.ncu-rep' -print0 | sort -z | xargs -0 sha256sum) \
        > "$out/MANIFEST.sha256"
    exit "$status"
}
trap finish EXIT
printf '%s\n' automation_validation_only > "$out/measurement-use.txt"
printf '%s\n' "$revision" > "$out/source-revision.txt"
cp "$stage/hotspot-g2-profile.sh" "$out/diagnostic.sh"
awk '$2 == "hotspot3d"' "$build/tested-binaries.sha256" > "$out/expected-binaries.sha256"
test "$(wc -l < "$out/expected-binaries.sha256")" = 1
(cd "$build" && sha256sum -c "$out/expected-binaries.sha256") > "$out/binary-check.log"
test -f "$framework"
sha256sum "$framework" > "$out/framework.sha256"
if ! podman image exists "$image"; then
    # The pinned profiling archive of V09 (validations/precision-e6a-profile/experiment.json).
    test "$(sha256sum "$archive" | cut -d' ' -f1)" = "$archive_sha256"
    podman load -q -i "$archive" > "$out/image-load.log"
fi
podman image exists "$image"
work=$(mktemp -d "/scratch/$USER/paper1-fletcher-g2.XXXXXXXX")
export GIT_LFS_SKIP_SMUDGE=1
git clone --quiet --no-checkout -- "$HOME/gpu-stencil-precision-analysis" "$work/source"
git -C "$work/source" switch --quiet --detach "$revision"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test "$(printf '%s\n' "$device" | wc -l)" = 1
test -z "$(nvidia-smi -i "$device" --query-compute-apps=pid --format=csv,noheader)"
nvidia-smi -i "$device" --query-gpu=name,uuid,driver_version,clocks.gr,clocks.mem,pstate,power.limit,power.default_limit \
    --format=csv > "$out/gpu-before.csv"
read -r limit default < <(nvidia-smi -i "$device" --query-gpu=power.limit,power.default_limit \
    --format=csv,noheader,nounits | tr -d ',')
test "$limit" = "$default"
restore=1
gpu_control "$memory_mhz" "$graphics_mhz" > "$out/control.stdout" 2> "$out/control.stderr"
nvidia-smi -i "$device" --query-gpu=clocks.gr,clocks.mem --format=csv > "$out/gpu-locked.csv"
podman run --interactive --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
    --env "PYTHONPATH=/framework.pyz:/study/applications/integration" --volume "$framework:/framework.pyz:ro" \
    --volume "$work/source:/study:ro" --volume "$build:/binaries:ro" --volume "$out:/field" --workdir /field \
    "$image" python3 - <<'PY' > "$out/run.stdout" 2> "$out/run.stderr"
import csv
import json
from pathlib import Path
import statistics
import subprocess

import common as C

root = Path('/field')
gpu = 'NVIDIA GeForce RTX 4090'
requested = [
    'gpu__time_duration.sum', 'dram__bytes_read.sum', 'dram__bytes_write.sum',
    'dram__throughput.avg.pct_of_peak_sustained_elapsed', 'lts__t_bytes.sum',
    'lts__throughput.avg.pct_of_peak_sustained_elapsed', 'l1tex__throughput.avg.pct_of_peak_sustained_active',
    'sm__throughput.avg.pct_of_peak_sustained_elapsed', 'sm__pipe_fp64_cycles_active.avg.pct_of_peak_sustained_active',
    'sm__pipe_fma_cycles_active.avg.pct_of_peak_sustained_active',
    'sm__inst_executed_pipe_lsu.avg.pct_of_peak_sustained_active', 'sm__warps_active.avg.pct_of_peak_sustained_active',
    'smsp__sass_thread_inst_executed_op_dfma_pred_on.sum', 'smsp__sass_thread_inst_executed_op_ffma_pred_on.sum',
    'launch__registers_per_thread', 'launch__occupancy_limit_registers', 'launch__block_size', 'launch__grid_size',
    'sm__inst_issued.avg.pct_of_peak_sustained_active', 'sm__pipe_alu_cycles_active.avg.pct_of_peak_sustained_active',
    'smsp__inst_executed.sum',
]
(root / 'ncu-version.txt').write_text(subprocess.run(['ncu', '--version'], capture_output=True, text=True,
                                                     check=True).stdout)
listing = subprocess.run(['ncu', '--query-metrics'], capture_output=True, text=True, check=True).stdout
(root / 'ncu-query-metrics.txt').write_text(listing)
available = {line.split()[0] for line in listing.splitlines() if line.strip() and '__' in line.split()[0]}
metrics = [name for name in requested if name.split('.')[0] in available or name.startswith('launch__')]
core = ('gpu__time_duration.sum', 'dram__bytes_read.sum', 'dram__bytes_write.sum', 'sm__throughput.avg.pct_of_peak_sustained_elapsed')
assert all(name in metrics for name in core), metrics
(root / 'metrics.json').write_text(json.dumps({'requested': requested, 'used': metrics,
                                               'dropped': [m for m in requested if m not in metrics]}, indent=1))
catalogue = C.load_workloads(C.workload_catalogs())
strategies = {'fp64': 'fp64', 'fp32': 'fp32', 'fp16': 'fp16', 'bf16': 'bf16', 'e4m3-state': 'fp8e4m3s'}
summary = []
for workload_id in ('hs3d-512x512x8-s5000', 'hs3d-1024x1024x8-s5000'):
    for strategy, precision in strategies.items():
        workload, shape = C.shaped_workload(catalogue[workload_id], {'strategy_id': strategy}, 'tuned', gpu)
        label = f'{workload_id}-{precision}'
        directory = root / label
        directory.mkdir()
        app = C.command('/binaries', workload, precision, str(directory / 'app'), label, 0, 'benchmark', 0, 0, 'pinned',
                        ('--no-save-final', '--min-region-s', '0.01', '--max-repetitions', '1', '--warmup-launches', '0'))
        cmd = ['ncu', '--target-processes', 'all', '--kernel-name', 'regex:hotspot_[a-z0-9_]+_kernel',
               '--cache-control', 'none', '--replay-mode', 'kernel', '--clock-control', 'none', '--launch-skip', '5', '--launch-count', '3',
               '--metrics', ','.join(metrics), '--export', str(directory / 'profile'), *map(str, app)]
        with (directory / 'ncu.stdout').open('x') as output, (directory / 'ncu.stderr').open('x') as errors:
            subprocess.run(cmd, stdout=output, stderr=errors, timeout=2400, check=True)
        raw = subprocess.run(['ncu', '--import', str(directory / 'profile.ncu-rep'), '--csv', '--page', 'raw',
                              '--print-units', 'base'], capture_output=True, text=True, check=True).stdout
        (directory / 'counters.csv').write_text(raw)
        rows = [row for row in csv.DictReader(raw.splitlines()) if 'hotspot_' in row.get('Kernel Name', '')]
        assert len(rows) == 3, (label, len(rows))
        entry = {'workload_id': workload_id, 'strategy_id': strategy, 'precision': precision, **shape,
                 'launches': len(rows)}
        for name in metrics:
            values = [float(row[name].replace(',', '')) for row in rows if row.get(name) not in (None, '', 'n/a')]
            entry[name] = statistics.median(values) if values else ''
        summary.append(entry)
with (root / 'profile-summary.csv').open('x') as stream:
    writer = csv.DictWriter(stream, fieldnames=list(summary[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(summary)
PY
