// Referência CPU do HotSpot3D (sequencial, laços triplos com índices e contornos explícitos).
// Estrutura independente do kernel GPU (que percorre z com rotação de registradores), mas com a mesma
// ordem de operações por célula: compilada com -ffp-contract=off, deve coincidir bit a bit com o kernel
// compilado com -fmad=false. Contorno: vizinho fora do domínio = a própria célula (fluxo nulo), como em
// computeTempCPU (3D.cu:104-109) e no kernel.
#pragma once

#include "hotspot3d_formats.hpp"
#include "hotspot3d_model.hpp"

namespace hotspot3d {

// Avança `steps` passos; o estado final é devolvido em `state` (buffer `scratch` é auxiliar).
template <typename T>
void cpu_reference(const T* power, T* state, T* scratch, int nx, int ny, int nz, int steps, const Params<T>& P);

// Coeficientes já arredondados para o formato de cálculo C, como recebidos pelo kernel misto.
struct MixedCoeffs {
    double sdc, ce, cw, cn, cs, ct, cb, cc, amb;
};

// Estratégias com armazenamento S, cálculo C e acumulação A distintos (DEC-004). Cada operação é feita em
// double, onde é exata, e arredondada para o formato correspondente (hotspot3d_formats.hpp), reproduzindo o
// kernel misto sem contração FMA.
template <Fmt S, Fmt C, Fmt A>
void cpu_reference_mixed(const HostBits<S>* power, HostBits<S>* state, HostBits<S>* scratch, int nx, int ny, int nz,
                         int steps, const MixedCoeffs& K, const stencil::ScaleCodec& tcod,
                         const stencil::ScaleCodec& pcod);

}  // namespace hotspot3d
