// Kernel do HotSpot3D derivado de Rodinia 3.1, cuda/hotspot3D/opt1.cu (hotspotOpt1), University of
// Virginia (ver hotspot3d_model.hpp). Corpo e ordem das operações preservados; mudanças marcadas
// [ADAPTAÇÃO]:
//   1. tipo `float` -> parâmetro de template T (precisão de armazenamento = cálculo = acumulação);
//   2. guarda de limites (i < nx, j < ny): o original lança nx/64 x ny/4 blocos (divisão inteira) e
//      deixa colunas/linhas excedentes sem atualização quando nx % 64 != 0 ou ny % 4 != 0.
// Pré-condições herdadas (verificadas no host): nz >= 2 (com nz = 1 o original lê e escreve fora do
// array) e nx*ny*nz < 2^31 (índices int, como no original).
#pragma once

namespace hotspot3d {

template <typename T>
__global__ void hotspot_opt1_kernel(T* p, T* tIn, T* tOut, T sdc, int nx, int ny, int nz, T ce, T cw, T cn,
                                    T cs, T ct, T cb, T cc) {
    T amb_temp = 80.0;

    int i = blockDim.x * blockIdx.x + threadIdx.x;
    int j = blockDim.y * blockIdx.y + threadIdx.y;
    if (i >= nx || j >= ny) return;  // [ADAPTAÇÃO 2]

    int c = i + j * nx;
    int xy = nx * ny;

    int W = (i == 0) ? c : c - 1;
    int E = (i == nx - 1) ? c : c + 1;
    int N = (j == 0) ? c : c - nx;
    int S = (j == ny - 1) ? c : c + nx;

    T temp1, temp2, temp3;
    temp1 = temp2 = tIn[c];
    temp3 = tIn[c + xy];
    tOut[c] = cc * temp2 + cw * tIn[W] + ce * tIn[E] + cs * tIn[S] + cn * tIn[N] + cb * temp1 + ct * temp3 +
              sdc * p[c] + ct * amb_temp;
    c += xy;
    W += xy;
    E += xy;
    N += xy;
    S += xy;

    for (int k = 1; k < nz - 1; ++k) {
        temp1 = temp2;
        temp2 = temp3;
        temp3 = tIn[c + xy];
        tOut[c] = cc * temp2 + cw * tIn[W] + ce * tIn[E] + cs * tIn[S] + cn * tIn[N] + cb * temp1 + ct * temp3 +
                  sdc * p[c] + ct * amb_temp;
        c += xy;
        W += xy;
        E += xy;
        N += xy;
        S += xy;
    }
    temp1 = temp2;
    temp2 = temp3;
    tOut[c] = cc * temp2 + cw * tIn[W] + ce * tIn[E] + cs * tIn[S] + cn * tIn[N] + cb * temp1 + ct * temp3 +
              sdc * p[c] + ct * amb_temp;
}

}  // namespace hotspot3d
