#!/usr/bin/env bash
# G2 (DEC-080) · Measured DRAM, L2, FP32 and FP64 ceilings of one PCAD GPU under the X6 power budget (DEC-081): the
# graphics ceiling and the memory clock locked with gpu_control, at the board's default power limit. The job compiles
# gpu-ceilings.cu inside the pinned stencil image, runs it, and samples clocks, power and clock-event reasons with
# nvidia-smi every 100 ms. Diagnostic only. Submit with sbatch from the stage directory, which holds this script and
# gpu-ceilings.cu, passing NODE, GRAPHICS_MHZ, MEMORY_MHZ, IMAGE_ID and IMAGE_ARCHIVE in the environment.
#SBATCH --job-name=paper1-gpu-ceilings
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --qos=short
#SBATCH --time=00:40:00
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
test -n "${SLURM_JOB_ID:-}"
test "$(hostname -s)" = "$NODE"
stage="$HOME/.reprohpc/validations/g2-ceilings"
out="$stage/ceilings-$NODE-$SLURM_JOB_ID"
mkdir "$out"
restore=0
sampler=
finish() {
    status=$?
    trap - EXIT
    if [[ -n $sampler ]]; then
        kill "$sampler" 2> /dev/null || true
        wait "$sampler" 2> /dev/null || true
    fi
    if [[ $restore = 1 ]]; then
        gpu_control auto > "$out/restore.stdout" 2> "$out/restore.stderr" || status=1
    fi
    nvidia-smi --query-gpu=clocks.gr,clocks.mem,pstate,power.limit --format=csv > "$out/gpu-after.csv" || status=1
    (cd "$out" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$out/MANIFEST.sha256"
    exit "$status"
}
trap finish EXIT
printf '%s\n' automation_validation_only > "$out/measurement-use.txt"
printf 'node=%s graphics_mhz=%s memory_mhz=%s image_id=%s image_archive=%s\n' \
    "$NODE" "$GRAPHICS_MHZ" "$MEMORY_MHZ" "$IMAGE_ID" "$IMAGE_ARCHIVE" > "$out/parameters.txt"
cp "$stage/gpu-ceilings.sh" "$out/diagnostic.sh"
cp "$stage/gpu-ceilings.cu" "$out/gpu-ceilings.cu"
if ! podman image exists "$IMAGE_ID"; then
    (cd "$(dirname "$IMAGE_ARCHIVE")" && sha256sum -c "$(basename "$IMAGE_ARCHIVE").sha256") > "$out/image-check.log"
    podman load -q -i "$IMAGE_ARCHIVE" > "$out/image-load.log"
fi
podman image exists "$IMAGE_ID"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test "$(printf '%s\n' "$device" | wc -l)" = 1
test -z "$(nvidia-smi -i "$device" --query-compute-apps=pid --format=csv,noheader)"
nvidia-smi -i "$device" --query-gpu=name,uuid,driver_version,clocks.gr,clocks.mem,pstate,power.limit,power.default_limit \
    --format=csv > "$out/gpu-before.csv"
nvidia-smi -i "$device" --query-supported-clocks=memory,graphics --format=csv > "$out/supported-clocks.csv"
grep -q "^$MEMORY_MHZ MHz, $GRAPHICS_MHZ MHz$" "$out/supported-clocks.csv"
# The budget runs at the board's default limit: refuse a node whose limit was changed.
read -r limit default < <(nvidia-smi -i "$device" --query-gpu=power.limit,power.default_limit \
    --format=csv,noheader,nounits | tr -d ',')
test "$limit" = "$default"
restore=1
gpu_control "$MEMORY_MHZ" "$GRAPHICS_MHZ" > "$out/control.stdout" 2> "$out/control.stderr"
nvidia-smi -i "$device" --query-gpu=clocks.gr,clocks.mem --format=csv > "$out/gpu-locked.csv"
nvidia-smi -i "$device" --format=csv -lms 100 \
    --query-gpu=timestamp,clocks.sm,clocks.mem,power.draw,temperature.gpu,utilization.gpu,clocks_event_reasons.active \
    > "$out/gpu-samples.csv" &
sampler=$!
podman run --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
    --volume "$out:/field" --workdir /field "$IMAGE_ID" bash -c \
    'nvcc --version > nvcc.txt && nvcc -O3 -std=c++17 -arch=sm_89 -o gpu-ceilings gpu-ceilings.cu &&
     ./gpu-ceilings > ceilings.json && python3 -c "import json; json.load(open(\"ceilings.json\"))"' \
    > "$out/run.stdout" 2> "$out/run.stderr"
