# Etapa 3. Validação das estratégias de cálculo reduzido

**[VALIDADO · 07 e 08/12/2026]** Implementação e validação das estratégias da Etapa 3 antes do fatorial: as que
calculam em precisão reduzida, as mistas, as emuladas e as de Tensor Cores, sem as que só armazenam em precisão reduzida
(escopo do responsável, 07/12). Classe `automation_validation_only`: não confirma hipóteses nem entra na análise do
fatorial. As estratégias e as fontes estão em [docs/precision-implementation.md](../../docs/precision-implementation.md#estratégias-da-etapa-3).

## Execução

- **Passo:** [`_tools/etapa3-dev.sh`](../_tools/etapa3-dev.sh), disparado pela fila do ReproHPC na alocação `843694` do
  `tupi1` (RTX 4090), sem controles de clock (valida implementação e campo, não mede desempenho). Ele compila a revisão
  pedida na imagem fixada, roda o driver e a suíte de testes e fecha a evidência com `MANIFEST.sha256`.
- **Driver:** [`_tools/etapa3_dev_driver.py`](../_tools/etapa3_dev_driver.py), dentro da imagem. Cada estratégia roda
  em modo de validação nas cargas das figuras, com a amostra do campo no mesmo passo, e é comparada com o FP64 da mesma
  aplicação pelo `stencil_compare`:
  - Fletcher 248³ até t = 0,40 s (400 passos), plano xz pela fonte, o instante da figura da Etapa 2;
  - HotSpot3D 512×512×8 com 5.000 passos, camada z = 4.
- **Figuras e classificação:** [`_tools/etapa3_fields.R`](../_tools/etapa3_fields.R), localmente, como as Figuras 21 e
  22 da Etapa 2, depois de [`_tools/etapa3_merge_fields.py`](../_tools/etapa3_merge_fields.py) juntar as rodadas.
- **Revisões:** commits soltos sob `refs/etapa3/dev`, fora da `main`, levados ao PCAD por bundle sobre `40b7f87`. O
  código da `e3c` (`bac2135`) é o mesmo dos commits `b02d8af` a `2215f07` da `main`.
- **Brutos:** `raw-output/etapa3-dev/tupi1/`, fora do Git, com cópia no PCAD conferida pelo manifesto.

| Rodada | Revisão | Passo | O que rodou | Resultado |
|---|---|---|---|---|
| `e3a` | `4d90e55` | `843694.4` (21h31–22h09 UTC) | compilação, 88 estratégias nas figuras, testes novos e suíte completa | manifesto conferido; suíte completa só com o teste novo falhando, por duas expectativas erradas do próprio teste |
| `e3b` | `8581f6a` | `843694.5` (00h06–00h21 UTC de 08/12) | estratégias acrescentadas depois da `e3a` (`fp16ndk`, `tc16h`, `tcs16`, `tcsbf16`), fonte inserida em FP32 nos estados largos e decodificador do posit sem laço | manifesto conferido; testes novos 2 de 2 |
| `e3c` | `bac2135` | `843694.6` (02h52–03h40 UTC de 08/12) | aceleração do Posit16 e dos formatos de 16 bits (campos das 10 estratégias tocadas nas duas aplicações), comparação com e sem CUDA Graph nas 65 estratégias do fatorial e testes novos | manifesto conferido nas duas cópias (`11dee1dc…`); testes novos 2 de 2; campos iguais bit a bit aos da `e3a` e da `e3b`; grafo sem mudança de bits nas 77 combinações |

## Resultado

As figuras e as tabelas estão em [`results/etapa3-strategies/`](../results/etapa3-strategies/):
- campo e diferença para o FP64 nas duas aplicações;
- classificação por aplicação, em CSV;
- resumo das três rodadas juntas (a mais recente prevalece por estratégia);
- comparação com e sem CUDA Graph (`cuda_graph.csv`).

| Aplicação | Estratégias testadas | Consistentes | Degradadas | Saem do fatorial |
|---|---|---|---|---|
| HotSpot3D | 47 | 31 | 1 (I16Q12, E = 0,33) | 14, todas por estagnação |
| Fletcher | 46 | 33 | 2 (BF16 adimensional e o controle E8M7, E = 0,11) | 10: 7 divergentes, 2 que recusam a carga e o I16Q12 |

Todas as estratégias novas da Etapa 3 ficaram consistentes nas duas aplicações. O fatorial fica com 31 estratégias no
HotSpot3D e 34 no Fletcher (sem os controles do emulador, com o FP64 e as degradadas): 65 × 8 cargas × 15 réplicas =
7.800 execuções.

## Critério das figuras

Para cada estratégia, E é a raiz do erro quadrático médio no plano da figura dividida pela da evolução da referência
desde o passo 0. No Fletcher, o campo inicial é nulo, e E é o L2 relativo do plano.

| Classe | Condição |
|---|---|
| **Campo diferente** | E ≥ 0,5: o campo não reproduz a simulação (estagnação, ruído ou apagamento) |
| **Degradado** | 0,1 ≤ E < 0,5 |
| **Consistente** | E < 0,1 |
| **Divergente** | L2 relativo do estado completo ≥ 1, ou valores não finitos |
| **Falhou** | o executável recusou a carga |

As estratégias com o campo diferente, divergentes ou que falharam saem do fatorial, com o motivo verificado (não basta a imagem):

| Aplicação | Estratégias | Motivo |
|---|---|---|
| HotSpot3D | FP16 e BF16 uniformes, BF16 compensado, FP16 e BF16 com acumulação FP32, E6M9, TC BF16, TC E4M3, TC E5M2, as quatro aritméticas de 4 a 8 bits em software | estagnação: o incremento por passo (~0,014 K) fica abaixo de meio espaçamento do formato no estado, e a temperatura fica na faixa inicial (E de 0,78 a 1,01) |
| Fletcher | E4M3 e E5M2 em software, TC E4M3 e E5M2, E4M3 por bloco com produto FP16 ou E4M3, I16Q12 com SR | ruído ou apagamento, L2 de 1,6 a 8,9 (como as classes P e N da investigação de 09/11) |
| Fletcher | I16Q12 | campo diferente (E = 0,58): a frente sobrevive, deformada |
| Fletcher | E3M2 e E2M1 em software | recusam a carga: coeficientes do meio viram zero |

Os controles do emulador ficam fora do fatorial por repetirem estratégias nativas:
- E5M10 e E8M7 emulados são iguais bit a bit ao FP16 e ao BF16 nativos;
- o `exmyd` em E8M23 é igual ao FP32 centrado.

## Aceleração do Posit16 e dos formatos de 16 bits (`e3c`)

Nos formatos de 16 bits, o valor passou a ficar no float exato nos registradores, e o código de 16 bits só na memória
([docs/precision-implementation.md](../../docs/precision-implementation.md#estratégias-da-etapa-3)).

- **No host:** os caminhos novos dão os mesmos bits do caminho anterior em todos os 2³² floats, nos sete formatos e no
  posit.
- **Na GPU:** as amostras do campo das 10 estratégias tocadas (as aritméticas emuladas, os controles e o SR em toda
  operação) ficaram iguais bit a bit às da `e3a` e da `e3b`, nas duas aplicações.

Tempo de kernels em modo de validação (sem trava de clock):

| Estratégia | Fletcher 248³ | HotSpot3D 512×512×8 |
|---|---|---|
| E6M9 | 26,7 → 13,8 s (1,94×) | 0,596 → 0,256 s (2,33×) |
| Posit16 | 53,0 → 29,0 s (1,82×) | 1,182 → 0,633 s (1,87×) |
| E5M10 e E8M7 (controles) | 1,93× e 2,18× | 2,32× e 2,62× |
| E8M10 a E8M19 | inalterado (já tinham o valor em float) | inalterado |
| FP16 e BF16 com SR em toda operação | — | 1,03× e 1,04× |

## CUDA Graph (`e3c`)

- **Desenho:** três pares por estratégia e carga, com o grafo desligado e ligado em ordem sorteada dentro do par, em
  modo benchmark (aquecimento de 500 ms e região de pelo menos 2 s), sem trava de clock.
  - Todas as estratégias do fatorial na menor carga de cada aplicação.
  - Seis estratégias baratas numa carga maior.
- **Execuções:** 462, nenhuma falha. O estado final ficou igual bit a bit com e sem grafo nas 77 combinações.

| Carga | Estratégias | Razão do tempo de kernels por simulação (ligado / desligado) |
|---|---|---|
| HotSpot3D 512×512×8 | 31 | mediana 0,984, de 0,908 (`fp16c`) a 0,997 |
| HotSpot3D 1024×1024×32 | 6 | mediana 0,999, de 0,996 a 1,001 |
| Fletcher 120³ | 34 | mediana 0,999, de 0,992 a 1,000 |
| Fletcher 248³ | 6 | mediana 1,000, de 0,999 a 1,004 (`bf16`, +0,4% nos três pares) |

Leitura:

- **Onde o grafo ganha:** tira o custo fixo de lançamento, que pesa nas cargas pequenas. Ganha até 9% no HotSpot3D em
  512×512×8 e fica dentro de ±0,4% nas cargas maiores.
- **O que custa:** a montagem do grafo leva 38 ms no HotSpot3D e 8 ms no Fletcher, uma vez por processo. Ela fica
  fora da região medida, mas entra no tempo total de uma simulação: na 512×512×8, o tempo total com o grafo sai
  mediana 25% maior.
- **Consequência para o fatorial:** o tempo total sai com e sem a montagem (`time_total_excluding_graph_setup_s`).

## Comparação entre nós (08/12)

- **Objetivo:** ver se o `tupi4`, o `tupi5` e o `tupi6`, alocados por 24 h para o fatorial, podem rodar réplicas em
  paralelo.
- **Inventário (somente leitura):**
  - comum aos três: RTX 4090 de 24 GB, driver 590.44.01, PCIe 4.0 x16, i9-14900KF, 125 GB de RAM, Debian 12 e a
    imagem fixada;
  - o `tupi4` tem outra placa, com VBIOS `95.02.3C.C0.F0`, limite padrão de 450 W e clock máximo de 3.120 MHz;
  - o `tupi5` e o `tupi6` têm VBIOS `95.02.3C.40.FB`, 500 W e 3.150 MHz;
  - os núcleos Linux diferem: 6.12 no `tupi4`, 6.1 nos outros dois.
- **Teste:** fase `nodes` do passo de validação, num passo de cada alocação.
  - As mesmas 32 configurações (8 estratégias × 2 cargas por aplicação), 3 repetições, na mesma ordem sorteada em
    todos os nós.
  - Protocolo de tempo do fatorial: grafo ligado, aquecimento de 500 ms e região de pelo menos 2 s, sem trava de
    clock.
  - Execuções: `nodes-tupi4-844146-1`, `nodes-tupi5-844147-1` e `nodes-tupi6-844148-1`, 96 cada, sem falha, com
    manifestos conferidos.
  - Tabela em [`results/etapa3-strategies/node_comparison.csv`](../results/etapa3-strategies/node_comparison.csv).
- **Resultado:**
  - O estado final ficou igual bit a bit nas 32 configurações, em todas as execuções dos três nós.
  - O tempo de kernels por simulação, contra o `tupi6`:

    | Nó | Mediana | Faixa | Clock SM típico |
    |---|---|---|---|
    | `tupi5` | −2,3% | −3,9% a 0% | 2.790 MHz |
    | `tupi4` | +1,8% | 0% a +7,1% | 2.655 MHz |

  - Nas configurações limitadas pela memória (HotSpot3D 1024×1024×32 em FP32, FP64, FP16 centrado e palavra dupla),
    os três ficam iguais (±0,2%).
  - As maiores diferenças estão nas configurações que chegam ao limite de potência do `tupi4`, onde o clock cai para
    2.490 a 2.625 MHz.
- **Consequência para o fatorial (DEC-102):**
  - os três nós rodam réplicas inteiras em paralelo;
  - limite de potência comum de 450 W;
  - teto gráfico calibrado em cada nó;
  - o nó entra como sessão no modelo, e os resultados também saem por nó.

## Segunda arquitetura (09 a 11/12)

O fatorial do Fletcher do E3 rodou nas quatro GH200 do `hydra` (Grid'5000) com o mesmo driver e o protocolo de tempo do
E3, em 16 blocos completos. Depois, a fidelidade das 10 estratégias com estado final diferente rodou num `hydra`. A
comparação descritiva com as RTX 4090 está em [`etapa3-gh200`](../etapa3-gh200/README.md).

## Verificações

- **Host** ([`rounded_arith_check.cu`](../../tests/numerical/rounded_arith_check.cu)): aprovado, ver
  [docs/precision-implementation.md](../../docs/precision-implementation.md#estratégias-da-etapa-3).
- **Testes na GPU** ([`test_etapa3_strategies.py`](../../tests/correctness/test_etapa3_strategies.py), `e3a`):
  - controles exatos:
    - `fp32dc` = `exmyd` (E8M23) bit a bit;
    - `emue5m10` = `fp16c` e `emue8m7` = `bf16c` bit a bit no HotSpot3D;
    - E5M10 e E8M7 emulados com o mesmo erro do FP16 e do BF16 adimensionais no Fletcher;
  - palavra dupla a 1,6 × 10⁻¹² K do FP64;
  - SR reprodutível com a semente e diferente entre sementes;
  - CUDA Graph igual ao laço;
  - erro decrescente com os bits da aritmética: no Fletcher, L2 de 1,8 × 10⁻³ em E8M10, 2,5 × 10⁻⁴ em E8M13, 3,4 × 10⁻⁵ em E8M16 e 4,7 × 10⁻⁶ em E8M19.
- **Código de máquina:** compilado localmente para SM 8.9 contra a revisão anterior (`2a3f580`):
  - os 73 kernels existentes do HotSpot3D ficaram iguais nos dois binários;
  - os kernels das políticas escalares do Fletcher também;
  - os de Tensor Core, renomeados pelos parâmetros novos de template, têm o mesmo corpo.

## Observações

- O Posit16 nunca arredonda um valor não nulo a zero. À frente da onda, onde a referência é minúscula, o campo fica com
  o menor posit (2⁻²⁸): uma diferença de ~10⁻⁸, 10⁻⁶ da amplitude, que a razão por plano da DEC-046 amplifica.
- A razão por plano da DEC-046 vale 1 nos formatos que zeram valores minúsculos à frente da onda, em t = 0,40 s. É um
  artefato do critério nesse instante, sem efeito no L2.
