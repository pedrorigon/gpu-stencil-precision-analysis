# Fletcher Wave Propagation: default kernel

Seismic wave propagation with the Fletcher method in TTI media, reduced to a
single propagation kernel, `kernel_propagate`, which is fletcher-baseline's
kernel_type 11. It updates both wave fields in one kernel per time step, with
(p, q) packed as `Field2` and the XY plane staged in shared memory (2.5D
blocking).

## Requirements

- CMake 3.18+
- A C++17 compiler
- NVIDIA GPUs: CUDA Toolkit (`nvcc`)
- AMD GPUs: ROCm Toolkit (`hipcc`)

## Build

`BACKEND` is required and must be `CUDA` or `HIP`.

### CUDA

    cmake -S . -B build \
        -D BACKEND=CUDA \
        -D CMAKE_CUDA_ARCHITECTURES=89 \
        -D CMAKE_BUILD_TYPE=Release
    cmake --build build -j$(nproc)

`CMAKE_CUDA_ARCHITECTURES` defaults to 89 and must match the GPU: `89` for Ada
Lovelace (L40S, RTX 4090), `86` for Ampere consumer, `80` for A100, `70` for V100.

### HIP

    cmake -S . -B build \
        -D BACKEND=HIP \
        -D CMAKE_CXX_COMPILER=hipcc \
        -D CMAKE_HIP_ARCHITECTURES=native \
        -D CMAKE_BUILD_TYPE=Release
    cmake --build build -j$(nproc)

Switching backends requires a fresh build directory.

## Run

    ./fletcher_<BACKEND> <TYPE> <NX> <NY> <NZ> <BORDER> <DX> <DY> <DZ> <DT> <TOTAL_TIME> \
                         [BLOCK_X] [BLOCK_Y] [BLOCK_Z] [WRITE_DATA]

Example:

    ./fletcher_CUDA TTI 244 244 244 16 12.5 12.5 12.5 0.001 0.5 32 16

| Argument | Meaning |
| --- | --- |
| `TYPE` | Output file prefix |
| `NX NY NZ` | Computational domain size |
| `BORDER` | Absorbing boundary width in cells |
| `DX DY DZ` | Grid spacing in meters |
| `DT` | Time step in seconds |
| `TOTAL_TIME` | Simulated time in seconds |
| `BLOCK_X/Y` | Thread block dimensions (default 32, 8) |
| `BLOCK_Z` | Accepted for compatibility with fletcher-baseline, unused (2D grid) |
| `WRITE_DATA` | 1 writes wave field snapshots to disk |

On NVIDIA, `BLOCK_X * BLOCK_Y` can be at most 512. The run prints a CSV line
with the backend, grid, step count, timings and throughput in GSamples/s.

## Precision

Every floating-point type on the device comes from the policy selected in
`include/precision.hpp`: `Field` (wave field storage), `Tile` (the plane staged
in shared memory), `Compute` (arithmetic) and `Model` (per-point coefficients).
Output snapshots are always written as float32.

`Fp32` is the control configuration and reproduces fletcher-baseline's
kernel_type 11 bit for bit; `scripts/check_bitexact.sh` verifies it.

## Layout

    include/     Driver interface, precision policy, Field2, stencil, physics, host model
    kernels/     Device kernels, shared by both backends
    src/         Host-side driver loop, source, I/O
    backends/    CUDA and HIP drivers
    scripts/     Build, run, benchmark and validation

## Scripts

All scripts resolve the project root themselves and can be called from anywhere.

| Script | Purpose |
| --- | --- |
| `compile_x86_cuda.sh` | Build CUDA and HIP-on-NVIDIA (x86) |
| `compile_arm_cuda.sh` | Build CUDA and HIP-on-NVIDIA (aarch64) |
| `compile_x86_hip.sh` | Build HIP on ROCm |
| `run_all.sh` | Run every binary found under `binaries/` |
| `benchmark.sh` | Sweep backends and block sizes into a CSV |
| `check_bitexact.sh` | Compare against fletcher-baseline kernel_type 11, byte for byte |
| `compare_outputs.sh` | Compare wave fields across backends |
| `compare_fp.py` | Floating-point comparison of two `.rsf@` files |
| `inspect_rsf.py` | Inspect and diff `.rsf@` wave field dumps |
