# Stencil CUDA toolchain

Build from a clean checkout in an authorized Linux development environment or allocated compute node. The pinned flake provides CUDA 12.9.

```bash
nix develop .#node
build_dir=$(toolchain/build.sh)
ctest --test-dir "$build_dir" --output-on-failure
reprohpc image build --flake . --attribute container --reference gpu-stencil-env:nixpkgs-6f06d20 \
  --output "$PWD/results/stencil-runtime.tar.gz"
```

The stencil flake defines the architecture-specific CUDA recipe. ReproHPC packages it, records its builder and checksum, and verifies the archived image and loaded OCI ID on the allocated compute node. The stencil preparation hook records CUDA and executable hashes. [PCAD execution and image arguments](../docs/reprohpc-integration.md)

The default CUDA 12.9 compiler launcher derives the NVCC symbol seed from each translation unit's source-relative path. This makes independently staged builds comparable at the binary checkpoint boundary. A resume still requires exact executable hashes. [NVIDIA CUDA 12.9 compiler options](https://docs.nvidia.com/cuda/archive/12.9.1/cuda-compiler-driver-nvcc/index.html#frandom-seed-frandom-seed)
