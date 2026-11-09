## `hotspot_mixed_kernel<S,C,A>` in `src/hotspot3d/hotspot3d_kernel.cuh` (L67-L137)

**Purpose:** Executar o mesmo stencil absoluto com formatos independentes para armazenamento (`S`), cálculo (`C`) e acumulação (`A`). O programa usa este caminho para FP16/BF16/FP8 e registra os três tipos (`hotspot3d_main.cu:L827-L840`).

**Inputs & Assumptions:**
- `p,tIn,tOut` são arrays de `DevT<S>`; `sdc,ce,...,cc` são `DevT<C>` arredondados para C no host (`hotspot3d_main.cu:L470-L475`).
- `tcod` e `pcod` são codecs de escala; somente S=E4M3/E5M2 recebe `kScaled<S>` (`hotspot3d_formats.hpp:L25-L29`).
- `A` precisa suportar `cvt<A,C>` e a soma `acc + term`; as instanciações disponíveis são F32/F16/BF16 conforme `STRATEGIES` (`hotspot3d_main.cu:L107-L117`, `L1019-L1025`).
- Guarda de `i,j` e índices de 64 bits evitam acesso de thread excedente e suportam volumes até `<2^40` (`L77-L99`; `hotspot3d_main.cu:L250-L253`).

**Outputs & Effects:**
- Para cada camada z escreve uma célula em `tOut[c]` após converter a acumulação A para S (`L100-L111`).
- A leitura de temperatura/potência passa por S→C; nenhum campo compartilhado ou escrita intermediária modifica `tIn`.

**Block-by-Block:**

```cuda
// L75-L89
const DevT<C> amb_temp = from_f32<C>(80.0f);
auto load = [](DevT<S> v, const stencil::ScaleCodec& cod) -> DevT<C> {
    if constexpr (kScaled<S>) return from_f32<C>(to_f32<S>(v) * cod.inv_scale + cod.offset);
    else return cvt<C, S>(v);
};
auto term = [](DevT<C> w, DevT<C> x) -> DevT<A> { return cvt<A, C>(w * x); };
auto store = [](DevT<A> acc, const stencil::ScaleCodec& cod) -> DevT<S> {
    if constexpr (kScaled<S>) return from_f32<S>((to_f32<A>(acc) - cod.offset) * cod.scale);
    else return cvt<S, A>(acc);
};
```
- **What:** Define o carregamento S→C, o produto em C seguido de C→A e o armazenamento A→S.
- **Why here:** Essas lambdas centralizam a política S/C/A para cada termo e permitem instanciar FP8 escalado sem mudar a equação.
- **Assumes:** `ScaleCodec` contém escala inversa consistente com a codificação host (`src/hotspot3d_formats.hpp:L51-L61`, `L84-L94`).
- **Establishes:** Cada valor carregado chega em C; cada termo chega em A antes de acumular; cada saída volta a S.
- **Depended on by:** `update` chama `load` para vizinhos/potência e `term` para nove parcelas (`L100-L111`).

```cuda
// L91-L99
long long c = i + static_cast<long long>(j) * nx;
const long long xy = static_cast<long long>(nx) * ny;
long long W = (i == 0) ? c : c - 1;
long long E = (i == nx - 1) ? c : c + 1;
long long N = (j == 0) ? c : c - nx;
long long So = (j == ny - 1) ? c : c + nx;
```
- **What:** Calcula índices de 64 bits e clampa vizinhos no plano.
- **Why here:** Arrays de bytes/16 bits permitem grades maiores; o índice mantém validade até o limite `<2^40` do host.
- **Assumes:** `c+xy` é válido porque o chamador exige `nz>=2` (`hotspot3d_main.cu:L240-L242`).
- **Establishes:** W/E/N/So representam autocópia nas faces x/y.
- **Depended on by:** `update` usa esses índices em todas as camadas (`L102-L105`, `L117-L136`).

```cuda
// L100-L111
auto update = [&](DevT<C> below, DevT<C> center, DevT<C> above) {
    DevT<A> acc = term(cc, center);
    acc = acc + term(cw, load(tIn[W], tcod));
    acc = acc + term(ce, load(tIn[E], tcod));
    acc = acc + term(cs, load(tIn[So], tcod));
    acc = acc + term(cn, load(tIn[N], tcod));
    acc = acc + term(cb, below);
    acc = acc + term(ct, above);
    acc = acc + term(sdc, load(p[c], pcod));
    acc = acc + term(ct, amb_temp);
    tOut[c] = store(acc, tcod);
};
```
- **What:** Soma nove parcelas em A na ordem centro, oeste, leste, sul, norte, abaixo, acima, potência e ambiente.
- **Why here:** Mantém a ordem do kernel original, mas faz conversão explícita por termo para A.
- **Assumes:** Operador `+` de `DevT<A>` expressa o arredondamento do acumulador A; a forma exata sob FMA é dependente do compilador.
- **Establishes:** Saída representa o valor absoluto arredondado/quantizado em S, com escala aplicada se necessário.
- **Depended on by:** O laço de camadas fornece `below/center/above` já em C (`L113-L136`).

```cuda
// L113-L136
DevT<C> temp1, temp2, temp3;
temp1 = temp2 = load(tIn[c], tcod);
temp3 = load(tIn[c + xy], tcod);
update(temp1, temp2, temp3);
// ... rotação e atualizações internas ...
update(temp1, temp2, temp3);
```
- **What:** Repete o padrão de rotação vertical do kernel absoluto, mas carrega cada camada uma vez em C.
- **Why here:** Evita converter a mesma camada vertical repetidamente.
- **Assumes:** As conversões de `load` são exatas para formatos nativos nos limites representáveis; FP8 aplica offset/escala por leitura.
- **Establishes:** Cada camada z recebe uma atualização com vizinhos horizontais em S→C e vizinhos verticais já convertidos.
- **Depended on by:** O ponteiro de saída troca no host após cada lançamento (`hotspot3d_main.cu:L715-L723`).

**Cross-Function Dependencies:**
- `DevT`, `to_f32`, `from_f32`, `cvt` em `hotspot3d_precision.cuh:L13-L50` definem as conversões device.
- `fast_encode`, `encode`, `decode` em `hotspot3d_formats.hpp:L51-L94` preparam/decodificam os mesmos formatos no host.
- `run` instancia S/C/A conforme `STRATEGIES` (`hotspot3d_main.cu:L1015-L1025`) e cria `kc` arredondando parâmetros para C (`L470-L475`).
- `cpu_reference_mixed` em `hotspot3d_cpu.cpp:L39-L75` executa a mesma sequência em `double` com `rnd(C,...)`, `rnd(A,...)` e `encode<S>`, servindo como oracle compartilhado.

**Open Questions:**
- [PENDENTE] A fonte não demonstra no nível PTX se todas as somas `acc + term` permanecem separadas de FMA no build de produção; os testes de igualdade são explicitamente sem FMA (`tests/correctness/test_hotspot3d_cpu_bitwise.py:L37-L45`).
- [PENDENTE] FP8 usa conversor CUDA e escala host; a saturação observada em produção só é conhecida após `output.saturated_count` (`hotspot3d_main.cu:L977-L985`).
- [PENDENTE] Não há instanciação C/A=F64 para S reduzido; a tabela de `STRATEGIES` restringe os formatos mistos atuais a C/A FP32, FP16 ou BF16 (`hotspot3d_main.cu:L107-L117`).

