## `hotspot_delta_kernel<K>` and `delta_update<K>` in `src/hotspot3d/hotspot3d_kernel.cuh` / `hotspot3d_codec.cuh` (kernel L139-L182; update L195-L210)

**Purpose:** Executar a forma de incremento das estratégias `d/dsr`: todos os termos são calculados em FP32 nas unidades do codec, e a nova temperatura é quantizada por `K::step` uma única vez.

**Inputs & Assumptions:**
- `K::U` é o tipo de armazenamento do codec: float, uint16/uint8 ou uint32 (`hotspot3d_codec.cuh:L62-L76`, `L103-L118`, `L120-L158`, `L163-L193`).
- `DeltaCoeffs d` já está em unidades de armazenamento; construção host converte coeficientes, offset, fonte e ambiente para essas unidades (`hotspot3d_main.cu:L590-L600`).
- O estado inicial e `p` já foram codificados em `K::U` pela preparação de entrada (`hotspot3d_main.cu:L603-L615`).
- `nz>=2` e volume `<2^40` são validados para a variante delta (`hotspot3d_main.cu:L240-L253`); o kernel usa índices `long long` (`hotspot3d_kernel.cuh:L148-L153`).

**Outputs & Effects:**
- Escreve `tOut[c]` em cada célula para cada passo; não modifica `tIn`/`p`.
- Para `K::kStochastic`, cada célula recebe bits determinísticos de `(c,step)`; para RN o parâmetro é zero (`hotspot3d_kernel.cuh:L155-L158`).

**Block-by-Block:**

```cuda
// hotspot3d_kernel.cuh:L141-L158
template <class K>
__global__ void hotspot_delta_kernel(..., DeltaCoeffs d, std::uint32_t step_key) {
    using U = typename K::U;
    const int i = ...;
    const int j = ...;
    if (i >= nx || j >= ny) return;
    long long c = i + static_cast<long long>(j) * nx;
    ...
    auto update = [&](U below, U center, U above) {
        const std::uint32_t r = K::kStochastic ? stencil::rounding_bits(c, step_key) : 0u;
        tOut[c] = delta_update<K>(center, tIn[W], tIn[E], tIn[So], tIn[N], below, above, p[c], d, r);
    };
```
- **What:** A thread calcula as quatro arestas horizontais, carrega a janela z e chama `delta_update`.
- **Why here:** O sorteio é derivado do índice linear e chave de passo, não de um estado global de RNG.
- **Assumes:** `step_key` foi criado no host/kernel launch como `mix32(step+1)` (`hotspot3d_main.cu:L488-L499`).
- **Establishes:** Mesmo `c` produz os mesmos bits de arredondamento em qualquer ordem de threads.
- **Depended on by:** `K::step` usa `r` para quantizar o novo estado (`hotspot3d_codec.cuh:L68-L75`, `L110-L116`, `L131-L139`, `L169-L187`).

```cuda
// hotspot3d_codec.cuh:L197-L210
const float vm = K::value(m);
float acc = d.cw * K::diff(w, m, vm);
acc = acc + d.ce * K::diff(e, m, vm);
acc = acc + d.cs * K::diff(s, m, vm);
acc = acc + d.cn * K::diff(n, m, vm);
acc = acc + d.cb * K::diff(below, m, vm);
acc = acc + d.ct * K::diff(above, m, vm);
acc = acc + d.src_a * K::value(pw);
acc = acc + d.src_b;
acc = acc + d.ct * (d.amb - vm);
return K::step(m, vm, acc, r);
```
- **What:** Calcula o incremento em FP32 com seis diferenças, fonte, constante e ambiente, na ordem declarada.
- **Why here:** As diferenças tornam incrementos pequenos independentes da magnitude absoluta de `vm`; a quantização de estado ocorre só em `step`.
- **Assumes:** `K::diff` devolve diferenças em unidades coerentes; ponto fixo usa subtração modular e formatos flutuantes decodificam `m`/vizinho (`hotspot3d_codec.cuh:L68-L75`, `L108-L116`, `L127-L139`).
- **Establishes:** `acc` é a atualização em unidades do codec antes do arredondamento final.
- **Depended on by:** Cada implementação de `K::step` define RN/SR, saturação e conversão ao armazenamento.

**Codec-specific effects:**
- `SoftFpCodec<E,M,SR>` decodifica low-bit em float e codifica `vm+delta` com `fp_encode` (`hotspot3d_codec.cuh:L62-L77`).
- `HwFpCodec<L,SR>` usa conversão CUDA em RN ou `fp_encode` em SR (`L79-L118`).
- `FixedCodec<B,SR>` trata `m` como inteiro, soma piso/fracionário do delta, faz RN-even/SR e satura em `[0,kMax]` (`L120-L158`).
- `F32DeltaCodec<SR>` usa `vm+delta`; no SR calcula erro exato de TwoSum e pode avançar um vizinho ULP (`L160-L193`).

**Cross-Function Dependencies:**
- `fp_range`/`FixedCodec::make_range` estabelecem `trange/prange` antes da execução (`hotspot3d_codec.cuh:L49-L58`, `L141-L145`; `hotspot3d_main.cu:L590-L600`).
- `rounding_bits`/`mix32` definem aleatoriedade estável (`src/common/lowbit_float.hpp:L41-L56`).
- `cpu_reference_delta` repete laços, contornos, chave e `delta_update` (`hotspot3d_codec.cuh:L213-L236`); `--cpu-check` compara bytes (`hotspot3d_main.cu:L785-L809`).

**Open Questions:**
- [PENDENTE] O caminho delta mistura operações fonte em FP32 com quantização em formatos de 4–16 bits; não há oracle algébrico independente para cada formato, além de comparações contra FP64 e determinismo (`tests/correctness/test_hotspot3d_extended.py:L31-L67`).
- [PENDENTE] A presença de FMA nos produtos/somas FP32 de `delta_update` em build de produção requer inspeção PTX ou execução controlada; o código não força `-fmad=false` (`hotspot3d_codec.cuh:L200-L210`).
- [PENDENTE] Para entradas fora do domínio positivo esperado, o significado da subtração modular de `FixedCodec::diff` e das faixas continua não documentado (`L127-L139`, `hotspot3d_main.cu:L590-L600`).

