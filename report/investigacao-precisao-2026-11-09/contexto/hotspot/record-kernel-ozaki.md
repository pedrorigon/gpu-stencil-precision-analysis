## `hotspot_ozaki_kernel`, `ozaki_update` e `ozaki_coeffs` in `src/hotspot3d/hotspot3d_kernel.cuh` / `hotspot3d_ozaki.cuh` (kernel L184-L224; update L84-L111; coeffs L113-L139)

**Purpose:** Representar estado e potência como bits de FP64, mas calcular cada atualização com fatias em FP32 e soma inteira, sem instrução FP64 no caminho do kernel.

**Inputs & Assumptions:**
- Arrays são `std::uint64_t*`; `OzakiCodec::to_units/from_units` apenas reinterpretam bits de `double` (`hotspot3d_ozaki.cuh:L162-L179`).
- `OzakiCoeffs` contém 8 vetores de seis fatias, termo ambiente inteiro e deslocamento de potência (`L30-L39`).
- Valores usados pelo gerador/modelo são não negativos; `ozaki_fixed` não trata bit de sinal e retorna zero para subnormais (`L41-L48`; entradas em `hotspot3d_model.hpp:L91-L95`).
- `nz>=2` e limites de grid são os mesmos dos outros kernels (`hotspot3d_kernel.cuh:L187-L196`; `hotspot3d_main.cu:L240-L253`).

**Outputs & Effects:**
- Para cada célula, grava bits do FP64 arredondado ao mais próximo em `tOut[c]` (`hotspot3d_kernel.cuh:L198-L223`).
- A função não altera arrays de entrada; o host troca os buffers entre passos (`hotspot3d_main.cu:L715-L723`).

**Block-by-Block:**

```cuda
// hotspot3d_ozaki.cuh:L41-L59
HS3D_HD std::uint64_t ozaki_fixed(std::uint64_t bits, int extra) { ... }
HS3D_HD void ozaki_slices(std::uint64_t x, float out[kOzakiSlices]) { ... }
```
- **What:** Converte mantissa/expoente FP64 para inteiro em unidades `2^-53` e extrai seis grupos de 10 bits (bits baixos residuais são descartados pela última fatia).
- **Why here:** Cada produto entre fatias cabe no significando FP32; grupos fixos permitem acumular pesos de potência de dois em inteiro.
- **Assumes:** Entradas são positivas, normais e cabem no intervalo previsto; não há tratamento de sinal ou subnormais além de zero.
- **Establishes:** `x[k][b]` são inteiros representáveis exatamente em float, usados por `ozaki_update`.

```cuda
// hotspot3d_ozaki.cuh:L61-L82
HS3D_HD std::uint64_t ozaki_to_bits(std::uint64_t r) { ... }
```
- **What:** Determina o bit mais significativo, desloca a soma inteira, aplica RN-even e reconstrói bits FP64.
- **Why here:** O arredondamento único ocorre depois da soma de todos os pares permitidos.
- **Assumes:** `r` é não negativo e não excede o intervalo de expoente tratado pelo reconstrutor.
- **Establishes:** Resultado em formato FP64 com uma única quantização final.

```cuda
// hotspot3d_ozaki.cuh:L84-L111
std::uint64_t ozaki_update(...) {
    float x[kOzakiTerms][kOzakiSlices];
    ozaki_slices(ozaki_fixed(...), x[0..7]);
    std::uint64_t r = d.amb_term;
    for (int a = 0; a < kOzakiSlices; ++a)
        for (int b = 0; b < kOzakiSlices; ++b) {
            if (a + b > kOzakiMaxPair) continue;
            float acc = 0.0f;
            for (int k = 0; k < kOzakiTerms; ++k) acc = acc + d.c[k][a] * x[k][b];
            const std::uint64_t si = static_cast<std::uint32_t>(acc);
            const int sh = 43 - 10 * (a + b);
            r += sh >= 0 ? si << sh : si >> (-sh);
        }
    return ozaki_to_bits(r);
}
```
- **What:** Fatia sete temperaturas e a potência, soma oito produtos parciais em FP32 para cada par de fatias até `a+b=6`, acumula em `r` e converte para FP64.
- **Why here:** O limite de pares remove contribuições abaixo da resolução declarada; o valor ambiente já está em `d.amb_term`.
- **Assumes:** Cada `acc` é inteiro e menor que `2^24`, conforme comentário da implementação; `static_cast<uint32_t>` não arredonda um valor não inteiro.
- **Establishes:** Uma atualização absoluta em bits FP64, com custo de muitas operações escalares por célula.
- **Depended on by:** `hotspot_ozaki_kernel` e `cpu_reference_ozaki` chamam a mesma função (`hotspot3d_kernel.cuh:L198-L223`, `hotspot3d_ozaki.cuh:L141-L159`).

```cpp
// hotspot3d_ozaki.cuh:L113-L139
OzakiCoeffs ozaki_coeffs(...) {
    while (sdc_w >= 0.5) { sdc_w *= 0.5; ++shift; }
    d.power_shift = shift;
    ozaki_split_weight(... seven weights ...);
    ozaki_split_weight(sdc_w, d.c[7]);
    d.amb_term = llround(ldexp(ct * amb, 53));
}
```
- **What:** Gera fatias dos pesos em FP64 do modelo, reduz `sdc` por potência de dois e codifica `ct*amb` em unidades inteiras.
- **Why here:** Todos os coeficientes são preparados fora do kernel uma vez por execução.
- **Assumes:** Pesos e `sdc` são não negativos e menores que os limites esperados; `ozaki_split_weight` usa `fabs(w)` (`L113-L119`).
- **Establishes:** `d` é o contrato numérico compartilhado pelo kernel e pela referência CPU.

**Cross-Function Dependencies:**
- `run` escolhe Ozaki antes de preparar entradas, mantém `trange/prange` identidade e registra `fp64_kind=emulated` (`hotspot3d_main.cu:L559-L601`, `L827-L840`).
- `tests/numerical/minifloat_check.cu:L119-L157` compara `ozaki_update` contra soma inteira em `__int128`; `tests/correctness/test_hotspot3d_extended.py:L69-L76` compara estado final a FP64 e procura instruções `.f64` no PTX.
- `hotspot_ozaki_kernel` compartilha contornos e rotação z com os kernels convencionais (`hotspot3d_kernel.cuh:L191-L223`).

**Open Questions:**
- [PENDENTE] A premissa de positividade não é validada como precondição; cargas Rodinia/sintéticas atualmente têm T e P não negativas, mas não há caso documentado de estado negativo (`hotspot3d_model.hpp:L91-L95`).
- [PENDENTE] A exatidão da poda `a+b>6` e do limite de `2^24` é coberta por teste aleatório específico, não por prova sobre todas as faixas de malha (`tests/numerical/minifloat_check.cu:L119-L157`).
- [PENDENTE] O percurso não forma GEMM/tile; não existe API WMMA ou `mma.sync`, portanto qualquer associação com Tensor Cores exigiria outra organização de dados (`rg` sem ocorrências em `src/hotspot3d`).

