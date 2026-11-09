# Fletcher numerical context dossier

## Scope and coverage

This record maps the adapted Fletcher CUDA implementation from command-line geometry and host model construction through precision policy, low-bit conversion, source injection, one fused time step, state swapping, and output. It is a context artifact only: it records what the code assumes and establishes, without classifying observed outputs or proposing changes.

Primary entry path:

`src/fletcher/src/main.cpp` → `runInstrumented` (`instrumented.cpp`) or `Model` (`model.cpp`) → `createDriver`/`CudaDriver` → `kernel_insert_source` + `kernel_propagate` → state swap/output.

Policy path:

root `CMakeLists.txt` L88-L129 chooses one `FLETCHER_PRECISION` per binary; `precision.hpp` L35-L176 binds `Field`, `Tile`, `Compute`, `Model`, labels, and stochastic flag; `cuda_driver.hpp` L36-L40 aliases those types; `cuda_driver.cpp` L203-L211 instantiates the kernel.

## System-wide invariants

1. **Two-state leapfrog ownership.** `dev_wc` is the current `(p,q)` state and `dev_wp` is the previous/output state at launch (`cuda_driver.cpp` L172-L179). `kernel_propagate` reads `wc` and `wp[i]`, writes `wp[i]`, then the driver swaps pointers. Initialization zeroes both states (`cuda_driver.cpp` L160-L162); each host-loop step injects source before propagation (`model.cpp` L52-L64; `instrumented.cpp` L237-L242).
2. **Interior-only writes and radius-four geometry.** `STENCIL_R=4` (`kernel_propagate.hpp` L11-L14); z loops run `iz= bord .. sz-bord-1`, x/y writes are guarded by the same `bord` (`L123-L138`), and all derivative accesses use offsets up to ±4 (`derivatives.hpp` L54-L105). Boundary cells are not overwritten by propagation.
3. **Typed precision boundaries.** Field reads are converted to `Compute` for derivatives/RHS (`kernel_propagate.hpp` L117, L130, L141-L147); model values are converted from `Model` to `Compute` at each updated point (`L149-L155`); the result is converted to `Field` once through `storeField` (`L155`). This is the place where storage-only policies differ from all-compute policies.
4. **Shared/register/global stencil tiers.** XY/XY-cross terms use a `Field2<Tile>` shared tile; Z uses a seven-element `Field2<Compute>` register window; XZ/YZ use flattened global `wc` with `strideX=1`, `strideY=sx`, `strideZ=sx*sy` (`kernel_propagate.hpp` L66-L72, L111-L147; `cuda_driver.cpp` L193-L201).
5. **Fixed term order.** `der2` and `derCross` use constants K0..K4/L11..L44 in source order (`derivatives.hpp` L6-L25, L54-L105), and `computeRHS` preserves its h1/h2, p/q coupling, and leapfrog expression order (`physics.hpp` L17-L39). The source comments identify this order as part of the baseline contract.
6. **Host model before device precision.** `buildHostModel` constructs all arrays as `float`, including absorbing boundary and TTI coefficients (`model_setup.hpp` L25-L28, L35-L95); `CudaDriver::initialize` converts/upload them to `Model` (`cuda_driver.cpp` L122-L155). `Fp32`/`Fp64` use float/double model arrays; BF16-model policies narrow the uploaded model only.
7. **Static scaling for low-bit fields.** `ScaledField` stores codec bits and multiplies physical values by `kScale` on encode and `kInvScale` on decode (`lowbit_field.hpp` L73-L86); `scale_for` chooses a power-of-two based on `kFieldAmplitude=8` and codec max finite (`L20-L29`). No per-step scale metadata is stored.
8. **Stochastic rounding scope and reproducibility.** SR policy writes hash `(cell, step_key)` words (`kernel_propagate.hpp` L52-L60; `src/common/lowbit_float.hpp` L51-L56), uses an independent mixed word for q, and receives `step_key=mix32(++step_)` (`cuda_driver.cpp` L203-L211). Warmup zeros fields and resets `step_` before measurement (`L253-L278`). Source injection remains deterministic conversion (`kernel_insert_source.hpp` L12-L16).
9. **DW32 arithmetic precondition.** `DW32` stores hi/lo FP32 pairs and uses `TwoSum`/`fmaf` products (`lowbit_field.hpp` L88-L140); root CMake adds `-fmad=false` only for `fletcher_dw32` (`CMakeLists.txt` L128-L129). `DW32` model remains float (`precision.hpp` L161-L169).
10. **Output representations differ by path.** Legacy snapshots and host staging are float (`kernel_extract_output.hpp` L5-L16; `cuda_driver.cpp` L214-L222), final files use `StateFile<Field>` (low-bit→float, DW32→double) (`cuda_driver.cpp` L65-L75, L295-L318), and receiver reads cast through float before returning double (`L352-L357`). Metadata declares the selected output dtype (`instrumented.cpp` L449-L459).
11. **Compile-time policy, not runtime precision.** Every precision is a separate external-project binary selected by CMake (`CMakeLists.txt` L88-L129); runtime options only affect geometry, medium, sampling, timing, and output (`instrumented.cpp` L121-L151).
12. **Flattening and source geometry.** `ind`/`IDX_3D` use `[z][y][x]` C-order with x fastest (`accessor.hpp` L15-L19; `kernel_propagate.hpp` L11, L139). Full dimensions add `2*bord+2*absorb`; source is the integer center (`main.cpp` L94-L104).

## Equation and tensorization map

The code's numerical operator can be represented without inferring beyond the expressions:

1. **Second derivative (axis stride `s`, radius 4):**

   `D²_s w[i] = (K0·w[i] + K1·(w[i+s]+w[i−s]) + K2·(w[i+2s]+w[i−2s]) + K3·(w[i+3s]+w[i−3s]) + K4·(w[i+4s]+w[i−4s])) · d²_s` (`derivatives.hpp` L54-L64). `d²_s` is `dxxinv`, `dyyinv`, or `dzzinv` from `launchPropagate` (`cuda_driver.cpp` L183-L189).
2. **Mixed derivative:** `derCross` forms antisymmetric centered combinations at offset pairs `(a·s11,b·s21)` with coefficient families L11/L12/L13/L14/L22/L23/L24/L33/L34/L44, then multiplies by `dinv` (`derivatives.hpp` L66-L106). The kernel maps `(s11,s21)` to `(1,TX)` for XY, `(strideX,strideZ)` for XZ, and `(strideY,strideZ)` for YZ (`kernel_propagate.hpp` L141-L147).
3. **TTI RHS:** `h1 = ch1dxx·xx + ch1dyy·yy + ch1dzz·zz + ch1dxy·xy + ch1dxz·xz + ch1dyz·yz`; `h2 = xx+yy+zz−h1`; `rhsp = v2px·h2p + v2pz·h1q + v2sz·(h1p−h1q)`; `rhsq = v2pn·h2p + v2pz·h1q − v2sz·(h2p−h2q)` (`physics.hpp` L24-L35). The leapfrog output is `2·wc − wp_old + rhs·dt²` (`physics.hpp` L37-L38).
4. **Coefficient variability:** Orientation coefficients depend on `theta`/`phi` via six trigonometric expressions (`model_setup.hpp` L67-L88); squared velocities depend on `vpz`, `vsv`, `epsilon`, and `delta` (`model_setup.hpp` L90-L95). Even with default homogeneous `Medium`, absorbing-boundary points receive spatially varying `vpz`/`vsv` before these arrays are formed (`boundary.hpp` L65-L124), so the ten `Model` arrays are spatial fields, not single scalars.
5. **Separable/tensorizable structure:** XY terms are the only terms staged in a 2D shared tile; Z terms are a one-dimensional register window; XZ/YZ terms read global memory (`kernel_propagate.hpp` L66-L72, L141-L147). The derivative coefficient tables are fixed and separable by axis strides, while `Coeffs<Compute>` are point-dependent and applied after all derivatives (`kernel_propagate.hpp` L149-L155). No matrix/tensor intrinsic path exists in the current kernel; all operations are scalar `Field2` arithmetic through overloaded operators (`field2.hpp` L16-L26).

## Cross-cutting assumptions and who establishes them

| Assumption | Established by | Location / status |
|---|---|---|
| Flattened point count fits 32-bit kernel index | `CudaDriver::initialize` check | `cuda_driver.cpp` L107-L111 |
| Radius-four halo exists | Host default `BORD=4`; caller-provided `bord` forwarded | `main.cpp` L12, L22, L94-L104; `instrumented.cpp` L160-L165; no kernel assertion beyond interior guard |
| Spacings are nonzero | Configuration only | `launchPropagate` reciprocal products `cuda_driver.cpp` L183-L191; no local validation |
| `absorb>0` | Configuration only | `RandomVelocityBoundary` divides by absorb (`boundary.hpp` L43-L46); `main.cpp` parses with `atoi` (`L64-L73`); no local check |
| Field amplitudes stay within static `kFieldAmplitude` | Reference envelope documented in source/tests | `lowbit_field.hpp` L7-L10; `tests/correctness/test_fletcher_extended.py` L36-L45; no runtime rescaling |
| Software FP layouts have valid encode shifts | `fp_encode` branch structure | `src/common/lowbit_float.hpp` L91-L108; no caller-side assertion for every declared `(E,M)` |
| Native FP8 conversions align with software format semantics | Not established in source | Native path `lowbit_field.hpp` L43-L53 vs software path `src/common/lowbit_float.hpp` L85-L123 |
| Host boundary random stream is reproducible | C runtime initial state only | `boundary.hpp` L112-L123; no `srand` or seed metadata found |
| C++/CUDA FMA contraction settings match intended arithmetic | Build flags | global `-ffp-contract=off` (`CMakeLists.txt` L22-L25), CUDA backend `-O3` (`src/fletcher/backends/cuda/CMakeLists.txt` L25-L27), DW32 `-fmad=false` root L128-L129 |
| CUDA FP8 support exists on target architecture | Build architecture selection | root `CMakeLists.txt` L3-L9, L99-L110; runtime capability check not found |
| Stochastic source write does not need SR | Kernel path | `kernel_insert_source.hpp` L12-L16; policy SR applies only in `storeField` |
| Receiver and snapshot comparisons account for output dtype | Metadata and conversion paths | `cuda_driver.cpp` L214-L222, L295-L318, L352-L357; `instrumented.cpp` L449-L459 |

## Open questions carried forward

1. **Codec equivalence:** Native CUDA FP8 nearest conversion (`NativeFp8::rn`) and software `fp_encode` stochastic path use distinct implementations (`lowbit_field.hpp` L43-L53). The context does not establish bitwise equivalence, saturation behavior, or treatment of special values across supported architectures.
2. **Static scale envelope:** `scale_for` relies on a fixed amplitude bound, while the source field and tests document measured envelope only at selected conditions (`lowbit_field.hpp` L7-L10; `test_fletcher_extended.py` L36-L45). The behavior when fields exceed this bound is delegated to codec saturation/rounding and is not dynamically tracked.
3. **Format edge conditions:** `fp_encode` constructs masks from `shift` after an early `shift>31` check (`src/common/lowbit_float.hpp` L91-L108). No source-level table proves the check covers every declared `SoftFp` layout; this needs format-specific numerical tests.
4. **Boundary randomization:** `rand()` is consumed during model construction without a seed or recorded sequence (`boundary.hpp` L112-L123). The effect on cross-run model identity is not established by the source.
5. **Halo precondition:** `kernel_propagate` assumes `bord` supports radius-four accesses (`kernel_propagate.hpp` L123-L147), but only the default path sets `BORD=4` (`main.cpp` L12, L22); custom border arguments are not validated in the caller.
6. **Output-path comparability:** Final-state files, snapshots, and receiver traces use different casts for low-bit and DW32 policies (`cuda_driver.cpp` L214-L222, L295-L318, L352-L357). The analysis/reporting layer must use the declared dtype and path when comparing them.
7. **Compute versus accumulation labeling:** Instrumented JSON writes `precision_accumulation=info.compute` (`instrumented.cpp` L351-L356), while the code has no separate accumulation type; whether this field is intended as a semantic alias or an independent experimental factor remains unspecified.
8. **Architecture-dependent native types:** CUDA FP8 and BF16 headers are included only under `__CUDACC__` (`precision.hpp` L24-L33); HIP uses a separate backend with a different policy-availability path. Cross-backend comparisons require confirming which policies were actually built.
9. **Warmup and SR keying:** Warmup resets `step_` after zeroing state (`cuda_driver.cpp` L274-L278), while `launchPropagate` increments it on every SR launch (`L203-L211`). The measured region's first-step key is therefore defined by reset behavior, not total launches.
10. **Model conversion cache:** `asModel<M>` caches the last repeated float value when converting homogeneous model arrays (`cuda_driver.cpp` L47-L63). If a future heterogeneous medium changes value patterns, conversion cost and host memory use follow those patterns; no invariant assumes homogeneity beyond current `Medium` defaults.

## Coverage boundary

Covered: CUDA precision definitions, common low-bit codec, CUDA driver allocation/launch/swap/output, source insertion, host source and loop, model setup and random boundary, derivative and physics equations, and root CMake policy selection.

Inspected but not expanded into this dossier: HIP driver implementation (`src/fletcher/backends/hip/hip_driver.cpp`), third-party pristine Fletcher, instrumentation utility implementations unrelated to numerical state, and external data/GIF artifacts. No numerical benchmark was executed in this context phase.
