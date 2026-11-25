#!/bin/bash
set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SIF="${HOME}/singularity/x86_hip_portability.sif"
BUILD_DIR="${PROJECT_ROOT}/build"
BIN_DIR="${PROJECT_ROOT}/binaries/hip_amd"

HIP_ARCH="native"

SING="singularity exec --rocm --bind ${PROJECT_ROOT}:${PROJECT_ROOT} ${SIF}"

mkdir -p "${BIN_DIR}"

echo "=========================================================="
echo "   Building for AMD HIP/ROCm (x86)"
echo "=========================================================="

echo -e "\n>> [1/1] Building HIP..."
rm -rf "${BUILD_DIR}" && mkdir -p "${BUILD_DIR}"
${SING} cmake -S "${PROJECT_ROOT}" -B "${BUILD_DIR}" \
    -D BACKEND=HIP \
    -D CMAKE_CXX_COMPILER=hipcc \
    -D CMAKE_HIP_ARCHITECTURES="${HIP_ARCH}" \
    -D CMAKE_BUILD_TYPE=Release
${SING} cmake --build "${BUILD_DIR}" -j$(nproc)
mv "${BUILD_DIR}/fletcher_HIP" "${BIN_DIR}/"

rm -rf "${BUILD_DIR}"

echo "----------------------------------------------------------"
echo "Binaries written to: ${BIN_DIR}"
ls -lh "${BIN_DIR}"
