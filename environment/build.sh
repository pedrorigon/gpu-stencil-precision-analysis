#!/usr/bin/env bash
# Compila o projeto em build/<arquitetura-host>-sm<cc>/ para a(s) GPU(s) presente(s).
# Diretórios separados por plataforma porque o /home pode ser compartilhado entre nós de arquiteturas
# diferentes (ex.: PCAD grace = aarch64 + L40S, tupi = x86_64 + RTX 4090).
# Variáveis opcionais:
#   CUDA_HOME   toolkit a usar (senão: nvcc no PATH, depois /usr/local/cuda)
#   CUDA_ARCH   capacidades de computação, ex. "86" ou "80;90" (senão: detectadas via nvidia-smi)
#   BUILD_DIR, BUILD_TYPE (Release), BUILD_JOBS, STENCIL_ENV_TAG (sufixo do diretório; o shell Nix usa "nix")
# Argumentos posicionais opcionais selecionam alvos CMake. Imprime o diretório de build na última linha.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ -n "${CUDA_HOME:-}" ]]; then
  nvcc="$CUDA_HOME/bin/nvcc"
elif command -v nvcc >/dev/null 2>&1; then
  nvcc="$(command -v nvcc)"
elif [[ -x /usr/local/cuda/bin/nvcc ]]; then
  nvcc=/usr/local/cuda/bin/nvcc
else
  echo "build.sh: nvcc não encontrado; defina CUDA_HOME" >&2
  exit 1
fi
"$nvcc" --version >/dev/null || { echo "build.sh: $nvcc não executa (nó de login sem compilação?)" >&2; exit 1; }

arch="${CUDA_ARCH:-}"
if [[ -z "$arch" ]] && command -v nvidia-smi >/dev/null 2>&1; then
  arch="$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader 2>/dev/null | tr -d '. ' | sort -u | paste -sd';' || true)"
fi
if [[ -z "$arch" ]]; then
  echo "build.sh: nenhuma GPU detectada; defina CUDA_ARCH (ex.: 86)" >&2
  exit 1
fi

# STENCIL_ENV_TAG (ex.: "nix", definido pelo flake.nix) separa builds de toolchains diferentes.
platform="$(uname -m)-sm${arch//;/_}${STENCIL_ENV_TAG:+-$STENCIL_ENV_TAG}"
build_dir="${BUILD_DIR:-$root/build/$platform}"
cmake -S "$root" -B "$build_dir" -DCMAKE_BUILD_TYPE="${BUILD_TYPE:-Release}" \
      -DCMAKE_CUDA_COMPILER="$nvcc" -DCMAKE_CUDA_ARCHITECTURES="$arch" >&2
targets=()
if (( $# )); then targets=(--target "$@"); fi
cmake --build "$build_dir" -j "${BUILD_JOBS:-$(nproc)}" "${targets[@]}" >&2
echo "$build_dir"
