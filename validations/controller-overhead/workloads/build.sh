#!/usr/bin/env bash
# Build the overhead workloads into DIRECTORY: the CPU classes always, the GPU classes when nvcc is available.
set -euo pipefail
source="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
output="${1:?usage: build.sh DIRECTORY}"
mkdir -p "$output"
cc="${CC:-cc}"
"$cc" -O2 -std=c11 -D_POSIX_C_SOURCE=200809L -o "$output/cpu_loop" "$source/cpu_loop.c"
"$cc" -O2 -std=c11 -D_POSIX_C_SOURCE=200809L -fopenmp -o "$output/triad" "$source/triad.c"
"$cc" -O2 -std=c11 -D_POSIX_C_SOURCE=200809L -o "$output/small_files" "$source/small_files.c"
if command -v nvcc >/dev/null 2>&1; then
    # The shared CUDA runtime keeps the binary small enough to stage; the image provides the same library.
    nvcc -O2 -std=c++17 -cudart shared -o "$output/gpu" "$source/gpu.cu"
fi
