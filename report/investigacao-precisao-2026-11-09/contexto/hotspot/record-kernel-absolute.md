## `hotspot_opt1_kernel<T>` in `src/hotspot3d/hotspot3d_kernel.cuh` (L21-L65)

**Purpose:** Atualizar uma célula por thread pelo stencil 3D absoluto, preservando o percurso do `opt1.cu` e usando o mesmo tipo `T` para arrays, coeficientes e soma. O chamador seleciona este kernel apenas quando S=C=A é um formato nativo (`hotspot3d_main.cu:L439-L442`).

**Inputs & Assumptions:**
- `p`, `tIn`, `tOut` (`T*`): potência, estado de entrada e estado de saída; os três buffers têm `nx*ny*nz` elementos, estabelecido por três `cudaMalloc` no chamador (`hotspot3d_main.cu:L672-L681`).
- `sdc, ce, cw, cn, cs, ct, cb, cc` (`T`): coeficientes produzidos por `compute_params<T>` (`hotspot3d_model.hpp:L24-L62`) e passados em `run` (`hotspot3d_main.cu:L494-L496`).
- `nx,ny,nz`: `nz>=2`, dimensões positivas e volume `<2^31` para fp32/fp64, validados antes de alocar (`hotspot3d_main.cu:L235-L253`).
- Thread block pode exceder a malha; a guarda `i>=nx || j>=ny` estabelece que threads excedentes não acessam dados (`L26-L29`).
- `T` nativo é `double` para F64 ou `float` para F32 (`hotspot3d_precision.cuh:L13-L20`).

**Outputs & Effects:**
- Escreve exatamente uma célula por `(i,j)` em cada camada z, em `tOut`; nenhuma sincronização global ou memória compartilhada é usada (`L21-L65`).
- Não modifica `p` ou `tIn`; o chamador troca `tIn_d/tOut_d` após cada lançamento (`hotspot3d_main.cu:L715-L723`).

**Block-by-Block:**

```cuda
// L24-L36
T amb_temp = 80.0;
int i = blockDim.x * blockIdx.x + threadIdx.x;
int j = blockDim.y * blockIdx.y + threadIdx.y;
if (i >= nx || j >= ny) return;
int c = i + j * nx;
int xy = nx * ny;
int W = (i == 0) ? c : c - 1;
int E = (i == nx - 1) ? c : c + 1;
int N = (j == 0) ? c : c - nx;
int S = (j == ny - 1) ? c : c + nx;
```
- **What:** Calcula índices bidimensionais e clampa vizinhos horizontais às próprias células nas faces.
- **Why here:** A guarda precede qualquer derivação de índice; o clamp permite um stencil sem ramos adicionais no termo de atualização.
- **Assumes:** `nx*ny` cabe em `int` no caminho nativo, garantido pelo limite de volume do chamador (`hotspot3d_main.cu:L250-L252`).
- **Establishes:** Para toda thread sobrevivente, W/E/N/S são índices válidos no plano corrente e representam fluxo nulo nas faces.
- **Depended on by:** O primeiro cálculo e todos os cálculos z reutilizam os índices incrementados (`L41-L64`).

```cuda
// L38-L42
T temp1, temp2, temp3;
temp1 = temp2 = tIn[c];
temp3 = tIn[c + xy];
tOut[c] = cc * temp2 + cw * tIn[W] + ce * tIn[E] + cs * tIn[S] + cn * tIn[N] + cb * temp1 + ct * temp3 +
          sdc * p[c] + ct * amb_temp;
```
- **What:** Atualiza a primeira camada z: abaixo e centro usam a própria camada, acima usa `z+1`.
- **Why here:** `nz>=2` garante `c+xy` válido (`hotspot3d_main.cu:L241-L242`).
- **Assumes:** Os produtos/somas ocorrem em `T`; qualquer contração FMA depende do build CUDA, não de uma barreira explícita.
- **Establishes:** `tOut[c]` é o passo seguinte para `(x,y,z=0)` e inclui fonte e ambiente.
- **Depended on by:** O laço usa `temp1/2/3` como janela vertical (`L49-L59`).

```cuda
// L43-L59
c += xy; W += xy; E += xy; N += xy; S += xy;
for (int k = 1; k < nz - 1; ++k) {
    temp1 = temp2;
    temp2 = temp3;
    temp3 = tIn[c + xy];
    tOut[c] = cc * temp2 + cw * tIn[W] + ce * tIn[E] + cs * tIn[S] + cn * tIn[N] + cb * temp1 + ct * temp3 +
              sdc * p[c] + ct * amb_temp;
    c += xy; W += xy; E += xy; N += xy; S += xy;
}
```
- **What:** Percorre camadas internas, mantendo três temperaturas consecutivas e atualizando os índices de plano.
- **Why here:** Evita recarregar a camada inferior já lida e mantém a ordem de termos do original.
- **Assumes:** `k<nz-1` torna `c+xy` válido; os índices horizontais permanecem no mesmo `(x,y)` nos planos incrementados.
- **Establishes:** Cada camada interna recebe exatamente uma atualização e a janela passa a representar `(z-1,z,z+1)`.
- **Depended on by:** Após o laço, `temp1/2/3` representam as duas últimas camadas usadas no fechamento (`L61-L64`).

```cuda
// L61-L64
temp1 = temp2;
temp2 = temp3;
tOut[c] = cc * temp2 + cw * tIn[W] + ce * tIn[E] + cs * tIn[S] + cn * tIn[N] + cb * temp1 + ct * temp3 +
          sdc * p[c] + ct * amb_temp;
```
- **What:** Atualiza a camada `z=nz-1`; `temp3` é reutilizado como vizinho acima (autocópia de fronteira).
- **Why here:** Fecha o domínio sem acessar `z=nz`.
- **Assumes:** O estado `temp3` ainda corresponde à última camada; isso depende de `nz>=2` e da contagem do laço.
- **Establishes:** Uma saída por camada z, incluindo a face superior.
- **Depended on by:** O ponteiro `tOut` será trocado pelo chamador como próximo `tIn` (`hotspot3d_main.cu:L715-L723`).

**Cross-Function Dependencies:**
- `compute_params<T>` (`hotspot3d_model.hpp:L38-L63`, internal): fornece pesos, `dt` e `cc` na ordem usada pelo kernel.
- `run` (`hotspot3d_main.cu:L434-L500`, caller): garante buffers, tipo e dispatch; `UNIFORM` restringe este caminho a F32/F64 nativos.
- `cpu_reference<T>` (`src/hotspot3d/hotspot3d_cpu.cpp:L9-L34`, sibling): usa laços explícitos x/y/z e a mesma expressão; testes sem FMA comparam bytes (`tests/correctness/test_hotspot3d_cpu_bitwise.py:L24-L36`).
- Shared state: `tIn_d/tOut_d` são alocados e trocados no host; não há estado global no kernel (`hotspot3d_main.cu:L634-L636`, `L715-L723`).

**Open Questions:**
- [PENDENTE] A contração FMA exata e a ordem efetiva de arredondamento do build de produção não são estabelecidas pelo fonte; a suíte mede isso por limite de ULP em build FMA (`tests/correctness/test_hotspot3d_cpu_bitwise.py:L33-L36`).
- [PENDENTE] Não há mapeamento Tensor Core ou agrupamento de células neste percurso; qualquer equivalência após tensorização exigiria novo kernel (`rg` sem ocorrências WMMA em `src/hotspot3d`).

