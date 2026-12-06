#!/usr/bin/env bash
# Desenvolvimento · Build completo e CTest de uma revisão do estudo numa GPU do PCAD, dentro da imagem fixada e sem o
# ReproHPC. É um diagnóstico de desenvolvimento (automation_validation_only): confere código novo na GPU antes de uma
# validação registrada, que repete o CTest no preparo de cada execução. A revisão chega num bundle git com a ref HEAD,
# aplicado sobre um clone do checkout do cluster (base do bundle em paper1-bundle-base). Submeta com sbatch a partir do
# diretório de estágio, que guarda este script e o bundle, com --partition e --nodelist do nó e, no ambiente, NODE,
# REVISION, BUNDLE (nome do arquivo no estágio), IMAGE_ID, IMAGE_ARCHIVE e, opcionalmente, CTEST_REGEX. Sem --nodelist,
# NODE vazio aceita o nó que o Slurm escolher na partição (o nome vai para parameters.txt e para o diretório de saída).
#SBATCH --job-name=paper1-ctest
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --gres=gpu:1
#SBATCH --qos=short
#SBATCH --time=01:30:00
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
test -n "${SLURM_JOB_ID:-}"
NODE=${NODE:-$(hostname -s)}
test "$(hostname -s)" = "$NODE"
stage="$HOME/.reprohpc/validations/dev-ctest"
out="$stage/ctest-$NODE-$SLURM_JOB_ID"
mkdir "$out"
work=
finish() {
    status=$?
    trap - EXIT
    nvidia-smi --query-gpu=clocks.gr,clocks.mem,pstate,power.limit --format=csv > "$out/gpu-after.csv" || status=1
    [[ -n $work ]] && rm -rf "$work"
    (cd "$out" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum) > "$out/MANIFEST.sha256"
    exit "$status"
}
trap finish EXIT
printf '%s\n' automation_validation_only > "$out/measurement-use.txt"
printf 'node=%s revision=%s bundle=%s image_id=%s image_archive=%s ctest_regex=%s\n' \
    "$NODE" "$REVISION" "$BUNDLE" "$IMAGE_ID" "$IMAGE_ARCHIVE" "${CTEST_REGEX:-}" > "$out/parameters.txt"
cp "$stage/ctest-diagnostic.sh" "$out/diagnostic.sh"
(cd "$stage" && sha256sum "$BUNDLE") > "$out/bundle.sha256"
if ! podman image exists "$IMAGE_ID"; then
    (cd "$(dirname "$IMAGE_ARCHIVE")" && sha256sum -c "$(basename "$IMAGE_ARCHIVE").sha256") > "$out/image-check.log"
    podman load -q -i "$IMAGE_ARCHIVE" > "$out/image-load.log"
fi
podman image exists "$IMAGE_ID"
work=$(mktemp -d "/scratch/$USER/paper1-ctest.XXXXXXXX")
export GIT_LFS_SKIP_SMUDGE=1
git clone --quiet --no-checkout -- "$HOME/gpu-stencil-precision-analysis" "$work/source"
git -C "$work/source" fetch --quiet "$stage/$BUNDLE" HEAD
git -C "$work/source" switch --quiet --detach "$REVISION"
test "$(git -C "$work/source" rev-parse HEAD)" = "$REVISION"
device=$(nvidia-smi --query-gpu=uuid --format=csv,noheader)
test "$(printf '%s\n' "$device" | wc -l)" = 1
test -z "$(nvidia-smi -i "$device" --query-compute-apps=pid --format=csv,noheader)"
nvidia-smi -i "$device" --query-gpu=name,uuid,driver_version,clocks.gr,clocks.mem,pstate,power.limit --format=csv \
    > "$out/gpu-before.csv"
podman run --rm --pull=never --device "nvidia.com/gpu=$device" --env CUDA_DEVICE_ORDER=PCI_BUS_ID \
    --env STENCIL_ENV_TAG=nix-oci --env "CTEST_REGEX=${CTEST_REGEX:-}" \
    --volume "$work/source:/study" --volume "$out:/field" --workdir /study "$IMAGE_ID" bash -c '
set -euo pipefail
nvcc --version > /field/nvcc.txt
build=$(applications/build.sh 2> /field/build.log | tail -n 1)
printf "%s\n" "$build" > /field/build-dir.txt
(cd "$build" && sha256sum fletcher*/fletcher_CUDA hotspot3d hotspot3d_nofma stencil_compare) > /field/binaries.sha256
status=0
if [[ -n $CTEST_REGEX ]]; then
    ctest --test-dir "$build" --output-on-failure --no-tests=error -R "$CTEST_REGEX" > /field/ctest.log 2>&1 || status=$?
else
    ctest --test-dir "$build" --output-on-failure > /field/ctest.log 2>&1 || status=$?
fi
# Saída completa de todos os testes (o ctest.log só mostra a dos que falham) e metadados das execuções, sem os
# estados binários.
cp "$build/Testing/Temporary/LastTest.log" /field/ctest-last.log || true
(cd "$build" && find test-output -type f ! -name "*.bin" -print0 | tar --null -czf /field/test-output.tar.gz -T -)
exit "$status"' > "$out/run.stdout" 2> "$out/run.stderr"
