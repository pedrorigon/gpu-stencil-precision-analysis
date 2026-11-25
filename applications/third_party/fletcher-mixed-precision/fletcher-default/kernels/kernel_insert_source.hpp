#pragma once

#include "field2.hpp"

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
