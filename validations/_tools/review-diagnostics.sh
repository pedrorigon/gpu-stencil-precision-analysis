#!/usr/bin/env bash
# Desenvolvimento · V23: diagnósticos das revisões independentes (validations/review-diagnostics/protocolo.md) num passo
# de uma alocação Slurm existente. Aplica os controles de CPU e GPU do protocolo com os mesmos utilitários do backend PCAD
# do ReproHPC (cpufreq-set, arquivo de boost, gpu_control), restaura o estado inicial na saída, mesmo com erro, e chama o
# driver dentro da imagem fixada em cada fase. É classe automation_validation_only, como as triagens técnicas da V11.
# Uso: review-diagnostics.sh STAGE REVISION BUNDLE_SHA256 IMAGE_ID TAG
# STAGE guarda study-REVISION.bundle; a saída vai para STAGE/TAG-JOB-STEP, fechada com MANIFEST.sha256.
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC GIT_LFS_SKIP_SMUDGE=1
test "$#" = 5
stage=$1 revision=$2 bundle_sha=$3 image=$4 tag=$5
test -n "${SLURM_JOB_ID:-}" && test -n "${SLURM_STEP_ID:-}"
bundle="$stage/study-$revision.bundle"
test "$(sha256sum "$bundle" | cut -d' ' -f1)" = "$bundle_sha"
out="$stage/$tag-$SLURM_JOB_ID-$SLURM_STEP_ID"
mkdir "$out"
phase() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$1" >> "$out/phase.log"; }
printf '%s\n' automation_validation_only > "$out/measurement-use.txt"
printf '%s\n' "$revision" > "$out/revision.txt"
hostname -s > "$out/host.txt"

base_khz=2100000
low_khz=1200000
boost_file=/sys/devices/system/cpu/cpufreq/boost
cpus=$(find /sys/devices/system/cpu -maxdepth 1 -name 'cpu[0-9]*' -printf '%f\n' | sed 's/^cpu//' | sort -n)
hw_min=$(cat /sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_min_freq)
cpu_state() {
    echo cpu,governor,min_khz,max_khz,cur_khz
    for c in $cpus; do
        d=/sys/devices/system/cpu/cpu$c/cpufreq
        printf '%s,%s,%s,%s,%s\n' "$c" "$(cat "$d/scaling_governor")" "$(cat "$d/scaling_min_freq")" \
            "$(cat "$d/scaling_max_freq")" "$(cat "$d/scaling_cur_freq")"
    done
}
cpu_state > "$out/cpu-initial.csv"
boost_initial=$(cat "$boost_file")
printf '%s\n' "$boost_initial" > "$out/boost-initial.txt"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test "$(printf '%s\n' "$device" | wc -l)" = 1
test -z "$(nvidia-smi -i "$device" --query-compute-apps=pid --format=csv,noheader)"
gpu_state() {
    nvidia-smi -i "$device" --format=csv --query-gpu=timestamp,name,uuid,driver_version,vbios_version,clocks.gr,\
clocks.mem,clocks.applications.graphics,clocks.applications.memory,power.draw,power.limit,temperature.gpu,pstate,\
clocks_event_reasons.active
}
gpu_state > "$out/gpu-initial.csv"
nvidia-smi -q > "$out/nvidia-smi-q.txt"
lscpu > "$out/lscpu.txt"
work=

restore() {
    status=$?
    trap - EXIT
    set +e
    printf '%s\n' "$boost_initial" > "$boost_file"
    tail -n +2 "$out/cpu-initial.csv" | while IFS=, read -r c governor min max _; do
        cpufreq-set -c "$c" -d "$hw_min" && cpufreq-set -c "$c" -u "$max" && cpufreq-set -c "$c" -d "$min" &&
            cpufreq-set -c "$c" -g "$governor"
    done
    gpu_control auto > "$out/gpu-restore.log" 2>&1
    cpu_state > "$out/cpu-restored.csv"
    cat "$boost_file" > "$out/boost-restored.txt"
    gpu_state > "$out/gpu-restored.csv"
    [[ -n $work ]] && rm -rf "$work"
    phase "end status=$status"
    (cd "$out" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$out/MANIFEST.sha256"
    exit "$status"
}
trap restore EXIT

set_cpu() {
    local khz=$1 c d
    printf '0\n' > "$boost_file"
    for c in $cpus; do
        cpufreq-set -c "$c" -g performance
        cpufreq-set -c "$c" -d "$hw_min"
        cpufreq-set -c "$c" -u "$khz"
        cpufreq-set -c "$c" -d "$khz"
    done
    for c in $cpus; do
        d=/sys/devices/system/cpu/cpu$c/cpufreq
        test "$(cat "$d/scaling_governor")" = performance
        test "$(cat "$d/scaling_min_freq")" = "$khz"
        test "$(cat "$d/scaling_max_freq")" = "$khz"
    done
    test "$(cat "$boost_file")" = 0
}

phase prepare
podman image exists "$image"
work=$(mktemp -d "/scratch/$USER/review-diagnostics.XXXXXXXX")
git clone --quiet --no-checkout -- "$HOME/gpu-stencil-precision-analysis" "$work/source"
git -C "$work/source" fetch --quiet -- "$bundle" HEAD
git -C "$work/source" switch --quiet --detach "$revision"
test "$(git -C "$work/source" rev-parse HEAD)" = "$revision"
test -z "$(git -C "$work/source" status --porcelain)"
mkdir "$work/scratch"
container() {  # CPUS, then the command run inside the pinned image
    # Rootless podman has no cpuset controller on the PCAD nodes; as the ReproHPC does, taskset pins the launcher and
    # the container inherits its affinity.
    local cpus=$1
    shift
    taskset -c "$cpus" podman run --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
        --env STENCIL_ENV_TAG=nix-oci --volume "$work/source:/study" --volume "$out:/field" \
        --volume "$work/scratch:/work-scratch" --workdir /study "$image" "$@"
}

phase build
container 0-15 bash -c 'set -euo pipefail
nvcc --version > /field/nvcc.txt
build=$(applications/build.sh hotspot3d hotspot3d_nofma stencil_compare 2> /field/build.log | tail -n 1)
printf "%s\n" "$build" > /field/build-dir.txt
(cd "$build" && sha256sum hotspot3d hotspot3d_nofma stencil_compare) > /field/binaries.sha256
ctest --test-dir "$build" --output-on-failure --no-tests=error \
    -R "^(test_hotspot3d_(analytic|cpu_bitwise|modes)|test_stencil_compare)$" > /field/ctest.log 2>&1' \
    > "$out/build.stdout" 2> "$out/build.stderr"
build=$(cat "$out/build-dir.txt")
driver() {
    local cpuset=$1
    shift
    container "$cpuset" python3 /study/validations/_tools/review_diagnostics_driver.py "$@" --out /field --build "$build"
}
driver 12-15 design > "$out/design.stdout" 2> "$out/design.stderr"

phase controls
set_cpu "$base_khz"
lock=
for graphics in 2790 2775 2760 2745 2730 2715 2700 2520 2490; do
    if gpu_control 10251 "$graphics" >> "$out/gpu-lock.log" 2>&1; then
        lock=$graphics
        break
    fi
done
test -n "$lock"
printf '10251 %s\n' "$lock" > "$out/gpu-lock.txt"

phase graph-check
driver 12-15 graph-check > "$out/graph-check.stdout" 2> "$out/graph-check.stderr" ||
    printf 'graph-check %s\n' "$?" >> "$out/failures.txt"

for block in 1 2 3 4 5 6; do
    arm=base khz=$base_khz
    if (( block % 2 == 0 )); then arm=low khz=$low_khz; fi
    set_cpu "$khz"
    cpu_state > "$out/cpu-block-$block.csv"
    gpu_state > "$out/gpu-block-$block.csv"
    phase "timing block $block $arm"
    driver 12-15 timing --block "$block" --arm "$arm" > "$out/timing-block-$block.stdout" \
        2> "$out/timing-block-$block.stderr" || printf 'timing block %s %s\n' "$block" "$?" >> "$out/failures.txt"
done

set_cpu "$base_khz"
phase horizon
driver 12-15 horizon --work /work-scratch > "$out/horizon.stdout" 2> "$out/horizon.stderr" ||
    printf 'horizon %s\n' "$?" >> "$out/failures.txt"
phase done
