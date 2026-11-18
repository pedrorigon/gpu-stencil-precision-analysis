#!/usr/bin/env bash
# Configure the stencil CUDA targets for the allocated accelerator.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ -n "${CUDA_HOME:-}" ]]; then
  nvcc="$CUDA_HOME/bin/nvcc"
elif command -v nvcc >/dev/null 2>&1; then
  nvcc="$(command -v nvcc)"
elif [[ -x /usr/local/cuda/bin/nvcc ]]; then
  nvcc=/usr/local/cuda/bin/nvcc
else
  echo "build.sh: nvcc is unavailable; set CUDA_HOME" >&2
  exit 1
fi
"$nvcc" --version >/dev/null || { echo "build.sh: $nvcc failed to execute" >&2; exit 1; }

arch="${CUDA_ARCH:-}"
if [[ -z "$arch" ]] && command -v nvidia-smi >/dev/null 2>&1; then
  arch="$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader 2>/dev/null | tr -d '. ' | sort -u | paste -sd';' || true)"
fi
if [[ -z "$arch" ]]; then
  echo "build.sh: no GPU detected; set CUDA_ARCH (for example, 86)" >&2
  exit 1
fi


platform="$(uname -m)-sm${arch//;/_}${STENCIL_ENV_TAG:+-$STENCIL_ENV_TAG}"
build_dir="${BUILD_DIR:-$root/build/$platform}"
cmake -S "$root" -B "$build_dir" -DCMAKE_BUILD_TYPE="${BUILD_TYPE:-Release}" \
      -DCMAKE_CUDA_COMPILER="$nvcc" -DCMAKE_CUDA_ARCHITECTURES="$arch" >&2
targets=()
if (( $# )); then targets=(--target "$@"); fi
cmake --build "$build_dir" -j "${BUILD_JOBS:-${REPROHPC_CPUS:-$(nproc)}}" "${targets[@]}" >&2
echo "$build_dir"
