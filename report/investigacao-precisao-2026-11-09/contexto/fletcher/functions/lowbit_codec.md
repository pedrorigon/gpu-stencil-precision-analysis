# Fletcher low-bit codec and double-word context

## `scale_for` in `src/fletcher/include/lowbit_field.hpp` (L20-L29)

**Purpose:** Choose the largest power-of-two scale that keeps `kFieldAmplitude` inside a codec's finite range.

**Inputs & Assumptions:** `fmt_max` is the codec maximum finite value; policy codecs instantiate it from `FpLayout::max_finite()` (L31-L37, L43-L50). `kFieldAmplitude` is a compile-time `8.0` (L20).

**Outputs & Effects:** Starts at `1.0`, doubles while `8*s*2 <= fmt_max`, then halves while `8*s > fmt_max`; returns a power of two (L23-L29). `ScaledField` multiplies physical values by this scale on encode and by the inverse on decode (L73-L85).

**Invariants:** For a finite input whose magnitude is no larger than `kFieldAmplitude`, the selected scale keeps the encoded magnitude within the codec's maximum finite range under the format's conversion rules. The source comment records a measured field envelope (`p` ~1.38, `q` ~3.72) and the intended margin (L7-L10), but this envelope is not recomputed by `scale_for`.

**Open Questions:** The source does not establish how an execution with amplitudes beyond `kFieldAmplitude` is represented; codec-specific encoding saturates (common `fp_encode` L85-L108), while `NativeFp8::rn` delegates to CUDA conversion (L43-L53).

---

## `SoftFp<E,M>::value/rn/sr` and `NativeFp8::value/rn/sr` (`lowbit_field.hpp` L31-L53)

**Purpose:** Supply a common codec interface (`U`, `kScale`, `kInvScale`, decode, nearest/stochastic encode) to `ScaledField`.

**Inputs & Assumptions:** `SoftFp` uses `stencil::FpLayout<E,M,None>` and `stencil::fp_decode/fp_encode`; `NativeFp8` uses CUDA's `Fp8` bit representation for nearest encode/decode and software `fp_encode` only for stochastic encode (L31-L53).

**Outputs & Effects:** `value(U)` returns an unscaled float; `rn(float)` and `sr(float,r)` return raw format bits. The `ScaledField` caller supplies values already multiplied by `kScale`.

**Cross-function dependencies:** The correctness of software formats is delegated to `stencil::fp_encode/fp_decode` in `src/common/lowbit_float.hpp` L85-L123. Native FP8 nearest rounding is delegated to CUDA, so the bit-level path differs from `SoftFp`.

**Open Questions:** There is no source-level check that CUDA's native FP8 conversion saturates or handles signed zero in the same way as `FpLayout` with `FpSpecials::Fn/Ieee`; equivalence is an experiment-time assumption.

---

## `Fixed<B>::value/clamp/rn/sr` (`lowbit_field.hpp` L55-L71)

**Purpose:** Represent a signed, uniformly quantized integer with `B` value bits and a fixed scale over `[-8,8]`.

**Inputs & Assumptions:** `U` selects `int8_t`, `int16_t`, or `int32_t` from `B` (L57-L58). `kMax=(1<<(B-1))-1`; `kScale=kMax/8`; `kInvScale=8/kMax` (L59-L61). The input to `rn`/`sr` is the scaled coordinate `x*kScale` supplied by `ScaledField`.

**Outputs & Effects:** `value` interprets bits as a float integer (L62). `clamp` saturates to `[-kMax,kMax]` (L63). `rn` uses `rintf` (L64). `sr` computes `floor`, converts the fractional part into a 32-bit threshold, increments if the threshold exceeds the supplied random word, and clamps (L65-L70).

**Invariants:** All fixed-point outputs lie in the signed range; `ScaledField::operator float` maps them back by `kInvScale` (L73-L80). Stochastic rounding uses a deterministic random word supplied by the kernel's `(cell,step)` hash.

**Open Questions:** The source does not document the rounding mode of `rintf` beyond the host/device math library; the active device rounding mode is therefore an implicit assumption.

---

## `ScaledField<Codec>` (`lowbit_field.hpp` L73-L86)

**Purpose:** Make a low-bit codec look like a scalar field value while applying the static amplitude scale.

**Inputs & Assumptions:** Constructor input is a physical `float` and is converted with `Codec::rn(x*kScale)` (L77-L79). `Codec::value(bits)` returns the format-domain float and is multiplied by `kInvScale` when read (L79). `stochastic` follows the same scaling before `Codec::sr` (L80-L85).

**Outputs & Effects:** The object stores only `Codec::U bits` (L75); no physical-scale metadata is stored per element. A default-constructed object leaves `bits` default-initialized according to its type (L76).

**Cross-function dependencies:** `Field2<Field>` stores two `ScaledField` objects; `convert` calls `static_cast<To>` lane by lane (`field2.hpp` L28-L33). `storeField` chooses deterministic `convert` or this type's `stochastic` factory (`kernel_propagate.hpp` L52-L61).

**Open Questions:** Static scaling is fixed by the codec's maximum finite value and `kFieldAmplitude`; no per-step or per-tile rescaling is performed in this path (the only scale writes are L77-L84). The effect of an actual field magnitude outside the documented envelope is left to codec saturation semantics.

---

## `float_to_bits`, `bits_to_float`, `mix32`, `rounding_bits`, `FpLayout`, `fp_encode`, and `fp_decode` (`src/common/lowbit_float.hpp` L21-L123)

**Purpose:** Provide host/device bit manipulation, deterministic random words, format layout metadata, and software encode/decode for arbitrary `(E,M)` formats.

**Inputs & Assumptions:** CUDA uses `__float_as_uint`/`__uint_as_float`; host uses `memcpy` (L21-L38). `rounding_bits` combines a signed 64-bit cell index and step key into a 32-bit hash (L51-L56). `FpLayout` defines exponent/mantissa widths, bias, minimum exponent, magnitude mask, and maximum code (L62-L77).

**Outputs & Effects:** `fp_encode` saturates format codes above `L::kMaxCode` and supports nearest-even or stochastic increment based on the 32-bit random input (L85-L109). `fp_decode` reconstructs normal/subnormal values and sign in FP32 (L111-L123).

**Invariants:** The hash is deterministic for a `(cell,step_key)` pair; `fp_encode` never emits a code above `kMaxCode` (L107-L108). The caller passes `shift`-dependent random bits only when stochastic rounding is requested (`L99-L104`).

**Open Questions:** `fp_encode` has an early zero path for FP32 subnormals (`L91`) and assumes `shift <= 31` before constructing a mask (`L95-L98`); no source-level caller proves this for every declared `(E,M)` layout, so the admissible range is an unchecked assumption for the context record.

---

## `DW32` operators (`lowbit_field.hpp` L88-L140)

**Purpose:** Emulate a wide floating-point value as a non-overlapping pair of FP32 values (`hi`,`lo`) using error-free sum/product building blocks.

**Inputs & Assumptions:** `DW32(float/int)` stores the value in `hi` with zero `lo`; `DW32(double)` splits a host constant into a float high part and residual low part (L92-L100). Device-to-host conversion is explicit: `operator float` returns `hi+lo`; `operator double` exists only on host (L100-L101).

**Outputs & Effects:** `two_sum` and `fast_two_sum` compute rounded sum plus residual (L105-L111). `operator+` combines the high/low sums and renormalizes twice (L113-L123); negation/subtraction are defined through these sums (L124-L125). `operator*` computes a high product and low error terms with `fmaf`, then renormalizes (L126-L136). `operator+=` delegates to `operator+` (L138); division is host-only and reconstructs through host `double` (L140).

**Invariants:** Device arithmetic uses FP32 operations only in this source; use of `fmaf` is intentional for product error terms (L126-L136). The root build adds `-fmad=false` for `fletcher_dw32` (CMakeLists.txt L128-L129), which is an explicit compile-time precondition for the residual sequence noted in the comments (L88-L92).

**Cross-function dependencies:** `CudaDriver::launchPropagate` computes reciprocal spacing in `Compute` (DW32) and therefore uses host/device operator `/`; the operator is host-only (L140), so this conversion is performed in the host driver before kernel launch (cuda_driver.cpp L181-L211). `kernel_propagate` invokes `computeRHS` with DW32 terms when this policy is selected (kernel_propagate.cpp L141-L155).

**Open Questions:** The source records residual accuracy claims in comments (L88-L92) but does not establish them for every operation/order in `computeRHS`; numerical validation is external to this context phase.
