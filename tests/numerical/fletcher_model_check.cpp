// [DEC-046] Política degenerada do Fletcher (lostDomainCoefficient, model_setup.hpp): o meio da carga
// fl-tti-c248-a16 numa malha menor (mesmo meio e mesma borda de 20 células), adimensionalizado como nas políticas "nd"
// e nas emulações. No domínio, os coeficientes são 0,146 a 0,841 (ch1d*) e 0,0108 a 0,0852 (v2*); na camada
// absorvente, as velocidades aleatórias descem a ~1e-14, e há zeros exatos. Só CPU.
#include "emulated_float.hpp"
#include "fixed_point.hpp"
#include "model_setup.hpp"

#include <cstdio>
#include <cstring>

static int errors = 0, checks = 0;

static void expect(const char* got, const char* want, const char* what)
{
    ++checks;
    const bool ok = (got == nullptr && want == nullptr) || (got && want && std::strcmp(got, want) == 0);
    if (!ok) {
        ++errors;
        std::printf("FALHA %s: %s em vez de %s\n", what, got ? got : "nenhum", want ? want : "nenhum");
    } else {
        std::printf("ok   %s\n", what);
    }
}

int main()
{
    const int nx = 16, bord = 4, absorb = 16, border = bord + absorb, s = nx + 2 * border;
    HostModel m = buildHostModel(s, s, s, nx, nx, nx, bord, absorb);
    nondimensionalize(m, 12.5f, 12.5f, 12.5f, 0.0010000000474974513f);
    using E2M1 = stencil::EmulatedFloat<stencil::FpLayout<2, 1, stencil::FpSpecials::None>>;
    using E3M2 = stencil::EmulatedFloat<stencil::FpLayout<3, 2, stencil::FpSpecials::None>>;
    using E4M3 = stencil::EmulatedFloat<stencil::LayoutE4M3>;
    expect(lostDomainCoefficient<float>(m, s, s, s, border), nullptr, "fp32: nenhum coeficiente perdido");
    expect(lostDomainCoefficient<double>(m, s, s, s, border), nullptr, "fp64: nenhum coeficiente perdido");
    expect(lostDomainCoefficient<stencil::I32Q24>(m, s, s, s, border), nullptr,
           "i32q24: nenhum coeficiente do domínio perdido (a borda fica de fora)");
    expect(lostDomainCoefficient<E4M3>(m, s, s, s, border), nullptr, "e4m3 (emue4m3): nenhum coeficiente perdido");
    expect(lostDomainCoefficient<E3M2>(m, s, s, s, border), "v2sz", "e3m2 (emufp6): v2sz = 0,0108 vira 0");
    expect(lostDomainCoefficient<E2M1>(m, s, s, s, border), "ch1dxx", "e2m1 (emufp4): ch1dxx = 0,146 vira 0");
    // Sem excluir a borda, as velocidades ínfimas da camada absorvente somem em E4M3, e os zeros exatos não contam.
    expect(lostDomainCoefficient<E4M3>(m, s, s, s, 0), "v2px", "e4m3 com a borda incluída: v2px ínfimo vira 0");
    std::printf("%d/%d verificações aprovadas\n", checks - errors, checks);
    return errors ? 1 : 0;
}
