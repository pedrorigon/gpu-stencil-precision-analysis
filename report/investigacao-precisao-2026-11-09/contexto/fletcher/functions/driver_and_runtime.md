# Fletcher CUDA driver and output context

## `asModel`, `CudaDriver::initialize`, and model upload (`src/fletcher/backends/cuda/cuda_driver.cpp` L40-L163)

**Purpose:** Convert host float model arrays to the active `Model`, allocate all device/host buffers, upload ten coefficient arrays, and zero both wave states.

**Inputs & Assumptions:** Grid dimensions/spacing/time and border/absorption/block sizes from `main`/`runInstrumented` (L92-L105). `n=sx*sy*sz` must fit the kernel's 32-bit flattened index; `initialize` exits when `n>INT_MAX` (L107-L111). The active policy determines `Model`, `Field`, and `Field2` sizes.

**Block-by-block:**

1. Copy dimensions and reject an oversized flattened domain (L100-L111).
2. Estimate memory for ten model arrays, two field arrays, and float output; query free CUDA memory and exit with code 5 if the estimate exceeds it (L113-L120).
3. Build `HostModel` on the host (`buildHostModel`), select source vectors, and convert each to `Model` using `asModel` (L122-L136). For non-float model types, `asModel<M>` caches the conversion of repeated float values and fills a vector of `M` (L47-L63).
4. Allocate ten `Model` arrays, two `Field2<Field>` states, float device output, and pinned host output (L138-L146). Copy the ten model arrays with CUDA events for timing (L148-L158), then zero current/previous fields and synchronize (L160-L163).

**Invariants:** All ten model arrays share the same logical length `n`; device model element width is `sizeof(Model)`. Initial current and previous fields are zero before the first source injection. The host model itself is always constructed in float (`model_setup.hpp` L25-L28), even when `Model` is BF16.

**Open Questions:** The memory pre-check uses `10*n*sizeof(Model)+2*n*sizeof(Field2<Field>)+n*sizeof(float)` (L113-L115), while allocations also include pinned host output (L144-L145); whether free-memory margin accounts for runtime/context overhead is not established in source.

---

## `CudaDriver::insertSource` and `CudaDriver::propagate` (`cuda_driver.cpp` L165-L179)

**Purpose:** Launch source injection, launch one propagation step, enforce synchronous completion, and swap state pointers.

**Inputs & Assumptions:** `index` and float `value` are supplied by the host loop; `dev_wc`/`dev_wp` were allocated and zeroed by `initialize` (L141-L162). `kernel_insert_source` adds to both lanes and converts back to `Field` (kernel_insert_source.hpp L7-L16).

**Effects:** `insertSource` casts the host sample to `Compute`, launches one thread, checks launch and device completion (L165-L170). `propagate` launches the active policy's kernel, checks both launch and asynchronous errors, then swaps `dev_wp` and `dev_wc` (L172-L179).

**Invariants:** At the start of each propagation launch, `dev_wc` names the current state (including the new source), and `dev_wp` names the previous state/output destination; after swap, the newly written state becomes current. The host loop's per-step ordering is source then propagate (`model.cpp` L52-L64; instrumented.cpp L237-L242).

**Open Questions:** `insertSource` does not use `Precision::stochastic`; source writes are deterministic conversions even for SR policies (kernel_insert_source.hpp L12-L16).

---

## `CudaDriver::launchPropagate` (`cuda_driver.cpp` L181-L212)

**Purpose:** Derive compute-type grid metrics/strides, calculate launch geometry/shared-memory bytes, and instantiate the active kernel policy.

**Inputs & Assumptions:** Device state/model pointers and dimensions from `initialize`; `dx,dy,dz,dt` are host floats converted to `Compute` (L183-L191). Spacing values are assumed nonzero for reciprocal products. `strideX=1`, `strideY=sx`, `strideZ=sx*sy` encode flattened C-order axes (L193-L195).

**Block-by-block:**

1. Convert spacings to `Compute` and calculate six inverse products (`1/hx²`, `1/hy²`, `1/hz²`, `1/(hx*hy)`, `1/(hx*hz)`, `1/(hy*hz)`) (L183-L191).
2. Set 2D launch grid over x/y and dynamic shared bytes for `Field2<Tile>` with radius-four halos (L197-L201).
3. Launch `kernel_propagate<Field,Tile,Compute,Model,Precision::stochastic>` with border, `dt`, dimensions, strides, metrics, model arrays, state pointers, and a per-step hash key (`mix32(++step_)`) only for SR policies (L203-L211).

**Invariants:** All metric constants enter the kernel already represented in `Compute`; their conversion happens once per launch rather than per grid point. The `SR` boolean is compile-time policy metadata; step keys are advanced on each measured/warmup launch (warmup resets `step_` to zero after zeroing state, L253-L278).

**Open Questions:** There is no local check for `dx/dy/dz==0`; valid spacing values are an experiment configuration precondition.

---

## `updateHost`, `saveFinalState`, `saveFieldSample`, and `readPoint` (`cuda_driver.cpp` L214-L357)

**Purpose:** Export p as float for legacy snapshots, as native/decoded state type for validation, or as scalar receiver samples.

**Effects and data paths:**

- `updateHost` launches `kernel_extract_output<Field>` and performs a synchronous D2H copy of `n` float p values (L214-L222).
- `saveFinalState` copies `Field2<Field>` to host, converts only the p lane via `StateFile<Field>` (`ScaledField`→float, `DW32`→double, native types unchanged), and writes `n` values (L295-L318). It does not modify device state.
- `saveFieldSample` copies the whole field and writes xy, xz, yz planes and strided interior volume in that order (`L322-L350`); metadata in `instrumented.cpp` describes this layout at L290-L317.
- `readPoint` copies one `Field` p value and casts through float before returning double (L352-L357), so receiver traces never preserve more than float after the device read.

**Invariants:** Sampling/export code reads `dev_wc` only; state evolution remains on-device. The same C-order flattening is used for final files and sample indexing (`L330-L344`).

**Open Questions:** For low-bit fields, final state is decoded float but legacy RSF snapshots are always float; for DW32, receiver/output paths use float while final-state files use double, so comparing artifacts requires honoring each path's declared dtype.

---

## `CudaDriver::warmup`, `beginRegion`, `endRegion`, `info` (`cuda_driver.cpp` L248-L390)

**Purpose:** Optional warmup, CUDA-event timing, and policy/memory metadata.

**Warmup:** `warmup` repeatedly calls the same `launchPropagate` on the allocated fields, synchronizes, then zeros both fields and resets `step_` (L253-L278). It does not inject sources. `beginRegion`/`endRegion` record CUDA events around the instrumented loop (L280-L293).

**Metadata:** `info` reports policy names/types and bytes (`L367-L382`), minimum per-update traffic as `3*sizeof(Field2<Field>)+10*sizeof(Model)` (L381-L382), and kernel register/local-memory attributes (`L383-L386`).

**Invariants:** Warmup runs on the actual policy/kernel and leaves a zeroed state for the measured region; SR hashes in the measured region start from `step_=0` regardless of warmup launch count (L274-L278). Metadata is derived from compile-time aliases rather than inferred from runtime values.

**Open Questions:** The `min_bytes_per_update` figure is a static traffic model and does not account for cache/shared-memory reuse; the source labels it minimum but does not derive cache hit assumptions (L381-L382).
