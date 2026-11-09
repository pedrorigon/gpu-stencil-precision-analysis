## `run<S,C,A,Cod>` e `compute_params<T>` em `src/hotspot3d/hotspot3d_main.cu` / `hotspot3d_model.hpp`

**Purpose:** Selecionar a implementação conforme S/C/A/codec, preparar entradas, calcular parâmetros/faixas e registrar a proveniência da execução.

**Inputs & Assumptions:**
- CLI exige estratégia, dimensões, passos, diretório, modo e pré-condições de tamanho/estabilidade (`hotspot3d_main.cu:L175-L255`).
- `STRATEGIES` mapeia os dez modos absolutos, 31 codecs delta e `oz64` a S/C/A, forma e arredondamento (`L96-L138`).
- `run` define `CODEC`, `OZAKI`, `UNIFORM`, `SCALED`, `DS`, `HB`, `Src` e `PT` em função dos parâmetros de template (`L434-L447`).

**Outputs & Effects:**
- Aloca três arrays GPU, executa `steps` kernels, copia o último estado, calcula estatísticas, opcionalmente salva checkpoints/estado e escreve `result.json` (`hotspot3d_main.cu:L672-L773`, `L814-L1002`).
- A execução dos 42 modos é determinada em `main` por macros `HOTSPOT3D_RUN`/`HOTSPOT3D_EXT` (`L1007-L1066`).

**Block-by-Block:**

```cpp
// L437-L447
constexpr bool CODEC = !std::is_void<Cod>::value;
constexpr bool OZAKI = CodecUnit<Cod>::kOzaki;
constexpr bool UNIFORM = !CODEC && (S == C && C == A && is_native(S));
constexpr bool SCALED = !CODEC && is_scaled(S);
using DS = ...;
using HB = ...;
using Src = ...;
using PT = ...;
```
- **What:** Define o tipo efetivo dos arrays host/device, fonte e parâmetros.
- **Why here:** O restante do corpo compila apenas o caminho relevante por `if constexpr`.
- **Assumes:** `sizeof(DS)==sizeof(HB)`, verificado por `static_assert` (`L447`).
- **Establishes:** A estratégia determina simultaneamente implementação de kernel e política de tipos, não apenas um rótulo.

```cpp
// L456-L475
const Params<PT> P = compute_params<PT>(nx, ny, nz, o.dt_scale);
const bool stable = static_cast<double>(P.cc) >= 0.0;
if (!stable && !o.allow_unstable) fail(...);
if constexpr (!UNIFORM && !CODEC) {
    kc = {from_f32<C>(P.stepDivCap), ...};
    K = {rnd(C, P.stepDivCap), ...};
}
```
- **What:** Calcula coeficientes físicos e prepara representações device/CPU para caminhos mistos.
- **Why here:** O kernel não recebe fórmulas de parâmetros; recebe coeficientes já convertidos.
- **Assumes:** `cc>=0` é critério de estabilidade operacional; os demais pesos derivam de grandezas positivas (`hotspot3d_model.hpp:L46-L61`).
- **Establishes:** `kc` corresponde ao valor efetivamente armazenado em C; `K` é o espelho host arredondado.

```cpp
// L559-L601
if constexpr (SCALED || CODEC) { ... }
```
- **What:** Obtém limites da entrada, cria escala FP8, faixa low-bit/q ou coeficientes Ozaki.
- **Why here:** As faixas precisam ser conhecidas antes de codificar entrada e alocar/copy buffers.
- **Assumes:** A faixa estimada a partir de entrada e equilíbrio contém a evolução (`L590-L600`; comentário do codec `hotspot3d_codec.cuh:L9-L12`).
- **Establishes:** `tcod/pcod` ou `trange/prange/dc/oz` são preenchidos antes de escrever `HostBuffer`.

```cpp
// L603-L615
if constexpr (CODEC) {
    const std::uint32_t rt = ...;
    const std::uint32_t rp = ...;
    temp[i] = Cod::to_units((t_at(i)-trange.offset)/trange.lsb, rt);
    power[i] = Cod::to_units((p_at(i)-prange.offset)/prange.lsb, rp);
} else {
    temp[i] = fast_encode<S>(t_at(i), tcod);
    power[i] = fast_encode<S>(p_at(i), pcod);
}
```
- **What:** Codifica cada campo no armazenamento escolhido, com sorteio distinto para temperatura/potência nos codecs SR.
- **Why here:** O estado inicial observado pelo kernel é o estado já quantizado; o tipo-fonte não chega à GPU.
- **Assumes:** `t_at/p_at` são determinísticos por índice/seed (`L550-L557`; `hotspot3d_model.hpp:L76-L95`).
- **Establishes:** A primeira leitura do kernel usa exatamente a representação S/U registrada.

```cpp
// L488-L500
if constexpr (OZAKI) hotspot_ozaki_kernel<<<...>>>(...);
else if constexpr (CODEC) hotspot_delta_kernel<Cod><<<...>>>(...);
else if constexpr (UNIFORM) hotspot_opt1_kernel<DS><<<...>>>(...);
else hotspot_mixed_kernel<S,C,A><<<...>>>(...);
```
- **What:** Dispatcha kernel absoluto, misto, delta ou Ozaki.
- **Why here:** Mantém caminhos convencionais separados dos codecs e do emulador FP64.
- **Assumes:** Os tipos de ponteiro `DS*` coincidem com assinatura de cada kernel.
- **Establishes:** `result.json.kernel` identifica a implementação escolhida (`L827-L840`).

**Cross-Function Dependencies:**
- `compute_params<T>` (`hotspot3d_model.hpp:L38-L63`) fornece física/discretização.
- `fast_encode`, `make_scale_codec`, codecs e Ozaki estabelecem representações host (`hotspot3d_formats.hpp:L51-L94`, `src/common/minifloat.hpp:L135-L147`, `hotspot3d_codec.cuh:L49-L158`, `hotspot3d_ozaki.cuh:L121-L139`).
- `cpu_reference*` são chamados apenas se `--cpu-check` (`hotspot3d_main.cu:L785-L809`) e usam a mesma entrada armazenada.
- A troca de buffers garante que o estado final seja o último passo (`L715-L732`).

**Open Questions:**
- [PENDENTE] A estabilidade `cc>=0` é registrada e pode ser desabilitada; a influência da quantização de coeficientes C/A sobre monotonicidade não é analisada pelo dispatcher (`hotspot3d_main.cu:L456-L475`).
- [PENDENTE] `trange/prange` para Ozaki permanecem identidade; isso é consequência de `OzakiCodec::to_units` reinterpretar bits, mas não há asserção explícita no host (`hotspot3d_main.cu:L559-L601`, `hotspot3d_ozaki.cuh:L162-L179`).
- [PENDENTE] `run` não registra `precision_compute` como aritmética low-bit para os modos d/q: registra C=FP32 mesmo quando S é 4–16 bits (`hotspot3d_main.cu:L830-L835`; catálogo `docs/07-catalogo-estrategias-metricas.md:L26-L56`).

