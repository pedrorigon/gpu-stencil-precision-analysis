# Plano de execução da pesquisa

**Ponto de retomada de 17/11/2026.** O roadmap R0–R8 foi aprovado em 17/11, com a padronização do
catálogo, a prioridade para Tupi e Grace e a manutenção de CUDA 12.9. Este documento reúne as
decisões e os critérios para avançar. Cada execução terá seu pré-registro, proveniência, resultados
e interpretação no [diário de bordo](../research-logbook/README.md).

## Escopo e autoridade

- **[OFICIAL]** A disciplina exige ambiente detalhado, desenho gerado por código, análise
  reproduzível em programação literária, discussão crítica e validação humana dos resultados.
  O relato da Etapa 3 deve incluir métricas, figuras, limitações e conclusões.
  [Enunciado e rubrica, seções 3 a 5](../references/oficiais/descricao-trabalho.pdf)
- **[ETAPA 1]** Estudar, em GPUs NVIDIA reais, o custo e a fidelidade de alternativas de precisão
  em estênceis 3D. Fletcher simula propagação de ondas TTI com diferenças finitas de oitava ordem
  e leapfrog em dois campos, `p` e `q`. HotSpot3D usa o modelo térmico do Rodinia, vizinhança de sete
  pontos e Euler explícito. FP64 é a referência computacional da discretização.
  [Proposta atualizada, slides 4 a 11](../references/oficiais/etapa-1-atualizada.pdf)
- **[AULA]** Separar controle e coleta da análise posterior, definir a unidade de replicação,
  cruzar os fatores pertinentes, aleatorizar dentro dos blocos e registrar as condições da
  observação. Os procedimentos usados no fatorial em andamento estão versionados.
  [Fundamentação](03-fundamentacao-metodologica.md) · [Plano de análise do fatorial v2](09-plano-de-analise.md)

O **primeiro artigo** é uma caracterização sistemática da precisão reduzida, mista e emulada.
As contribuições são uma decomposição das políticas numéricas por componente, a identificação
dos mecanismos de erro nos dois regimes físicos, a explicação dos custos em diferentes GPUs
e um acervo de resultados positivos e negativos. O modelo preditivo de custo e erro,
a seleção adaptativa de precisão e o estudo aprofundado da dinâmica do erro são trabalhos
posteriores da dissertação. A campanha completa do artigo prevê A100, RTX 4090, L40S e H200.
P100 e V100 saíram do escopo aprovado.

## Estado de retomada e decisões vigentes

| Referência | Estado e uso |
|---|---|
| `main` em `d285fc3` | Revisão da campanha DEC-047. Emprega o desenho histórico DEC-041/046. |
| `cc3ece1`, DEC-045 | **[VALIDADO]** Validação em tupi6 e grace2, com 1.280 linhas válidas por nó. Há uma tentativa adicional na grace2. Use as tabelas, amostras, hashes e diagnósticos para formular contrastes, com o escopo das duas cargas de validação. |
| `b4c0439`, job `837807`, DEC-046 | **[VALIDADO]** Conferência de seis tratamentos na tupi4. Há duas recusas de domínio esperadas e quatro execuções com estado comparável. Os critérios do comparador por plano e de 0,001 K permanecem como evidência histórica. As correções de sentinela e contagem antecedem `d285fc3`. |
| `d285fc3`, DEC-047 | **Em coleta.** Campanha completa de 15.360 execuções por nó, com 5.056 de acurácia. Há cadeias distintas na tupi6 e na grace2. Em 17/11 estavam em execução `838421` na tupi6 e `838444` na grace2. As poti ficaram fora, conforme DIFF-57. |
| `catalog-v1` → `e7aab48`, DEC-048/049 | **[VALIDADO]** Tag local fixa 64 IDs do HotSpot3D e 65 do Fletcher, com 128 ativos, e as 13 versões novas do Fletcher. SHA-256 de `experiments/strategies.json` na tag: `cd0963da8cdf03cb49302974a0c1e288c0cd17834f2504ad447f62c4f55d41d0`. |
| Implementação do plano em `40ce547` | Revisão histórica integrada à `main`. `d3d340e` registra DEC-049/050, `44175d7` contém R1, `5dc85ee` contém a migração R2 e `2149c84` prepara R4. Testes registrados naquela revisão incluem 334 de runner e análise, 26 verificações no comparador e 99% de cobertura nos módulos novos de refinamento. A aprovação experimental segue parcial. |
| `44175d7`, job `838455`, DEC-050 | **[PENDENTE]** A tentativa em tupi3 falhou em 17/11 ao serializar um `PosixPath` em `execution.json`. A cópia parcial foi conferida. A série temporal FP64 e o piloto espacial de quatro camadas aguardam correção e nova alocação. [Registro da tentativa](../research-logbook/experiments/EXP-20261117-01-refinamento-dec050.md) |
| `838393`, DEC-048 | **[PENDENTE]** Validação de versões Tensor Core na grace1. Em 17/11, Slurm retornou `PENDING (Resources)`. O job inclui as versões inteiras até a v4. A v5 tem evidência da tupi4 no job `838424`. |

As decisões DEC-041 a DEC-046 e o histórico dos controles estão no [registro de decisões](06-decisoes-e-pendencias.md).
Os objetos Git preservam as revisões de origem dos protocolos e do catálogo.

```bash
git show 40ce547:docs/06-decisoes-e-pendencias.md
git show 5dc85ee:docs/10-catalogo-de-estrategias.md
git show 2149c84:environment/README.md
git show e7aab48:experiments/strategies.json
```

Os desenhos da DEC-047 e os da caracterização têm identidades próprias. A DEC-038 continua
definindo o desenho histórico com todas as estratégias ativas. A DEC-049 orienta a seleção
para o artigo depois da reavaliação da DEC-050. A implantação dos novos kernels na campanha do
artigo depende de correção, equivalência e seleção registradas para essa campanha.

## Perguntas e hipóteses do artigo

As hipóteses de trabalho abaixo serão fixadas com suas cargas, contrastes e observáveis no
pré-registro de cada experimento. As medições exploratórias anteriores servem para motivá-las.

| Pergunta | Hipótese de trabalho e contraste |
|---|---|
| **Q1. Que erro domina em cada regime e quando SR ajuda?** | **H1.** No HotSpot3D, a estagnação sob RN está associada ao incremento abaixo de meia distância local entre representáveis do estado. Comparar a fração prevista com as atualizações observadas e medir o viés por semente. Falta de associação com a estagnação ou persistência de viés sob SR contrariam a hipótese. |
| Q1 | **H2.** No Fletcher, o RMS sob SR deve ficar perto de √2 vezes o RMS sob RN quando o erro dominante se propaga como ruído. Comparar RN × SR com a mesma colocação. Melhora sustentada com SR no incremento refuta a extensão da hipótese para a formulação C1. |
| **Q2. Que bits e componentes controlam o erro?** | **H3.** As contribuições de estado e coeficientes podem somar aproximadamente em quadratura. Variar as duas precisões em um fatorial cruzado e estimar a interação. Erro conjunto sistematicamente diferente ou interação relevante contrariam a aproximação. |
| Q2 | **H4.** Uma vez acomodada a faixa do expoente, a redução de um bit de mantissa aproximadamente dobra o erro na faixa de transição. Verificar a inclinação e marcar underflow, saturação, estagnação e pisos de erro. Desvio sistemático com a faixa coberta refuta a lei na carga estudada. |
| **Q3. Onde a mudança de bytes ou unidade reduz o custo?** | **H5.** O ganho do armazenamento reduzido depende do tráfego de DRAM e do custo da conversão. Cruzar carga residente no L2 e carga limitada por DRAM, medir bytes, conversões e vazão relativa ao teto. Ganhos sem associação com esses mecanismos exigem outra explicação. |
| Q3 | **H7.** Com a mesma reestruturação do kernel, a unidade matricial pode ganhar onde a versão escalar é limitada por computação. Comparar `tc32control` e `tc16` com a mesma organização e caracterizar sensibilidade por GPU. Uma razão de tempo sem melhora sob essas condições contraria a hipótese. |
| **Q4. Onde a emulação de alta precisão compete com FP64 nativo?** | **H6.** A previsão é vantagem para palavra dupla e expansão INT8 v5 em Ada e menor custo de FP64 nativo/DMMA onde a vazão nativa é maior (A100/H200). Comparar cada emulação dentro da mesma GPU, condicionada à adequação. Uma emulação adequada que vença o nativo nesse segundo grupo contraria a previsão. |

**[VALIDADO, escopo da DEC-045]** A estagnação térmica aparece em vários formatos com RN.
Na tupi6, o erro máximo da forma de incremento FP16 foi 6,92 K com RN e 0,0644 K com SR.
No Fletcher, `q32` teve L2 relativo perto de `4e-5` e razão por plano igual a 1.
A fusão temporal térmica perdeu tempo na carga pequena e `tc16` v1 levou cerca de 2,98 vezes
o tempo do FP32 na carga de ondas. A DEC-048 mediu versões com os mesmos bits e tempos
diferentes. Essas observações motivam o estudo de estagnação, ruído fora da frente de onda,
limite de formatos de até 8 bits, custo da reestruturação matricial e emulação FP64 por
aplicação. [Validação das estratégias](../research-logbook/experiments/EXP-20261112-01-validacao-estrategias.qmd)

## Catálogo, contrastes e prioridades

O tratamento científico é identificado por `(application, strategy_id)`. A implementação
selecionada registra `implementation_id`, `kernel_version`, unidade, algoritmo e arquitetura
mínima. Estado, coeficientes, cálculo, acumulação, RN/SR, escala, formulação, compensação e
emulação têm campos próprios. O desenho canônico inclui rótulo de apresentação e mantém
`precision` como identificador executável para leitura dos CSVs, manifests e estados antigos.
A migração em `5dc85ee` associa 129 IDs históricos e 13 versões a 121 identidades por aplicação,
120 ativas no desenho canônico. `--catalog-v2` ativa essa revisão e o gerador usa v1 por padrão.
Escolhas alternativas, como `fp16-tensor` com `tc16v8`, são fixadas no desenho e no catálogo
congelado da campanha.

RN designa arredondamento ao mais próximo e SR, arredondamento estocástico. FMA designa
a multiplicação e soma fundidas. A política de contração FMA precisa ser a mesma nos
controles que pretendem isolar uma diferença de formulação.

| Família | Tratamentos, controles e disposição |
|---|---|
| Referências | `fp64` e `fp32` em ambas as aplicações, no mesmo nó, carga e janela. No Fletcher, `fp64diff` controla a formulação. `tc32control` controla a reestruturação para Tensor Core. |
| Formato do estado | Preservar FP16/BF16 em armazenamento, as versões com cálculo baixo necessárias ao contraste e FP8 E4M3 como fronteira. No HotSpot3D, manter `fp16a32` para separar acumulação de gravação do estado. Formatos menores da escada numérica entram no braço de acurácia quando o contraste pede. |
| Colocação e arredondamento | Fletcher com BF16 nos coeficientes (`fp32mbf16`, `fp16smbf16`, `bf16smbf16`), `fp16nd` e `fp16ssr`. HotSpot3D com `fp32d`, `fp32dsr`, `fp16d`, `fp16dsr`, `bf16d`, `bf16dsr`, `fp16c` e `fp16res`. Comparar RN/SR no mesmo ponto de quantização. |
| Escala e ponto fixo | Usar `q32`, `q16` e escala por bloco do Fletcher como sondas de faixa dinâmica. No HotSpot3D, `q32d`, `q16d` e `q16dsr`, além da escada SR de `q12dsr` a `q4dsr` e comparações E/M no braço de acurácia. Investigar a anomalia `q8` × `q8sr` no Fletcher. |
| Emulação e unidade | Fletcher `dw32`, `tcbf16x9`, `tc16`, `bfp16tc16` e `tci8fp64`. HotSpot3D `tc16`, `tcbf16x9`, `tci8fp64` e investigação de `oz64`. Preservar INT8 via MMA, CRT e DP4A para ablação. Diferenciar armazenamento FP8, conversões do formato e MMA em FP8. |
| Equivalências observadas | `bf16`/ `bf16diff` no Fletcher, os três caminhos INT8 em ambos os apps e a fusão do incremento FP32 no HotSpot3D foram agrupados com as implementações recuperáveis. A fusão absoluta tem identidade própria, pois difere do FP32 absoluto. E5M2 em software e em Tensor Core exercitam mecanismos distintos. |
| Candidatas a sair da campanha principal | Variantes RN que repetem estagnação, formatos ultrabaixos fora da faixa útil, variantes dominadas e reproduções antigas. A exclusão científica exige a DEC-050 e justificativa por família. Arquivar dados, versões, falhas, checkpoints, controle comparável e diferença entre limite do método e defeito corrigível. |

### Triagem por identificador histórico

**[PROPOSTA]** A lista preserva a triagem da auditoria que motivou o roadmap. A decisão
final sobre a campanha exige R1 e R2. Os sete IDs de consolidação do Fletcher e os dez
do HotSpot3D continuam ligados às suas implementações. A evidência E5M2 do HotSpot3D
justificou a distinção de mecanismos na migração, conforme a tabela anterior.

| Aplicação | Disposição para a próxima revisão | IDs históricos |
|---|---|---|
| Fletcher | Manter | `fp64`, `fp32`, `fp64diff`, `tc32control`, `fp16s`, `bf16s`, `bf16`, `fp8e4m3s`, `fp32mbf16`, `fp16smbf16`, `bf16smbf16`, `fp16nd`, `fp16ssr`, `q32`, `q16`, `dw32`, `tcbf16x9`, `tci8fp64`, `tc16`, `bfp16tc16` |
| Fletcher | Aprimorar | `fp32diff`, `fp32nd`. Entre as mantidas, aprimorar `tc32control` e `tcbf16x9`. |
| Fletcher | Consolidar ou preservar como oráculo/ablação | `bf16diff`, `tci8crt`, `dp4afp64`, `emue4m3`, `emue5m2`, `emufp6`, `emufp4`. As versões da DEC-048 ficam como implementações. |
| Fletcher | Investigar | `q8`, `q8sr`. Diagnosticar as estrias de `i32q24` antes de interpretar o negativo. |
| Fletcher | Candidatas a sair da campanha | `bf16nd`, `bf16ssr`, `fp16ndsr`, `fp8e5m2s`. Formatos `fp8e4m3z`, `fp8e5m2z`, `fp7e3m3z`, `fp6e2m3z`, `fp6e3m2z`, `fp5e2m2z`, `fp5e3m1z`, `fp4e2m1z` e as oito variantes correspondentes com sufixo `sr`. Também `q16sr`, `q12sr`, `q6sr`, `q5sr`, `q4sr`, `i16q12`, `i16q12sr`, `i32q24`, `tcbf16`, `tce4m3`, `tce5m2`, `bfp8tc16`, `bfp8tce4m3`. |
| Fletcher | Histórico inativo | `bf16legacy` |
| HotSpot3D | Manter | `fp64`, `fp32`, `fp32d`, `fp32dsr`, `fp16s`, `bf16s`, `fp16a32`, `fp16d`, `fp16dsr`, `bf16d`, `bf16dsr`, `fp16res`, `fp16c`, `q32d`, `q16d`, `q16dsr`, `tc16`, `tcbf16x9`, `tci8fp64` |
| HotSpot3D | Manter na escada de acurácia | `q12dsr`, `q8dsr`, `q6dsr`, `q5dsr`, `q4dsr`, `fp8e4m3d`, `fp8e4m3dsr`, `fp8e5m2dsr`, `fp7e3m3dsr`, `fp6e2m3dsr`, `fp6e3m2dsr`, `fp5e2m2dsr`, `fp5e3m1dsr`, `fp4e2m1dsr`. `fp8e4m3dsr` também é sonda no braço de desempenho. |
| HotSpot3D | Investigar | `oz64`, e atribuir o erro de `tcbf16x9` à formulação ou à unidade. |
| HotSpot3D | Consolidar ou preservar como oráculo/ablação | `tci8crt`, `dp4afp64`, `emue4m3`, `emue5m2`, `emufp6`, `emufp4`, `fp32t2`, `fp32t4`, `fp32dt2`, `fp32dt4` |
| HotSpot3D | Candidatas a sair da campanha | `fp16`, `bf16`, `bf16a32`, `fp8e4m3s`, `fp8e5m2s`, `bf16c`, `fp8e5m2d`, `fp7e3m3d`, `fp6e2m3d`, `fp6e3m2d`, `fp5e2m2d`, `fp5e3m1d`, `fp4e2m1d`, `q8d`, `i16q12`, `i16q12sr`, `i32q24`, `tcbf16`, `tce4m3`, `tce5m2` |

Os resultados de paridade da DEC-048 valem para as cargas e versões verificadas. A campanha
principal do artigo deverá fixar uma implementação por estratégia, comum às GPUs onde ela
é suportada. Comparar v1 e a candidata canônica em E8. `fp32diff` e `fp32nd` precisam de
controle de contração FMA. `tc32control` e `tcbf16x9` precisam de comparação em estrutura
compatível com a versão de referência. O erro térmico baixo de `tcbf16x9` deve ser atribuído
por ablação da formulação e da unidade.

### Estratégias a implementar em R3

| ID | Experimento de implementação | Foco da validação |
|---|---|---|
| **A1** | Estender a varredura E/M na transição. No Fletcher, cobrir de 10 a 23 bits de mantissa e contrastes como E5M10, E6M9, E8M7, E8M10 e E8M15. No HotSpot3D, investigar a transição de 4 a 16 bits com SR. | Oráculo de conversão contra RN/SR, alcance, subnormais e saturação. Desempenho para caminhos de armazenamento implementados, com custo de empacotar 24 bits explícito. |
| **A2** | Escala por bloco ou plano no caminho CUDA escalar, com `block_scaled_field.hpp` como ponto de partida. | Isolar o efeito da escala do efeito de Tensor Core. Verificar blocos parciais, cantos, troca de escala, custo de redução e estado fora de faixa. |
| **B1** | Palavra dupla em FP32 no HotSpot3D, reaproveitando a aritmética do Fletcher e expondo a política de contração. | Separar representação, cálculo, entrada e coeficientes. Verificar o erro contra FP64, regressão das referências e custo na mesma GPU. |
| **C1** | Forma de incremento do leapfrog. Representar separadamente o incremento de meio passo, preservando a discretização de ondas pretendida. | Demonstrar, para `p` e `q`, equivalência em aritmética exata, inicialização dos níveis de tempo, escalas, fonte, halo e camada absorvente. Comparar contra o FP64 original ao longo do tempo, inclusive nas fronteiras, antes das comparações de precisão. |
| **C2** | Variar os bits dos coeficientes no Fletcher, da família E8M3 a E8M23, e testar FP16 com adimensionalização. | Cruzar precisão do modelo com a do estado, medir interação, atestar domínio representável dos coeficientes e erro de fase. |
| **C4** | Colocar SR separadamente no incremento, na acumulação ou na escrita onde há quantização, após C1 no Fletcher. | Condições e sementes controladas, alvo de quantização registrado, viés e variância por semente, custo do sorteio e contraste com RN. |

B2 (expansão INT8 v5 nas duas aplicações), B3 (TF32/FP16 com correção para classe FP32),
B4 (DMMA em FP64), B5 (soma compensada no operador), C3 (estado residual ou Kahan) e C5
(dithering determinístico) são extensões propostas, a priorizar pelo piloto e pelo mecanismo.
ZFP, posits/takums e seleção adaptativa ficam para a agenda posterior. Cada candidato entra
na coleta após validar a finalidade numérica, as condições de contorno e os formatos de
operandos e de armazenamento.

## Protocolo numérico e desempenho

### Adequação da DEC-050

1. Medir RMSE e L2 do candidato em relação à referência FP64 no mesmo instante, na mesma
   região e na mesma escala. No Fletcher, excluir halo e camada absorvente, avaliar `p` e
   `q` separadamente e exigir adequação dos dois campos. No HotSpot3D, usar o campo completo
   e reportar erro máximo em K como diagnóstico.
2. Estimar o erro de discretização com séries FP64 no tempo e no espaço, comparando pontos
   coincidentes e mantendo o problema físico. A estimativa temporal usa `dt`, `dt/2` e
   `dt/4`, com o mesmo tempo final. No Fletcher, corrigir a amplitude da fonte da convenção
   histórica por `4^k` no nível temporal `k`. No piloto térmico já preparado, refinar x e y
   por 3 e 9 com quatro camadas fixas e a mesma função inicial suave. Essa estimativa vale
   para o piloto horizontal.
3. Reportar ordem observada, RMSE de cada direção, suporte e alinhamento. Na implementação
   R1, as diferenças devem decrescer acima de 32 ε de FP64 vezes a amplitude RMS e ter
   cosseno de pelo menos 0,95. A correção total usa a norma da soma das correções vetoriais,
   incluindo o produto interno. Um cancelamento abaixo da resolução ou uma série sem
   convergência deixa a estimativa indeterminada.
4. Comparar κ, a razão entre o RMSE de precisão e o RMSE de discretização, com 0,1.
   Parear carga, região, instante, contrato numérico e SHA-256 de cada referência.
   Valores não finitos no candidato com referência finita reprovam. Com referência
   incompatível, campo ausente ou ausência de estimativa espacial, registrar a lacuna.
   O critério de 0,001 K da DEC-046 pertence à campanha anterior. O parâmetro `PRECISION`
   do Rodinia determina o passo do modelo.
5. No Fletcher, medir sismogramas, tempo de chegada, amplitude, dispersão e deriva da
   energia discreta quando os observáveis existirem. No HotSpot3D, acompanhar estagnação,
   balanço térmico, ponto quente e deriva do estado estacionário. Para SR, decompor média
   assinada, viés e variância entre sementes e examinar o espectro do erro.

**[PENDENTE]** Construir séries espaciais equivalentes para as cargas de referência. O
HotSpot3D histórico usa entradas sintéticas indexadas pela malha. Para refinar, as entradas
precisam representar a mesma temperatura e distribuição de potência no espaço físico.
O Fletcher precisa de tratamento comum da injeção pontual, da camada aleatória e das
condições de fronteira entre níveis. O erro de discretização dessas cargas segue aberto
após uma validação apenas temporal. Os estados finais completos da validação `cc3ece1`
estão ausentes do acervo conferido, embora os hashes e amostras estejam preservados.
As 904 avaliações de campo do Fletcher e as 452 térmicas ficaram indeterminadas na
reanálise inicial das 2.561 tentativas. [Registro do refinamento](../research-logbook/experiments/EXP-20261117-01-refinamento-dec050.md)

### Desenho, comparabilidade e análise

- **Fase 1, controle e coleta.** Identificar aplicação, carga, GPU, estratégia, implementação,
  réplica e semente. Gerar tratamentos e ordem por código. Aleatorizar em blocos por nó,
  registrar sessão e repetir processos independentes. As repetições internas ampliam a
  janela de medição e pertencem à mesma observação. Fixar CUDA Graphs em OFF no fatorial
  aprovado. Separar a coleta de estados, diagnósticos e Nsight das janelas de tempo.
- **Cargas.** Cruzar caso residente no L2 com caso maior que a capacidade de cache, com os
  mesmos tamanhos nas GPUs e memória limitada pela RTX 4090. Usar o chip sintético histórico
  para compatibilidade e entrada Rodinia quando aplicável ao novo contraste térmico.
  Conferir regime por bytes de DRAM e tamanho do conjunto ativo. Guardar parâmetros de
  fonte, meio, contorno e tempo físico, inclusive nos estudos de refinamento.
- **Controles.** Registrar binários, flags, versão CUDA, driver, UUID, clock SM/memória,
  potência, temperatura, afinidade, warmup e processos concorrentes. Fixar uma versão por
  estratégia no braço principal. Verificar hashes de saída determinística por nó e contrato.
  Validar sentinelas e registrar quedas, censura, `domain_unsupported` e
  `resource_unavailable`. Usar a regra de validade da sessão e o protocolo da revisão.
- **Desempenho e recursos.** Separar tempo total, mediana da região de kernels por simulação
  e transferências H2D/D2H. Derivar tempo e energia por ponto-passo, vazão, pico NVML, bytes
  alocados, tráfego de DRAM e banda atingida. Relatar ocupação, instruções por unidade,
  conversão e espera em perfis. Medir os tetos de banda, FP32/FP64, MMA e conversão na mesma
  GPU. Energia como evidência comparativa exige E9.
- **Fase 2, análise.** Verificar os manifests, consolidar sem regravar os brutos, selecionar
  a primeira tentativa válida conforme o plano e avaliar sensibilidade incluindo tentativas
  válidas adicionais. Conservar e investigar atípicos. Estimar contrastes dentro de cada GPU
  com IC por blocos, réplicas a partir da variância do piloto e multiplicidade conforme plano
  registrado. Reportar valores absolutos, razões contra FP32 e FP64, curvas de erro no tempo
  e Pareto tempo × erro por aplicação e GPU.
- **Escopo estatístico.** Mede-se uma instância de cada modelo na comparação principal.
  Tratar GPU e sessão como fatores e declarar a variação entre nós onde houver mais de uma
  unidade. Comparar a mesma configuração de kernel, código e flags, registrar SASS e
  contagens e separar a ablação de versões. Um contraste entre modelos é estudo de caso
  com mecanismo medido, com inferência limitada ao hardware e às condições amostradas.

Para resultados finais, exigir cobertura dos tratamentos ou falha final documentada,
estabilidade de controles, integridade de hashes, fidelidade avaliada e regeneração
programática das tabelas e figuras. Os critérios quantitativos da DEC-041 para a campanha
histórica estão no [plano de análise pré-registrado](09-plano-de-analise.md).

## Hardware, acesso e operação

| GPU | Acesso e dependência |
|---|---|
| **RTX 4090, sm_89** | **[VALIDADO]** Tupi/PCAD. Usar nó devidamente alocado e preservar a cadeia da tupi6. A primeira tentativa de refinamento foi em tupi3. |
| **L40S, sm_89** | **[VALIDADO]** Grace/PCAD, host aarch64 com imagem correspondente. Preservar a cadeia da grace2. A grace1 tem o job `838393` pendente. |
| **A100, sm_80** | **[PENDENTE]** Local e acesso a documentar. Perfil `a100-portability.json` e checagens locais em `2149c84`. O caminho de MMA FP8 exige arquitetura posterior. Confirmar na GPU o caminho de armazenamento FP8, os demais kernels, os contadores e os controles. |
| **H200, sm_90** | **[PENDENTE]** Acesso e alocação no Grid’5000, alvo `chicoree`. Perfil `h200-portability.json` e checagem OAR preparados em `2149c84`. Confirmar imagem, driver, alocação, controles, compilação, smoke e contadores. |

O PCAD é a plataforma de validação imediata. Usar a imagem da arquitetura, CUDA 12.9,
controles do nó, preflight e scratch. O frontend serve às consultas e à operação de
fila prevista na documentação. Build, testes e execução experimental ficam no nó
alocado. A cadeia existente usa QoS `short`, jobs de até 4 h e cópia final controlada
com SHA-256. Cada nova coleta tem uma alocação e um diretório próprios. A100 e H200
condicionam os resultados da campanha de quatro GPUs. O trabalho inicial em Tupi e
Grace é o caminho aprovado. [Ambiente e operação do PCAD](reprohpc-integration.md)

## Experimentos e critérios de passagem

| Experimento | Protocolo e evidência exigida |
|---|---|
| **E1** Reanálise histórica | Aplicar a DEC-050 onde estados, métricas e referências pareadas existirem. Registrar falta de cobertura por campo/carga e conservar as colunas legadas. |
| **E2** Discretização | Séries FP64 independentes no tempo e espaço com ordem observada e evidência por campo. Validar a extrapolação e justificar casos indeterminados. |
| **E3** Colocação no Fletcher | Fatorial de estado, modelo, operador e arredondamento. Braço de acurácia com 10 sementes independentes para SR, diagrama de fronteiras e controles para C1. |
| **E4** Colocação no HotSpot3D | Contrastes de incremento, acumulação, estado e compensação, com entrada Rodinia e carga limitada por DRAM. Controlar a faixa de temperatura e a estagnação. |
| **E5** Mecanismos do erro | Evolução de estagnação, viés, variância, espectros e erro em região quiescente. Usar os observáveis físicos e sementes registrados. |
| **E6** Contadores e tetos | Nsight por GPU e kernel com bytes, instruções, ocupação, esperas e limites medidos. Registrar permissão dos contadores e overhead em perfil separado. |
| **E7** Desempenho | Braço principal cruzado nas quatro GPUs, com as implementações fixadas, cargas comuns, controle de sessão e resultados finais válidos ou falhas declaradas. |
| **E8** Ablação | Comparar v1 e candidata nas mesmas cargas e GPUs, com hashes determinísticos e métricas por unidade, formato e versão. |
| **E9** Energia | Validar o contador NVML contra a integral da potência em regime estável, seguindo o M1. Fixar duração mínima confiável e documentar incerteza antes da análise de energia por ponto-passo. |

| Fase | Depende de | Trabalho e critério de fechamento | Estado em 17/11 |
|---|---|---|---|
| **R0** Base | Aprovação | Registrar DEC-049/050, confirmar tag, hash, 129 IDs e código anterior. | **[VALIDADO]** |
| **R1** Adequação | R0 | E1/E2, cobertura mínima de 95% do cálculo novo, evidência de convergência compatível por carga, critérios físicos e reanálise de `cc3ece1` com lacunas identificadas. | Métrica e reanálise local verificadas. Corrigir a serialização que interrompeu o job `838455` e completar séries de refinamento e diagnósticos físicos. |
| **R2** Catálogo | R0. Exclusões após R1. | Resolver IDs antigos e novos, congelar o catálogo no runner, preservar arquivos históricos e confirmar equivalências por implementação. Validar desenho e consumidores no smoke do PCAD. Fixar a seleção científica depois de R1. | Migração local verificada, quatro desenhos anteriores idênticos, smoke gerado com 240 linhas. Smoke em GPU e seleção **[PENDENTE]**. |
| **R3** Candidatos | R2 e critérios numéricos aplicáveis de R1. | Implementar A1/A2/B1/C1/C2/C4, corrigir controles e validar contra referência, contornos, igualdade determinística e formatos. Registrar resultados dos testes na Tupi/Grace. | **[PENDENTE]** |
| **R4** Portabilidade | R0. Preparação em paralelo. | Confirmar stack, alocação, build e smoke em cada GPU. Comparar checksums, caminhos de conversão, matriz de compatibilidade e medir microbenchmarks de teto. | Preflight A100/H200 preparado e testado localmente. Validação nas quatro GPUs **[PENDENTE]**. |
| **R5** Piloto | R1–R4 conforme o braço; validação de campo. | Estimar variâncias de sessão × célula e resíduo com blocos completos aninhados em sessões. Definir réplicas e sementes antes da coleta confirmatória. | **[PENDENTE]** Desenho e análise preparados. [Protocolo R5](../experiments/precision-replication-pilot/README.md) |
| **R6** Acurácia | R3 e R5. | Executar E3–E5, com células medidas ou falhas declaradas e diagnósticos que sustentem a avaliação de H1–H4. | **[PENDENTE]** |
| **R7** Desempenho | R4 e R5. | Executar E6–E9, consolidar controles, interferências, contadores, energia elegível e resultados para H5–H7. | **[PENDENTE]** |
| **R8** Artigo | R6 e R7. | Regenerar figuras, tabelas e relatório, confrontar hipóteses, discutir negativos e limitações e preparar dados para a futura dissertação. | **[PENDENTE]** |

## Retomada operacional

1. Consultar `squeue` e `sacct` para `838393` e conferir o estado separado das cadeias
   DEC-047. Verificar logs, código de saída, recibo de cópia e SHA-256 antes de usar uma coleta
   encerrada. Registrar a data e o resultado no diário.
2. Para R1, preservar o tar e o log da tentativa em tupi3. Corrigir a serialização de caminhos
   no metadado de execução e verificar que a coleta grava JSON válido antes de reagendar.
   Na nova coleta, conferir o tar e abrir `collection/refinement.json` numa cópia local.
   Registrar a convergência de cada campo e o escopo horizontal do piloto. O comando abaixo
   escreve em uma pasta de saída nova.

   ```bash
   python3 analysis/numerical_adequacy.py --runs <consolidacao-cc3ece1>/runs_all.csv \
     --refinement <copia-local>/collection/refinement.json --output-dir <saida-nova>
   ```

   O `runs_all.csv` da validação está em
   `results/processed/cc3ece1-validation-consolidation-20261112T221426Z/` no acervo local.
   SHA-256 `173c5f94a1ca7377130fef498ebb43460deb57023ff62b353ac9929736902407`.
   Pareamentos ausentes mantêm a marca de indeterminação.
3. Montar as famílias espaciais E2 com entradas e contornos comuns. Fixar workload, geometria,
   normalização, suporte de comparação, validade e critério de parada antes do job.
   Obter estados e metadados suficientes para a adequação. Atualizar DEC-050 e a decisão de
   seleção R2 só com as fontes verificadas.
4. Executar o smoke canônico na Tupi ou Grace, usando a revisão que contém `5dc85ee`. Para
   o desenho `--catalog-v2`, conferir os IDs, o hash e as versões efetivas, e validar
   mudanças de implementação isoladamente. As fases R3 e R5 avançam conforme os critérios
   da tabela. R4 pode preparar preflight e procedimentos quando houver acesso ao hardware.
5. Manter o progresso das cadeias em seus registros, e manter novos experimentos na
   revisão, alocação e acervo que lhes correspondem. A análise do artigo deve receber
   entradas versionadas e o diário deve ligar cada interpretação ao seu pré-registro,
   às saídas e à aprovação humana.

Em R8, o produto reutilizável terá uma linha por aplicação, carga, GPU, estratégia e
implementação, com bits por componente, arredondamento, escala, formulação, faixa
dinâmica, estimativas de discretização, observáveis de regime e respostas de erro,
tempo, energia elegível e contadores. A interpretação, as decisões e as limitações
ficam ligadas aos registros cronológicos. [Índice do diário de bordo](../research-logbook/README.md)
