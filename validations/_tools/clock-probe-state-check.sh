#!/usr/bin/env bash
# V12 · Clock probes without final fields (bf02639), as a step of allocation 841694 on tupi2 (DEC-080).
# The saved-state and checksum-only probes of each anchor workload must keep one final checksum, at least 5 s of
# kernel region and NVML samples in the region. Diagnostic only; no clock is changed.
# The binaries mount at /binaries: the image's HOME is /build, where its entrypoint links the host driver.
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
stage="$HOME/.reprohpc/validations/paper1-tupi2-841694"
test "$SLURM_JOB_ID" = 841694
test "$(hostname -s)" = tupi2
revision=bf02639f2ae43d99662c40f9f4040373e2661c4c
image=b50453877805b468653084eae0e366cd8a11c9f5937b354f917a744cb1809fce
framework="$stage/reprohpc-f1c38afbf074b08e2f1dc79762851ebe90720082.pyz"
source_bundle="$stage/study-$revision.bundle"
native="$stage/native-raw/native-stencil-smoke/tupi2/20261127T232435Z_7b69f6515f27_0d30f5ceb3c7_aa5f230a77204c279427363749aac562/sessions/0001/attempt-0001/artifacts/prepared-artifacts/source/build/x86_64-sm89-nix-oci"
check="$stage/clock-probe-state-$SLURM_STEP_ID"
mkdir "$check"
trap '(cd "$check" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$check/MANIFEST.sha256"' EXIT
printf '%s\n' automation_validation_only > "$check/measurement-use.txt"
printf '%s\n' "$revision" > "$check/probe-revision.txt"
printf '%s\n' 0d30f5ceb3c7a856db74d0b833fca8ff62e57cfd > "$check/binary-revision.txt"
printf '%s  %s\n' 02dec846bd83889f8d3e959e2ae4b6117fe46d27c1e7ecca96b7ed8110da84bd "$source_bundle" \
    f7a4e2715e92901b4313c8e60a2b61934cc3af937e2c1c45b60dae628f11900b "$framework" \
    a5bf9fab4abcbc254ff2f0e23752f077bc26b74643bd9964f5510b5fcd892bc2 "$native/fletcher_fp64/fletcher_CUDA" \
    5a3b5034f3f901844f618efb3225802dad03f7df63d7af8430f47909a4926a75 "$native/hotspot3d" | sha256sum -c > "$check/inputs.sha256"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test -n "$device"
test -z "$(nvidia-smi -i "$device" --query-compute-apps=pid --format=csv,noheader)"
work=$(mktemp -d "/scratch/$USER/paper1-clock-state.XXXXXXXX")
export GIT_LFS_SKIP_SMUDGE=1
git clone -q --no-checkout -- "$HOME/gpu-stencil-precision-analysis" "$work/source"
git -C "$work/source" fetch -q -- "$source_bundle" HEAD
git -C "$work/source" switch -q --detach "$revision"
podman run --interactive --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
    --env PYTHONPATH=/framework.pyz:/study/applications/integration \
    --volume "$framework:/framework.pyz:ro" --volume "$work/source:/study:ro" --volume "$native:/binaries:ro" \
    --volume "$check:/field" --workdir /field "$image" python3 - <<'PY' > "$check/run.stdout" 2> "$check/run.stderr"
import csv
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic

import common as C


root = Path('/field')
workloads = ['fl-tti-c184-a16-t0.5', 'hs3d-512x512x8-s5000']
catalogue = C.load_workloads(C.workload_catalogs())
design = root / 'design.csv'
with design.open('x', encoding='utf-8') as stream:
    stream.write('workload_id,precision,rounding_seed\n')
    for name in workloads:
        stream.write(f'{name},fp64,29\n')
records = []
for number, name in enumerate(workloads, 1):
    checksums = set()
    for save in (True, False):
        label = f'{number}-' + ('saved' if save else 'checksum-only')
        directory = root / label
        directory.mkdir()
        if save:
            argv = C.command('/binaries', catalogue[name], 'fp64', directory, 'clock-probe', 0, host_memory='pinned',
                             extra=('--min-region-s', 5, '--max-repetitions', 10000000, '--rounding-seed', 29))
        else:
            argv = [sys.executable, '/study/applications/integration/probe_load.py', '--design', str(design), '--row',
                    str(number), '--build-dir', '/binaries', '--host-memory', 'pinned', '--output', str(directory),
                    '--seconds', '3', '--soak', '2']
        started = monotonic()
        with (directory / 'stdout.txt').open('w') as output, (directory / 'stderr.txt').open('w') as errors:
            subprocess.run(list(map(str, argv)), env=C.run_env(), stdout=output, stderr=errors, check=True)
        elapsed = monotonic() - started
        result = json.loads((directory / 'result.json').read_text())
        state = directory / 'final_state.bin'
        checksum = result['output']['final_checksum']
        region = result['timing']['kernel_region_total_s']
        assert state.is_file() == save and result['status'] == 'ok' and checksum and region >= 5.0
        samples = result['nvml']['n_samples_in_region']
        assert samples > 0
        checksums.add(checksum)
        records.append(dict(workload=name, save_state=save, kernel_region_s=region, runner_s=elapsed,
                            state_bytes=state.stat().st_size if save else 0, final_checksum=checksum,
                            kernel_launches=result['timing']['kernel_launches'], nvml_samples=samples))
    assert len(checksums) == 1, name
with (root / 'paired.csv').open('x') as stream:
    writer = csv.DictWriter(stream, fieldnames=records[0].keys(), lineterminator='\n')
    writer.writeheader()
    writer.writerows(records)
PY
