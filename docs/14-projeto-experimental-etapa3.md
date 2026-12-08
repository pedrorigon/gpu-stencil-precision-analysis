# 14 — Projeto experimental da Etapa 3

**[APROVADO em 08/12/2026, DEC-102; registrado em `lab-notebook/precision-strategies-e3/preregistration.qmd`, que lista as diferenças desta proposta]** Desenho do fatorial da Etapa 3 a partir do escopo aprovado na
[DEC-101](06-decisoes-e-pendencias.md), das estratégias validadas no `tupi1`
([validação](../validations/etapa3-strategies/README.md)) e do método já registrado no X6
([pré-registro](../lab-notebook/precision-tradeoff/preregistration.qmd), [plano de análise](09-plano-de-analise.md)).
As escolhas em aberto estão na §10, cada uma com uma recomendação. Nada aqui foi executado como experimento científico.

## 0. Resumo

| Item | Proposta |
|---|---|
| Partes | **E3-T** (tempo): fatorial completo em blocos. **E3-A** (fidelidade): uma execução de validação por configuração, com as sementes do SR |
| Fatores | aplicação (estrato) · estratégia (31 no HotSpot3D, 34 no Fletcher) · carga (8 por aplicação) |
| Réplicas | 15 blocos completos, com a ordem sorteada dentro de cada bloco |
| Execuções | E3-T: 65 × 8 × 15 = **7.800**. E3-A: 560 (as 65 estratégias e os controles do emulador nas 8 cargas) mais 7 estratégias SR × 8 cargas × 14 sementes extras (784) |
| Bloqueio | nó (sessão) > bloco > execução. Blocos inteiros por nó, em 3 a 5 RTX 4090 em paralelo |
| Constantes | CUDA Graph ligado · orçamento de potência (DEC-081) · região medida ≥ 2 s · aquecimento de 500 ms · GPU exclusiva · imagem fixada · sem energia |
| Resposta primária | tempo de kernels por simulação (`kernel_time_per_sim_s`), na forma de razão contra o FP32 e contra o FP64 |
| Análise | modelo linear misto em log, contrastes com IC de 95%, SESOI de 5%, bootstrap por sessão, fronteira de Pareto e modelos de escala |
| Custo | ver §7: cerca de 53 h de GPU no E3-T e 6 h no E3-A, ou ~13,5 h de relógio com 4 nós |

## 1. Objetivos, perguntas e hipóteses

As perguntas seguem os cinco objetivos específicos da Etapa 1 ([docs/02](02-proposta-cientifica.md) §2). Elas são
estimativas, com intervalo, e não testes de “há diferença”, porque com 15 blocos quase toda diferença seria
significativa e só o tamanho do efeito interessa.

| ID | Pergunta | Objetivo | Estatística | Saída |
|---|---|---|---|---|
| Q1 | Quanto cada estratégia custa contra o FP32 e contra o FP64, por carga? | 1, 2 | razão `R = T(s)/T(ref)` com IC de 95%; classificação pela SESOI (§5) | tabela T1, mapa de razões |
| Q2 | Quanto cada estratégia degrada o resultado, e ela atende ao critério da aplicação? | 3 | métricas contra o FP64; aprovação pela DEC-046; SR com média e IC entre as 15 sementes | tabela T2, figuras de campo e de erro × carga |
| Q3 | O efeito depende da carga? | 4 | interação estratégia × carga; perfil de `R` nas 8 cargas | perfis de razão; modelo de escala |
| Q4 | Qual é o compromisso entre custo e fidelidade? | 5 | fronteira de Pareto por carga (razão × erro), com a linha de aprovação | figuras de Pareto |
| Q5 | Qual o efeito de cada dimensão da estratégia? | 1, 4 | pares que diferem numa só dimensão, gerados do catálogo (como `contrastes_uma_dimensao` do X6) | tabela de contrastes |

**Hipóteses confirmatórias** (poucas e com regra de decisão fixada antes; o resto é descritivo):

| ID | Enunciado | Regra | Onde |
|---|---|---|---|
| H1 | No HotSpot3D, o ganho das estratégias com estado de 16 bits contra o FP32 cresce quando o estado FP32 sai da L2 (72 MiB): a razão de razões entre uma carga na DRAM e a 512×512×8 fica abaixo de 1 | limite superior do IC de 95% < 1, em cada estratégia do conjunto pré-definido (`fp16c`, `fp16wsr`, `bf16wsr`, `i16q12`, `tc16`, `tc16h`) e em cada carga a partir de 1024²×8 | E3-T |
| H2 | No Fletcher, a mesma aritmética nos Tensor Cores custa menos que em CUDA Cores (`tc16` × `tcs16`, `tcbf16` × `tcsbf16`) | IC de 95% de `R` inteiro abaixo de 0,95 nas 8 cargas | E3-T |
| H3 | A palavra dupla FP32 (`dw32`) é mais rápida que o FP64 nativo da RTX 4090 em todas as cargas, nas duas aplicações | IC de 95% de `R(dw32/fp64)` inteiro abaixo de 0,95 | E3-T |
| H4 | No Fletcher, o erro da aritmética emulada corretamente arredondada cai à metade por bit de mantissa (E8M10 a E8M19) | inclinação de log₂(L2 relativo) por bit em −1 ± 0,2 (a faixa da H4 do X1, DEC-094), nas 7 cargas que a validação não usou | E3-A |

A H1 retoma a P9-H3 do X6 com oito cargas. A H2 isola a unidade, porque o par tem os mesmos operandos e a mesma
acumulação. A H3 tem incerteza real: nas cargas grandes do HotSpot3D, FP64 e palavra dupla movem os mesmos 24 bytes
por célula. A H4 tem a inclinação já vista em 248³ na validação, por isso confirma só nas outras cargas, como o X1
fez com as cargas retidas.

## 2. Unidade experimental, fatores e respostas

**Unidade:** uma execução, ou seja, um processo com uma estratégia numa carga. As repetições internas da região medida
são subamostras da mesma execução, e só a mediana delas entra na análise. Assim não há pseudorreplicação (aula 7).

**Hierarquia:** nó (uma alocação, a sessão) > bloco (réplica completa, atômica) > execução.

| Fator | Papel | Níveis |
|---|---|---|
| Aplicação | estrato: analisada em separado, sem comparar tempos entre aplicações | HotSpot3D, Fletcher |
| Estratégia | primário, aninhado na aplicação | 31 e 34 (anexo A) |
| Carga | primário | Fletcher: cubos N = 120, 184, 248, 312, 376, 440, 504 e 536, 500 passos. HotSpot3D: 512×512×8 e 1024×1024×{4, 8, 16, 32, 64, 128, 256}, 5.000 passos (DEC-101) |
| Bloco | bloqueio | 15 |
| Nó (sessão) | bloqueio | 3 a 5 RTX 4090 (`tupi1`, `tupi2`, `tupi4`, `tupi5`; o `tupi3` está fora pelo disco cheio) |
| Semente de SR | pareada por bloco | uma por bloco, a mesma em todas as estratégias SR do bloco |

As 16 cargas já estão nos catálogos (`workloads_cubic.csv` e `workloads_chip.csv`). Pelos bytes por célula medidos na
validação, todas as 65 estratégias cabem nas maiores cargas. O pior caso é o FP64 do Fletcher em 536³, com 22,2 GB
dos 24,8 GB livres.

**Respostas:**

- **Primária:** `kernel_time_per_sim_s`, a mediana do tempo de kernels por simulação nas repetições da região,
  medida com eventos CUDA (DEC-041).
- **Secundárias:**
  - `time_total_s` e seus componentes: alocação, H2D, D2H e montagem do grafo;
  - vazão (atualizações por segundo) e banda efetiva (bytes mínimos por atualização × vazão);
  - memória do dispositivo (`app_device_bytes`).
- **Registradas, sem análise de energia:** clock SM alcançado, temperatura inicial e eventos de limite de potência.
  Servem às regras de validade e entram como covariáveis.
- **Fidelidade (E3-A):** L2 relativo, erro máximo absoluto, critério por plano do Fletcher (DEC-046) e evolução do erro
  em 10 instantes.

## 3. Desenho

### E3-T: tempo

- **Tipo:** blocos completos aleatorizados (RCBD), com o fatorial completo estratégia × carga dentro de cada bloco.
  - Cada bloco tem as 520 configurações das duas aplicações, numa permutação sorteada por código (R, Mersenne-Twister,
    semente registrada), como no `design/generate.R` do X6.
  - O bloco é atômico: roda inteiro numa sessão (`design.blocks: atomic`, DEC-065).
  - Cada nó roda blocos inteiros, em número equilibrado: 5 nós com 3 blocos, 4 nós com 4, 4, 4 e 3, ou 3 nós com 5.
- **Por que blocos completos e não uma permutação única das 7.800:**
  - uma interrupção perde no máximo um bloco, e os demais continuam comparáveis;
  - o efeito de nó e de sessão sai dos contrastes;
  - o X6 mostrou que a interação sessão × célula é o maior componente depois do resíduo.
- **Por que não triagem nem fatorial fracionado:** todas as estratégias são de interesse, e as interações com a carga
  são a pergunta Q3. A triagem da aula 2 serve para descartar fatores, e aqui não há fator a descartar.
- **Acurácia fora das janelas de tempo** (docs/11, “separar a coleta de estados das janelas de tempo”):
  - o E3-T roda com `--no-save-final`;
  - a ligação com o E3-A é o `final_checksum`, que toda execução grava: o checksum de cada execução do E3-T tem de ser
    igual ao da mesma configuração e semente no E3-A.

### E3-A: fidelidade

- **Execuções:** uma por configuração, em modo de validação, com as 65 estratégias e os controles do emulador
  (`exmyd`, `emue5m10` e `emue8m7`) nas 8 cargas de cada aplicação.
- **Estratégias SR:** 15 sementes, as mesmas dos blocos do E3-T, porque o erro de SR é uma variável aleatória.
- **Referência FP64:** uma por carga, calculada uma vez, com o checksum conferido entre os nós.
- **Amostras:** do campo em 10 instantes (evolução do erro, docs/09 §2) e os planos das figuras nas cargas da
  Etapa 2.
- **Clock:** sem controle, por ser numérico (DEC-080). A execução fica num único RTX 4090, porque a MMA pode somar em
  outra ordem noutra arquitetura e mudar os bits.

### Por que 15 réplicas bastam (e sobram)

- **Variância do X6 no RTX 4090** (`tupi2`, modelo `sessao_interacao`): desvios-padrão em log de 0,10% (Fletcher) e
  0,16% (HotSpot3D) no resíduo, 0,04 a 0,06% na interação sessão × célula e 0,03 a 0,05% no bloco.
- **Meia-largura prevista do IC de 95%** da razão, pela `regra_sessoes` do X6:
  - 3 nós × 5 blocos: 0,13% a 0,14%;
  - 4 × 4: 0,11% a 0,13%;
  - 5 × 3: 0,11% a 0,13%.
- **Folga:** são 35 vezes menos que a SESOI de 5%. Com 15 blocos, o limite é o custo, não a precisão.
- **Ressalvas:**
  1. a variância entre nós de mesmo modelo ainda não foi medida (no `tupi1` a V23 viu o SM a 2.535 MHz sob a trava
     de 2.790 MHz);
  2. a região de 2 s pode ter mais ruído que a de 30 s do X6.

  As duas entram no modelo pelo efeito de sessão.

## 4. Protocolo de medição e controles

- **Execução:**
  1. contexto, modelo, alocação e H2D;
  2. aquecimento por tempo com o próprio kernel (500 ms, DEC-020);
  3. região medida: a simulação inteira, repetida a partir do mesmo estado inicial até somar pelo menos 2 s de kernel
     (`--min-region-s 2`), e a mediana por simulação é a resposta;
  4. D2H e liberação.

  Tempo pelos eventos CUDA na GPU, com o checksum do estado final.
- **CUDA Graph:** ligado em todas as execuções (D-E3-3). A comparação pareada da `e3c` (462 execuções, três pares
  intercalados por estratégia e carga, sem trava) mediu o efeito no tempo de kernels por simulação:

  | Carga | Efeito do grafo |
  |---|---|
  | HotSpot3D 512×512×8, todas as 31 estratégias | menor, mediana −1,6%, até −9,2% |
  | HotSpot3D 1024×1024×32 | −0,1% |
  | Fletcher 120³ | −0,1%, até −0,8% |
  | Fletcher 248³ | de −0,1% a +0,4% |

  O estado final ficou igual bit a bit nas 77 combinações
  ([resultado](../validations/etapa3-strategies/README.md#cuda-graph-e3c)). A montagem do grafo, de 38 ms no HotSpot3D e
  8 ms no Fletcher, fica fora da região e entra uma vez no tempo total. Por isso, `time_total_s` sai também sem ela
  (`time_total_excluding_graph_setup_s`).
- **Clock: orçamento de potência (DEC-081).**
  - Memória travada, teto gráfico calibrado no início de cada sessão nas cargas âncora e limite de potência padrão
    (450 W).
  - As estratégias que chegam ao limite rodam abaixo do teto. As razões comparam implementações sob a mesma potência,
    e o clock alcançado fica registrado.
  - A alternativa, trava fixa como na Etapa 2, está na D-E3-2.
- **Isolamento:**
  - GPU exclusiva, contaminação detectada pelos processos antes e depois;
  - 4 CPUs com afinidade fixa (perfil `pcad`);
  - temperatura, clock e eventos de limite lidos pelo NVML, com os mesmos amostradores do X6, só para validade.
- **Validade:** a regra única do executor (docs/09 §3, DEC-087), com até 3 tentativas. A análise usa a primeira
  tentativa válida. `censored`, `resource_unavailable` e `domain_unsupported` são resultados.
- **Atípicos:** marcados por |log T − mediana| > 3,5 MAD com desvio ≥ 1%, nunca excluídos. Uma análise de
  sensibilidade mostra o efeito da exclusão.
- **Forma de bloco:** a original em todas as estratégias (D-E3-5). O ajuste da DEC-083 cobre só as estratégias do X6.
- **Invariantes:**
  - checksum igual entre blocos e nós em cada configuração determinística, e igual ao do E3-A;
  - `kernel_region_s ≤ time_total_s` (DEC-086);
  - deriva com a ordem de execução estimada por nó.

## 5. Análise (Fase 2)

- **Modelo do tempo, por aplicação:** o do X6 (`sessao_interacao`), em logaritmo:
  `log T = célula (estratégia × carga) + sessão + sessão × célula + bloco(sessão) + ε`, com REML (`lme4`).
  - As razões são diferenças de médias de célula, com IC de 95% pelos graus de liberdade de Satterthwaite (`emmeans`).
  - O bootstrap por sessão (10.000 reamostragens, semente registrada) é a checagem de robustez.
  - A média geométrica das réplicas acompanha o resultado.
- **Regra de decisão (SESOI 5%, a do X6):**

  | Classe | Condição |
  |---|---|
  | Mais rápida | IC de 95% inteiro abaixo de 0,95 |
  | Mais lenta | IC de 95% inteiro acima de 1,05 |
  | Equivalente | IC de 90% dentro de [0,95, 1,05] (TOST) |
  | Inconclusiva | nenhuma das anteriores |

- **Interação com a carga (Q3, H1):**
  - contraste da razão entre cargas;
  - no HotSpot3D, regressão segmentada de log T em log(células), com a quebra no tamanho que esgota a L2;
  - no Fletcher, o expoente de escala de cada estratégia em log N³.
- **Modelos lineares** (rubrica MODEL):
  1. o modelo misto acima;
  2. o modelo de escala;
  3. um modelo de banda: o tempo por atualização contra os bytes por atualização nas estratégias limitadas pela
     memória, que dá a banda efetiva e mostra quem sai da reta, isto é, quem é limitado pelo cálculo.
- **Fidelidade:**
  - os valores determinísticos não têm IC, porque o estado é único;
  - no SR, média e IC de 95% entre as 15 sementes;
  - aprovação pela DEC-046 e curvas de erro × carga;
  - para a H4, a inclinação de log₂(erro) por bit, com IC, em cada carga.
- **Pareto:** dominância em (razão de tempo, erro) por carga, com o IC do tempo e a marca de aprovação.
- **Multiplicidade:** Holm dentro de cada família de hipóteses (tempo: H1 a H3; fidelidade: H4). Benjamini–Hochberg
  (q = 0,05) nos contrastes exploratórios de Q5.
- **Diagnósticos:**
  - resíduos contra ajustados e QQ por nó;
  - componentes de variância com IC;
  - taxa de inválidas por tratamento;
  - concordância entre o IC do modelo e o do bootstrap.
- **Visualização (rubrica ARTE):**
  - mapa de razões (estratégia × carga), com a classe;
  - perfis de razão por família ao longo das cargas;
  - Pareto por carga;
  - erro × carga;
  - painéis de campo como os da Etapa 2.
- **Programação literária:** caderno Quarto em R (`tidyverse`, `lme4`, `emmeans`). Todo número do relatório sai do
  caderno, a partir dos brutos com recibo.

## 6. Reprodutibilidade

- **Definições:** `experiments/<id>/experiment.json` do E3-T e do E3-A, com `design/generate.R` (níveis e semente lidos
  do JSON).
- **Registro:**
  - `analysis-plan.json` com os contrastes, as hipóteses e a SESOI;
  - pré-registro em `lab-notebook/<id>/preregistration.qmd`, cujo SHA-256 o ReproHPC grava em cada execução;
  - commit e tag de registro antes da primeira linha.
- **Ambiente:** imagem pelo digest, bundle do código, recibos e manifesto por sessão.
- **Dados:** brutos imutáveis, publicados no Git LFS ao fechar a execução.
- **Análise:** snapshot com SHA-256 e manifesto.

## 7. Custo e cronograma

Custo previsto pelos tempos de kernel das validações, com o custo fixo de cada execução (processo, modelo no host,
cópias, aquecimento) e a região mínima. O tempo de kernels escala com o domínio atualizado no Fletcher. No HotSpot3D,
escala com as células e com o piso da banda da DRAM fora da L2. Os números do Posit16 e do E6M9 já são os da versão
acelerada (`e3c`). Sem a aceleração, o E3-T custaria 59 h. O `reprohpc experiment plan --estimate` confirma antes do
registro.

| Parte | Por bloco | Total |
|---|---|---|
| E3-T Fletcher | 2,85 h | 42,7 h |
| E3-T HotSpot3D | 0,71 h | 10,7 h |
| E3-A (duas aplicações, um nó) | — | 5,8 h (Fletcher 3,2 h; HotSpot3D 2,6 h, dos quais 1,9 h são as sementes do SR) |

| Nós RTX 4090 em paralelo | E3-T em horas de relógio |
|---|---|
| 2 | 26,7 |
| 3 | 17,8 |
| 4 | 13,4 |
| 5 | 10,7 |

As três maiores cargas do Fletcher respondem por cerca de 74% do tempo do bloco. Se só houver dois nós, a D-E3-9
dá a alternativa.

**Cronograma (entrega em 13/12, meta 12/12):**

| Quando | O quê |
|---|---|
| 08/12 manhã | validação desta proposta; adaptações do §8; registro |
| 08/12 tarde e noite | bloco de ensaio (§8, item 7) e início da coleta nos nós disponíveis; E3-A em paralelo num nó |
| 09/12 | fim da coleta com 4 nós; análise sobre os blocos que já fecharam |
| 10 e 11/12 | análise final, relatório ACM e apresentação |
| 12/12 | revisão, `.tgz` e conferência da reprodução num clone limpo |

## 8. O que falta implementar antes da coleta

1. **CUDA Graph no adaptador.** `applications/integration/dispatch.py` hoje exige `cuda_graph = 0` (“The stencil protocol
   fixes CUDA Graphs off”). Ele precisa aceitar a constante ligada e passar `--cuda-graph` aos binários, com teste.
2. **Acurácia separada.** Hoje o adaptador mede acurácia no bloco 1 e em toda linha SR, e cada uma dessas linhas roda a
   própria referência FP64. Pelo modelo de custo, são ~8 h de GPU a mais no E3-T: 4,3 h no bloco 1 e 3,5 h nas linhas
   SR dos outros blocos. Somam-se a escrita e a comparação de estados de até 3 GB por linha.
   - No E3-T, uma opção para não medir acurácia.
   - O E3-A como operação `fields`, com uma referência por carga.
3. **Definições do E3-T e do E3-A:**
   - os níveis pelos ids do catálogo (`strategy-catalog.json`);
   - `--region-seconds=2`, `--block-policy=original`;
   - os controles do orçamento de potência e o `timeout_s` de 1.800 s (a execução mais longa prevista, TC INT8 CRT em
     536³, leva ~8 min).
4. **Plano de análise e pré-registro**, com as hipóteses e os contrastes desta proposta.
5. **Caderno de análise:** adaptar o consolidado do X6 (`analysis/factorial/`) às 65 estratégias e 16 cargas, e
   testá-lo com os dados do bloco de ensaio.
6. **Estimativa** de custo com `reprohpc experiment plan --estimate`.
7. **Bloco de ensaio:** as duas aplicações nas duas menores cargas, num nó, com critérios de seguir ou parar fixados
   antes:
   - todas as linhas válidas;
   - checksums iguais aos do E3-A;
   - duração dentro de ±25% da prevista.
8. **Alocações:** você combina com a administração. A conta é de 3 a 5 RTX 4090 por ~11 a 18 h cada, mais um nó por
   ~6 h para o E3-A.

## 9. Ameaças à validade

- **Variação entre placas do mesmo modelo:** fica no efeito de sessão. Os resultados também saem por nó, e a
  ordenação das estratégias é comparada entre nós pelo τ de Kendall.
- **Estratégias limitadas pela potência:** sob o orçamento, rodam abaixo do teto. A razão mede a implementação sob a
  mesma potência, não sob o mesmo clock.
- **Competitividade (G2):** as estratégias emuladas e as de expansão são implementações deste estudo, não kernels
  otimizados para cada formato. Os ganhos e as perdas valem para estas implementações, como no X6 (DEC-092).
- **Região de 2 s nas cargas pequenas e residentes na L2:** na Etapa 2 apareceram células bimodais no HotSpot3D
  512×512×8. A sensibilidade compara média, mediana e a análise sem atípicos.
- **Cobertura:**
  - um modelo de GPU (Ada, SM 8.9);
  - entrada sintética no HotSpot3D e o modelo TTI no Fletcher;
  - CUDA Graph fixo, sem o efeito dele como fator.

## 10. Decisões para validar

| ID | Decisão | Recomendação | Alternativa |
|---|---|---|---|
| D-E3-1 | Hipóteses confirmatórias | H1 a H4 da §1; o resto descritivo | outra seleção, ou só estimativas (Q1 a Q5) sem hipóteses |
| D-E3-2 | Regime de clock | orçamento de potência (DEC-081), o regime validado e registrado do X6 | trava fixa como na Etapa 2, no maior valor que todas as 65 estratégias sustentam sem limite de potência (mais baixo, por causa das emulações) |
| D-E3-3 | CUDA Graph | ligado nas duas aplicações: a `e3c` mediu até −9% no tempo de kernels nas cargas pequenas, ±0,4% nas demais e nenhum bit diferente | desligado, como no X6 (o tempo total de uma simulação curta fica sem os 38 ms de montagem) |
| D-E3-4 | Região mínima | 2 s (sem energia, a duração não muda o tempo por simulação, DEC-085) | 5 s, para reduzir o ruído das cargas pequenas, com +~3 h de GPU no E3-T |
| D-E3-5 | Forma de bloco | a original em todas as estratégias | ajuste das 65 estratégias antes (+~3 h de GPU num nó; no X6, só o FP64 do Fletcher ganhou, 9%) |
| D-E3-6 | Nós | blocos inteiros por nó, em 3 a 5 RTX 4090 em paralelo | um nó só (~59 h, fora do prazo) |
| D-E3-7 | Experimentos | um E3-T com as duas aplicações no mesmo bloco, mais o E3-A | um experimento por aplicação |
| D-E3-8 | Controles do emulador no E3-T | fora (só no E3-A) | incluir E5M10 e E8M7 emulados no E3-T, para medir o custo da emulação contra o nativo com os mesmos bits (+~4,6 h de GPU) |
| D-E3-9 | Plano B com 2 nós | 15 blocos nas 5 menores cargas do Fletcher e nas 8 do HotSpot3D, e 5 blocos nas três maiores do Fletcher: ~32 h de GPU, ~16 h com 2 nós | manter 15 em tudo: ~27 h de relógio com 2 nós, coleta até 10/12 |
| D-E3-10 | SESOI | 5% em tempo, como no X6 | 2% |

## Anexo A. Estratégias do fatorial

Saem as que só armazenam em precisão reduzida (DEC-101), as com o campo diferente, as divergentes, as que recusam a
carga e os controles do emulador ([validação](../validations/etapa3-strategies/README.md)).

**HotSpot3D (31)**

| Categoria | N | Estratégias |
|---|---|---|
| Referência | 1 | FP64 (`fp64`) |
| FP32 e formulações | 4 | FP32 (`fp32`), FP32 incremento (`fp32d`), FP32 incremento SR (`fp32dsr`), FP32 centrado (`fp32dc`) |
| Cálculo em 16 bits | 1 | FP16 centrado compensado (`fp16c`) |
| Precisão mista | 5 | dois FP16 (`fp16res`), FP16 com soma FP32 e SR (`fp16wsr`), BF16 com soma FP32 e SR (`bf16wsr`), tendência FP16 com estado FP32 (`fp16t32`), tendência BF16 com estado FP32 (`bf16t32`) |
| Aritmética inteira | 3 | I32Q24 (`i32q24`), I16Q12 SR (`i16q12sr`), I16Q12 (`i16q12`, degradada) |
| Aritmética emulada | 7 | E8M10, E8M13, E8M16, E8M19 (`emue8m*`), FP16 e BF16 com SR em toda operação (`emufp16sr`, `emubf16sr`), posit(16,1) (`emup16`) |
| Tensor Cores | 3 | TC FP16 (`tc16`), TC FP16 com acumulação FP16 (`tc16h`), TC TF32 (`tctf32`) |
| Emulação de precisão maior | 7 | TC BF16×9 (`tcbf16x9`), TC 3×TF32 (`tctf32x3`), FP64 de Ozaki (`oz64`), palavra dupla (`dw32`), FP64 por INT8 nos TC (`tci8fp64`), FP64 por CRT nos TC (`tci8crt`), FP64 por DP4A (`dp4afp64`) |

**Fletcher (34)**

| Categoria | N | Estratégias |
|---|---|---|
| Referência | 1 | FP64 (`fp64`) |
| FP32 e formulações | 4 | FP32 (`fp32`), FP32 em ladrilhos do TC (`tc32control`), FP32 em diferenças (`fp32diff`), FP32 adimensional (`fp32nd`) |
| Cálculo em 16 bits | 3 | BF16 em diferenças (`bf16`), FP16 adimensional (`fp16nd`), BF16 adimensional (`bf16nd`, degradada) |
| Precisão mista | 4 | FP16 com soma FP32 e SR (`fp16ndsr`), tendência FP16 e BF16 com estado FP32 (`fp16t32`, `bf16t32`), FP16 com integração compensada (`fp16ndk`) |
| Aritmética inteira | 1 | I32Q24 (`i32q24`) |
| Aritmética emulada | 6 | E6M9, E8M10, E8M13, E8M16, E8M19 (`emue*`), posit(16,1) (`emup16`) |
| Tensor Cores | 7 | TC FP16 (`tc16`), TC FP16 com acumulação FP16 (`tc16h`), a aritmética do TC FP16 em CUDA Cores (`tcs16`), TC BF16 (`tcbf16`), a aritmética do TC BF16 em CUDA Cores (`tcsbf16`), TC TF32 (`tctf32`), TC FP16 com escala por bloco (`bfp16tc16`) |
| Emulação de precisão maior | 8 | TC BF16×3, ×6 e ×9 (`tcbf16x*`), TC 3×TF32 (`tctf32x3`), palavra dupla (`dw32`), FP64 por INT8 nos TC (`tci8fp64`), por CRT (`tci8crt`) e por DP4A (`dp4afp64`) |

## Referências de método

- R. Jain, *The Art of Computer Systems Performance Analysis*, caps. 16–22 (projetos 2^k r, fatoriais completos).
- D. C. Montgomery, *Design and Analysis of Experiments*, cap. 4 (blocos completos aleatorizados).
- T. Kalibera e R. Jones, “Rigorous Benchmarking in Reasonable Time”, ISMM 2013 (réplicas em vários níveis e
  dimensionamento pelos componentes de variância).
- T. Hoefler e R. Belli, “Scientific Benchmarking of Parallel Computing Systems”, SC 2015 (IC, unidades
  independentes, relato).
- D. Lakens, “Equivalence Tests”, *Social Psychological and Personality Science* 8(4), 2017 (SESOI e TOST).
- D. Bates, M. Mächler, B. Bolker e S. Walker, “Fitting Linear Mixed-Effects Models Using lme4”, *J. Stat. Softw.*
  67(1), 2015.
- Y. Benjamini e Y. Hochberg, *J. R. Stat. Soc. B* 57(1), 1995.
- V. Garcia Pinto, L. L. Nesi e L. M. Schnorr, minicurso ERAD/RS 2020 (metodologia em duas fases).
