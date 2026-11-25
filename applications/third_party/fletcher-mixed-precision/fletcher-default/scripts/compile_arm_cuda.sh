#!/bin/bash
set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SIF="${HOME}/singularity/arm_cuda_portability.sif"
BUILD_DIR="${PROJECT_ROOT}/build"
BIN_DIR="${PROJECT_ROOT}/binaries/nvidia_arm"

ARCH="89"

SING="singularity exec --nv --bind ${PROJECT_ROOT}:${PROJECT_ROOT} ${SIF}"

mkdir -p "${BIN_DIR}"

echo "=========================================================="
echo "   Building for NVIDIA ARM (sm_${ARCH})"
echo "=========================================================="

echo -e "\n>> [1/2] Building CUDA..."
rm -rf "${BUILD_DIR}" && mkdir -p "${BUILD_DIR}"
${SING} cmake -S "${PROJECT_ROOT}" -B "${BUILD_DIR}" \
    -D BACKEND=CUDA \
    -D CMAKE_CUDA_ARCHITECTURES=${ARCH} \
    -D CMAKE_BUILD_TYPE=Release
${SING} cmake --build "${BUILD_DIR}" -j$(nproc)
mv "${BUILD_DIR}/fletcher_CUDA" "${BIN_DIR}/"

echo -e "\n>> [2/2] Building HIP on NVIDIA ARM..."
rm -rf "${BUILD_DIR}" && mkdir -p "${BUILD_DIR}"
(
    export HIP_PLATFORM=nvidia
    ${SING} cmake -S "${PROJECT_ROOT}" -B "${BUILD_DIR}" \
        -D BACKEND=HIP \
        -D CMAKE_CXX_COMPILER=hipcc \
        -D CMAKE_HIP_ARCHITECTURES=${ARCH} \
        -D CMAKE_BUILD_TYPE=Release
    ${SING} cmake --build "${BUILD_DIR}" -j$(nproc)
    mv "${BUILD_DIR}/fletcher_HIP" "${BIN_DIR}/fletcher_HIP_NVIDIA"
) || echo "WARNING: HIP on NVIDIA build failed. Check that hip-runtime-nvidia is available for aarch64."

rm -rf "${BUILD_DIR}"

echo "----------------------------------------------------------"
echo "Binaries written to: ${BIN_DIR}"
ls -lh "${BIN_DIR}"
