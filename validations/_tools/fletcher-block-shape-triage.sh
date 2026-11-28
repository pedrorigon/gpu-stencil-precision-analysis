#!/usr/bin/env bash
# V11 · Fletcher block-shape triage on tupi2, as a step of allocation 841694 (DEC-080).
# Six block shapes in FP32 and FP64 on cubes of 40 and 184 physical points under a 2,400 MHz graphics lock.
# The bits of p and q must match across shapes at every timed edge before the three shuffled timing blocks run.
# Diagnostic only: it selects candidates to confirm under verified clocks. Analysis: fletcher-block-shape.R.
# The binaries mount at /binaries: the image's HOME is /build, where its entrypoint links the host driver.
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
stage="$HOME/.reprohpc/validations/paper1-tupi2-841694"
test "$SLURM_JOB_ID" = 841694
test "$(hostname -s)" = tupi2
image=b50453877805b468653084eae0e366cd8a11c9f5937b354f917a744cb1809fce
native="$stage/native-raw/native-stencil-smoke/tupi2/20261127T232435Z_7b69f6515f27_0d30f5ceb3c7_aa5f230a77204c279427363749aac562/sessions/0001/attempt-0001/artifacts/prepared-artifacts/source/build/x86_64-sm89-nix-oci"
out="$stage/fletcher-baseline-$SLURM_STEP_ID"
mkdir "$out"
restore=0
finish() {
    status=$?
    trap - EXIT
    if [[ $restore = 1 ]]; then
        gpu_control auto > "$out/restore.stdout" 2> "$out/restore.stderr" || status=1
        nvidia-smi --query-gpu=clocks.gr,clocks.mem,pstate,power.limit --format=csv > "$out/gpu-after.csv" || status=1
    fi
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
nvidia-smi -i "$device" --query-gpu=uuid,driver_version,clocks.gr,clocks.mem,pstate,power.limit --format=csv > "$out/gpu-before.csv"
awk '/^(Cpus_allowed_list|Mems_allowed_list):/' /proc/self/status > "$out/placement.txt"
gpu_control 2400 > "$out/control.stdout" 2> "$out/control.stderr"
restore=1
podman run --interactive --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
    --volume "$native:/binaries:ro" --volume "$out:/field" --workdir /field "$image" python3 - <<'PY' > "$out/run.stdout" 2> "$out/run.stderr"
import csv
from hashlib import file_digest
from itertools import product
import json
from pathlib import Path
from random import Random
import subprocess

root = Path('/field')
shapes = ((32, 8), (16, 16), (64, 4), (16, 8), (32, 4), (64, 2))
precision = ('fp32', 'fp64')
edge = (40, 184)
rng = Random(94423)


def save_csv(path, rows):
    with (root / path).open('x') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def run(size, kind, shape, label, extra, time):
    directory = root / label
    directory.mkdir()
    program = ('fletcher' if kind == 'fp32' else 'fletcher_fp64') + '/fletcher_CUDA'
    cmd = ['/binaries/' + program, 'TTI', size, size, size, 16, 12.5, 12.5, 12.5, '0.001', time, *shape,
           '--device', '0', '--output-dir', directory, '--run-id', label, '--nvml-interval-ms', '50', *extra]
    with (directory / 'stdout.txt').open('x') as output, (directory / 'stderr.txt').open('x') as errors:
        subprocess.run(list(map(str, cmd)), stdout=output, stderr=errors, timeout=240, check=True)
    result = json.loads((directory / 'result.json').read_text())
    assert result['status'] == 'ok' and result['config']['precision'] == kind
    assert tuple(result['config']['block'][:2]) == tuple(shape)
    return directory, result


checks = []
for size, kind in product(edge, precision):
    digests = set()
    for shape in shapes:
        name = f'accuracy-{size}-{kind}-{shape[0]}x{shape[1]}'
        directory, result = run(size, kind, shape, name, ['--mode', 'validate', '--save-q'], '0.032')
        fields = []
        for filename in ('final_state.bin', 'final_state_q.bin'):
            with (directory / filename).open('rb') as stream:
                fields.append(file_digest(stream, 'sha256').hexdigest())
        digests.add(tuple(fields))
        checks.append(dict(edge=size, precision=kind, block_x=shape[0], block_y=shape[1], p_sha256=fields[0], q_sha256=fields[1]))
    assert len(digests) == 1, (size, kind)
save_csv('correctness.csv', checks)

design = []
for block in range(1, 4):
    treatments = list(product(edge, precision, shapes))
    rng.shuffle(treatments)
    design.extend(dict(block=block, edge=size, precision=kind, block_x=x, block_y=y) for size, kind, (x, y) in treatments)
save_csv('design.csv', design)
rows = []
for index, cell in enumerate(design, start=1):
    directory, result = run(cell['edge'], cell['precision'], (cell['block_x'], cell['block_y']), f'timed-{index:03d}',
                            ['--mode', 'benchmark', '--no-save-final', '--warmup-ms', '200',
                             '--min-region-s', '0.4', '--max-repetitions', '100000'], '0.012')
    timing, nvml = result['timing'], result['nvml']
    region = timing['kernel_region_total_s']
    assert region >= 0.4 and result['output']['final_checksum']
    with (directory / 'nvml_samples.csv').open() as stream:
        snapshots = [row for row in csv.DictReader(stream) if
                     nvml['energy_region_start_s'] <= float(row['t_s']) <= nvml['energy_region_end_s']]
    kernel = timing['kernel_time_per_sim_s']
    loaded = [row for row in snapshots if int(row['util_gpu_pct']) >= 80]
    rows.append(dict(cell, run_order=index, steps=result['config']['steps'], kernel_s=kernel, region_s=region,
                     gfx_2400_samples=sum(int(r['sm_clock_mhz']) == 2400 for r in loaded), loaded_samples=len(loaded),
                     memory_mhz='/'.join(sorted({r['mem_clock_mhz'] for r in loaded})),
                     event_samples=sum(int(r['clock_event_reasons'], 0) != 0 for r in loaded),
                     state_checksum=result['output']['final_checksum'], grid_x=result['config']['grid'][0],
                     grid_y=result['config']['grid'][1]))
save_csv('timing.csv', rows)
PY
