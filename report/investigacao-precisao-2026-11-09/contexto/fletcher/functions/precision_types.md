# Fletcher precision policy context

## `Fp32`, `Fp64`, storage-only and all-compute policies in `src/fletcher/include/precision.hpp`

**Purpose:** The policy is the compile-time source of the four device-side type roles used by every driver and kernel. `Precision` aliases one selected struct (`FLETCHER_PRECISION`, default `Fp32`) at L173-L176.

**Inputs & assumptions:** The translation unit is compiled with CUDA (`__CUDACC__`) for the extended policies; CUDA headers and `lowbit_field.hpp` are included at L24-L30. Host code sees the same policy names but does not instantiate CUDA-only types. `FLETCHER_PRECISION` is a compile definition, not a runtime option (root `CMakeLists.txt` L88-L129).

**Outputs & effects:** Each policy defines `Field`, `Tile`, `Compute`, `Model`, a human-readable `id`/`names[4]`, and `stochastic` (L35-L43, L45-L53, L57-L85, L89-L124, L127-L159, L162-L170). `CudaDriver` binds these aliases at `src/fletcher/backends/cuda/cuda_driver.hpp` L36-L40 and dispatches a template instantiation from them.

**Block-by-block:**

```cpp
// precision.hpp L35-L53
struct Fp32 { using Field=float; using Tile=float; using Compute=float; using Model=float; ... };
struct Fp64 { using Field=double; using Tile=double; using Compute=double; using Model=double; ... };
```
- **What:** Control and native reference policies put storage, tile, arithmetic, and model in one type.
- **Establishes:** The `Fp32` kernel uses float in all tiers; `Fp64` uses double in all tiers.
- **Depended on by:** `CudaDriver::launchPropagate` converts spacing/time to `Compute` (L183-L191) and `kernel_propagate` casts model arrays to `Compute` (L149-L155).

```cpp
// precision.hpp L57-L86
struct Fp16s { Field=__half; Tile=float; Compute=float; Model=float; ... };
struct Bf16s { Field=__nv_bfloat16; Tile=float; Compute=float; Model=float; ... };
struct Bf16 { Field=Tile=Compute=Model=__nv_bfloat16; ... };
```
- **What:** `Fp16s`/`Bf16s` only narrow the global field; `Tile`, arithmetic, and model remain float. `Bf16` narrows all four roles.
- **Establishes:** A field read is converted to `Compute` in `kernel_propagate` and an update is converted back to `Field`; in storage-only policies this conversion boundary is the only reduced-precision state boundary.
- **Assumes:** CUDA `__half` and `__nv_bfloat16` constructors/conversions define the rounding used by `static_cast`; no project-local alternate implementation is present.

```cpp
// precision.hpp L89-L124
template<class FieldT, class ModelT, bool SR> struct ExtendedPolicy {
  using Field=FieldT; using Tile=float; using Compute=float; using Model=ModelT;
  static constexpr bool stochastic=SR;
};
```
- **What:** Extended policies (FP8, BF16 model, stochastic field write) retain float tile/compute, optionally narrow model, and select stochastic rounding at the final field store.
- **Establishes:** `Precision::stochastic` becomes the kernel template parameter and controls `storeField` (kernel file L52-L61) and `step_key` generation (CUDA driver L203-L211).
- **Assumes:** A type with `stochastic=true` has a valid stochastic conversion path; `HasStochastic`/`FieldBits` in the kernel provide it for CUDA-native fields, while `ScaledField::stochastic` provides it for low-bit codecs.

```cpp
// precision.hpp L127-L159
#define FLETCHER_LOWBIT(NAME, ID, STORAGE, SR, ...) \
 struct NAME : ExtendedPolicy<fletcher_field::ScaledField<__VA_ARGS__>, float, SR> { ... };
```
- **What:** Low-bit field policies encode a `ScaledField<Codec>` in global memory, decode to float for tile/compute/model, and optionally use stochastic field encoding. FP8 `z` policies use `NativeFp8` codecs; software FP and fixed-point policies use `SoftFp`/`Fixed` codecs.
- **Establishes:** The `Field` object is a wrapper containing codec bits, not a CUDA native `float`; `kernel_extract_output` and `saveFinalState` must explicitly decode it.
- **Assumes:** `Codec::kScale`/`kInvScale` are valid for every format, and `ScaledField`'s conversion operators are available in device code (implemented in `lowbit_field.hpp` L73-L86).

```cpp
// precision.hpp L161-L170
struct Dw32 { using Field=Tile=Compute=fletcher_field::DW32; using Model=float; ... };
```
- **What:** Double-word policy stores and computes a pair of FP32 values while keeping model coefficients in float.
- **Establishes:** `StateFileT<DW32>` emits host `double` for final-state files (CUDA driver L65-L75); the DW32 build is compiled with `NO_FMAD` at root `CMakeLists.txt` L128-L129.
- **Assumes:** DW32 arithmetic's non-contracted `TwoSum`/`TwoProd` sequence remains intact under the selected CUDA flags (implementation in `lowbit_field.hpp` L88-L140).

**Cross-function dependencies:**

- `CudaDriver::CudaDriver` and `createDriver` instantiate a single policy binary; command-line options do not select policy at runtime (`cuda_driver.cpp` L90, L393-L395).
- `CudaDriver::info` reports `Precision::id` and `names` verbatim (`cuda_driver.cpp` L367-L375), so metadata relies on each policy's labels matching actual type aliases.
- `root CMakeLists.txt` enumerates all policy binaries at L115-L129. The HIP policy header only defines CUDA-only extended types under `__CUDACC__` (precision.hpp L24-L33, L55-L171), so CUDA and HIP builds have different available policy sets; this is an integration assumption to verify when comparing backends.

**Open Questions:**

- Whether all CUDA architectures selected by `CMAKE_CUDA_ARCHITECTURES` accept the native FP8 types used by `Fp8e4m3s`/`Fp8e5m2s` is not established in source; only the architecture is passed through CMake (root `CMakeLists.txt` L3-L9, L99-L110).
- Whether `__nv_fp8_*` conversion semantics are identical to `stencil::fp_encode` for the `z` codecs is not established; the native path and software path are separate (`lowbit_field.hpp` L43-L53).
- The `names[4]` labels describe storage/tile/compute/model, while the instrumented JSON labels accumulation as `info.compute` (`instrumented.cpp` L351-L356); any distinction between compute and accumulation is therefore a metadata assumption, not a separate type role.

---

## `StateFileT`, `stateValue`, and `dtypeOf` in `src/fletcher/backends/cuda/cuda_driver.cpp`

**Purpose:** Define how final state is serialized and identified independently of the device field object (L65-L75, L359-L365).

**Inputs & Assumptions:** A `Field` type from the active policy. `ScaledField` is decoded to float; `DW32` is decoded to double; native CUDA fields preserve their type. `stateValue` uses `static_cast` unless types already match (L70-L75).

**Outputs & Effects:** `saveFinalState` writes only the p lane in C-order (L295-L318); `dtypeOf<StateFile<Field>>` drives metadata (`info` L367-L376 and `instrumented.cpp` L449-L459).

**Open Questions:** `dtypeOf` has explicit specializations for native CUDA types and low-bit policies are mapped through `StateFileT` to float, but no direct `dtypeOf<ScaledField<...>>` specialization exists; the path is therefore only valid because `StateFile<Field>` resolves to `float` before `dtypeOf` is called (L65-L69, L375). 
