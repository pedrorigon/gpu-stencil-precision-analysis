# Fletcher CUDA kernel execution context

## `dynamicShared<T>` in `src/fletcher/kernels/kernel_propagate.hpp` (L15-L22)

**Purpose:** View the single dynamic shared-memory allocation as an array of the active tile type.

**Inputs & Assumptions:** The CUDA launch supplies enough bytes for `(block_x+2R)*(block_y+2R)*sizeof(Field2<Tile>)` (`cuda_driver.cpp` L197-L203). The byte buffer is aligned to 16 and reinterpreted as `T*` (kernel_propagate.hpp L18-L22).

**Outputs & Effects:** Returns a pointer used for XY tiles of the current z plane. No bounds or type tag is stored in shared memory.

**Open Questions:** The source does not assert that every `Field2<Tile>` alignment is compatible with the 16-byte declaration; this is a CUDA layout assumption for each policy.

---

## `stochasticValue<Field>` and `storeField<Field,SR,Compute>` in `src/fletcher/kernels/kernel_propagate.hpp` (L25-L61)

**Purpose:** Convert compute results to field storage, optionally using deterministic stochastic rounding tied to point and timestep.

**Inputs & Assumptions:** `FieldBits` specializes CUDA `__half` and `__nv_bfloat16` by constructing from encoded 16-bit bits (L27-L35). `HasStochastic` detects a static `Field::stochastic(float,uint32_t)` method (L37-L40), which is available for `ScaledField` (lowbit_field.hpp L80-L85). Other fields use `FieldBits` and software `fp_encode` with the field layout (L42-L50).

**Block-by-block:**

```cpp
// kernel_propagate.hpp L52-L61
template<class Field,bool SR,class Compute>
Field2<Field> storeField(Field2<Compute> v, long long i, uint32_t step_key) {
  if constexpr (SR) { const uint32_t r=rounding_bits(i,step_key); return {stochasticValue(v.x,r), stochasticValue(v.y,mix32(r))}; }
  return convert<Field>(v);
}
```
- **What:** Deterministic path applies ordinary scalar conversion; stochastic path gives p and q separate random words (`r`, `mix32(r)`).
- **Establishes:** Field writes are the only place where SR affects a policy; all derivative and RHS arithmetic has already run in `Compute`.
- **Depended on by:** `kernel_propagate` writes `wp[i]` through this function (L155).

**Open Questions:** `FieldBits` has only `__half` and `__nv_bfloat16` specializations; any future stochastic native field type would need an additional path. The source does not define a stochastic path for `DW32` (`Precision::stochastic=false`).

---

## `kernel_propagate<Field,Tile,Compute,Model,SR>` in `src/fletcher/kernels/kernel_propagate.hpp` (L63-L170)

**Purpose:** Execute one full Fletcher time step using a 2.5D block: XY derivatives from shared memory, Z derivatives from a per-thread register window, and XZ/YZ derivatives from global memory.

**Inputs & Assumptions:** `bord` is the halo/boundary width; `sx,sy,sz` are full grid dimensions; `strideX/Y/Z` map axes to flattened storage; six reciprocal grid products and ten `Model` coefficient arrays; `wc` current and `wp` previous/output pair fields; `step_key` for SR (L74-L93). `STENCIL_R=4` (L13).

**Block-by-block:**

1. Set block/tile dimensions and get shared-memory pointer (L95-L102). `TX=BX+2R`, `TY=BY+2R` reserves radius-four XY halos.
2. Compute `(ix,iy)` and shared tile coordinates `(tx,ty)` (L103-L109). Initialize zero values for out-of-domain loads (L108-L109).
3. Fill a seven-element `r_wc` register window for z (`iz0=bord-R+k`) if `iz0` and `(ix,iy)` are in range; otherwise use zero (L111-L121). This window supplies z neighbors for the first propagated plane.
4. For each `iz` from `bord` to `sz-bord-1`, cooperatively load `wc` at that z into shared memory with XY halos and zero out-of-range `(gx,gy)` (L123-L134), then synchronize (L135).
5. Guard updates to `ix,iy` inside `bord..sx-bord-1`/`bord..sy-bord-1`; flatten `i`; compute six `Terms6` derivatives: `xx`,`yy`,`xy` from shared tile, `zz` from `r_wc`, `xz`,`yz` from global `wc` with x/z and y/z strides (L137-L147).
6. Convert all ten model coefficients at `i` from `Model` to `Compute` and build `Coeffs<Compute>` (L149-L154). Call `computeRHS` with current `r_wc[R]`, previous `wp[i]`, and `dt`; store the result through `storeField` (L155-L156). Synchronize before overwriting shared data (L157).
7. Shift the z register window by one and load `iz+1+R` from `wc` or zero (L159-L169).

**Invariants:**

- All arithmetic in `der2`, `derCross`, and `computeRHS` occurs in `Compute`; field and tile values are converted at read boundaries (`derivatives.hpp` L56-L63, L68-L105; kernel L117, L130, L146; `computeRHS` L21-L38).
- Updates are written only for interior indices with four-cell radius; `iz` loop begins/ends at `bord`, and x/y guards use the same value (L123-L138). No write occurs for boundary cells.
- `wp` is read as previous state and then overwritten in place for each interior point (L155); the driver swaps `dev_wp` and `dev_wc` after each kernel (cuda_driver.cpp L172-L179).
- Shared-memory synchronization surrounds each plane's cooperative load and before the next plane's tile reuse (L135-L157).

**Cross-function dependencies:**

- `der2`/`derCross` depend on valid radius-four addresses and `convert<C>` semantics (derivatives.hpp L54-L105).
- `computeRHS` depends on p/q lane semantics, coefficient order, and current/previous state meanings (physics.hpp L17-L39).
- `storeField` depends on codec conversion and SR hash semantics (`lowbit_field.hpp` L73-L85; `src/common/lowbit_float.hpp` L51-L56).
- `launchPropagate` supplies all kernel arguments and shared-memory byte count (cuda_driver.cpp L181-L212).

**Open Questions:** The kernel's `bord` precondition is not asserted against `STENCIL_R` in the kernel; it is supplied by the host (`main.cpp` uses `BORD=4`, L12, L22; instrumented path forwards `bord`, L160-L165). Whether callers can pass smaller values remains a configuration assumption.

---

## `kernel_insert_source<Field,Compute>` and `kernel_extract_output<Field>` in `src/fletcher/kernels/` 

### `kernel_insert_source` (`kernel_insert_source.hpp` L5-L16)

**Purpose:** Add one host-computed source sample to both p and q lanes of a single current-state point.

**Inputs & Assumptions:** `value` is passed in `Compute`, `index` is a flattened valid grid index, `wc` points to current field storage (L7-L10). The host computes `value=Source(dt,it-1)` and uses the source-center index (`model.cpp` L52-L58; `main.cpp` L94-L104).

**Effects:** Converts `wc[index]` to `Compute`, adds `value` to both lanes, converts back to `Field` (L12-L16). This happens before every propagation step (`cuda_driver.cpp` L165-L170; instrumented loop L237-L242).

**Open Questions:** This kernel has no SR template and uses ordinary `convert<Field>` for the write (L15); stochastic policies therefore round source injection through their deterministic conversion path, while SR is applied to propagation output only.

### `kernel_extract_output` (`kernel_extract_output.hpp` L5-L16)

**Purpose:** Export p (`x`) from the active field into a contiguous float staging buffer.

**Effects:** For `i<n`, writes `static_cast<float>(wc[i].x)` to `out[i]` (L13-L16). `CudaDriver::updateHost` launches it and copies the float buffer to pinned host memory (cuda_driver.cpp L214-L222).

**Open Questions:** For `DW32`, this cast uses `DW32::operator float` (`lowbit_field.hpp` L100), while final-state serialization uses host double (`cuda_driver.cpp` L65-L75); the two output paths intentionally have different conversion widths.
