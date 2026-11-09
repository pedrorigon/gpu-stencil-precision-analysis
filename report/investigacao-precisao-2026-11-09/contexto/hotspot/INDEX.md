# Índice rápido — contexto HotSpot3D

* **Dossiê completo:** [`DOSSIER.md`](DOSSIER.md)
* **Kernel absoluto S=C=A:** [`record-kernel-absolute.md`](record-kernel-absolute.md)
* **Kernel misto S/C/A (FP16/BF16/FP8):** [`record-kernel-mixed.md`](record-kernel-mixed.md)
* **Delta d/dsr + `delta_update`:** [`record-kernel-delta.md`](record-kernel-delta.md)
* **Ozaki/`oz64`:** [`record-kernel-ozaki.md`](record-kernel-ozaki.md)
* **Codecs, faixas, SR/RN:** [`record-codecs-ranges.md`](record-codecs-ranges.md)
* **Conversões device:** [`record-precision-conversions.md`](record-precision-conversions.md)
* **Dispatch, entrada, metadados:** [`record-dispatch-inputs.md`](record-dispatch-inputs.md)
* **Testes e independência dos oráculos:** [`record-tests-oracles.md`](record-tests-oracles.md)

## Invariantes observáveis

1. `compute_params<T>` preserva a equação Rodinia; `cc=1-(2ce+2cn+3ct)` (`src/hotspot3d/hotspot3d_model.hpp:L38-L62`).
2. O programa exige `nz>=2`, volume `<2^40` (e `<2^31` para `fp32/fp64`) e, salvo `--allow-unstable`, `cc>=0` (`src/hotspot3d/hotspot3d_main.cu:L235-L253`, `L456-L464`).
3. Contornos x/y são autocópia; z usa janela de três camadas ou índices auto-clamp na referência (`src/hotspot3d/hotspot3d_kernel.cuh:L33-L64`, `L95-L137`, `L150-L181`, `L193-L223`).
4. `hotspot_mixed_kernel` faz S→C, produto em C, C→A, soma em A e A→S (`src/hotspot3d/hotspot3d_kernel.cuh:L81-L111`).
5. d/q/low-bit fazem incremento FP32 nas unidades do codec e quantizam uma vez por célula; SR usa hash determinístico de célula/passo (`src/hotspot3d/hotspot3d_codec.cuh:L195-L236`, `src/common/lowbit_float.hpp:L41-L56`).
6. `oz64` guarda bits FP64 e recompõe por fatias FP32 + soma inteira; a chamada não usa WMMA/Tensor Core (`src/hotspot3d/hotspot3d_ozaki.cuh:L84-L139`).

## Perguntas sem decisão

* FMA efetivo no caminho misto/delta em produção.
* Cobertura de escala/faixa após evolução e saturações para todos os workloads.
* Oracle algébrico independente para d/q/low-bit.
* Casos negativos/subnormais para Ozaki.
* Layout/tile/halo e qualquer ganho real de um caminho Tensor Core.

