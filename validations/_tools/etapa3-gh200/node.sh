#!/usr/bin/env bash
# Etapa 3, GH200: executado em cada nó implantado (usuário comum). Carrega a imagem ARM64 fixada, faz o checkout da
# revisão, compila no contêiner para a GPU do nó (SM 9.0), roda os testes novos e a parte k/n do fatorial do Fletcher
# (etapa3_dev_driver.py --factorial) ou, no modo fidelity, a parte k/n da fidelidade do Fletcher nas estratégias ONLY
# (etapa3_dev_driver.py --fidelity, estados no disco local do nó), gravando cada execução no diretório do job.
# Uso: node.sh STAGE RUN PART BLOCKS DEADLINE_EPOCH REVISION [MAX_ROWS] [factorial|fidelity] [ONLY]
set -euo pipefail
umask 077
stage=$1 run=$2 part=$3 blocks=$4 deadline=$5 revision=$6 max_rows=${7:-0} mode=${8:-factorial} only=${9:-}
[[ $mode = factorial || ( $mode = fidelity && -n $only ) ]]
image=sha256:0b00c806175d2a3a745f47d0ae253591254603f91025f98f4bb2c7d0d85e05ba
host=$(hostname -s)
out="$run/$host"
mkdir -p "$out"
phase() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$1" >> "$out/phase.log"; }
phase "start part=$part blocks=$blocks deadline=$deadline revision=$revision mode=$mode only=$only"
nvidia-smi -q > "$out/nvidia-smi-q.txt"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
podman image exists "$image" || podman load -q -i "$stage/gpu-stencil-env-nixpkgs-6f06d20-aarch64.tar.gz" > "$out/podman-load.txt"
podman image exists "$image"
work=$(mktemp -d /tmp/e3gh.XXXXXXXX)
git clone --quiet --no-checkout "$stage/study.bundle" "$work/source"
git -C "$work/source" switch --quiet --detach "$revision"
test -z "$(git -C "$work/source" status --porcelain)"
mkdir "$work/scratch"
cpus=$(nproc)
container() {
    podman run --rm --pull=never --network=none --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
        --env STENCIL_ENV_TAG=nix-oci --env BUILD_JOBS="$cpus" --volume "$work/source:/study" --volume "$out:/out" \
        --volume "$work/scratch:/work-scratch" --workdir /study "$image" "$@"
}
phase build
container bash -c 'set -euo pipefail
nvcc --version > /out/nvcc.txt
build=$(applications/build.sh 2> /out/build.log | tail -n 1)
printf "%s\n" "$build" > /out/build-dir.txt
(cd "$build" && find . -maxdepth 2 -type f -perm -u+x \( -name "hotspot3d*" -o -name fletcher_CUDA -o -name stencil_compare \) \
    -print0 | sort -z | xargs -0 sha256sum) > /out/binaries.sha256'
build=$(cat "$out/build-dir.txt")
phase ctest-new
container ctest --test-dir "$build" --output-on-failure --no-tests=error -R '^(test_etapa3_strategies|test_rounded_arith)$' \
    > "$out/ctest-new.log" 2>&1 || printf 'ctest-new %s\n' "$?" >> "$out/failures.txt"
if [[ $mode = fidelity ]]; then
    phase fidelity
    container python3 /study/validations/_tools/etapa3_dev_driver.py --build "$build" --out /out --work /work-scratch \
        --fidelity --apps fletcher --only "$only" --part "$part" \
        > "$out/fidelity.stdout" 2> "$out/fidelity.stderr" || printf 'fidelity %s\n' "$?" >> "$out/failures.txt"
else
    phase factorial
    container python3 /study/validations/_tools/etapa3_dev_driver.py --build "$build" --out /out --work /work-scratch \
        --factorial --app fletcher --part "$part" --blocks "$blocks" --deadline-epoch "$deadline" --max-rows "$max_rows" \
        > "$out/factorial.stdout" 2> "$out/factorial.stderr" || printf 'factorial %s\n' "$?" >> "$out/failures.txt"
fi
phase done
rm -rf "$work"
(cd "$out" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$out/MANIFEST.sha256"
