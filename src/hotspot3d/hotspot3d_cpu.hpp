// Referência CPU do HotSpot3D (sequencial, laços triplos com índices e contornos explícitos).
// Estrutura independente do kernel GPU (que percorre z com rotação de registradores), mas com a mesma
// ordem de operações por célula: compilada com -ffp-contract=off, deve coincidir bit a bit com o kernel
// compilado com -fmad=false. Contorno: vizinho fora do domínio = a própria célula (fluxo nulo), como em
// computeTempCPU (3D.cu:104-109) e no kernel.
#pragma once

#include "hotspot3d_model.hpp"

namespace hotspot3d {

// Avança `steps` passos; o estado final é devolvido em `state` (buffer `scratch` é auxiliar).
template <typename T>
void cpu_reference(const T* power, T* state, T* scratch, int nx, int ny, int nz, int steps, const Params<T>& P);

}  // namespace hotspot3d
