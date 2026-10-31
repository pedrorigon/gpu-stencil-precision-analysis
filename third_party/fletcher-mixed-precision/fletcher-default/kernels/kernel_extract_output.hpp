#pragma once

#include "field2.hpp"

// Writes the p lane as float into a contiguous buffer, the format of the .rsf@
// output whatever precision the field is stored in.
template<class Field>
__global__ void kernel_extract_output(
    const int n,
    const Field2<Field> * const __restrict__ wc,
    float * const __restrict__ out)
{
    const long long i = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) {
        out[i] = static_cast<float>(wc[i].x);
    }
}
