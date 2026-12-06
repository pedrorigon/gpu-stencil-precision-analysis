#pragma once

#include "field2.hpp"
#include "lowbit_float.hpp"

#include <type_traits>

// Adds the source term to both lanes (p and q) of one point.
template<class Field, class Compute>
__global__ void kernel_insert_source(
    const Compute value,
    const int index,
    Field2<Field> * const __restrict__ wc)
{
    Field2<Compute> w = convert<Compute>(wc[index]);
    w.x += value;
    w.y += value;
    wc[index] = convert<Field>(w);
}

// [A1] Estado lógico (E, M): a soma da fonte volta ao formato ao mais próximo, como a conversão de kernel_insert_source
// para os tipos do CUDA (fp16s e fp16ssr inserem a fonte com RN).
template<class Field>
__global__ void kernel_insert_source_logical(
    const float value,
    const int index,
    Field2<Field> * const __restrict__ wc,
    const stencil::FpFormat format)
{
    static_assert(std::is_same<Field, float>::value, "o estado lógico fica guardado em FP32");
    Field2<float> w = wc[index];
    w.x += value;
    w.y += value;
    stencil::FpFormat nearest = format;
    nearest.stochastic = false;
    wc[index] = Field2<float>{stencil::fp_round_rt(w.x, 0u, nearest), stencil::fp_round_rt(w.y, 0u, nearest)};
}
