# Fletcher source, boundary, and host loop context

## `RandomVelocityBoundary` in `src/fletcher/include/boundary.hpp` (L7-L136)

**Purpose:** Extend the homogeneous input medium with random/absorbing boundary velocities before model coefficients are built.

**Inputs & Assumptions:** Full dimensions `sx,sy,sz`; input-domain dimensions `nx,ny,nz`; border and absorption widths; mutable float arrays `vpz`,`vsv` (L7-L13). The caller allocates and initializes all arrays before calling (model_setup.hpp L35-L60).

**Block-by-block:**

1. Scan the interior region starting at `bord+absorb` and compute maximum P/S speeds (`maxP`,`maxS`) using `ind` (L22-L36).
2. Set `bordLen=bord+absorb-1`, `firstIn=bordLen+1`, and `frac=1/absorb` (L40-L46).
3. For every full-grid cell, skip the input grid region (L50-L63). Cells in the absorption envelope are assigned interpolated velocities based on the nearest input-grid point and a random fraction from `rand()/RAND_MAX` (L65-L124). Remaining outer cells get zero velocity (L126-L133).

**Invariants:** Interior cells remain at the medium-provided values; only boundary/outside cells are changed. Absorbing-zone values interpolate between the nearest input value and `maxP/maxS*rfac` proportionally to the maximum axis distance (`dist` L108-L118, L120-L123).

**Cross-function dependencies:** The resulting arrays are consumed immediately by `buildHostModel` to derive `vsv²`, `vpz²`, and TTI coefficients (model_setup.hpp L57-L95); no device kernel recomputes boundary values.

**Open Questions:** `absorb` is used as a divisor (`frac=1.0f/absorb`, L45); the caller does not reject zero in `RandomVelocityBoundary` itself. `main.cpp` accepts `absorb=atoi(args[5])` without a local validation (L64-L73). Whether experiment configurations always use a positive absorption width is therefore an external assumption.

---

## `Source` in `src/fletcher/src/source.cpp` (L3-L11)

**Purpose:** Generate the scalar source wavelet sample for one time step.

**Inputs & Assumptions:** `dt` and integer step `it`; constants `FCUT`, `PICUBE`, `TWOSQRTPI`, `THREESQRTPI` are macros in `source.hpp` L6-L10. Arithmetic is explicitly `float` (`source.cpp` L4-L10).

**Block-by-block:**

```cpp
// source.cpp L5-L10
tf=TWOSQRTPI/FCUT; fc=FCUT/THREESQRTPI;
fct=fc*((float)it*dt-tf); expo=PICUBE*fct*fct;
return ((1-2*expo)*expf(-expo));
```
- **What:** Compute a Gaussian-derivative-style pulse centered at `tf` and return the float sample.
- **Establishes:** The host source value is rounded to float before conversion to device `Compute` (`model.cpp` L54-L58; instrumented.cpp L237-L240).

**Open Questions:** The constants are decimal macros without `f` suffix (`source.hpp` L7-L10), so the intermediate macro arithmetic may be performed in double before assignment to float; exact host compiler evaluation order is not recorded beyond the source expressions.

---

## `Model` in `src/fletcher/src/model.cpp` (L15-L124)

**Purpose:** Run the original non-instrumented host loop around a polymorphic backend driver.

**Inputs & Assumptions:** Grid/time parameters and backend argv; `createDriver` returns a fully initialized backend implementation (L15-L24, L39-L46). `st` is computed as `ceil(tmax/dt)` in `main.cpp` L94-L100.

**Block-by-block:**

1. Create driver and initialize device/model fields (L39-L47).
2. For `it=1..st`, compute source sample, call `insertSource`, then `propagate` (L49-L64). Source is injected before each update.
3. At simulated times crossing `tOut` (initially `dtOutput=0.01`), call `updateHost`; if `write_data`, dump float p snapshots (L66-L83).
4. Finalize backend and print timing/throughput counters (L86-L124).

**Invariants:** Backend controls state precision and buffer swaps; the host loop passes source as float and never directly accesses device field storage. Snapshot extraction is separate from model update and copies p through float staging (`CudaDriver::updateHost`, L214-L222).

**Open Questions:** The output condition uses `float tSim=it*dt` and `float tOut`, so snapshot cadence follows float arithmetic; instrumented code intentionally mirrors this (instrumented.cpp L228-L261), but the number of snapshots depends on the selected `dt`/`tmax` values.

---

## `main` and option handling (`src/fletcher/src/main.cpp` L16-L134; `instrumented.cpp` L121-L158)

**Purpose:** Parse positional Fletcher arguments, derive full-grid/source geometry, and select either the original loop or instrumented mode.

**Inputs & Assumptions:** Positional argument order is fixed by `FLETCHER_ARGS=11` (main.cpp L12-L15, L59-L74). Optional block sizes default to `BSIZE_X=32`, `BSIZE_Y=8` (driver.hpp L19-L20; main.cpp L75-L92). Full dimensions are `nx+2*bord+2*absorb` in every axis; source is the exact integer center `(sx/2,sy/2,sz/2)` (main.cpp L94-L104).

**Effects:** With no named options, opens an RSF output and calls `Model`; with `--output-dir`, enters an output directory and calls `runInstrumented` (L113-L133). `parseOption` accepts `--medium`, `--receivers`, validation mode, state sampling, warmup, and snapshot options (instrumented.cpp L121-L151).

**Open Questions:** `main` uses `atoi/atof` with no range/error checks for positional dimensions and spacings (L64-L73); the accepted configuration domain is therefore established by experiment harnesses rather than this parser.
