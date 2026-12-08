#!/usr/bin/env bash
# Etapa 3, desenvolvimento: compila a revisão pedida na imagem fixada, roda as estratégias de cálculo reduzido nas cargas
# das figuras do campo (etapa3_dev_driver.py) e a suíte de testes, num passo de uma alocação Slurm existente, pela fila do
# ReproHPC. Sem controles de CPU e GPU: valida implementação e campo, não mede desempenho. Classe
# automation_validation_only, como as triagens técnicas.
# Uso: etapa3-dev.sh STAGE REVISION BUNDLE_SHA256 IMAGE_ID TAG PHASES [ONLY]
# PHASES: lista separada por vírgulas de build, fields, graph, nodes, fidelity, ctest, ctest-new. ONLY: estratégias,
# separadas por vírgulas; na fase fidelity, a parte do nó (k/n).
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC GIT_LFS_SKIP_SMUDGE=1
test "$#" -ge 6
stage=$1 revision=$2 bundle_sha=$3 image=$4 tag=$5 phases=$6 only=${7:-}
test -n "${SLURM_JOB_ID:-}" && test -n "${SLURM_STEP_ID:-}"
bundle="$stage/study-$revision.bundle"
test "$(sha256sum "$bundle" | cut -d' ' -f1)" = "$bundle_sha"
out="$stage/$tag-$SLURM_JOB_ID-$SLURM_STEP_ID"
mkdir "$out"
phase() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$1" >> "$out/phase.log"; }
printf '%s\n' automation_validation_only > "$out/measurement-use.txt"
printf '%s\n' "$revision" > "$out/revision.txt"
hostname -s > "$out/host.txt"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test "$(printf '%s\n' "$device" | wc -l)" = 1
nvidia-smi -q > "$out/nvidia-smi-q.txt"
work=
finish() {
    status=$?
    trap - EXIT
    set +e
    [[ -n $work ]] && rm -rf "$work"
    phase "end status=$status"
    (cd "$out" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$out/MANIFEST.sha256"
    exit "$status"
}
trap finish EXIT

phase prepare
podman image exists "$image"
work=$(mktemp -d "/scratch/$USER/etapa3-dev.XXXXXXXX")
git clone --quiet --no-checkout -- "$HOME/gpu-stencil-precision-analysis" "$work/source"
git -C "$work/source" fetch --quiet -- "$bundle" "refs/etapa3/dev"
git -C "$work/source" switch --quiet --detach "$revision"
test "$(git -C "$work/source" rev-parse HEAD)" = "$revision"
test -z "$(git -C "$work/source" status --porcelain)"
mkdir "$work/scratch"
cpus=$(nproc)
container() {  # o comando roda dentro da imagem fixada, com a GPU alocada
    taskset -c "0-$((cpus - 1))" podman run --rm --pull=never --device "nvidia.com/gpu=$device" \
        --env CUDA_DEVICE_ORDER=PCI_BUS_ID --env STENCIL_ENV_TAG=nix-oci --env BUILD_JOBS="$cpus" \
        --volume "$work/source:/study" --volume "$out:/field" --volume "$work/scratch:/work-scratch" \
        --workdir /study "$image" "$@"
}
has() { [[ ",$phases," == *",$1,"* ]]; }

phase build
container bash -c 'set -euo pipefail
nvcc --version > /field/nvcc.txt
build=$(applications/build.sh 2> /field/build.log | tail -n 1)
printf "%s\n" "$build" > /field/build-dir.txt
(cd "$build" && find . -maxdepth 2 -type f -perm -u+x \( -name "hotspot3d*" -o -name fletcher_CUDA -o -name stencil_compare \) \
    -print0 | sort -z | xargs -0 sha256sum) > /field/binaries.sha256' > "$out/build.stdout" 2> "$out/build.stderr"
build=$(cat "$out/build-dir.txt")

if has fields; then
    phase fields
    container python3 /study/validations/_tools/etapa3_dev_driver.py --build "$build" --out /work-scratch \
        ${only:+--only "$only"} > "$out/fields.stdout" 2> "$out/fields.stderr" || printf 'fields %s\n' "$?" >> "$out/failures.txt"
    cp -r "$work/scratch/fields" "$out/fields" 2> /dev/null || true
fi
if has graph; then
    phase graph
    container python3 /study/validations/_tools/etapa3_dev_driver.py --build "$build" --out /work-scratch --graph \
        > "$out/graph.stdout" 2> "$out/graph.stderr" || printf 'graph %s\n' "$?" >> "$out/failures.txt"
    cp -r "$work/scratch/graph" "$out/graph" 2> /dev/null || true
fi
if has nodes; then
    phase nodes
    nvidia-smi --query-gpu=clocks.sm,clocks.mem,power.limit,temperature.gpu --format=csv > "$out/nodes-gpu-before.csv"
    container python3 /study/validations/_tools/etapa3_dev_driver.py --build "$build" --out /work-scratch --nodes \
        > "$out/nodes.stdout" 2> "$out/nodes.stderr" || printf 'nodes %s\n' "$?" >> "$out/failures.txt"
    cp -r "$work/scratch/nodes" "$out/nodes" 2> /dev/null || true
fi
if has fidelity; then
    phase fidelity
    container python3 /study/validations/_tools/etapa3_dev_driver.py --build "$build" --out /work-scratch --fidelity \
        --part "${only:-1/1}" > "$out/fidelity.stdout" 2> "$out/fidelity.stderr" || printf 'fidelity %s\n' "$?" >> "$out/failures.txt"
    cp -r "$work/scratch/fidelity" "$out/fidelity" 2> /dev/null || true
fi
if has ctest-new; then
    phase ctest-new
    container ctest --test-dir "$build" --output-on-failure --no-tests=error -R '^(test_etapa3_strategies|test_rounded_arith)$' \
        > "$out/ctest-new.log" 2>&1 || printf 'ctest-new %s\n' "$?" >> "$out/failures.txt"
fi
if has ctest; then
    phase ctest
    container ctest --test-dir "$build" --output-on-failure --no-tests=error > "$out/ctest.log" 2>&1 ||
        printf 'ctest %s\n' "$?" >> "$out/failures.txt"
fi
phase done
