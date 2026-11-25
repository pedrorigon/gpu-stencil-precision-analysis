# Fletcher

Solver CUDA de propagação acústica TTI com diferenças finitas. O manifesto e os catálogos de `workloads/` definem as entradas do estudo. As políticas em `include/precision.hpp` e os kernels em `kernels/` implementam as estratégias. O driver CUDA em `backends/cuda/` grava os campos `p` e `q` e suas amostras conforme o modo.

Compile a partir da raiz com `applications/build.sh`. O binário `fletcher/fletcher_CUDA` usa a política FP32. Os demais alvos usam a mesma árvore com a política selecionada pelo CMake. `fletcher_pristine/fletcher_CUDA` é o original usado na regressão bit a bit. O modo instrumentado registra tempos, alocações, NVML, configuração e descritores de campo. A referência de fidelidade é FP64 e o comparador aplica a tolerância ao domínio físico nos dois campos.

A coleta científica usa o [manifesto](application.json) e a integração em `../integration/`. O [build CUDA](../../docs/cuda-build.md) descreve a toolchain. A [cópia original](../third_party/fletcher-mixed-precision/fletcher-default/README.md) documenta as opções do baseline.
