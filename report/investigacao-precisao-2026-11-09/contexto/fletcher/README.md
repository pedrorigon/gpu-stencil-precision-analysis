# Fletcher context dossier index

Scope: numerical and execution context for the adapted Fletcher CUDA path, before any correctness or performance verdict. No project source or existing document was modified. Claims are line-cited to the current tree.

Artifacts:

- [`functions/precision_types.md`](functions/precision_types.md): policy roles, compile-time selection, state-file dtype mapping.
- [`functions/lowbit_codec.md`](functions/lowbit_codec.md): static scaling, software/native low-bit formats, fixed point, stochastic encode, DW32 arithmetic.
- [`functions/stencil_math.md`](functions/stencil_math.md): flattening, packed p/q lanes, derivative offsets, TTI RHS, host model coefficients.
- [`functions/kernel_execution.md`](functions/kernel_execution.md): shared/register/global stencil tiers, field write conversion, source/extract kernels.
- [`functions/source_and_boundary.md`](functions/source_and_boundary.md): random absorbing boundary, source wavelet, host loop, option geometry.
- [`functions/driver_and_runtime.md`](functions/driver_and_runtime.md): CUDA allocation/upload, launch/swap, metrics, exports, warmup.
- [`DOSSIER.md`](DOSSIER.md): cross-function invariants, assumptions, and open questions.

Read boundary: CUDA backend and its host callers were followed through `main.cpp`, `model.cpp`, `instrumented.cpp`, `model_setup.hpp`, `boundary.hpp`, kernels, common low-bit codec, and CMake policy selection. HIP backend was inspected only to record that it shares the policy aliases but has a separate upload/launch path; no HIP-specific context file was needed for the CUDA-focused investigation.
