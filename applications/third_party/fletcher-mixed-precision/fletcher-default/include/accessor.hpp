#pragma once

#include <cmath>

// __host__ __device__ is only valid under nvcc or hipcc. Host translation
// units include these headers as plain C++, so the fallback must stay.
#if defined(__CUDACC__) || defined(__HIPCC__)
  #define INLINE __host__ __device__ inline
  #define FORCE_INLINE __host__ __device__ __forceinline__
#else
  #define INLINE inline
  #define FORCE_INLINE inline
#endif

// 3D -> 1D index helper
INLINE int ind(int ix, int iy, int iz, int sx, int sy)
{
  return (iz * sy + iy) * sx + ix;
}
