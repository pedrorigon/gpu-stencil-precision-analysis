#!/usr/bin/env bash
#SBATCH --job-name=stencil-refinement
#SBATCH --nodes=1
#SBATCH --exclusive
#SBATCH --qos=short
#SBATCH --time=01:00:00
#SBATCH --propagate=NONE
#SBATCH --output=stencil-refinement-%j.out
# DEC-050: coleta de acurácia FP64 em uma alocação própria. Nenhum tempo entra na análise de desempenho.
# STENCIL_COMMIT fixa a revisão. STENCIL_SOURCE e STENCIL_BUNDLE são opcionais para uma revisão local.
set -euo pipefail

node="$(hostname -s)"
job="${SLURM_JOB_ID:?execute a coleta em uma alocação do PCAD}"
[[ "$(squeue -h -j "$job" -t R -o %N)" == "$node" ]] || { echo "job $job fora de $node" >&2; exit 2; }
part="${SLURM_JOB_PARTITION:?partição da alocação ausente}"
source_repo="${STENCIL_SOURCE:-$HOME/gpu-stencil-precision-analysis}"
reprohpc_podman_args=()
if [[ -r "$source_repo/environment/reprohpc_runtime.sh" ]]; then
  source "$source_repo/environment/reprohpc_runtime.sh"
  stencil_reprohpc_runtime
fi
commit="${STENCIL_COMMIT:?indique a revisão da coleta}"
platform="experiments/platforms/pcad-$part-factorial.json"
common="experiments/runner/common.py"
site() { python3 "$source_repo/$common" site "$source_repo/$platform" "$1" --node "$node"; }
scratch="$(site scratch)"
[[ -n "$scratch" && -d "${scratch%/*}" ]] || { echo "scratch do nó indisponível" >&2; exit 2; }
work="$scratch/refinement-$job"
mkdir -p "$scratch"
mkdir "$work"
git clone --quiet --no-checkout --shared "$source_repo" "$work/src"
cd "$work/src"
if [[ -n "${STENCIL_BUNDLE:-}" ]]; then git fetch --quiet "$STENCIL_BUNDLE" HEAD; fi
git checkout --quiet --detach "$commit"
[[ "$(git rev-parse HEAD)" == "$commit" ]]

uid="$(id -u)"
if [[ -w "/run/user/$uid" ]]; then
  export XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus"
fi
apps="$(nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader)"
[[ -z "$apps" ]] || { echo "outros processos encontrados na GPU: $apps" >&2; exit 2; }
container="$(site container)"
[[ "$container" == podman:* ]]
image="${container#podman:}"
if ! podman image exists "$image"; then
  archive="$(site image_archive)"
  (cd "$(dirname "$archive")" && sha256sum -c "$(basename "$archive").sha256")
  gzip -dc "$archive" | podman load
fi
case "$(uname -m):$(podman image inspect --format '{{.Architecture}}' "$image")" in
  x86_64:amd64|aarch64:arm64) ;;
  *) echo "arquitetura da imagem incompatível com o nó" >&2; exit 2 ;;
esac
STENCIL_IMAGE_ID="$(podman image inspect --format '{{.Id}}' "$image")"
export STENCIL_IMAGE_ID
in_container() {
  podman run --rm --label "stencil.job=$job" --device nvidia.com/gpu=all --hostname "$node" \
    -v "$PWD:/work" -w /work "${reprohpc_podman_args[@]}" -e STENCIL_IMAGE_ID -e SLURM_JOB_ID "$image" "$@"
}

id="${commit:0:7}-refinement-$node-$job"
stage="results/raw/$id"
dest="$HOME/stencil-refinement/${commit:0:7}/$node-$job"
mkdir -p "$stage/logs"
in_container nvidia-smi -L | tee "$stage/logs/device.txt"
in_container nvcc --version | tee "$stage/logs/cuda.txt"
build="$(in_container environment/build.sh stencil_compare fletcher_fp64 hotspot3d 2>"$stage/logs/build.log" | tail -n 1)"
[[ "$build" == /work/* ]]
in_container python3 tests/numerical/test_stencil_compare.py --build-dir "$build" | tee "$stage/logs/comparator.txt"
rc=0
in_container python3 experiments/runner/collect_refinement.py --build-dir "$build" \
  --workload-id fl-tti-c248-a16-t0.5 --workload-id hs3d-512x512x8-s5000 --hotspot-pilot \
  --output-root "/work/$stage" --campaign-id collection | tee "$stage/logs/refinement.txt" || rc=$?
if [[ -f "$stage/collection/refinement.json" ]]; then
  in_container python3 analysis/numerical_adequacy.py --refinement "$stage/collection/refinement.json" \
    --output-dir "$stage/analysis" || rc=$?
fi
copier=experiments/runner/slurm/copy_raw.sh
mkdir -p "$dest"
bash "$copier" can-copy "$job" 180 "$stage"
bash "$copier" final "$stage" "$dest/raw.tar" "$dest/COPIA_FINAL.txt" "$id"
exit "$rc"
