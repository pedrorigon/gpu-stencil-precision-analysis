# 06 — Registro de decisões, riscos e pendências

> **Natureza:** documento vivo, voltado a distinguir o que foi **apresentado**, **proposto**, **validado** ou **não realizado**.  
> **Não é um relato de experimentos já executados.** Preencher decisões apenas com evidências e identificação de quem as aprovou.

**Atualização documental de 17/11/2026.** O roadmap aprovado e as decisões DEC-047 a DEC-050 têm seu ponto
de retomada consolidado no [plano de execução da pesquisa](11-plano-execucao-pesquisa.md). O
[diário de bordo](../research-logbook/README.md) liga os protocolos e os resultados às campanhas e suas revisões.

## Convenções de estado
- **APRESENTADO:** consta no PDF atualizado da Etapa 1.
- **PROPOSTO:** sugestão ainda não aprovada/executada.
- **PENDENTE:** exige decisão, verificação ou experimento.
- **VALIDADO:** acompanhado de teste, artefato, logs e aprovação humana.
- **SUBSTITUÍDO:** histórico preservado, decisão atual apontada.

## 1. Estado inicial factual (criação do pacote documental)
| Item | Estado | Evidência/observação |
|---|---|---|
| Repositório GitHub | **INFORMADO PELO USUÁRIO** | Nome `gpu-stencil-precision-analysis`; usuário informou ter criado/clonado, não houve inspeção local desta cópia |
| Contexto científico e rubrica | **DOCUMENTADO** | Enunciado e slides atualizados copiados em `references/oficiais/` |
| Materiais das aulas | **DOCUMENTADOS** | PDFs acessíveis das aulas 1–11 e 13; URLs das aulas 4, 6, 10, 12, 13 indexados em `docs/03` |
| Escolha por medição e aplicações | **APRESENTADO** | Etapa 1 slides 4–8 |
| Implementações das precisões | **NÃO VERIFICADO/REALIZADO NESTE PACOTE** | Os documentos não constituem código funcional |
| Reserva/acesso às GPUs | **NÃO VERIFICADO** | Não assumir disponibilidade, privilégios ou versões |
| FP32/FP64 validado | **NÃO REALIZADO NESTE PACOTE** | Exigir testes independentes |
| Resultados de tempo, erro ou memória | **INEXISTENTES NESTE PACOTE** | Não há benchmark medido |
| DoE executado | **NÃO REALIZADO** | Exemplo de código no plano é apenas ilustrativo |
| Documento literário executável | **NÃO REALIZADO** | A produzir durante desenvolvimento técnico |

## 1.1 Estado verificado em 31/10/2026 (sessão de implementação assistida por IA)
Numeração de marcos desta sessão: a da solicitação de 30/10 (ver DEC-013 para o mapeamento com `docs/04`).

| Item | Estado | Evidência |
|---|---|---|
| Ambiente local caracterizado | VERIFICADO | `environment/README.md` §1; inventário automático `environment/collect_env.sh` |
| PCAD | **USADO em 08/11: desenho inteiro no tupi5, job alocado pelo usuário (DEC-021).** PREPARADO em 07/11 (pedido do usuário): código num remoto Git no home (o GitHub é privado), dados do Rodinia e imagem OCI no home, conferidos (`verify_sources.sh`, SHA-256); nenhum nó alocado ainda (consulta de 07/11, 22:10: tupi1, 2, 3, 5 e 6 ocupadas, tupi4 fora do ar). Em 09/11, a automação do experimento fatorial passou a resolver o que depende do nó (tupi1, grace; DEC-033). Na noite de 09/11, a cópia do repositório passou a ser um clone do GitHub, feito na tupi5 com uma chave própria do PCAD, e o repositório bare do home foi removido; os dois smokes do experimento único passaram na tupi5, e a execução completa começou nela (DEC-039) | `environment/README.md` §2, §4.5 e §4.6 |
| HotSpot3D original (Rodinia 3.1 @ `366b283`) | INCORPORADO INTOCADO, COMPILADO E EXECUTADO NA RTX 3070 | `third_party/rodinia_3.1/`; CTest `third_party_pristine`, `test_rodinia_buffer_swap` |
| DEC-003 (buffers) | **CONFIRMADO E CORRIGIDO**, com teste de regressão | ver DEC-003 |
| HotSpot3D FP32/FP64 adaptado | IMPLEMENTADO E TESTADO (aprovação humana pendente) | `src/hotspot3d/`; suíte CTest (9 testes) aprovada nos dois toolchains, sistema (CUDA 12.6, GCC 11) e Nix (CUDA 12.9, GCC 14), com estados finais idênticos bit a bit entre eles |
| HotSpot3D: estratégias de 8 e 16 bits (armazenamento, cálculo e acumulação separados; FP8 só armazenamento, com escala) | IMPLEMENTADAS E TESTADAS (aprovação humana pendente) | DEC-004; 10 estratégias idênticas bit a bit à emulação em CPU (build sem FMA) |
| Fletcher (`fletcher-default` @ `93dd120`) | INCORPORADO INTOCADO + CÓPIA EDITÁVEL; políticas fp64, fp32, fp16s, bf16s e bf16 e modo instrumentado IMPLEMENTADOS E TESTADOS (aprovação humana pendente) | DEC-001, DEC-004, DEC-019; CTest `test_fletcher_fp32_pristine` (26/26), `test_fletcher_physics` (8/8), `test_fletcher_sanitizer` (24/24) |
| Suíte CTest (11 suítes) | APROVADA em 31/10 nos três ambientes: sistema (CUDA 12.6), Nix (CUDA 12.9) e imagem OCI do flake executada com Apptainer | `tests/`; DEC-018 |
| Memória e movimentação de dados | IMPLEMENTADO (aprovação humana pendente): memória do host, tráfego mínimo e banda efetiva, redução de memória, cópias periódicas do Fletcher; profiling de DRAM implementado, sem execução (contadores restritos) | DEC-027; 13 suítes CTest em 07/11 |
| Runner, desenho em R, coleta | IMPLEMENTADOS E EXECUTADOS em 08/11 (runner v3: HotSpot3D e Fletcher, todas as estratégias, acurácia pelo descritor do estado, árvore limpa exigida, identidade do ambiente); testados em campanhas de fumaça em rascunho (descartadas) | `experiments/`; DEC-009, DEC-012, DEC-020, DEC-021, DEC-026 |
| Limites de erro e análise de compromisso | IMPLEMENTADOS (aprovação humana pendente); testados com dados de fumaça (descartados) | `experiments/runner/error_limits.py`, `analysis/precision_tradeoff.Rmd`; DEC-024, DEC-025 |
| Desenho principal (600 execuções por GPU) | APROVADO pelo usuário em 08/11/2026 | `experiments/design/precision_study.R`; DEC-009 |
| Piloto HotSpot3D (12 execuções) | **EXECUTADO** em 31/10: 12/12 ok, 0 contaminadas, integridade 9/9 | `data/raw/hotspot3d_pilot_pedrorigon_20261031T045459Z/` (descartado, DEC-022); DEC-009 |
| Piloto v2 (protocolo DEC-020/DEC-021, workloads longos) | **EXECUTADO** em 31/10: 12/12 ok, 0 contaminadas; speedup na região de kernels 2,17 e 2,18 | `data/raw/hotspot3d_pilot_v2_pedrorigon_20261031T054705Z/` (descartado, DEC-022); DEC-020 |
| Evolução temporal do erro | EXECUTADA: workloads de 100 passos (a cada 1 e 10 passos) e longos (20.000 a cada 500; 2.000 a cada 100) | `data/raw/accuracy_*` (descartado, DEC-022) |
| Análise R Markdown | **EXECUTADA** para os dois pilotos; figuras no padrão de artigo (PDF com fontes embutidas e PNG, sem título, nomes descritivos) | `analysis/theme_article.R`; saídas descartadas com os dados (DEC-022) |
| Diagnóstico de interferência e regime de clock | EXECUTADO (3 campanhas); protocolo da DEC-020 validado (razão início/regime 0,993–1,000 com aquecimento) | DEC-012, DEC-020; `data/raw/interference_*` (descartado, DEC-022) |
| Resultados preliminares em ambiente padronizado | **COLETADOS em 08/11 na RTX 4090 (600/600; aguardando validação do usuário; ver DEC-021)**. Antes: os dados locais de 31/10 eram exploratórios e foram descartados; refazer com código versionado, ambiente Nix e controles aplicados (ou no PCAD) | DEC-022 |
| Ambiente Nix (`flake.nix`, `flake.lock`) e imagem OCI (`nix build .#container`) | IMPLEMENTADOS E TESTADOS localmente (build e 11/11 suítes no shell e na imagem, via Apptainer); não testados no PCAD nem em aarch64 | DEC-018 |
| Controles de hardware (`environment/hpc_controls.sh`) | IMPLEMENTADO, com backend `pcad` (mecanismos do PCAD sem root); `status`, `clocks` e simulação testados; `apply`/`restore` reais não executados (root local; PCAD não acessado) | DEC-021 |
| Sessão isolada local (`environment/isolated_session.sh`) e sonda de clock (`clock_probe.py`) | IMPLEMENTADAS em 07/11 (pedido do usuário); 1ª sessão com root executada em 08/11 (isolamento e restauração completos; dois problemas encontrados e corrigidos); 2ª tentativa em 08/11 sem dados (duas sessões simultâneas; trava de sessão e parada só do gerenciador de vídeo); 3ª sessão em 08/11 completa (piloto, replicação 1: 30/30 linhas) | DEC-021; DIFF-22 a DIFF-25 |
| Estratégias estendidas e malhas cúbicas (DEC-028) | IMPLEMENTADAS E TESTADAS em 08/11 (aprovação humana pendente); campanhas em andamento | `docs/07-catalogo-estrategias-metricas.md`; suítes no tupi5 |
| Propagação, vídeos e histogramas (DEC-029) | IMPLEMENTADOS em 08/11 (aprovação humana pendente) | `run_propagation.py`, `render_propagation.py`, `propagation_figures.R`, `performance_histograms.R` |
| Validação das estratégias (DEC-045) | IMPLEMENTADA, COLETADA (grace2 e tupi6, 1.280 de 1.280 em cada) e ANALISADA em 12/11; achados investigados e decididos em 13/11 (DEC-046) | `experiments/design/precision_factorial_validation.csv`, `analysis/strategy_validation.py`, `analysis/strategy_validation_figures.R` |
| Aceitação e validade depois da validação (DEC-046) | IMPLEMENTADA em 13/11 (pedido do usuário), com testes locais e compilação para sm_89, e versionada no mesmo dia; CONFERIDA NA GPU em 13/11 (job 837807, tupi4, conjunto `acceptance`): seis de seis linhas como esperado; os dois desvios (sentinela e `STATUS.txt`) corrigidos em 16/11, a conferir na próxima coleta [PENDENTE] | `src/common/stencil_compare.cpp`, `experiments/runner/rowstate.py`, `src/fletcher/include/model_setup.hpp`, `experiments/design/precision_factorial_acceptance.csv` |
| Campanha completa (DEC-047) | CADEIAS EM ANDAMENTO desde 16/11 (decisão do usuário): commit d285fc3, tupi6 (RTX 4090) desde 12:04 e grace2 (L40S) desde 15:05; poti fora (DIFF-57); coleta [PENDENTE] | `experiments/design/precision_factorial.csv`; no PCAD, `~/stencil-plans-full/` e `~/stencil-factorial-full/d285fc3/<nó>/` |
| Kernels de Tensor Core novos (DEC-048): `tc16v2` a `tc16v10`, `tci8fp64v2` a `tci8fp64v5` | IMPLEMENTADOS de 16 a 17/11 (decisões do usuário) no branch local `perf/tensor-v2` (a9fd437 a e7aab48, sem push), fora do catálogo e da campanha; mesmos bits das versões 1 em todas as conferências (RTX 3070 local e RTX 4090 no PCAD: testes, igualdade na c248 e perfis); `tc16v8` empata com o `fp32` (jobs 838375 e 838392) e `tci8fp64v5` leva 0,96 do tempo do `fp64` em 500 passos (job 838424, tupi4); L40S pendente (838393) | `src/fletcher/kernels/kernel_propagate_tensor_v2.hpp`, `src/common/integer_rounding.hpp`, `tests/correctness/test_precision_v2*.py`, `tests/numerical/integer_rounding_check.cpp`; no Ubuntu, `~/stencil-validacao/tensor-v2/` |
| Pré-relatório da Etapa 2 (pedido do usuário em 08/11) | ENVIADO em 08/11 às 23:31 (Etapa 2). Quinta versão gerada em 09/11, com resultados aguardando a validação do autor | `report/etapa2/pre_relatorio.tex`, `analysis/etapa2_analise.ipynb`, `analysis/etapa2_lib.R`, `analysis/pointwise_error_quantiles.py`, `report/etapa2/build.sh`; pacote até 16 MB em `dist/`, regenerado com os dados que chegarem e verificado por reexecução isolada (macros idênticas). A revisão acrescentou: medidas absolutas antes das derivadas; análise de gargalo (banda efetiva contra o pico da DRAM no clock de memória observado, speedup contra redução de bytes, sensibilidade ao clock entre as travas de 2760 e 2535 MHz); escalabilidade, transferências e capacidade em função da malha; custo fixo do contexto no pico NVML (regressão); distribuições (boxplots, densidades, IC em função de k); ULP só entre formatos nativos; quantis exatos do erro por ponto; tabelas de desenho, controles, proveniência e ferramentas lidas dos registros. A evolução temporal do erro do HotSpot3D foi medida com `accuracy_evolution.py` em 36 s de pausa registrada dos histogramas. `sync_data.sh` passou a ler nó, usuário e caminhos de `report/etapa2/sync.local.env` (fora do Git e do pacote). **Terceira versão (08/11, pedido do usuário, validado):** só execuções do tupi5 (RTX 3070 fora por ora); experimentos consolidados num único conjunto derivado, `data/tupi5/` (`analysis/consolidate_tupi5.R`: execuções selecionadas, tentativas, desenho com o estado de cada linha, tabelas de acurácia, ambiente, proveniência e manifesto; `data/raw/` intacto); texto reescrito como artigo (hipóteses H1 a H4, decisões explicadas no ponto em que ocorreram, sem jargão interno nem tabela de critérios), três diagramas TikZ (projeto experimental, fases de uma execução, fluxo dos dados) e dez figuras, sempre com medidas absolutas antes das razões; análise de sensibilidade dos atípicos; `propagation_figures.R` ganhou `--strategies` para a figura com seis estratégias. Constatado: no HotSpot3D cúbico a extrapolação de Richardson não define limite (diferenças no nível do arredondamento do FP64, ordem negativa). **Quarta versão (08/11, pedido do usuário):** explicações só com domínios em que todas as estratégias foram executadas (e, na acurácia, medidas); boxplots no erro entre domínios, no erro por ponto e na repetibilidade das 80 estratégias; discussão das imagens da propagação; sem o quadro de situação, sem a data e sem a seção de declaração de IA: o uso do Claude Opus 5.5 é descrito na metodologia, nas palavras do autor; scripts de operação do nó incluídos em versão parametrizada (`experiments/runner/pcad_operacao/`). **Quinta versão (09/11, depois do envio de 08/11 às 23:31, sem prazo):** aplicados os 33 pontos da revisão do autor. Tabelas de desenhos, de métricas de acurácia, de controles e o catálogo viraram diagramas ou figuras (projeto experimental, protocolo de acurácia, controles com a evidência de cada um e matriz formato × tipo de atualização com os identificadores). Figuras em escala 1:1 com rótulos maiores, malhas escritas por extenso nos gráficos (o glifo ³ da fonte não aparece em alguns leitores de PDF) e grupos de cores alinhados às faixas de bits. Com poucas réplicas, o traço das figuras é a amplitude das execuções, e não o IC de t com 1 ou 2 graus de liberdade. **Correções de leitura feitas com os dados:** a tolerância de 0,001 K do HotSpot3D é atendida nos 15 domínios cúbicos medidos por FP64 + Emu (Ozaki), Q32 + Inc, FP32 + Inc e FP32 + Inc + SR, em 13 deles pelo FP32 uniforme e em nenhum abaixo de 32 bits (a frase anterior, de que nenhuma estratégia atendia, só valia para as cargas de referência); o FP16 + Inc + SR só fica abaixo do FP32 na carga longa de 512×512×8, não nos domínios cúbicos (causa não isolada); o BF16 uniforme não está na fronteira do Fletcher. **Guarda nova:** o caderno confere as afirmações qualitativas do texto (`results/etapa2/tables/text_claims.csv`), e `report/etapa2/build.sh` avisa quando alguma deixa de valer. **Pendente:** evolução temporal do erro do HotSpot3D com as 26 estratégias que faltam (41 no total) e imagens do campo do HotSpot3D, cobertas pela etapa de acurácia do novo experimento (DEC-031), ainda não executado. |

## 2. Decisões apresentadas na Etapa 1 (não confundidas com validação)
| ID | Item apresentado | Status |
|---|---|---|
| E1-01 | Aplicações Fletcher e HotSpot3D | APRESENTADO |
| E1-02 | Medição em GPUs L40S, RTX 4090, H200* | APRESENTADO; H200 condicionada |
| E1-03 | Referência FP64 nativa/emulada | APRESENTADO; implementação pendente |
| E1-04 | FP32, BF16, FP16, FP8 e FP4** | APRESENTADO; FP4 condicional |
| E1-05 | Tempo total, kernels, cópia, throughput, speedup | APRESENTADO; janelas pendentes |
| E1-06 | Memória pico, redução, GPU utilization por NVML | APRESENTADO; instrumentação pendente |
| E1-07 | L2 relativo, distância ULP, erro máximo e evolução temporal | APRESENTADO; protocolo pendente |
| E1-08 | 20 execuções independentes, IQR e IC95% Student | APRESENTADO; independência real a verificar |
| E1-09 | Nix, controle CPU/GPU, warm-up e metadados | APRESENTADO; viabilidade a verificar |

`*` conforme disponibilidade Grid'5000. `**` se houver suporte adequado.

## 3. Pendências técnicas numeradas

### DEC-001 — Versões-fonte e variantes de ambas as aplicações
**Status:** PENDENTE.  
**Problema:** referências são URLs de repositório, não commits imutáveis.  
**Alternativas:** submódulos fixados, vendorização com licença, scripts de checkout com SHA.  
**Critério:** implementação original identificável, compilação reproduzível, código licenciado apropriadamente.  
**Evidência esperada:** commits SHAs, hash de fonte, build logs, testes.  
**Atualização 31/10/2026 — HotSpot3D: IMPLEMENTADO (aprovação humana pendente).** A pedido do usuário, o código
fica dentro do repositório: cópia **intocada** de um subconjunto de HPC-FAIR/rodinia_3.1 @
`366b283456506ef2fe2c2b7dc5e83e941ffc5524` em `third_party/rodinia_3.1/` (licença UVA mantida), manifesto
SHA-256 e `third_party/verify_sources.sh` (detecta qualquer alteração; baixa sob demanda e verifica os dados
512x*, ~93 MB, não versionados). Código derivado e editável em `src/hotspot3d/`. A variante usada é a única
CUDA do Rodinia para este benchmark: `cuda/hotspot3D/opt1.cu` (incluída por `3D.cu`).
**Fletcher: PENDENTE** — o usuário indicará um repositório mais atual e enxuto; o da Etapa 1
(`pedrorigon/fletcher_petrobras` @ `273b586`, GPL-3.0, ~30 variantes) não será usado sem confirmação.
**Atualização 31/10/2026 — Fletcher: FONTE DEFINIDA PELO USUÁRIO, INCORPORADA.** Diretório `fletcher-default/` do
repositório privado `pedrorigon/fletcher-mixed-precision` @ `93dd120bc917f1d674f651f8cc9de06ffc109a23`
(versão de kernel único com política de precisão), extraído com `git archive` para
`third_party/fletcher-mixed-precision/` (38 arquivos, manifesto SHA-256 conferido com os blobs do commit) e
copiado sem alterações para `src/fletcher/` (cópia editável). Detalhes da auditoria: DEC-019.

### DEC-002 — Referência FP64 nativa versus emulada
**Status:** PENDENTE.  
**Problema:** as variantes de código citadas na análise preliminar usam `float` em partes centrais. “FP64” não fica pronto apenas selecionando GPU.  
**Alternativas:** reimplementação consistente com `double` (preferencialmente nativa); emulação por software identificada como categoria distinta.  
**Critério:** fidelidade à mesma discretização e condições; testes de CPU/checkpoints, resultados finitos, análise de erro.  
**Risco:** FP64 emulada pode distorcer comparação temporal e não deve ser agrupada silenciosamente com FP64 nativa.  
**Atualização 31/10/2026 — HotSpot3D: IMPLEMENTADO E TESTADO (aprovação humana pendente).** FP64 **nativo**
(`double` na GPU; `fp64_kind = native` no registro), obtido parametrizando por tipo o kernel e as fórmulas do
original sem alterar equações, passo de tempo, contornos ou ordem das operações. Evidências: igualdade bit a
bit com a referência CPU em build sem FMA; solução exata (aritmética racional) de casos uniformes; identidade de
balanço global com resíduo ~1e-16; compute-sanitizer sem erros (`tests/correctness/`).

### DEC-003 — Corretude do buffer final no HotSpot3D
**Status:** HIPÓTESE TÉCNICA A TESTAR.  
**Origem:** inspeção anterior do `cuda/hotspot3D/opt1.cu` da versão pública apontou troca `tIn_d ↔ tOut_d` a cada timestep seguida de cópia do ponteiro `tOut_d`. Isso **pode** copiar o estado anterior.  
**Teste:** casos de 1 e 2 timesteps, saída GPU × CPU e inspeção de qual buffer contém o último estado; checar outras implementações/correções antes de alterar.  
**Evidência:** commit/trecho, saída, diagnóstico e teste de regressão.  
**Não afirmar bug confirmado sem executar/validar.**  
**Atualização 31/10/2026 — CONFIRMADO POR EXECUÇÃO E CORRIGIDO NA VERSÃO ADAPTADA (original intocado).**
- Mecanismo (`opt1.cu:85-96`): após cada lançamento os ponteiros são trocados; o último estado fica em `tIn_d`,
  mas o original copia `tOut_d`, que contém o estado do passo anterior.
- Evidência bit a bit (`tests/regression/rodinia_harness.cu` inclui `3D.cu`/`opt1.cu` sem modificação e grava
  os arrays): para 64×64×8 e 512×512×8 com n ∈ {1, 2, 3, 4, 7, 100}, a saída GPU do original após n passos é
  **idêntica** à da versão adaptada após n−1 passos e diferente da de n passos; com n = 1 é a própria entrada.
- Mascaramento: a referência CPU do original (`computeTempCPU`) troca ponteiros locais, e o buffer comparado
  contém T_n para n ímpar e T_{n−1} para n par. A "Accuracy" impressa é ~0,13 (64×64×8) ou ~0,9 (512×512×8)
  para n ímpar e ~1e-5 para n par; o caso padrão do Rodinia (n = 100) passa e esconde o problema.
- Correção (`src/hotspot3d/hotspot3d_main.cu`, marcada `[CORREÇÃO DEC-003]`): copiar `tIn_d` após o laço.
- A mesma comparação mostra que a versão adaptada FP32 reproduz **bit a bit** a aritmética do original.
- Teste de regressão: CTest `test_rodinia_buffer_swap` (50 verificações).

### DEC-004 — Tipos numéricos e políticas de conversão
**Status:** IMPLEMENTADO E TESTADO, aprovação humana pendente (atualizações abaixo; estado inicial: PENDENTE).  
**Critério:** especificar separadamente armazenamento, cálculo e acumulação, tipos de coeficientes, FMA, arredondamento e tratamento de subnormais. FP8/FP4 podem requerer quantização explícita; Tensor Core throughput não garante vantagem para stencil.  
**Atualização 31/10/2026 — política do HotSpot3D para fp32/fp64 (IMPLEMENTADA; aprovação humana pendente):**
- `precision_storage = precision_compute = precision_accumulation` = tipo T; registrados separadamente em cada execução.
- Coeficientes: fórmulas do original avaliadas com T no lugar de `float`, preservando os tipos dos literais
  (macros double/int) — com T = float os coeficientes são os do original.
- Entrada: texto do Rodinia convertido diretamente para T (`strtof`/`strtod`, como `sscanf("%f")`); sintética
  gerada em double e arredondada para T. Cada precisão arredonda a mesma definição do problema; esse
  arredondamento faz parte do efeito medido.
- FMA: build de produção com o padrão do nvcc (`-fmad=true`, registrado em `build_fmad`); `-fmad=false` só em
  testes. Sem `--use_fast_math`. Código de host com `-ffp-contract=off` (resultados idênticos entre x86_64 e aarch64).
- Estratégias com armazenamento ≠ cálculo (FP16/BF16 etc.) ainda não implementadas.

**Atualização 31/10/2026 (2) — estratégias de 8 e 16 bits IMPLEMENTADAS E TESTADAS (pedido do usuário; aprovação
humana pendente).** HotSpot3D (`--precision`; kernel `hotspot_mixed_kernel<S, C, A>` em `src/hotspot3d/`; fp32 e
fp64 continuam no kernel original):

| id | armazenamento S | cálculo C | acumulação A |
|---|---|---|---|
| `fp64`, `fp32` | T | T | T |
| `fp16s`, `bf16s` | FP16, BF16 | FP32 | FP32 |
| `fp16`, `bf16` | FP16, BF16 | FP16, BF16 | FP16, BF16 |
| `fp16a32`, `bf16a32` | FP16, BF16 | FP16, BF16 | FP32 |
| `fp8e4m3s`, `fp8e5m2s` | FP8 E4M3, E5M2 (com escala e deslocamento) | FP32 | FP32 |

- Cada produto coeficiente × valor é calculado em C, convertido para A e somado em A na ordem do original
  (centro, oeste, leste, sul, norte, abaixo, acima, potência, ambiente); o resultado é arredondado para S
  (ao par; FP8 com saturação `satfinite`). Coeficientes calculados em FP32, como no original, e arredondados
  para C. Temperatura e potência ficam em S.
- FP8 é **armazenamento quantizado**, não aritmética FP8: armazenado = RN_sat((x − deslocamento) × escala), lido
  como armazenado / escala + deslocamento em FP32. O deslocamento é o ponto médio do intervalo inicial e a escala, a
  potência de 2 que leva o maior desvio inicial a 25% do maior finito do formato (`--storage-headroom`); um codec
  para temperatura e outro para potência, gravados em `result.json` e no descritor `final_state.json`;
  saturações contadas (`output.saturated_count`).
- Verificação: emulação em CPU (cada operação arredondada para seu formato a partir do valor exato em double)
  idêntica bit a bit à GPU sem FMA nas 10 estratégias (`test_hotspot3d_cpu_bitwise`); conversões da biblioteca
  `src/common/minifloat.hpp` idênticas às do CUDA na GPU (`test_minifloat`, 22 casos); modos, memória de host e
  descritor (`test_hotspot3d_modes`); compute-sanitizer em fp32, fp64, fp16, bf16a32 e fp8e4m3s.
- Fletcher (`FLETCHER_PRECISION`, um binário por política): `fp64`, `fp32` (controle, idêntico ao intocado),
  `fp16s` e `bf16s` (campos de onda em 16 bits; ladrilho, cálculo e modelo em FP32) e `bf16` (tudo em BF16).
  **Inviáveis, não implementadas:** FP16 no cálculo ou no modelo (v2px ≈ 1,3e7 > 65504, o maior finito do FP16) e
  FP8 nos campos de onda (a amplitude varia em muitas ordens de grandeza no espaço e no tempo, entre a fonte e a
  frente de onda; uma escala estática não a acomoda).
- Observações exploratórias de testes (não são resultados): no HotSpot3D, o armazenamento FP16 estagna perto de
  330 K (espaçamento de 0,25 K, maior que o incremento por passo) e a aritmética BF16 deriva (média 309,9 K
  contra 329,1 K em 10 passos de um caso pequeno); no Fletcher (48³, 100 passos), L2 relativo ao FP64 de 2,5e-6
  (fp32), 1,7e-3 (fp16s), 1,4e-2 (bf16s) e 0,33 (bf16).

### DEC-005 — Matriz de GPU × estratégia
**Status:** PENDENTE.  
**Critério:** confirmar CC, GPU, CUDA/driver, biblioteca, permissões e instruções efetivas; marcar inviável separadamente de “testado e lento”. Não presumir FP4 nativa em Ada/Hopper.

**Atualização 31/10/2026 — FP4 INVIÁVEL (decisão do usuário) e FP8 por arquitetura (VERIFICADO):**
- FP4 (E2M1) não será implementado, cumprindo a condição da Etapa 1 ("se houver suporte adequado"): as GPUs do
  estudo (Ampere sm_86, Ada sm_89; Hopper sm_90, se usada) não têm conversão nem aritmética FP4 em hardware
  (introduzidas na Blackwell). Como armazenamento emulado, o E2M1 tem 1 bit de mantissa (8 magnitudes por sinal):
  mesmo com escala, não representa estados de estêncil, e o FP8 E4M3 (3 bits) já fica longe das tolerâncias nos
  testes (DEC-004).
- FP8: a conversão é de hardware só a partir da Ada. No mesmo código, o kernel `fp8e4m3s` compilado para sm_89
  usa `F2FP.F16.E4M3.UNPACK_B` (30, leitura) e `F2FP.SATFINITE.E4M3.F32.PACK_AB_MERGE_C` (5, escrita); para sm_86
  (RTX 3070 local), nenhuma `F2FP`, e a conversão é emulada com operações inteiras (229 `LOP3`, 176 `PRMT`), por
  `cuobjdump -sass`. **Consequência:** tempos de FP8 na GPU local medem a emulação; o desempenho de FP8 só é
  avaliado nas GPUs Ada (L40S, RTX 4090, RTX 4070).
- Tensor Cores não são usados por nenhuma estratégia (estêncil escalar); o throughput nominal FP8/FP16 de Tensor
  Core não se aplica.

### DEC-006 — Workloads e parâmetros físicos
**Status:** PENDENTE.  
**Critério:** testar 1/2 timesteps para corretude; selecionar grids representativos e com duração adequada; especificar coeficientes/contornos, tamanhos e hash. Modelo TTI é específico do Fletcher, quando pertinente.  
**Atualização 31/10/2026 — HotSpot3D (PROPOSTO para o piloto; aprovação humana pendente):**
- Os dados do Rodinia são ruído i.i.d. uniforme: T ~ U(320, 340), P ~ U(0, 1), 6 casas decimais;
  autocorrelação de lag 1 |r| < 0,01 em x, y e z e χ² de 10 classes < 16,9 (crítico 5%) em 512×512×8 e 64×64×8.
  O gerador sintético (`hotspot3d_model.hpp`, splitmix64 por índice, semente registrada) reproduz essas
  distribuições para qualquer malha, de forma portátil.
- Estabilidade: o esquema explícito é monótono se cc ≥ 0, isto é, 4·ce + 3·ct ≤ 1 para malhas quadradas, com
  ce ≈ 1,30e-7·N² e ct ≈ 6,67e-5·nz (dt fixo do original). Logo N ≲ 1385 em x-y; malhas com cc < 0 são
  recusadas (código 6). Também nz ≥ 2 e nx·ny·nz < 2³¹ (índices `int` do kernel original).
- Workloads do piloto (`workloads/hotspot3d/workloads.csv`): 512×512×8 com 100 passos (configuração do script
  `run` do Rodinia; cc = 0,862) e 1024×1024×32 com 100 passos (16× células; cc = 0,447; 0,75 GiB em FP64).
  Ambos com entrada sintética (semente 1), para não confundir tamanho com tipo de entrada.
- Observação exploratória (execução única, não é resultado): o throughput FP32 caiu de ~28 para ~15 G
  células/s ao passar de nz = 8 para nz = 64 em 512×512 — `nz` deve ser tratado como característica do
  workload, não só o número total de células.

### DEC-007 — Delimitação e método dos tempos
**Status:** PENDENTE.  
**Critério:** escopo `T_total`, eventos, cópias, streams, sincronizações, tempo de análise numérica separado; considerar instrumentação e sobreposição.  
**Atualização 31/10/2026 — janelas IMPLEMENTADAS (aprovação humana pendente):** definidas em
`experiments/schemas/README.md`. `time_total_s` (host, alocação → H2D → kernels → D2H → liberação),
`kernel_region_s` (eventos CUDA), `h2d_s`/`d2h_s` (eventos), `kernel_sum_s` opcional por eventos por passo.
Aquecimento dentro do processo (lançamentos numa malha mínima separada) e execuções de aquecimento do runner
ficam fora das medições. Modos `benchmark` e `validate` produzem estados idênticos bit a bit (teste).
**Pendente:** experimento de efeito de sonda (NVML ligado/desligado; eventos por passo ligados/desligados).
**Atualização 31/10/2026 (diagnóstico, não é o experimento de sonda):** com eventos por passo ligados, NVML a
20 ms e desligada não se distinguiram quanto a picos (150–246 contra 152–295 picos/s; 6 execuções por nível,
3 por precisão). O
efeito dos próprios eventos por passo sobre `kernel_region_s` continua sem medição. O regime de clock afeta a
definição das janelas: ver DEC-020.

### DEC-008 — NVML e estabilidade da plataforma
**Status:** PENDENTE.  
**Critério:** registrar janela/amostragem/valores, recursos compartilhados, idle memory, clocks e temperatura; identificar o que pode ser configurado legalmente/sem privilégios. Não inferir ocupação de SM da NVML.  
**Atualização 31/10/2026 — IMPLEMENTADO (aprovação humana pendente):** amostrador NVML dentro do processo
(thread, 20 ms por padrão, `dlopen` de `libnvidia-ml.so.1`: sem NVML o programa roda e registra
"indisponível"), associando dispositivo CUDA e NVML pelo PCI bus id. Cada amostra registra seu custo, memória
do dispositivo e do processo, número de processos de computação, utilização, temperatura, clocks, potência e
motivos de redução de clock. Localmente não há permissão para fixar clocks (application clocks descontinuados
no driver) nem governor: as condições são **registradas**, não controladas.
**Atualização 31/10/2026 — resolução efetiva da NVML (VERIFICADO no piloto):** na RTX 3070 (driver 595.99.02),
utilização, potência e clock ficaram **idênticos** em amostras consecutivas por até 400 ms com amostragem de
20 ms; na execução 6 do piloto, as 20 amostras dentro de uma região de 287 ms de kernels consecutivos
informaram utilização média de 9%. Clock e utilização NVML não servem para diagnosticar execuções curtas; a
memória por `cudaMemGetInfo` (exata) é a medida principal de memória, e a duração por passo (eventos CUDA) é o
diagnóstico de regime (DEC-020). Seção "Recursos" de `analysis/hotspot3d_pilot.Rmd`.

### DEC-009 — DoE e inferência estatística
**Status:** desenho principal APROVADO pelo usuário em 08/11/2026 ("Pode fazer tudo que é necessário", em resposta à
recomendação de rodar o desenho inteiro depois do piloto); autoriza a execução, sem declarar resultados.  
**Critério:** selecionar fatores/níveis e blocos de aleatorização, registrar semente, diferenciação entre piloto e 20 repetições, avaliar independência/pseudorreplicação e construir IC do contraste relevante.  
**Atualização 31/10/2026 — desenho do piloto GERADO (aprovação humana pendente):**
`experiments/design/hotspot3d_pilot.R` → fatorial completo precisão {fp64, fp32} × workload {2 níveis} × 3
replicações = 12 execuções, aleatorização completa, semente 20261030, `RNGkind` fixado
(Mersenne-Twister/Inversion/Rejection); sidecar `.meta.json` com versões e hashes. Regenerar produz CSV
idêntico (verificado). Unidade experimental = processo independente. Speedup estimado como razão de médias
geométricas com IC de Welch em log(T) (`analysis/hotspot3d_pilot.Rmd`). **Pendente:** execução do piloto e
desenho principal (20 replicações, blocos por GPU/sessão, workloads finais).
**Atualização 31/10/2026 — piloto EXECUTADO na RTX 3070 local (valida o método; não é resultado de desempenho):**
`data/raw/hotspot3d_pilot_pedrorigon_20261031T045459Z/` (descartado, DEC-022) (12/12 ok, 0 contaminadas, ordem do desenho
respeitada, 9/9 verificações de integridade). Speedup FP32 sobre FP64 na região de kernels: 2,40 (IC95%
2,31–2,49) em 512×512×8 e 2,17 (2,11–2,23) em 1024×1024×32; tempo total: 2,11 e 2,09. CV da região de kernels
entre 1,1% e 1,9%. Estados finais idênticos entre replicações (SHA-256). Ressalvas que mudam a interpretação:
DEC-020 (regime de clock) e DEC-012 (interferência gráfica). Código não versionado no momento da coleta
(`build_git_dirty = TRUE`; commit base `536c6a9`; SHA-256 do binário em `campaign.json`).

**Atualização 31/10/2026 (2) — desenho principal PROPOSTO (aprovação humana pendente):**
`experiments/design/precision_study.R` → por GPU, todas as estratégias implementadas (10 no HotSpot3D, 5 no
Fletcher; DEC-004) × 2 workloads por aplicação (`hs3d-512x512x8-s20000`, `hs3d-1024x1024x32-s2000`,
`fl-tti-244-a16-t0.5`, `fl-tti-344-a16-t0.3`) × 20 replicações (Etapa 1) = 600 execuções, aleatorização completa,
semente 20261101, `RNGkind` fixado; a GPU é bloco entre campanhas (o desenho inteiro roda em cada plataforma).
Regenerar produz CSV idêntico (verificado); o runner o aceita (`--dry-run`: binário certo por política). A
referência FP64 de cada workload é gerada pelo runner no mesmo nó. Pendente: aprovação de fatores e níveis; o
`fl-tti-344-a16-t0.3` em FP64 (6,6 GB) cabe com folga só nas GPUs de 12 GB ou mais.

### DEC-010 — Comparação de acurácia
**Status:** IMPLEMENTADO E TESTADO, aprovação humana pendente (atualizações abaixo; estado inicial: PENDENTE).  
**Critério:** referenciar mesma malha, timestep e grandeza; definir ULP por formato, política de `NaN`, `Inf`, zeros, conversões, checkpoints, tratamento de denominador nulo de L2 e propriedades físicas.  
**Atualização 31/10/2026 — IMPLEMENTADO E TESTADO para fp32/fp64 (aprovação humana pendente):**
`src/common/stencil_compare.cpp` + `float_compare.hpp`. ULP pela ordem monotônica dos padrões de bits (+0 e −0
coincidem), no formato do **candidato**, com a referência FP64 arredondada para esse formato (round-to-nearest-even);
NaN/Inf contados e excluídos; normas com soma compensada em double; L2 relativo `null` se ‖ref‖ = 0 (a norma da
diferença continua informada); percentis de ULP exatos até 4095. Testes com respostas conhecidas em
`tests/numerical/test_stencil_compare.py`. Evolução temporal: `experiments/runner/accuracy_evolution.py`
(checkpoints sincronizados). FP16/BF16/FP8 exigirão estender a conversão e a ordem de bits.

**Atualização 31/10/2026 (2) — formatos de 8 e 16 bits e critérios adicionais IMPLEMENTADOS E TESTADOS (aprovação
humana pendente):** `stencil_compare` aceita f64, f32, f16, bf16, e4m3 e e5m2, cada lado com escala e deslocamento
opcionais (valor = armazenado / escala + deslocamento; os do FP8 vêm do descritor do estado, e o runner os passa
automaticamente). ULP no formato de armazenamento do candidato, com a referência codificada como o candidato (mesma
escala, deslocamento e, em FP8, saturação). Novas métricas: `reference_max_abs`, `max_abs_error_rel_reference_max`
(erro máximo relativo ao maior |referência|) e, com `--shape`, `max_abs_error_rel_running_plane_max`: o critério
de `scripts/compare_fp.py` do Fletcher original (|a − b| comparado com o maior |referência| acumulado até cada
plano z, iniciado em 1e-15; o estado passa com tolerância T se e somente se o valor ≤ T). Testes:
`test_stencil_compare` (17 verificações, inclusive FP16/BF16/FP8 com respostas conhecidas e o critério por plano).
**Achado (dados de fumaça, não resultado):** no Fletcher, a maior parte da malha está à frente da onda, com valores
próximos de zero que os formatos de 16 bits arredondam para zero ou subnormais; isso domina os percentis de ULP e o
critério por plano (fp16s: 1,06, acima de 0,1, embora com L2 relativo 1,7e-3). Ver DEC-024.

### DEC-011 — Publicação e licença dos PDFs das aulas
**Status:** PENDENTE DE AVALIAÇÃO HUMANA.  
**Problema:** os slides foram fornecidos pelo usuário para consulta; disponibilizar material de terceiros em GitHub público pode exigir permissão/licença.  
**Proposta:** manter cópias locais no ZIP, **ignorar `references/aulas/**/*.pdf` no Git por padrão** até verificar direito de redistribuição; os docs preservam nomes e links de proveniência.

### DEC-012 — Uso concorrente da GPU local (contaminação das medições)
**Status:** IMPLEMENTADO (aprovação humana pendente). **Data:** 31/10/2026.  
**Contexto:** a RTX 3070 também controla o monitor e foi usada ao mesmo tempo por outra sessão do usuário
(`fletcher_CUDA`). No teste de fumaça do runner (6 execuções de 512×512×8, política "sinalizar"), as
execuções com outro processo de computação ativo tiveram região de kernels de ~15,5 ms (FP32) e ~35 ms (FP64)
contra ~8,2 ms e ~16,8 ms nas execuções limpas.  
**Decisão:** antes e depois de cada execução o runner consulta os processos de computação da GPU
(`nvidia-smi --query-compute-apps`), e o amostrador NVML registra o número de processos durante a região
medida. Tentativa com concorrência é marcada `contaminated`, preservada, e a linha do desenho é reexecutada
(até `max_attempts` = 3; política padrão "aguardar GPU livre"). A análise usa a primeira tentativa válida e
relata todas. Processos gráficos (display) não são detectáveis como concorrência de computação: limitação
documentada da plataforma local.
**Atualização 31/10/2026 — interferência gráfica QUANTIFICADA:** `experiments/runner/interference_check.py`
mede a duração de cada passo (um evento CUDA por passo, 6000 passos de 512×512×8). Sem nenhum processo de
computação concorrente, houve passos isolados de 0,3 a 1,4 ms (mediana normal: 66,6 µs em FP32, 140 µs em FP64),
150–295 por segundo, com intervalo mediano de ~2,5 ms, somando 9–17% do tempo de kernels
(`data/raw/interference_pedrorigon_20261031T051033Z/` (descartado, DEC-022); uma campanha anterior com 3000 passos, de 05:06 UTC,
mostrou 8,7–21,9%). A intensidade variou entre campanhas próximas no tempo. Hipótese compatível, não comprovada:
preempção pelo ambiente gráfico (dois monitores ativos, 75 Hz e 240 Hz, e processos gráficos do tipo G no
inventário). Consequência: tempos locais servem para validar o fluxo, não para concluir sobre desempenho; o
mesmo diagnóstico deve ser executado no nó do PCAD (sem monitor) para mostrar a ausência do efeito. A
verificação de concorrência do runner não detecta essa interferência.

### DEC-013 — Numeração dos marcos (conflito entre documentos)
**Status:** PENDENTE DE DECISÃO HUMANA.  
`docs/04` usa M0 contexto, M1 auditoria, M2 FP64, M3 instrumentação, M4 DoE/piloto, M5 análise, M6 entrega; a
solicitação de 30/10 usa M0 auditoria/caracterização, M1 baselines + FP64, M2 infraestrutura de execução e
coleta, M3 DoE + piloto, M4 análise. Mapeamento: sol. M0 ≈ docs/04 M0+M1 (parte); sol. M1 ≈ M1+M2;
sol. M2 ≈ M3; sol. M3 ≈ M4; sol. M4 ≈ M5. **Proposta:** adotar a numeração da solicitação nos relatos e,
após aprovação, atualizar `docs/04` com a tabela de correspondência (texto atual preservado).

### DEC-015 — Versionamento dos dados brutos pequenos
**Status:** SUBSTITUÍDO pela DEC-075 (decisão do usuário, 25/11/2026): brutos nunca entram no Git comum, por falta de
espaço; o texto abaixo nunca foi aplicado (nenhum arquivo de `data/raw/` está no histórico). Situação original:
RESOLVIDO (decisão do usuário, 31/10/2026): **versionar no Git a parte em texto das campanhas** e
demais informações relevantes pequenas (`runs.csv`, `result.json`, logs, amostras NVML, `accuracy.json`,
inventário do ambiente, cópias do desenho/configuração, `MANIFEST.sha256`); **não versionar binários**.
Implementação: `.gitignore` ignora `data/raw/**/*.bin` (estados finais, referências e checkpoints) em vez de
`data/raw/` inteiro, e a configuração padrão de plataforma não guarda estados binários
(`keep_state_max_bytes = 0`): permanecem o SHA-256 de cada estado e as métricas de acurácia calculadas na
coleta. Os estados são reproduzíveis bit a bit (mesmo binário e GPU), o que permite verificá-los pelo hash.
Histórico: antes, `data/raw/` inteiro era ignorado, com a ideia de guardar os dados fora do Git com manifesto.
Tamanhos em 31/10: piloto 788 KB, evolução do erro 1,5 MB + 332 KB, diagnósticos de interferência 1,5 MB cada.
**Atualização 31/10/2026 — `results/` (decisão do usuário):** versionado, desde que sem builds pesados: tabelas
CSV e figuras (PDF para o LaTeX e PNG) entram no Git (~0,6 MB por campanha); o HTML renderizado
(`results/**/*.html`, ~1,2 MB, regenerável pelo Rmd e com as figuras embutidas de novo) fica fora.

### DEC-016 — Disco local quase cheio
**Status:** MITIGADO. Partição raiz de 468 GB com 2–8 GB livres (o disco encheu durante os testes de 30/10;
em 31/10 havia 76 GB livres).
Estados binários não são guardados nas campanhas (só o SHA-256; DEC-015); referências são removidas ao fim da
campanha (reproduzíveis bit a bit); testes apagam intermediários grandes; `accuracy_evolution.py` estima o
espaço e recusa execuções que não caibam. Liberar espaço é decisão do usuário.

### DEC-017 — Outros problemas do HotSpot3D original (documentados; original não alterado)
**Status:** VERIFICADO.
- Makefile: `FLAGS = -g -G` (código de dispositivo em modo depuração, sem otimizações: tempos sem valor de
  desempenho) e `include ~/rodinia_3.0/common/make.config` (caminho pessoal, não portável). O CMake compila o
  original com essas flags exatas e também otimizado.
- `nz = 1`: o kernel lê e escreve a camada z+1 inexistente — compute-sanitizer memcheck: 2853 erros
  (escritas globais inválidas) em 64×64×1 com 2 passos. A versão adaptada exige nz ≥ 2.
- nx não múltiplo de 64 (ou ny de 4): a grade usa divisão inteira e deixa células sem atualização —
  initcheck: 3840 leituras de memória não inicializada em 96×96×8. A versão adaptada usa grade arredondada para
  cima com guarda de limites; memcheck/initcheck sem erros (CTest `test_hotspot3d_sanitizer`).
- `readinput` não aborta em erro de leitura (`fatal` só imprime); tempo impresso com resolução de 1 ms.

### DEC-018 — Nix
**Status:** IMPLEMENTADO E TESTADO localmente (shell e imagem OCI); PCAD e aarch64 pendentes (atualizações abaixo).
Estado inicial: PENDENTE. Nix 2.35.2 está instalado localmente; não foi encontrado no nó de login do PCAD.
A reprodutibilidade atual se apoia em versões registradas automaticamente (toolchain, driver, commit, hashes
dos binários) e em scripts de build. Driver e toolkit CUDA continuam dependentes do hospedeiro mesmo com Nix.
**Atualização 31/10/2026 — IMPLEMENTADO E TESTADO LOCALMENTE (pedido do usuário):** `flake.nix` + `flake.lock`
(nixpkgs `nixos-26.05` @ `6f06d204d8f2`, 29/10/2026) definem o ambiente de desenvolvimento: CUDA 12.9 (nvcc,
cudart, cccl, cabeçalhos da NVML, compute-sanitizer, cuobjdump; software não livre permitido só para o CUDA),
GCC 14.4 (o compatível com esse nvcc), CMake 4.1.6, Python 3.13.17, R 4.5.3 com os pacotes da análise, pandoc
3.7 e as fontes das figuras (`FONTCONFIG_FILE`). O driver (libcuda, libnvidia-ml) vem do hospedeiro, porque
precisa casar com o módulo do kernel: o `shellHook` o localiza (`/run/opengl-driver/lib` ou `ldconfig -p`) e
expõe só essas bibliotecas por links, sem misturar a glibc do sistema. `STENCIL_ENV_TAG=nix` separa o build
(`build/<arch>-sm<cc>-nix`). Uso: `nix develop`, depois os mesmos comandos de `environment/README.md` §4.
Testado em 31/10: shell construído em ~1 min (store 2,4 → 6,9 GB); build completo; 9/9 testes; HotSpot3D
512×512×8 (100 passos) com estados finais FP32 e FP64 **idênticos bit a bit** aos do build do sistema (CUDA 12.6,
GCC 11) e mesmo número de registradores. Como o Nix só enxerga arquivos rastreados pelo Git, `flake.nix` e
`flake.lock` foram marcados com `git add -N` (intenção de adicionar; nada preparado nem commitado).
**Pendente:** PCAD (Nix ausente no login; opções: Nix sem root, se o nó permitir, ou imagem de contêiner gerada
pelo flake e usada com Singularity/Apptainer, já empregado pelo usuário no PCAD).

**Atualização 31/10/2026 (2) — imagem de contêiner IMPLEMENTADA E TESTADA localmente (pedido do usuário):**
- `nix develop .#node`: o mesmo shell sem as ferramentas da análise (R, pandoc, fontes), para os nós de cálculo.
- `nix build .#container`: imagem OCI do shell `node` (`dockerTools.streamLayeredImage`; 1,5 GB sem compressão,
  512 MB como SIF), com rótulo `gpu-stencil-env:nixpkgs-<rev>`. Ao iniciar, o ponto de entrada refaz o ambiente
  como `nix develop` (variáveis da derivação, setup do stdenv, `shellHook`) e executa o comando dado; o caminho
  fixo `stencil-env` serve ao `apptainer exec`. O driver vem do hospedeiro (CDI do Podman, `--nv` do Apptainer); o
  carregador dinâmico no caminho padrão deixa o `nvidia-smi` montado pelo runtime rodar com a glibc da imagem.
  `STENCIL_ENV_TAG=nix-oci` separa o build e `STENCIL_IMAGE` identifica a imagem nos registros.
- Testado em 31/10 com Apptainer 1.5.3 (`--nv --cleanenv`): ferramentas nos mesmos caminhos do Nix que o `nix
  develop` do hospedeiro (nvcc 12.9, CMake 4.1.6, GCC 14.4, Python 3.13), `nvidia-smi` funcional, build completo e
  11/11 suítes CTest. Docker local sem runtime NVIDIA: só o formato da imagem foi exercitado com ele.
- Estados finais **idênticos bit a bit** entre os três ambientes (sistema: CUDA 12.6 e GCC 11; Nix: CUDA 12.9 e GCC
  14; imagem OCI) em HotSpot3D fp32, fp16s e fp8e4m3s (128×128×8, 100 passos) e Fletcher bf16s (48³, 50 passos).
- **Atualização 07/11/2026:** imagem `gpu-stencil-env:nixpkgs-6f06d20` (518 MB compactada) no home do PCAD, com
  SHA-256 conferido lá; `campaign.sbatch` testado de ponta a ponta na máquina local pelo contêiner (Apptainer):
  controles tentados e divergências registradas, build e 13/13 suítes na imagem, diagnóstico, piloto com
  `--select`, limites de erro, e árvore e build limpos no mesmo commit (exigência `require_clean_git` atendida).
- **Pendente:** Podman no PCAD (`--device nvidia.com/gpu=all`, armazenamento em `/scratch/<usuário>`); build e
  imagem aarch64 (nós grace): as derivações do shell e da imagem para `aarch64-linux` são avaliadas sem erro
  (`nix eval`), mas não foram construídas (sem máquina aarch64 aqui) nem testadas.
- Identidade do ambiente registrada em cada campanha: DEC-026.

### DEC-019 — Fletcher (`fletcher-default`): incorporação, testes e auditoria
**Status:** INCORPORADO, GENERALIZADO, INSTRUMENTADO E TESTADO (aprovação humana pendente; atualizações abaixo).
Estado inicial: incorporado e testado na política Fp32; integração à infraestrutura de medição pendente.
**Data:** 31/10/2026. **Fonte:** DEC-001.
**Build:** o `CMakeLists.txt` do próprio Fletcher é chamado como `ExternalProject` pelo CMake do projeto (`fletcher`
a partir de `src/fletcher/`, `fletcher_pristine` a partir da cópia intocada), com as arquiteturas detectadas por
`environment/build.sh` e `-ffp-contract=off` no código de host. Nenhum arquivo do Fletcher foi alterado.
Em x86_64, o build com as flags do upstream (sem `-ffp-contract=off`) produziu `.rsf@` idêntico (MD5) ao do
projeto em 48³ com 100 passos; em aarch64 a flag evita contrações em `Source()`, no contorno e no modelo.
**Testes executados (RTX 3070, CUDA 12.6):**
- `test_fletcher_fp32_pristine` (26/26): `.rsf@` e cabeçalho idênticos byte a byte entre `src/fletcher/` e a
  cópia intocada em 48³ (blocos 32×8, 16×16, 64×8) e 37×29×23 (32×8, 24×4), 100 passos; execução repetida
  idêntica; 10 instantâneos coerentes com o cabeçalho; último instantâneo finito e não nulo. É a regressão que
  protege a política Fp32 durante as edições manuais.
- `test_fletcher_sanitizer` (8/8): memcheck, initcheck, racecheck e synccheck sem erros em 24³ (32×8) e
  21×13×11 (16×16), incluindo a extração de um instantâneo.
- **Não reproduzido aqui:** a igualdade com o kernel_type 11 do `fletcher-baseline` declarada no commit (o
  baseline não foi incorporado).
**Achados da auditoria (código não alterado):**
1. A política de precisão é de tempo de compilação (`include/precision.hpp`: `Field`, `Tile`, `Compute`, `Model`)
   e só `Fp32` existe. Ela mapeia para `precision_storage` (Field e Model), `precision_compute` e
   `precision_accumulation` (Compute). Construir várias políticas lado a lado exige escolher a política por
   definição de compilação (hoje é um alias fixo); o teste de regressão precisa de um build Fp32.
2. A saída é sempre float32 (componente p). Uma referência FP64 gravada assim fica arredondada para float32:
   basta para ULP no formato FP32, mas soma até 0,5 ulp(FP32) relativo ao erro L2 e impede comparar candidatos
   mais precisos que FP32. Recomendação: gravar o estado final no tipo nativo, como no HotSpot3D.
3. Modelo (`model_setup.hpp`), fonte (`Source()`), `dt` e espaçamentos são calculados no host em float para
   qualquer política. Uma política FP64 integraria em double um problema definido por coeficientes float: isso
   isola o efeito da precisão do solver, mas difere do HotSpot3D (coeficientes no tipo T) e deve ser declarado.
4. Tempos: `gettimeofday` (não monotônico, resolução de µs); `t_propagate` soma o tempo de host de cada
   lançamento mais `cudaDeviceSynchronize`; `insertSource` sincroniza a cada passo; `t_loop_total` inclui as
   cópias D2H periódicas (`updateHost` a cada 0,01 s simulado, mesmo com `WRITE_DATA=0`). Não há eventos CUDA,
   janelas H2D/D2H, NVML nem `result.json`: a integração ao runner exige instrumentação (DEC-007, DEC-008).
5. `--maxrregcount=127`: o kernel FP32 usa exatamente 127 registradores, sem spill (`cuobjdump`). Em FP64 o
   limite tende a causar spill, efeito que precisa ser medido e registrado por build.
6. GSamples/s conta (sx−8)(sy−8)(sz−8)·passos, incluindo a zona de absorção; a definição de amostra deve ser
   explicitada e harmonizada com o HotSpot3D (células atualizadas × passos).
7. `WRITE_DATA=1` grava a grade inteira a cada 0,01 s simulado (ex.: 244³, absorção 16, 0,5 s → ~4,6 GB):
   usar só em validação, com malhas pequenas.
8. Robustez: argumentos lidos com `atoi`/`atof` sem validação; `strcpy` do prefixo para um buffer de 128 bytes;
   arquivos `.rsf`/`.rsf@` criados no diretório corrente mesmo com `WRITE_DATA=0`. O runner deve executar no
   diretório da execução, com prefixo curto.
9. Contorno aleatório com `rand()` sem semente explícita (sequência padrão da glibc): determinístico com glibc,
   possivelmente diferente com outra libc.
**Próximo passo proposto:** o usuário generaliza a política em `src/fletcher/`; em seguida, instrumentação no
padrão do HotSpot3D (janelas por eventos, NVML, `result.json`, estado final nativo) em arquivos separados, para
não conflitar com as edições. Coordenar antes de alterar código do Fletcher.

**Atualização 31/10/2026 (2) — generalização, instrumentação, validação física e integração IMPLEMENTADAS E
TESTADAS (pedido do usuário; aprovação humana pendente):**
- Políticas: DEC-004. Achado 1 resolvido (política por definição de compilação, um binário por política).
- Modo instrumentado (`src/fletcher/src/instrumented.{hpp,cpp}`; ativado por opções nomeadas depois dos
  argumentos posicionais, sem elas o programa é o original): `--output-dir`, `--run-id`, `--device`, `--mode`,
  `--nvml-interval-ms`, `--warmup-ms` (DEC-020), `--no-save-final`, `--medium vp,eps,delta,theta,phi`,
  `--receivers x,y,z;...` (só validate). Mesmo laço de tempo do original; região medida por eventos CUDA; fases
  de inicialização separadas (construção do modelo, alocação, H2D por eventos); estado final p no tipo nativo
  (achado 2 resolvido); `result.json` no esquema do HotSpot3D (`fletcher_result/1`), com registradores e spill do
  kernel (achado 5: 127 registradores e 0 bytes de spill em todas as políticas, 126 em bf16s).
- Validação física (`test_fletcher_physics`, 8/8): centrossimetria em torno da fonte em FP64 antes de a onda
  chegar à absorção (diferença 0); velocidades de propagação por correlação cruzada entre receptores — meio
  isotrópico 3011 m/s em x e z (esperado 3000), VTI 3643 m/s em x (esperado vp·√(1+2ε) = 3650) e 3028 m/s em z
  (3000), tolerância de 3%; políticas de 16 bits com campos finitos.
- Sanitizer (`test_fletcher_sanitizer`, 24/24): quatro ferramentas nas quatro novas políticas, no modo instrumentado.
- Runner: aplicação `fletcher` (catálogo `workloads/fletcher/workloads.csv`, binário por política, mesmas
  opções nomeadas); amostra harmonizada (DEC-025, achado 6).
- Achado 3 permanece: modelo, fonte e `dt` calculados em float para todas as políticas (declarado em
  `config.precision_model` = política do modelo no dispositivo).

**Atualização 07/11/2026 — cópias periódicas do instantâneo (diferença ENCONTRADA E DOCUMENTADA; opção IMPLEMENTADA):**
o laço original (`model.cpp`) chama `updateHost()` a cada 0,01 s simulado (a cada 10 passos com dt = 1 ms) também
com `WRITE_DATA=0`: um kernel extrai p para um buffer float e uma cópia síncrona leva n × 4 bytes para memória de
host fixada, sem uso quando nada é gravado. O modo instrumentado só fazia isso com `WRITE_DATA=1`, e o comentário do
código afirmava "mesmo laço do original". Situação atual: o padrão continua sem essas cópias — a região medida
corresponde ao `t_propagate` do original, base do seu GSamples/s, e não ao `t_loop_total` —, o comentário foi
corrigido e `--snapshot-copies` reproduz o original (`snapshot_count`, `snapshot_d2h_s`, `snapshot_d2h_bytes` em
`result.json`; coluna `snapshot_copies` do catálogo; workload `fl-tti-244-a16-t0.5-snap`). Teste
`test_fletcher_modes` (8/8): número de cópias igual ao do laço original com a mesma aritmética em float (5 em 50
passos), bytes, e estado final idêntico bit a bit com e sem as cópias.

### DEC-020 — Regime de clock da GPU e duração da região medida
**Status:** IMPLEMENTADO E VALIDADO (recomendação aprovada pelo usuário em 31/10/2026; ver atualização abaixo).
**Data:** 31/10/2026. **Evidência:** `data/raw/interference_pedrorigon_20261031T051033Z/` (descartado, DEC-022) (512×512×8, 6000 passos, um evento CUDA por
passo; tabela `clock_regime` da análise). A duração mediana do passo FP64 é 159,7 µs no início e 140,3 µs
depois de uma transição entre 161 e 230 ms de kernels contínuos (razão 1,138 nas 6 execuções FP64); o FP32
fica em 66,6–67,6 µs. É compatível com o aumento do clock SM pelo boost automático (clocks não fixados; leituras
NVML de 1725 e 1980 MHz no piloto, sem resolução temporal: DEC-008), afetando o kernel FP64, limitado por
cálculo na RTX 3070 (FP32:FP64 = 64:1), e não o FP32, limitado por memória.
**Consequência no piloto:** toda a região FP64 de 512×512×8 (19,5 ms) ocorre no regime inicial: a razão
FP64/FP32 por passo é 2,37 no início e 2,11 em regime, e o speedup medido nesse workload (2,40) reflete o regime
inicial. A diferença para 1024×1024×32 (2,17; região de 287 ms, parte em cada regime) não pode ser atribuída só
ao workload.
**Alternativas:** (a) aquecimento por tempo dentro do processo, com o próprio kernel em buffers descartáveis do
tamanho do problema, até a duração por passo estabilizar; (b) regiões medidas longas (passos calibrados por
workload para alguns segundos), tornando a transição desprezível; (c) relatar também a mediana por passo em
regime, o que exige medir o efeito de sonda dos eventos por passo (DEC-007); (d) fixar clocks onde houver
permissão administrativa (nunca alterar clocks de equipamento compartilhado sem autorização).
**Recomendação:** (a) + (b), executando `interference_check.py` em cada plataforma antes da campanha para
caracterizar transição e interferência. Os tempos do piloto ficam como validação do fluxo, não como estimativa
de speedup.
**Critério de aceitação proposto:** em cada plataforma, a mediana do passo na região medida não difere entre o
início e o fim mais que o ruído (ex.: razão ≤ 1,01) para todas as precisões.
**Atualização 31/10/2026 — (a) + (b) IMPLEMENTADOS E VALIDADOS na RTX 3070:**
- (a) `--warmup-ms MS` no HotSpot3D: o próprio kernel em buffers descartáveis do tamanho do problema, em lotes de
  até ~20 ms, até completar MS; buffers liberados antes da região medida; `warmup_load_s` e
  `warmup_load_launches` em `result.json`. Estado final idêntico bit a bit com e sem aquecimento (teste). A
  plataforma padrão usa `warmup_ms = 1000`, repassado pelo runner só às execuções medidas.
- (b) workloads longos `hs3d-512x512x8-s20000` e `hs3d-1024x1024x32-s2000` (regiões de 1,3 a 5,7 s nesta GPU);
  os de 100 passos ficam no catálogo para o histórico.
- Validação (`data/raw/interference_pedrorigon_20261031T054608Z/` (descartado, DEC-022), aquecimento 0 e 1000 ms, 3 repetições): sem
  aquecimento, razão FP64 1,130–1,139; com 1000 ms, 0,993–1,000 (FP32: 1,000). **Critério atendido** em todas as
  execuções com aquecimento.
- Piloto v2 (`data/raw/hotspot3d_pilot_v2_pedrorigon_20261031T054705Z/` (descartado, DEC-022), desenho `hotspot3d_pilot_v2.R`,
  semente 20261031): speedup FP32 sobre FP64 na região de kernels 2,17 (IC95% 2,15–2,20) em 512×512×8 e 2,18
  (2,02–2,36) em 1024×1024×32. A diferença entre workloads do piloto v1 (2,40 contra 2,17) desapareceu.
- Pendente: confirmar a duração do aquecimento em cada plataforma do PCAD com `interference_check.py`.

### DEC-021 — Controle do ambiente de execução (variabilidade e reprodutibilidade)
**Status:** IMPLEMENTADO (aprovação humana pendente); a aplicação dos controles que exigem root fica com o
usuário (localmente, com `sudo`) e, no PCAD, depende de autorização da administração. **Data:** 31/10/2026.
**Origem:** pedido do usuário (31/10): Nix, turbo boost desligado, frequência controlada e as demais práticas
de HPC que reduzem a variabilidade e aumentam a reprodutibilidade.
**Camadas:**
1. Software fixado: flake Nix (DEC-018).
2. Hardware, com root (`environment/hpc_controls.sh`): `status` (sem privilégios; chave=valor);
   `apply --state F` grava o estado anterior em F e aplica governor `performance`, boost desligado
   (`cpufreq/boost` ou `intel_pstate/no_turbo`), frequência fixa (mín. = máx.; base sem boost ou kHz dado),
   opcionalmente estados ociosos desabilitados (`--cstates-max N`), e na GPU persistence mode, clocks travados
   (`--gpu-clock-mhz`, `--gpu-mem-clock-mhz`) e modo `EXCLUSIVE_PROCESS` (`--gpu-exclusive`);
   `restore --state F` desfaz tudo; `--dry-run` mostra as escritas sem executá-las.
3. Processo, sem root (em toda execução do runner): afinidade fixa em duas CPUs com afinidade à GPU, em núcleos
   físicos distintos, fora da CPU 0 (`cpu_affinity: "auto"`); `CUDA_MODULE_LOADING=EAGER`; aquecimento por
   tempo (DEC-020); temperatura inicial registrada, com espera opcional (`max_start_temp_c`); concorrência de
   computação verificada (DEC-012).
4. Verificação: o runner lê `hpc_controls.sh status` no início e no fim de cada sessão
   (`environment/controls_*`), compara com `controls.expect` da plataforma e registra as diferenças em
   `campaign.json`. Política `record` (segue e registra) ou `require` (recusa iniciar).
**Testado:** `status` real; recusa de `apply` sem root; `apply`/`restore` em `--dry-run` (para o Ryzen 5 5600X
com acpi-cpufreq: boost 0, governor `performance`, 3,7 GHz fixos, reversão na ordem correta); afinidade
automática (CPUs 9 e 11: a máscara herdada da sessão exclui as CPUs 4 e 10); piloto v2 com política `record`
(registrados: governor `schedutil`, boost ligado, persistence desligado, modo `Default`).
**Não testado:** `apply`/`restore` reais (`sudo` pede senha nesta sessão).
**Para aplicar localmente (usuário):** `sudo environment/hpc_controls.sh apply --state /var/tmp/stencil-controls.state
--gpu-exclusive --cstates-max 1` (e `--gpu-clock-mhz M`, com M escolhido pelo diagnóstico), `"policy": "require"`
na plataforma, campanha, e então `sudo environment/hpc_controls.sh restore --state /var/tmp/stencil-controls.state`.
**Fora do alcance atual:** isolamento de núcleos (`isolcpus`, `nohz_full`: exigem reinicialização), afinidade de
IRQs, SMT desligado e GPU sem monitor (na máquina local a GPU controla o display, DEC-012). Esses itens dependem
de configuração do sistema, e no PCAD da administração; nós exclusivos sem monitor já resolvem parte deles. O clock
travado da GPU deve ser sustentável sob o limite de potência em todas as precisões: verificar com o diagnóstico
(razão ≈ 1 e ausência de `clock_event_reasons` de potência ou temperatura).

**Atualização 31/10/2026 (2) — mecanismos do PCAD IMPLEMENTADOS (testados só em simulação):** a página do cluster
(https://gppd-hpc.inf.ufrgs.br/, "Comandos especiais e administrativos", indicada pelo usuário) permite, sem root:
`cpufreq-set`/`cpufreq-info` (governor e frequência; restabelecidos no início de cada alocação), escrita em
`/sys/devices/system/cpu/cpufreq/boost`, `sudo /sbin/sysctl kernel.numa_balancing=0|1` e, dentro de um job Slurm,
`gpu_control <mem> <gráfico> | <gráfico> | auto` (trava de clocks; liga o persistence mode) e
`gpu_powerlimit <W> [gpu] | auto` (limite de potência), ambos desfeitos pelo epilog do job. Pares de clock não
aceitos são descartados em silêncio pelo driver (exemplo da página: L40S só aceita memória 9001 ou 405 MHz).
- `hpc_controls.sh` ganhou o backend `pcad` (escolhido automaticamente quando `gpu_control` existe), as opções
  `--gpu-power-limit-w` e `--numa-balancing`, o subcomando `clocks` (pares aceitos) e a validação prévia do clock
  pedido contra `nvidia-smi --query-supported-clocks` (recusa sem alterar nada). `--dry-run` não grava mais o
  arquivo de estado. Estado em `status`: `kernel.numa_balancing`, limites de potência e `controls.backend`.
- A trava não pode ser lida de volta: `controls.expect_sm_clock_mhz` da plataforma faz o runner conferir, em cada
  execução, o clock SM mínimo e máximo da região medida (`sm_clock_as_expected` em `runs.csv`; também na análise).
- `campaign.sbatch` aplica `controls.apply` da plataforma no nó, fora do contêiner, e restaura ao sair (trap).
- Plataformas `experiments/platforms/pcad-{tupi,poti,grace}.json`: CPU na frequência base sem boost (grace também
  sem balanceamento de NUMA), política `record` até validar o `apply` no nó. **Pendente:** escolher a trava de clock
  de cada GPU pelo procedimento de `environment/README.md` §4.4 (diagnóstico de interferência e regime de clock) e
  passar a política a `require`.

**Atualização 07/11/2026 — sessão isolada local IMPLEMENTADA (pedido do usuário: "o mais isolada e correta
possível, sem interferência"; aprovação humana pendente).** Os mecanismos de estabilização locais e os do PCAD são
diferentes, e o código os separa (observação do usuário): localmente, com root, `environment/isolated_session.sh`
(backend `sysfs`; recusa rodar onde houver `gpu_control`); no PCAD, sem root, `campaign.sbatch` com o backend `pcad`
(seção 6 da página do cluster, conferida de novo em 07/11: `cpufreq-set`, arquivo de boost, `sysctl` de NUMA,
`gpu_control` e `gpu_powerlimit` dentro do job; nada sobre C-states, SMT, interrupções, cgroups ou modo exclusivo).
A sessão local aplica: CPU na frequência base sem boost, estados ociosos > 1 e SMT desligados; reserva das CPUs de
medição (`systemctl set-property --runtime ... AllowedCPUs` em `system.slice`, `user.slice` e `init.scope`; afinidade
de todas as interrupções movida para as outras CPUs; irqbalance parado); GPU em persistence mode e
`EXCLUSIVE_PROCESS`; trava de clock escolhida e verificada pela sonda; opcionalmente o ambiente gráfico parado
(`systemctl isolate multi-user.target`, a partir de um console de texto). Os passos sem root rodam como o usuário,
num escopo do systemd com todas as CPUs; a suíte de testes roda antes do modo exclusivo (que o compute-sanitizer
pode não suportar). A plataforma da sessão exige os controles (`require`), a trava observada e as CPUs de medição.
**Sonda de clock (`experiments/runner/clock_probe.py`):** cargas mais pesadas (FP64 e FP32 dos maiores workloads)
sem trava; trava = maior clock aceito, com o maior clock de memória, abaixo do menor clock SM sustentado menos 30
MHz; verificação com a trava aplicada (clock constante a até 15 MHz e nenhum motivo de potência ou temperatura),
tentando clocks menores se falhar. Teste da ferramenta na RTX 3070, sem trava e sem isolamento (não é resultado):
HotSpot3D 1024×1024×32 a 1965–1980 MHz; Fletcher 244³ FP64 (40 s de região) a 1950–1965 MHz; Fletcher FP32 caiu
para 1875 MHz com limite de potência (220 W) → trava sugerida 1845 MHz com a memória em 7001 MHz.

**Atualização 08/11/2026 — 1ª sessão isolada executada pelo usuário (sudo, console de texto, `--stop-display`):**
`data/raw/session_pedrorigon_20261108T021642Z/`, com a campanha e o diagnóstico da sessão, descartados a pedido do
usuário depois da análise abaixo (os valores citados ficam como observação). Funcionou e foi verificado: ambiente gráfico
parado, irqbalance parado, CPU na frequência base sem boost, estados ociosos > 1 e SMT desligados, CPUs de medição
4 e 5 reservadas (30 interrupções movidas para 0-3; 14 fixas por CPU), build e 13/13 testes, GPU em modo
exclusivo, trava de 1800 MHz escolhida pela sonda e verificada constante sob carga; controles exigidos pela
campanha conferidos sem divergência no início e no fim; árvore e build limpos no mesmo commit; restauração
completa (estado antes = depois, inclusive interrupções, cgroups e ambiente gráfico). Problemas: (1) o FP64 do
Fletcher em 344³ faltou memória no aquecimento (DIFF-22); (2) o HotSpot3D E5M2 em 1024×1024×32 bateu no limite de
potência (220 W) e rodou a 1755-1770 MHz, abaixo da trava, porque a sonda só testava FP64 e FP32 (DIFF-23); (3) por
causa da falha, `campaign.sbatch` parou antes dos limites de erro. Corrigidos: aquecimento do Fletcher sobre os
próprios campos; sonda com todas as estratégias e o HotSpot3D com 4x os passos; limites de erro executados mesmo com
linhas falhas. O piloto deve ser refeito com o código corrigido. Efeito do isolamento no diagnóstico de
interferência (12 execuções, vídeo parado, trava de 1800 MHz): nenhum passo acima do dobro da mediana (contra
150-295 por segundo com o vídeo ligado, DEC-012), excesso de 0,26-0,53% do tempo de kernels (contra 9-20%), clock
SM constante em 1800 MHz e razão início/regime 1,000-1,007 mesmo sem aquecimento (contra 1,13, DEC-020).

**Atualização 08/11/2026 — 2ª tentativa, sem dados (duas sessões simultâneas; DIFF-24):** pelo journal do sistema,
o comando foi iniciado no tty3 às 02:53:24 UTC e, 26 s depois, de novo no tty1: ao parar o gdm, a 1ª sessão deixou o
tty1 com uma tela de login. As duas compilaram e rodaram a suíte ao mesmo tempo, no mesmo build; na 1ª,
`test_hotspot3d_cpu_bitwise` falhou (concorrência) e ela restaurou o estado; ao religar o gdm
(`Conflicts=getty@tty1.service`), encerrou o login do tty1, e a 2ª sessão, com SIGHUP, restaurou as cópias que tinha
salvado — os valores já alterados pela 1ª. Resíduo: `/proc/irq/default_smp_affinity` em 033 e 11 interrupções
legadas (1, 3-6, 10-15) nas CPUs 0-1,4-5 (originais fff e 0-11, pela cópia da 1ª sessão); o restante conferido como
restaurado. Nenhuma campanha rodou; os registros (só logs e cópias de estado,
`data/raw/session_pedrorigon_20261108T025324Z/` e `..._025350Z/`) foram descartados a pedido do usuário depois
desta análise. O journal mostrou também que
`systemctl isolate multi-user.target` inicia os serviços inativos desse alvo: um runner de CI (GitHub Actions)
habilitado na máquina (falhou só porque o registro tinha expirado), o anacron e o thermald. Corrigido: uma sessão
por vez (trava em `/run/lock`); recusa começar com estado não restaurado de sessão anterior ou no console que o
gerenciador de vídeo ocupa ao voltar; só o gerenciador de vídeo é parado (`systemctl stop display-manager.service`)
e religado por último, depois do registro; volta ao console da sessão (`chvt`); registro imune à queda do console.

**Atualização 08/11/2026 — 3ª sessão isolada, completa (piloto, replicação 1, commit `a822868`):**
`data/raw/session_pedrorigon_20261108T031616Z/`, `precision_study_pedrorigon_20261108T032842Z/`,
`interference_pedrorigon_20261108T032756Z/` e `error_limits_pedrorigon_20261108T033732Z/`. Verificado: 13/13 testes;
30/30 linhas `ok` na 1ª tentativa, sem processos concorrentes; manifestos conferidos; árvore e build limpos no mesmo
commit; controles exigidos conforme o esperado; as 11 verificações de integridade da Fase 2 passam (a de determinismo
entre replicações é trivial com uma replicação; o FP64 repetiu a referência bit a bit); restauração completa. A sonda,
agora com todas as estratégias, escolheu 1665 MHz (antes 1800): o FP8 E5M2 no HotSpot3D caiu a 1695-1725 MHz com o
limite de potência; com a trava, clock constante nas 15 execuções da verificação e nas 30 da campanha, sem razão de
limitação registrada e potência máxima de 195 W. Diagnóstico de interferência (12 execuções, vídeo parado): nenhum
passo acima do dobro da mediana, excesso total de 0,07-0,79% e razão início/regime de 1,000-1,006. No journal, durante
a sessão: tarefas do cron e um serviço de usuário alheio ao projeto em laço de reinício a cada ~2,5 s (já ocorria com
o vídeo ligado), todos fora das CPUs de medição e sem processo de computação na GPU.
**Observações de piloto (n = 1 por célula, sem intervalo de confiança; não são resultados finais):** em relação ao
FP64, FP32 acelera 9,9-11,1× no Fletcher e 2,3-2,5× no HotSpot3D; as estratégias de 16 bits, 13,8-15,0× e 4,8×.
Fletcher: FP32 atende aos dois critérios; `fp16s` fica abaixo do limite de discretização (L2 relativo de 0,0078 e
0,0056, limites de 0,011 e 0,010) e atende à versão global do critério do `compare_fp.py` (0,027 e 0,024), mas não à
por plano (1,0; DIFF-18, DEC-024 pendente); `bf16s` excede o limite (0,067 e 0,047); `bf16` diverge sem valores não
finitos (L2 relativo de 131 em 344³ e 300 passos e de 1,7e5 em 244³ e 500 passos, contra 0,33 em 48³ e 100 passos):
compatível com instabilidade numérica, causa **não confirmada**. HotSpot3D: só o FP64 atende aos critérios; o FP32 já
excede 0,001 K (0,0044 e 0,083 K) e o limite de discretização; 16 e 8 bits estagnam, com erro máximo de 37-107 K.
**A investigar:** no HotSpot3D 1024×1024×32, FP16, BF16 e FP8 E5M2 têm a mesma vazão (~67 G atualizações/s) com ocupação
da banda de pico de 93% e 46% (ver o piloto no tupi5 abaixo; confirmação exige contadores, DEC-027).

**Atualização 08/11/2026 — piloto no tupi5 (RTX 4090, job do usuário, commit `4aeefe9`, sem trava de clock):**
`data/raw/session_tupi5_20261108T143530Z/`, `precision_study_tupi5_20261108T144250Z/`,
`interference_tupi5_20261108T144210Z/` e `error_limits_tupi5_20261108T145231Z/`; valida a sessão no PCAD
(`environment/pcad_session.sh`), não é campanha final. 13/13 testes no contêiner; 30/30 linhas `ok`; 11/11 verificações
da Fase 2; clock de 2775-2805 MHz, sem razão de limitação, potência máxima de 404 W; nenhum pico de interferência. A
trava falhou (DIFF-28). **Os erros são os mesmos da RTX 3070 em todas as estratégias**, inclusive o FP8 com conversão em
hardware no sm_89 (L2 relativo com os três algarismos relatados). Observação de piloto sobre a dúvida acima: na RTX 4090,
FP32 e FP16 ficam em 92-93% da banda de pico (76 e 151 G/s) e o FP8, em 79% (258 G/s), o que aponta a DRAM como limite do
FP16 e o cálculo como limite do FP8 emulado na RTX 3070, e a igualdade de vazão ali como coincidência (hipótese, sem
contadores). No HotSpot3D 512×512×8, o estado cabe no L2 de 72 MiB da RTX 4090 (`ws_l2_ratio` de 0,08 a 0,67), o que não vale para
a RTX 3070: a comparação entre GPUs deve considerar isso.

**Atualização 08/11/2026 — desenho inteiro no tupi5 (RTX 4090, job do usuário, commit `4d9d26d`):**
`data/raw/session_tupi5_20261108T150323Z/`, `precision_study_tupi5_20261108T151205Z/`,
`interference_tupi5_20261108T151124Z/` e `error_limits_tupi5_20261108T174523Z/`; relatório por
`analysis/precision_tradeoff.Rmd`, com tabelas e figuras em `results/precision_study_tupi5_20261108T151205Z/`. Dados
**aguardando validação do usuário** (por isso ainda fora do Git). Verificado: 13/13 testes no contêiner; 600/600 linhas `ok` na
1ª tentativa, sem contaminação; manifestos conferidos no nó e depois da cópia; árvore e build limpos no mesmo commit; 12/12
verificações de integridade; estado final único por célula nas 20 replicações; SM constante em 2760 MHz nas 600 execuções,
sem razão de limitação, e memória constante em 10251 MHz (só a trava gráfica, DIFF-28); CPU em 3,2 GHz sem boost, com
governor performance e CPUs de medição 13 e 15; nenhum pico no diagnóstico de interferência, razão início/regime de
0,996-1,004; controles restaurados. Nó mantido alocado a pedido do usuário.
**Dispersão:** CV mediano de 0,04% no tempo de kernels. Deriva ao longo da campanha de no máximo 0,34% (fora das três células
abaixo). Três células do HotSpot3D 512×512×8 têm CV maior: `fp8e4m3s` (3,2%), `fp8e5m2s` (3,5%) e `fp16a32` (1,6%). As
duas de FP8 têm dois modos, em torno de 114 e 122 ms. O tempo da região acompanha o do aquecimento por lançamento do mesmo processo
(r de 0,92, 0,81 e 0,66), o que indica uma propriedade do processo inteiro, e não um evento durante a medição; a causa **não foi
determinada** (hipótese: alocação física). Também há picos isolados de `alloc` e `free` (até 54 ms), fora da região de kernels,
que alargam o IC do tempo total nos workloads curtos: valores sinalizados, não removidos.
**Estados entre GPUs:** idênticos bit a bit à RTX 3070 (piloto local) em 29 das 30 células, inclusive todo o Fletcher e o
FP8 E4M3 com conversão em hardware no sm_89 e emulada no sm_86. Exceção: `fp8e5m2s` em 1024×1024×32, com L2 relativo de
0,166257111506 nas duas GPUs (diferença de 6e-14), sem causa determinada.
**Resultados na RTX 4090 (n = 20, IC 95% de ±0,01 na maioria e de até ±0,10 nas células com modos; região de kernels):**
speedup sobre o FP64 de 9,0-10,1× (FP32), 10,4-11,4× (`fp16s`), 10,3-11,3× (`bf16s`) e 11,8-12,0× (`bf16`) no Fletcher;
2,05× (FP32), 4,04-4,06× (16 bits) e 6,92× (FP8) no HotSpot3D 1024×1024×32; 4,76×, 5,60-6,10× e 6,03-6,06× no 512×512×8.
Sobre o FP32, `fp16s` acelera 1,13-1,16× e reduz a memória alocada em 13% no Fletcher 344³ (3397 para 2944 MB). Com o critério da
DEC-024, FP32 e `fp16s` são os únicos que atendem no Fletcher; `bf16` diverge. No HotSpot3D, só o FP64 atende (FP32: erro
máximo de 0,0044 e 0,083 K, contra 0,001 K; 16 e 8 bits: 37-107 K). Na região de kernels do HotSpot3D 1024×1024×32, FP64, FP32 e
16 bits ficam em 91-93% da banda de pico e FP8 em 78%, o que aponta a DRAM como limite (hipótese sem contadores; DEC-027).
**Pendente:** interpretação escrita no Rmd; validação pelo usuário; tráfego de DRAM (contadores liberados no tupi5:
`RmProfilingAdminOnly: 0`); causa da divergência do `bf16` e dos dois modos; L40S (Etapa 1, imagem aarch64 por construir).

### DEC-022 — Descarte dos dados exploratórios locais de 31/10/2026
**Status:** RESOLVIDO (decisão do usuário, 31/10/2026: "se não são os finais pode limpar").
**Dados descartados:** as 9 campanhas de `data/raw/` (pilotos v1 e v2, 4 evoluções do erro, 3 diagnósticos de
interferência; ~12 MB de texto) e as saídas derivadas em `results/` (~3,5 MB), nunca versionadas.
**Por que não eram finais:** (1) código não versionado no momento da coleta (commit base `536c6a9` com árvore
modificada; o código commitado depois difere em partes não numéricas); (2) GPU local que controla dois monitores,
com interferência de 9–20% do tempo de kernels (DEC-012); (3) controles de hardware não aplicados (governor
`schedutil`, boost ligado, persistence desligado, modo `Default`; DEC-021); (4) toolchain do sistema, não o
ambiente Nix (DEC-018); (5) o piloto v1, as duas primeiras evoluções e os dois primeiros diagnósticos são anteriores
ao protocolo de aquecimento (DEC-020).
**O que permanece:** os valores observados citados em DEC-008, DEC-009, DEC-012, DEC-020 e no ledger, como registro
exploratório das decisões (sem os dados brutos que os sustentavam). Conflito com a regra de preservar dados brutos do
`AGENTS.md` resolvido pela decisão explícita do usuário, registrada aqui.
**Como regenerar:** tudo a partir do código versionado: desenhos `hotspot3d_pilot.R` e `hotspot3d_pilot_v2.R`,
`interference_check.py` (níveis de aquecimento 0 e 1000 ms reproduzem o problema e a correção da DEC-020) e
`accuracy_evolution.py` (comandos em `environment/README.md` §4).
**Atualização 07/11/2026:** a primeira execução local (piloto do desenho principal, iniciada às 22:43 sem os
controles de hardware, pois exigem root) foi interrompida e seus dados (`data/raw/precision_study_*` e
`interference_*`, ~880 MB) removidos a pedido do usuário, que vai rodar a sessão isolada com sudo.
**Próximo passo:** resultados preliminares da Etapa 2 (critério RESULTS) a partir de campanhas com árvore limpa, no
ambiente Nix e com os controles aplicados via `sudo environment/hpc_controls.sh apply` (política `require`), ou no
PCAD.

### DEC-023 — Memória de host das transferências
**Status:** IMPLEMENTADO (aprovação humana pendente). **Data:** 31/10/2026.
**Contexto:** o HotSpot3D original usa memória paginável (`malloc`) nas cópias H2D/D2H, que entram no tempo total.
**Decisão:** no HotSpot3D adaptado, memória fixada (`cudaMallocHost`) por padrão, com `--host-memory pageable`
para reproduzir o original; registrada em `config.host_memory` e na plataforma (`host_memory`). Justificativa:
cópias de memória fixada não passam pelo buffer intermediário do driver e variam menos com o estado da memória do
host. O Fletcher mantém a memória do original (o modelo é construído em vetores do host). Estados finais idênticos
bit a bit entre as duas opções (`test_hotspot3d_modes`). Comparações de tempo total entre aplicações não são
feitas (DEC-025). **Atenção:** a alocação da memória fixada (`cudaMallocHost`) acontece na preparação da entrada,
registrada em `input_prep_s` e fora de `time_total_s`; numa comparação fixada × paginável, esse custo deve ser
somado, ou o ganho das cópias fica superestimado.

### DEC-024 — Limites de erro das estratégias de precisão
**Status:** IMPLEMENTADO (ferramenta e análise); critério principal do Fletcher **DECIDIDO em 08/11/2026** (ver o fim
desta seção). **Data:** 31/10/2026. **Origem:** pedido do usuário ("limites de erro justificados"; docs/05 §5.2 pede
limites derivados da discretização e do caso, não um limite universal).
**Dois limites por workload:**
1. **Tolerância declarada pela aplicação.** HotSpot3D: `PRECISION 0.001` ("required precision in degrees",
   `3D.cu:16` do Rodinia), usada no próprio original para fixar dt (a maior elevação de temperatura por passo é
   0,001 K): erro máximo absoluto ≤ 0,001 K. Fletcher: `scripts/compare_fp.py` do projeto original, tolerância
   padrão 0,1 relativa ao maior |referência| acumulado por plano z (`max_abs_error_rel_running_plane_max` ≤ 0,1).
2. **Limite de discretização.** O erro de precisão não deve passar de 10% do erro de truncamento temporal da
   própria referência FP64 (o arredondamento não altera materialmente a solução discretizada).
   `experiments/runner/error_limits.py` executa a referência FP64 com dt, dt/2 e dt/4 até o mesmo tempo físico e
   compara os pares consecutivos; a Fase 2 calcula a ordem observada p = log2(d₀₁/d₁₂) e a extrapolação de Richardson
   e₀ ≈ d₀₁·2^p/(2^p − 1) (L2 relativo). A diferença temporal é um limite inferior do erro de discretização (o
   espacial não entra), o que torna o critério conservador.
**Fletcher, escala da fonte (VERIFICADO):** a fonte é somada ao campo a cada passo sem o fator dt²
(`kernel_insert_source`), o que equivale a uma força s(t)/dt²; com dt/2 a amplitude quadruplica. O fator de ajuste
ótimo entre dt e dt/2 foi 4,003 (3,997 entre dt/2 e dt/4) em 48³: o estado mais fino é comparado dividido por 4
(exato em binário). A razão d₀₁/d₁₂ foi 2,50 (ordem observada 1,32, entre a ordem 2 do salto de rã e a ordem 1 da
fonte amostrada um passo antes) — por isso a ordem observada, e não a teórica, na extrapolação. No HotSpot3D a
razão foi 2,00 (Euler explícito, ordem 1). O erro máximo do Fletcher é dominado pelo ponto da fonte (singular), que
não converge: os limites usam a norma L2.
**Critério principal do Fletcher (pendente até 08/11/2026):** o critério de `compare_fp.py`, como implementado (máximo acumulado
por plano), reprova o armazenamento FP16 nos dados de fumaça (1,06) por causa dos planos à frente da onda, onde os
valores são quase nulos (DEC-010); com o máximo global de |referência|, o mesmo estado fica em 0,005. A análise
(`analysis/precision_tradeoff.Rmd`) relata os dois e o limite de discretização. **Observação de fumaça (não é resultado):** no HotSpot3D pequeno (128×128×8,
200 passos), o próprio FP32 ficou acima de 0,001 K (erro máximo 0,0028 K, dominado pelo arredondamento dos
coeficientes) e praticamente sobre o limite de discretização; os workloads finais dirão se o mesmo ocorre neles.
**Decisão de 08/11/2026 (recomendação aceita pelo usuário: "Pode fazer tudo que é necessário"):** no Fletcher, o
critério principal é o limite de discretização junto com a tolerância 0,1 de `compare_fp.py` relativa ao máximo
global de |referência| (`ok_app`). A versão por plano, como o original a implementa, continua relatada
(`ok_app_plane`), mas não decide: é dominada por planos quase nulos à frente da onda (DIFF-18). No piloto local,
`fp16s` ficou em 1,0 por plano e em 0,024-0,027 global.

### DEC-025 — Amostra e vazão (MSamples/s)
**Status:** IMPLEMENTADO (aprovação humana pendente). **Data:** 31/10/2026. **Origem:** docs/05 §2.4 [PENDENTE].
**Decisão:** amostra = ponto atualizado pelo kernel de passo de tempo, por passo (`config.cell_updates`). HotSpot3D:
todas as células (nx·ny·nz·passos). Fletcher: (sx − 2·borda)(sy − 2·borda)(sz − 2·borda)·passos, a malha sem a
borda do estêncil e com a zona de absorção, que é atualizada — a mesma contagem do GSamples/s do original
(`model.cpp`). Nenhuma atualização inexistente de preenchimento entra. Vazão principal: `cell_updates / (10⁶ ·
time_total_s)` (denominador da Etapa 1, slide 9); secundária: com `kernel_region_s`, comparável ao GSamples/s do
original (que usa o tempo de propagação). O trabalho por amostra difere entre as aplicações (7 pontos e 1 campo no
HotSpot3D; estêncil de 8ª ordem com derivadas cruzadas e 2 campos no Fletcher): vazões não são comparadas entre
aplicações, como pede docs/05.

### DEC-026 — Rastreabilidade das campanhas: árvore limpa e identidade do ambiente
**Status:** IMPLEMENTADO (pedido do usuário; aprovação humana pendente). **Data:** 31/10/2026.
- "Sujo" passou a incluir arquivos não versionados (um fonte novo também entra no build), exceto as saídas `data/`
  e `results/`, no build (`cmake/write_git_info.cmake`), no runner e no inventário (`collect_env.sh`).
- `require_clean_git: true` (padrão das plataformas): a campanha só começa com a árvore limpa e o build feito a
  partir do commit atual (`generated/git_info.hpp`); senão, nada é criado.
- `campaign.json` registra `git` (commit, alterações), `build_git`, `environment` (SHA-256 de `flake.nix` e
  `flake.lock`, revisão e `narHash` do nixpkgs, `IN_NIX_SHELL`, `STENCIL_ENV_TAG`, `STENCIL_IMAGE`, contêiner), o
  SHA-256 de cada binário usado e, por sessão, o estado da árvore; uma retomada exige o mesmo runner e os mesmos
  binários. Runner v3.

### DEC-027 — Memória e movimentação de dados
**Status:** IMPLEMENTADO (pedido do usuário em 07/11/2026; aprovação humana pendente); profiling da DRAM
implementado e **não executado** (contadores restritos a administradores).
**Já registrado antes (DEC-007, DEC-008):** memória alocada pela aplicação (`app_device_bytes`, soma das
alocações), `cudaMemGetInfo` antes e depois da alocação (consumo real, com a granularidade do alocador), memória
NVML do dispositivo e do processo a cada 20 ms, bytes e tempos de H2D e D2H (eventos CUDA), alocação e liberação
(relógio do host), tudo por execução.
**Acrescentado:**
- Memória do host: `host_pinned_bytes` (memória fixada pelo programa), `host_buffer_bytes` (HotSpot3D: buffers
  das cópias), `host_model_bytes` (Fletcher: modelo no host, liberado após o envio) e `host_rss_peak_bytes`
  (pico residente do processo, `/proc/self/status`), em `result.json` e `runs.csv`.
- Tráfego mínimo de memória global por ponto e passo, declarado por cada programa (`min_bytes_per_update`): 3 ×
  armazenamento no HotSpot3D (T e P lidos, T escrito); 6 × campo + 10 × modelo no Fletcher (wc e wp lidos, wp
  escrito, 10 coeficientes). A análise calcula a banda efetiva (tráfego mínimo × pontos ÷ região de kernels) e a
  fração do pico teórico (2 × clock de memória observado na região medida × largura do barramento; DIFF-29). Fração > 1
  indica conjunto de trabalho servido pelo L2 entre passos (dado de fumaça: 129% com o conjunto em 0,75 × L2),
  por isso a análise mostra `ws_l2_ratio`; os workloads de medição são muito maiores que o L2.
- Análise: banda das cópias (GB/s), fração do tempo total em cópias e em alocação/liberação, redução de memória
  em relação ao FP64 nas duas contagens (aplicação e pico NVML, que inclui o contexto e fica perto de zero),
  utilização NVML e memória do host (`analysis/precision_tradeoff.Rmd`, seção "Movimentação de dados e memória").
- Cópias periódicas do Fletcher: DEC-019.
- `experiments/runner/kernel_profile.py`: passada separada com o Nsight Compute (cada lançamento é repetido para
  ler os contadores; as durações não substituem as das campanhas): bytes lidos e escritos na DRAM, tráfego e acerto
  do L2, % do pico de DRAM e de SM, ocupação, registradores; a análise divide pelo tráfego mínimo (parâmetro
  `profile`). **Limitação verificada:** nesta máquina o driver restringe os contadores a administradores
  (`RmProfilingAdminOnly: 1`; `ERR_NVGPUCTRPERM`, inclusive para métricas só de lançamento). A ferramenta registra a
  falha (`counter_permission_denied`) sem estimar nada; a leitura do CSV foi testada só com o formato documentado
  (`test_kernel_profile_parse`). Para executar: administrador habilita o acesso (opção
  `NVreg_RestrictProfilingToAdminUsers=0` do módulo nvidia) ou execução como root numa máquina própria; no PCAD,
  pedir à administração.

### DEC-028 — Estratégias estendidas e varredura de malhas cúbicas
**Status:** IMPLEMENTADO E TESTADO (pedidos do usuário em 08/11/2026; aprovação humana pendente). Campanhas no tupi5 em
andamento em 08/11; os dados ainda não foram validados pelo usuário.
**Pedidos:** "uma gama bem maior de estratégias" (fp8, fp5 e outras, "ozark scheme", entendido como esquema de Ozaki), malhas
cúbicas 120³, 152³, ... (+32) "até não ter mais espaço na GPU" e, depois, o mesmo número de estratégias no Fletcher.
**Catálogo completo:** `docs/07-catalogo-estrategias-metricas.md` (42 no HotSpot3D, 38 no Fletcher), gerado do que os programas
registram. **Sempre:** armazenar em poucos bits não é calcular em poucos bits; o cálculo dessas estratégias é em FP32.

**HotSpot3D.**
- *Forma de incremento* (sufixo `d`): T' = T + Σ c_k (T_k − T) + c_t (T_amb − T) + sdc·P. É a mesma discretização, reescrita para
  o incremento não se perder na soma com T. Não muda a física.
- *Escala estática*: faixa invariante calculada antes da execução, L = min(T0min, amb + sdc·Pmin/ct) e H = max(T0max, amb +
  sdc·Pmax/ct). Fator limitado a 2^14 porque o BF16 estourava (DIFF-31).
- *Formatos*: FP32, FP16, BF16, E4M3, E5M2, E3M3, E2M3, E3M2, E2M2, E3M1, E2M1, ponto fixo de 32 a 4 bits. Os de menos de 8 bits são
  em software (`src/common/lowbit_float.hpp`), guardados em um byte: a redução de memória real é a de um byte, não a do nome.
- *Arredondamento estocástico* (sufixo `sr`; Croci e Giles, 2022): sorteio por hash de (célula, passo), reprodutível bit a bit.
- *Esquema de Ozaki* (`oz64`; Ozaki et al., 2012): 6 fatias de 10 bits, produtos parciais exatos em FP32, soma inteira de 64 bits,
  um arredondamento para FP64, sem instrução FP64 no kernel (conferido no PTX; DIFF-34). Tensor Cores não são usados: a API WMMA
  de `mma.h` não tem FP8, e uma atualização de estêncil não é um produto de matrizes densas.

**Fletcher.**
- Campo FP8 com conversão nativa (`fp8e4m3s`, `fp8e5m2s`), modelo BF16 (`fp32mbf16`, `fp16smbf16`, `bf16smbf16`) e sorteio (`fp16ssr`, `bf16ssr`).
- Campo com escala estática (sufixo `z`) em E4M3 a E2M1, com e sem sorteio, e ponto fixo de 32 a 4 bits. O limite é a amplitude
  medida na referência (`kFieldAmplitude` = 8, conferida no teste): diferente do HotSpot3D, a onda não tem região invariante.
- `dw32`: FP64 emulado por pares de FP32 (Joldes, Muller e Popescu, 2017). **É aritmética de pares, não o esquema de Ozaki.** Exige
  `-fmad=false` (DIFF-32).
- **Ficaram de fora, com motivo:** FP16 no cálculo ou no modelo (v2px ≈ 1,3e7 acima do maior FP16; ver DEC-004) e a forma de
  incremento (a equação de onda de segunda ordem não tem a mesma estrutura). **Esquema de Ozaki no Fletcher: não implementado;
  pendente de decisão do usuário.**

**Varredura.** `workloads/generate_cubic.py` gera os catálogos. HotSpot3D: N = 120 ... 3000, 4e10 atualizações por execução (10 passos
no mínimo); a partir de N = 1208, c_c < 0 e `dt_scale` = 0,9/perda mantém a estabilidade. Fletcher: N ≤ 1400, 500 passos. Desenhos:
`precision_cubic.R` (`--set core` e `--set fletcher-extended`), com blocos completos em sequência e, por decisão minha, **3
replicações em vez das 20 da Etapa 1** (CV mediano de 0,04% na campanha anterior). **Decisão pendente do usuário**, com os histogramas
da DEC-029 como complemento. Quem não cabe: recusa antes de construir o modelo, código 5, `resource_unavailable` (não é falha).
**Trava:** 2535 MHz em todas as campanhas da varredura, medida pela sonda com todas as estratégias: os kernels em software com sorteio
atingem o limite de 500 W (pico de 514 W), e a trava da campanha anterior, de 2760 MHz, não se sustentaria.
**Escolhas registradas:** `Precision::stochastic` por política, `kernel_local_bytes` = 0 em todas as estratégias, e referência FP64 onde cabe.
**Testes:** `test_hotspot3d_extended` (144), `test_fletcher_extended` (71), `test_fletcher_modes` (39), `test_fletcher_physics` (14),
`test_fletcher_fp32_pristine` (26), sanitizadores (72 e 72), `minifloat_check`. Execuções em 08/11 no tupi5.

### DEC-029 — Propagação por estratégia: amostras do campo, vídeos e histogramas
**Status:** IMPLEMENTADO (pedido do usuário em 08/11/2026; aprovação humana pendente). Só com dados medidos.
**Pedido:** figura da propagação com os valores, outra com a diferença entre valores, "como se fosse um vídeo [...] mostrando a onda se
propagando em 3D e 2D, um para cada precisão", histograma "de performance e variação da precisão para cada uma das precisões".
**Fase 1.** `--state-every K --state-stride S` (só em `--mode validate`, recusado em benchmark, com `timing_comparable` = false) grava
os planos xy, xz e yz pela fonte e o volume interior no tipo do estado final (FP64 para `fp64` e `dw32`, FP32 nas demais, decodificado).
`test_fletcher_modes` confere que o estado final não muda e que os pontos da última amostra são os do estado final.
`experiments/runner/run_propagation.py` executa todas as estratégias, com hashes em `states.sha256`.
**Malha.** `fl-tti-c248-a16-t0.5`: a frente percorre cerca de 120 pontos em 0,5 s (3000 m/s, Δx = 12,5 m), e o interior tem 124 de cada lado
da fonte: a onda inteira cabe no vídeo. K = 5 dá 100 quadros; S = 2 dá um volume de 124³.
**Fase 2.** `analysis/render_propagation.py` (vídeos), `analysis/propagation_figures.R` (figuras do artigo e erro por ponto) e
`analysis/performance_histograms.R`. Escalas de cor fixas na campanha: a mesma cor é o mesmo valor em qualquer estratégia. Não finitos
em magenta. Vídeo e figura usam só amostras; a vista 3D é composição volumétrica em software, com um octante removido e um deslocamento
fixo na projeção dos voxels (só visual: não entra em nenhum número).
**"Variação da precisão":** entendida como a distribuição do erro por ponto, log10 |p − p_FP64|, no instante final. A confirmar com o usuário.
**Histogramas de desempenho.** Vazão entre replicações, sem excluir pontos. Três replicações não formam histograma, por isso
`precision_histogram.R`: as 80 combinações em `hs3d-c248` e `fl-tti-c248-a16-t0.5`, em 20 blocos completos (DEC-030).
**Não versionados:** amostras `.bin` (já no `.gitignore`) e vídeos `.mp4`, regeneráveis pelo código.
**Pendente:** vídeos do HotSpot3D (o programa já grava checkpoints; falta o executor e o renderizador lerem esses formatos).
**Ordem no nó.** Para caber na alocação, a C1 fica parada (SIGSTOP entre linhas) enquanto rodam a propagação, a C2 e os histogramas, e depois
continua. As pausas ficam em `operator_pauses.log`, copiado para a sessão bruta. Ver DIFF-35. A fila mudou depois: ver DEC-030.

### DEC-030 — Só as malhas que todas as estratégias alcançam, no que ainda não rodou
**Status:** DECISÃO DO USUÁRIO em 08/11/2026, às 19:15 (opção B), aplicada às 19:18. Dados ainda não validados.
**Motivo do usuário:** não faz sentido comparar, por exemplo, FP5 numa malha em que FP32 ou FP64 não rodam. A referência do erro só existe
onde o FP64 cabe. **Substitui**, para o que ainda não tinha rodado, o pedido de ir "até não ter mais espaço na GPU" (DEC-028).
**Limites:** N ≤ 984 no HotSpot3D e N ≤ 536 no Fletcher, mais os workloads do estudo principal. No Fletcher, o FP64 foi recusado em 568³ (medido).
No HotSpot3D, ver DIFF-36.
**Como foi feito:** `experiments/design/continue_campaign.py` gera, a partir do desenho original e do `runs.csv`, um desenho com as linhas que
faltam, na mesma ordem aleatória, sem as retiradas; `source_run_order` guarda o número original. As linhas retiradas ficam em `<id>.cut.csv`.
O `--resume` recusa um desenho alterado, então a continuação é uma campanha nova, com o mesmo commit, os mesmos binários e a mesma trava:
- C2: `precision_cubic_fletcher_ext_tupi5_20261108T194246Z` (537 linhas) continua em `precision_cubic_fletcher_ext_cont_tupi5_20261108T221831Z`;
- C1: `precision_cubic_24564mib_tupi5_20261108T190405Z` (204 linhas) continua em `precision_cubic_24564mib_cont_tupi5_20261108T221831Z`;
- histogramas: `precision_histogram_c248_tupi5_20261108T221831Z`, com 20 replicações em vez de 12.
A análise precisa juntar cada campanha com a sua continuação. As referências FP64 foram reaproveitadas por ligação física, sem recálculo.
**Conferido na aplicação:** 0 linhas repetidas; registradas + a executar + retiradas = desenho inteiro (C2: 537 + 559 + 229 = 1325; C1: 204 + 4245 +
3383 = 7832); `runs.csv` da C1 com o mesmo hash antes e depois; nenhum processo medido ativo na parada, feita logo após gravar uma linha; nada apagado.
**Fila:** C2 réplica 1, histogramas, C1 réplica 1, C1 réplica 2, C2 réplica 2, C1 réplica 3, até 01:45. O executor antigo da C1 fica pausado até o fim,
porque encerrá-lo restauraria os controles da GPU; `guard2.sh` faz isso às 01:45. Como as campanhas interrompidas não passam pelo `finish()`, elas
não têm `MANIFEST.sha256`; há um `INTERRUPTED.txt` em cada uma.
**Consequência:** as linhas acima do limite que ainda não tinham rodado não têm vazão medida; as que já rodaram continuam nos dados, só para a
capacidade, fora da comparação. A maior malha de cada estratégia vem do cálculo de memória, conferido nas execuções; uma execução por estratégia na
maior malha (cerca de 25 min) fica como opção para o fim, se sobrar tempo.

### DEC-031 — Experimento fatorial único, por um comando sbatch
**Status:** DECISÃO DO USUÁRIO em 09/11/2026, às 00:53, com a fila anterior parada a pedido do usuário às 00:55 (548 de 559 linhas da extensão do Fletcher, réplica 3 da varredura não iniciada). Automação testada no nó; primeiro job em lote e medição real ainda não executados.
**Revisão posterior:** o usuário reduziu o conjunto completo para 15 réplicas e 13.380 execuções na DEC-037. Os números de 20 réplicas abaixo descrevem a decisão original, preservada como histórico.
**Motivo do usuário:** experimentos que façam mais sentido, com todas as métricas que não afetem o desempenho, rodando de ponta a ponta com um único `sbatch`, sem operação manual.
**O que muda em relação a E1, E2 e E3:** eles usavam travas de clock (2760 e 2535 MHz), aquecimentos (1000 e 200 ms), conjuntos de estratégias e números de réplicas diferentes, e os tempos não podiam ser comparados entre eles. Agora há um único fatorial, aplicação × estratégia × carga, em 20 blocos completos, com as mesmas condições em todas as linhas:
- HotSpot3D: 42 estratégias em N = 120, 184, 248, 312, 376, 440, 504, 536, 632, 760, 888 e 984, e nas duas cargas do Rodinia;
- Fletcher: 38 estratégias em N = 120, 184, 248, 312, 376, 440, 504 e 536;
- 892 linhas por réplica e 17.840 no total (`experiments/design/precision_factorial.R`, semente 20261110). Estimativa a partir dos tempos medidos: 45 a 50 min por réplica, cerca de 16 h, mais a acurácia.
**Aquecimento:** 500 ms em todas as linhas (DEC-020: o FP64 chegou ao regime depois de 160 a 230 ms de carga).
**Métricas novas (DEC-008), sem nenhuma chamada a mais à NVML dentro da região medida:** energia na região pela integral da potência amostrada, potência média, utilização da memória, clock de memória mínimo e máximo, temperatura média, CPU de usuário e de sistema, faltas de página, trocas de contexto e carga do host antes de cada execução. O contador de energia da NVML é lido só fora da região medida (`energy_counter_window_mj`): ele leva 1,3 ms em mediana, com picos de 42 ms, contra cerca de 25 µs das outras leituras, e na amostragem de 20 ms subiu o custo de 0,26 ms para até 7 ms por amostra, com desvios isolados no tempo total (até 40% numa linha curta). Fora da amostragem, o custo voltou a 0,19 ms em mediana, e os tempos novos ficaram iguais aos anteriores (kernels: razão de 0,998 a 1,001; total: de 0,994 a 1,000, em 7 linhas). O contador e a integral concordam no FP64 do Fletcher em 536³ (14,03 kJ em 84,5 s de janela contra 13,90 kJ em 82,7 s de região). A leitura de potência é filtrada pelo driver, o que torna a integral pouco confiável em regiões de menos de 1 s.
**Acurácia em etapa própria, antes da campanha (`accuracy_stage.py`):** limites de discretização em todas as cargas; evolução do erro com todas as estratégias do HotSpot3D, com o estado final guardado para as imagens do campo; o mesmo erro com 1.000 passos em N = 120, 248 e 504, porque na campanha de desempenho os passos caem com N e os dois efeitos se confundem; e amostras do campo de todas as estratégias do Fletcher.
**Automação (`experiments/runner/slurm/factorial.sbatch`):** confere nó, GPU, disco e imagem antes de alterar qualquer coisa; cópia de trabalho no disco local, presa a um commit; controles, build, testes e trava por `environment/pcad_session.sh`; cópias em texto para a área do usuário a cada 20 min, com `STATUS.txt`; parada entre duas linhas 25 min antes do limite do job; o mesmo comando retoma sem repetir linhas e refaz as que falharam; cinco falhas seguidas param a campanha, sem marcar como tentadas as linhas restantes.
**Testes em 09/11 no tupi5, com o conjunto `smoke`, num passo `srun` dentro do job 835632 e com `sbatch --test-only`:** 15 de 15 testes; acurácia completa; 60 de 60 linhas, com 2 réplicas completas, sem repetidas nem faltando, clock sempre na trava e erro medido nas 32 linhas da réplica 1, inclusive FP64 e emulações em 984³ e 536³; parada por USR1 entre duas linhas, com os controles restaurados; retomada com o mesmo comando. **Não testado:** um job em lote de verdade, porque o nó estava ocupado pelo próprio job, e a campanha completa.
**Limite conhecido:** se o disco local for limpo entre dois jobs, os dados em texto voltam da área de cópia, mas o executor recusa retomar, porque a recompilação do mesmo commit não é idêntica byte a byte (testado; a sessão termina com código 1, sem alterar dados, com os controles restaurados). Opções a decidir: guardar os binários na área de cópia ou aceitar o mesmo commit, conferindo os hashes dos estados finais.
**Pendente:** o primeiro job em lote, a medição real, os contadores de hardware (`ncu` existe no nó, com `RmProfilingAdminOnly` = 0, mas não está na imagem), o caderno e o texto para o novo conjunto de dados. As campanhas anteriores continuam preservadas em `data/raw/` e não se misturam com esta.

### DEC-032 — Investigação numérica e projeto de estratégias computacionais (sem implementação)
**Status:** INVESTIGAÇÃO DOCUMENTADA em 09/11/2026, a pedido do usuário; correções e novos kernels **PROPOSTOS,
NÃO IMPLEMENTADOS**. Este registro não representa aprovação humana das propostas nem revoga os dados históricos.
**Evolução posterior:** o usuário aprovou a implementação; correções, novos kernels e validação estão registrados na DEC-034. O status acima descreve a entrega da investigação antes dessa autorização.
**Escopo autorizado:** investigar divergências Fletcher/HotSpot3D, auditar armazenamento/cálculo/acumulação e pesquisar
estratégias computacionais e Tensor Cores; o usuário determinou explicitamente que nenhum código fosse alterado nesta etapa.
**Relatório:** [investigação detalhada](../report/investigacao-precisao-2026-11-09/relatorio.md), com tabelas das 38 estratégias
Fletcher e 42 HotSpot3D, figuras, fontes primárias, propostas de kernel e critérios de aceitação. Evidências e dossiês no mesmo diretório.
**[VALIDADO — análise de fontes e resultados existentes]:**
- 3.800 planos xz lidos (38 × 100 checkpoints). BF16 uniforme Fletcher perde a propriedade de derivada zero da constante:
  a soma dos pesos BF16 é +0,006195068359375. O símbolo do suboperador tem modos longos positivos; a contribuição causal
  no TTI completo ainda exige ablação GPU. Os estados gravados confirmam a divergência extrema.
- HotSpot3D FP8 absoluto 248³ usa faixa [274,386] K, que não cobre a referência final [81,0863,83,8039] K. E4M3 termina
  integralmente no limite inferior; E5M2 estagna em 298 K antes da saturação. Faixa inicial não garante cobertura da trajetória.
- O ramo `shift > 31` de `fp_encode` zera probabilidades SR representáveis. Oito contraexemplos reproduzidos diretamente
  pelo header C++ original no host; 1.644 casos RN positivos analisados separadamente, sem divergências observadas.
- Q32d tem contraexemplo de diferença fora de int32; ocorrência nas campanhas não demonstrada. Oz64 tem domínio
  positivo/faixa restrita, não aritmética IEEE FP64 geral. DW32 aproxima alta precisão por pares, com faixa FP32.
- FP8/FP4–FP7/Q atuais calculam predominantemente em FP32. A ausência de FP8 na interface WMMA tradicional não significa
  ausência de MMA FP8: a ISA oferece caminho para SM89+. Nenhuma estratégia atual usa Tensor Cores.
**[PROPOSTA]:** preservar invariantes do operador BF16; corrigir faixa e SR; validar domínios Q32/Oz64; criar contrato
numérico explícito e novos identificadores. Avaliar FP16 adimensionalizado/SIMD, ponto fixo inteiro real, escalas por bloco,
matricização separável e caminhos INT8/Ozaki I/II com kernels próprios. BF16x9/TF32 não têm ganho de pico suficiente na
RTX 4090 para justificar aceleração FP32 por simples substituição. Cada caminho exige validação numérica e custo completo.
**Verificações desta etapa:** integridade dos 50 arquivos consolidados; análise dos checkpoints e GIFs; verificações
aritméticas no host; pesquisa primária; hashes antes/depois dos 130 arquivos de fontes/testes/experimentos/build preservados.
**Não executado:** alterações em kernels/testes/runners, nova suíte GPU, ablação, profiling e benchmark tensorial.
**Critério de aceitação futuro:** mesma discretização/fonte/contornos ou mudança explicitada; erro dentro do critério
predefinido; backend/ISA comprovados; preparação/conversões/reconstrução/epílogo incluídos no tempo; comparação com o melhor
controle convencional equivalente e repetições com incerteza. Ganhos publicados de GEMM/stencils genéricos não provam ganho nestes kernels.

### DEC-033 — O experimento fatorial em outros nós do PCAD (tupi1, grace) sem mudar a tupi5
**Status:** DECISÃO DO USUÁRIO em 09/11/2026, ao aprovar a proposta que seguiu a análise de portabilidade, mais as três decisões de desenho do mesmo dia (abaixo); IMPLEMENTADO E TESTADO NESTA MÁQUINA (sem nó do PCAD); validação nos nós PENDENTE.
**Motivo:** com alocações pedidas na grace1 e na tupi1, além da tupi5, o usuário perguntou se a automação do DEC-031 rodaria nelas como na tupi5. A análise, só de leitura, mostrou três situações:
- **grace1, não rodaria:** a imagem só existe em x86_64 e nada conferia a arquitetura; a trava de 2535 MHz fica fora da faixa da L40S (390 a 2520 MHz, pela página do PCAD); `pcad-grace.json` não tem `site`.
- **tupi1, rodaria com ressalvas:** aplicaria a trava da tupi5 sem verificação sob carga, e as CPUs de fundo 16–31 não existem ali (as cópias ficariam sem fixação, sem registro).
- **Qualquer nó:**
  - a pasta comum de cópias misturaria a acurácia de dois nós rodando ao mesmo tempo (`accuracy_stage/`, `accuracy_<etapa>_a<n>/`, `COMMIT`);
  - o aviso USR1 só chega a jobs em lote;
  - os controles exigidos só eram conferidos depois da etapa de acurácia, que leva horas.

**Decisões do usuário em 09/11/2026, depois da implementação:**
1. **O nó é um fator da análise.** O mesmo desenho, com a mesma semente e a mesma ordem, roda inteiro em cada nó, então o fator nó (tupi5, tupi1, grace1) fica cruzado com estratégia, carga e réplica; as réplicas são blocos dentro de cada nó.
   - **Restrição:** o nó não é aleatorizado. Cada nível reúne tudo o que muda junto: a placa física, o host, o PCIe, o kernel e o driver; na grace, também o modelo da GPU, a arquitetura e a trava.
   - **Consequência:** a diferença entre tupi1 e tupi5 (mesma GPU, mesma trava) mede o efeito da máquina com a GPU fixa; a da grace, a da plataforma inteira, sem separar causas.
   - **Identificação:** os dados já trazem o nó e o commit em `runs.csv` (`hostname`, `build_git_commit`), no nome da campanha e na pasta de cópias. Como o código muda entre execuções (decisão 4), as comparações entre nós usam execuções do mesmo commit.
2. **Trava comum para hardware comum.** A trava é por modelo de GPU: 2535 MHz para a RTX 4090, escolhida e verificada pela sonda no tupi5 (DEC-031).
   - **Outras placas do mesmo modelo** (tupi1, tupi3, tupi6): a mesma trava, verificada sob carga antes de medir. Se não se sustentar, a sessão para sem medir; as opções são a trava mais alta estável da placa (`STENCIL_CLOCK_MHZ=0`) ou baixar a trava comum de todo o modelo.
   - **Hardware diferente** (a L40S da grace): sem padronização. A sonda escolhe o maior clock aceito que fique 30 MHz abaixo do menor clock sustentado sob a carga real, e o verifica (clock constante, sem limitação de potência ou temperatura), descendo para os clocks seguintes se falhar.
3. **Controles: o comando do PCAD, ou o equivalente; sem nenhum dos dois, só documentar.** São os da seção 6 da página do PCAD, a mesma em todos os nós:
   - governor `performance` e frequência fixa na base (`cpufreq-set`);
   - boost desligado (`/sys/devices/system/cpu/cpufreq/boost`);
   - NUMA balancing desligado nos nós de dois soquetes (`sudo /sbin/sysctl`);
   - clock e potência da GPU (`gpu_control`, `gpu_powerlimit`).

   Equivalentes no ARM, para o driver CPPC:
   - a base é a frequência nominal ACPI CPPC;
   - sem arquivo de boost, limitar a frequência máxima à nominal é o boost desligado;
   - sem o governor `performance`, a frequência fixa (mín. = máx.) cumpre o mesmo papel.

   Um controle que o nó não tem, nem equivalente, fica documentado em `unsupported_not_required` e no registro da sessão, sem ser exigido (`controls.unsupported` = "record", o padrão). Um controle que existe e não fica no valor pedido continua parando a sessão.
4. **O código é sempre o mais recente.** Os kernels mudam em paralelo (outra sessão), e cada execução nova usa o commit atual da cópia do repositório no PCAD, depois de um `git pull`.
   - **Pastas por commit:** cada commit tem cópia de trabalho, pasta de cópias e campanha próprias (`<scratch>/stencil-factorial-<conjunto>-<commit>`, `~/stencil-factorial-<conjunto>/<commit>/<nó>/`, `factorial_<conjunto>_<nó>_<commit>`), e uma execução de outro commit fica preservada.
   - **Retomada:** continua só a execução do mesmo commit, porque a campanha exige os mesmos binários; `STENCIL_COMMIT=<commit>` continua uma execução anterior depois de um pull.
   - **Avisos da verificação prévia:** se o remoto tiver uma versão mais nova que a cópia, e quais commits cada nó já rodou.
   - **Alternativas recusadas pelo usuário (09/11):** clonar sempre a ponta da `main`, e o script atualizar sozinho a cópia do PCAD. A `main` estava 49 commits atrás, ainda sem o experimento fatorial, e clonar de novo numa retomada obrigaria a recompilar, o que impede retomar (DEC-031). O `git pull` continua manual.
5. **Cópias sem E/S no fim do job.** Pedido do usuário, a partir do relato dos administradores do PCAD: jobs que terminam copiando entre discos deixam o nó preso. O `/home` é NFS servido pelo frontend, em HDDs (§2.2 da página do PCAD; export com `sync`), e o scratch é o disco local do nó. O Slurm do PCAD dá 30 s entre o TERM e o KILL (`KillWait`) e tira do ar o nó cujo processo não morre em 60 s (`UnkillableStepTimeout`, "Kill task failed").
   - **Só a cópia final** (decisão do usuário, para não acrescentar variância às medições, nem pequena): nada vai para o `/home` durante a execução. Antes havia uma cópia de texto a cada 20 min. Ela rodava nas CPUs de fundo, mas dividia cache, memória, disco e rede com a medição, e cerca de 840 arquivos e 3 MiB por janela, numa campanha da tupi5 de 08/11, iam para o NFS. O vigia do prazo também passou para as CPUs de fundo.
   - **Fim normal** (`copy_raw.sh`): a cópia só começa com 5 min ou mais de job, grava de verdade (`sync` no `/home` e no scratch), confere arquivo por arquivo e registra o resultado em `COPIA_FINAL.txt`.
   - **Com o TERM:** nenhuma cópia começa, e os dados ficam só no scratch do nó. `STENCIL_COPY_ONLY=1` com o `STENCIL_COMMIT` da execução só copia, numa próxima alocação do mesmo nó.
   - **Risco aceito:** até a cópia, os dados existem só no disco do nó. Ele é apagado após 30 dias sem acesso, ou quando fica com menos de 200 GB livres.

**O que muda.** Na tupi5, os valores resolvidos e a plataforma de sessão continuam os mesmos, byte a byte.
- **Valores por nó:** `site.*` pode ser escalar, que vale em qualquer nó, ou mapa resolvido pelo nome do nó, pelo modelo da GPU, pela arquitetura e por `default` (`common.py site_value`).
  - Em `pcad-tupi-factorial.json`, `gpu_lock_mhz` = {tupi5: 2535, "NVIDIA GeForce RTX 4090": 2535, default: null}, e `gpu_lock_verified` = {tupi5: true}. A entrada da tupi5 garante a mesma trava mesmo se a consulta do modelo falhar.
  - `background_cpus` = {tupi5: "16-31", default: "auto"}.
  - `common.py lock_plan` decide entre aplicar direto, verificar ou rodar a sonda; `STENCIL_CLOCK_MHZ` tem precedência (0 = sonda).
- **CPUs de fundo "auto"** (`common.py background_cpus`): os núcleos de eficiência num processador híbrido; senão, as CPUs fora dos núcleos físicos das CPUs medidas. A escolha fica no registro do job.
- **Pastas por commit e por nó** (decisão 4): cópia de trabalho, cópias e campanha; não havia nenhuma pasta `stencil-factorial-*` no PCAD em 09/11.
- **Plataforma pela partição:** na grace, a nova `pcad-grace-factorial.json`, com as mesmas condições de medição, `--numa-balancing 0` exigido, imagem por arquitetura e trava pela sonda.
- **Verificação prévia** (`experiments/runner/preflight.py`), só leitura: `factorial.sbatch` a roda antes de criar a cópia de trabalho e para em qualquer bloqueio, sem alterar nada. Inclui o commit, a versão em relação ao remoto (`git ls-remote`) e as execuções já registradas. `STENCIL_DRY_RUN=1` mostra os valores resolvidos e a verificação.
- **Parada pelo relógio do job** (`stop_at_deadline.sh`, com o tempo restante de `job_time_left.sh`): o arquivo de parada é criado 25 min antes do fim, lido do Slurm a cada 2 min, em qualquer forma de execução. O USR1 continua.
- **Cópia para o `/home`** (`copy_raw.sh`, decisão 5): só a final, com tempo mínimo, `sync`, conferência e `COPIA_FINAL.txt`; nenhuma com o TERM. `STENCIL_COPY_ONLY=1` faz só a cópia de uma execução que ficou no nó.
- **Sessão** (`pcad_session.sh`):
  - a imagem é conferida (arquitetura, GPU no contêiner) antes de qualquer controle;
  - repassa `--cpu-freq` e `--numa-balancing` de `controls.apply`;
  - confere os controles exigidos logo depois de aplicados;
  - `--clock-verify-mhz`: aplica a trava comum do modelo e a verifica sob carga antes de medir;
  - documenta, sem exigir, um controle que o nó não tem nem equivalente (`controls.unsupported` = "record", o padrão; "block" o exige);
  - `session.json` registra a arquitetura do nó e da imagem.
- **Controles** (`hpc_controls.sh`): equivalentes do ARM para a base e o boost (nominal ACPI CPPC), e o status passa a listar os governors disponíveis. No acpi-cpufreq da tupi5, nada muda.
- **Imagem e descoberta:** `environment/build_image.sh` gera a imagem do flake para a arquitetura da máquina, com o Nix local ou com o Nix dentro do Podman, num nó com internet. `pcad_discovery.sbatch` passa a rodar a verificação prévia.

**Testes em 09/11, nesta máquina (RTX 3070, sem Slurm):**
- `tests/runner/test_node_portability.py`, 48 de 48, no Python 3.9 e no 3.10:
  - as cópias (`copy_raw.sh`):
    - o tempo restante do job, com `squeue` falso;
    - a cópia final recusada com menos de 5 min;
    - o filtro da cópia (texto e amostras de campo, sem `.bin` nem `.mp4`), e que não resta modo de cópia periódica;
    - a cópia final completa e marcada;
    - um arquivo ilegível na origem, que deixa `COPIA_FINAL.txt` como "INCOMPLETA" (rsync com código 23) e não como "completa";
  - a versão do código: execução nova ou retomada por commit, `STENCIL_COMMIT` (commit anterior e inexistente), lista de execuções por commit e nó, e o aviso de versão atrasada num remoto local que recebeu um commit novo, que some depois do `git pull`;
  - a tupi5 resolve os valores anteriores, também sem o modelo da GPU;
  - o plano de trava: RTX 4090 comum (tupi5 aplica direto; tupi1, 3 e 6 verificam), outro modelo e a L40S vão à sonda, e `STENCIL_CLOCK_MHZ` tem precedência;
  - a plataforma de sessão sai idêntica, byte a byte, à do código anterior em quatro combinações de CPUs e trava, com e sem o estado real da tupi5;
  - controles ausentes documentados, inclusive o governor sem `performance`; um controle presente no valor errado continua exigido;
  - `hpc_controls.sh` numa árvore sysfs falsa: no CPPC, a base é a nominal e o boost conta como desligado pelo limite; sem nominal, nada é inventado; o caminho do acpi-cpufreq (tupi5) não muda;
  - CPUs de fundo em três topologias (híbrida, com SMT, dois soquetes);
  - parada pelo relógio com `squeue` falso;
  - verificação prévia fora de um job, sem exceções e sem criar pastas;
  - `factorial.sbatch` com `STENCIL_DRY_RUN=1`, nome do nó e modelo da GPU falsos (tupi5, tupi1, grace1).
- A trava de 2535 MHz foi recusada contra a lista real de clocks da RTX 3070 ("até 2100 MHz").
- `hpc_controls.sh apply --dry-run`: na tupi, o comando de CPU continua `--cpu-freq base`; na grace, ganha `--numa-balancing 0`.
- `bash -n` e shellcheck (nível warning) não acharam nada nos scripts alterados.
- A derivação `.#packages.aarch64-linux.container` avalia.

**Pendente:**
1. Regressão na tupi5: o conjunto `smoke` com o código novo (as pastas do commit novo são outras, então ele começa do zero), comparado ao teste do DEC-031.
2. tupi1 e grace1: verificação prévia, `smoke` e comparação de `final_state_sha256` com as mesmas linhas da tupi5. Na tupi1, a verificação da trava comum de 2535 MHz sob carga é a primeira evidência de que ela vale para o modelo.
3. Imagem aarch64: nenhum caminho foi executado. O `build_image.sh` no nó exige internet, e a emulação local exige root.
4. Controles da CPU Grace, na primeira sessão: driver de frequência, nominal ACPI CPPC, boost e `sudo /sbin/sysctl`.
5. Análise do conjunto fatorial com o nó como fator: ler `~/stencil-factorial-<conjunto>/<commit>/<nó>/`, manter `hostname` como fator e comparar nós no mesmo commit.

### DEC-034 — Implementação autorizada da investigação numérica e novos backends
**Status:** APROVADO PELO USUÁRIO em 09/11/2026 (“Está aprovado, pode implementar!”); implementação concluída e validada localmente nos caminhos suportados pela RTX 3070 (SM86). FP8 MMA e a validação no PCAD permanecem pendentes de hardware/ambiente próprios. O registro DEC-032 continua sendo o relatório anterior à implementação.
**Objetivo e hipótese:** eliminar erros de implementação demonstrados e comparar estratégias com computação efetiva de baixa precisão, preservando fonte, contornos e física. Invariantes do operador, escalas adequadas e caminhos computacionais próprios podem melhorar a fidelidade ou o custo, mas ganhos de desempenho exigem medição.
**Implementação:** contrato numérico versão 2; correções de SR, Q32d, faixa FP8 HotSpot, domínio Oz64 e operador BF16 Fletcher; variantes adimensionalizadas/SIMD, ponto fixo inteiro, emulação lógica, resíduo temporal; kernels MMA próprios FP16/BF16/FP8, decomposição BF16 em nove MMAs, produtos INT8 por fatias/CRT, comparação DP4A, escalas por bloco, fusão temporal HotSpot e CUDA Graphs. Detalhamento e comandos em [docs/08](08-implementacao-precisao-v2.md).
**Controles:** build isolado `build/precision-v2-sm86`; dados e binários anteriores preservados; `bf16legacy` conserva o operador anterior. Novas variantes não entram silenciosamente no catálogo histórico de desenhos. Coletor preserva ordem, sementes, falhas, hashes e ambiente. Validação com snapshots/diagnóstico é separada de benchmark.
**[VALIDADO — fechamento local]:** suíte conjunta **23/23 testes**, sem falhas, em 409,63 s: regressões contra originais preservados, física/contornos, contratos, sementes, aquecimento, graphs, ferramentas de memória/barreiras e ISA. Inclui 649.208 casos do oráculo de conversão, 804.810 de ponto fixo, 384 de MMA FP16/BF16/INT8, 5.504 de quantização/reconstrução inteira, 8.192 equivalências bit a bit da especialização HotSpot, 148 verificações integradas novas, 68 com Compute Sanitizer das novas estratégias e 11 da ISA. FP8 MMA foi compilado e sua instrução identificada para SM89, sem execução local. [Log e contagens](../results/precision-v2-20261109/tests/summary.json).
**Correções durante a validação:** SR depois de um resultado já FP16 era identidade; a variante temporal declara soma FP32 antes da escrita SR. A instrumentação alterou o FMA do controle HotSpot; especialização compilada restaurou as 50/50 verificações Rodinia. Normalização inteira com duas unidades de folga eliminou dígitos +128 fora do INT8. Logs anteriores e falhas foram preservados.
**[VALIDADO — evidências numéricas]:** Fletcher 248³/500 passos: BF16 legado com amplitude 4224 versus aproximadamente 0,01168 da referência; a forma consistente elimina a explosão, mas BF16 ainda falha no erro máximo. FP16 adimensionalizado e Tensor FP16 atendem em p/q. HotSpot 64³/2.000 passos: corrigir a faixa FP8 elimina clipping da escala, mas as 524.288.000 atualizações continuam estagnadas; BF16 absoluto tem ponto fixo 320 K confirmado independentemente na CPU e GPU. Alta precisão INT8/CRT é híbrida e apresentou erros próximos ao arredondamento FP64 nos casos medidos. Vinte sementes distintas por variante SR produziram estados distintos; FP16 SR atende em p em 20/20 e em q em 15/20, sem alegação de superioridade universal.
**[VALIDADO — desempenho]:** 1.440 execuções, todas bem-sucedidas, em quatro campanhas com 20 réplicas por combinação, ordem aleatorizada em blocos; casos principais 64³/128³ e caminhos avançados 32³. Fletcher 128³ sem graph: FP16 adimensionalizado tem razão de medianas de 1,243× contra FP32 na GPU e 1,086× em preparação + total; atende ao erro p/q. Tensor FP16 é mais lento que FP32. HotSpot 128³: FP32 delta atende à tolerância e supera FP64; as fusões de passos medidas são mais lentas que seu controle. Os caminhos inteiros de alta precisão foram mais lentos que FP64 nos casos avançados. São resultados de piloto local, sem clocks travados; não há speedup presumido a partir do formato ou da ISA.
**Reprodutibilidade:** campanhas `data/raw/precision-v2-*-20261109`, derivados e [relatório completo](../results/precision-v2-20261109/relatorio-implementacao.md). Fontes e executáveis congelados nas campanhas finais; as quatro iniciais têm fontes arquivados posteriormente e integralmente conferidos contra seus 127 hashes originais. Nenhum manifesto bruto foi alterado. Os 600 pares com/sem graph têm estados armazenados idênticos; verificações adicionais p/q coincidem em binário e hash de p com os benchmarks. Vinte execuções curtas FP32 32³ têm concorrência desconhecida por ausência de amostra NVML dentro da região; nenhuma linha foi descartada. A análise verifica manifestos, preserva seus fontes e gera programaticamente erros, tabelas, gráficos, intervalos bootstrap e GIFs.
**Riscos e domínio:** erros elevados de formatos grosseiros continuam sendo resultados experimentais; execução finita não implica acurácia. INT8 de alta precisão tem reconstrução/epílogo FP64 nativos declarados. BF16x9 em software não equivale ao modo Blackwell. FP8 MMA exige SM89; compilação para esse alvo não substitui execução real. Testes nesta estação não validam clocks/portabilidade/desempenho no PCAD.
**Critério de aceitação:** estados `p/q` ou temperatura completos e contornos corretos; sementes reprodutíveis; teste independente dos formatos, operadores e reconstrução; memória/barreiras sem erros nas ferramentas disponíveis; ISA correspondente ao backend; erro avaliado antes de ganhos; tempo total inclui preparação/conversão/reconstrução e construção de graphs explicitamente medida. Sem commits automáticos.
**[PENDENTE]:** executar MMA FP8 em SM89+, validar portabilidade/controles no PCAD e perfilar os custos dos kernels no hardware de destino. FP4/FP6 nativos Blackwell, MMA esparso e outras hipóteses da pesquisa não são anunciados como implementações nativas validadas. A implementação lógica desses formatos não constitui aceleração de hardware. Separar região GPU, total instrumentado, preparação do modelo/entrada e duração do processo ao publicar resultados; a preparação no host permanece uma medição separada, adicionada explicitamente na análise.

### DEC-035 — Revisão, commits e integração da implementação
**Status:** AUTORIZADO PELO USUÁRIO em 09/11/2026: revisar, criar Conventional Commits em inglês sem coautoria e integrar a branch atual à `main` por rebase e merge.
**[VALIDADO]:** cópia limpa do commit `2675591`, sem as alterações pendentes das outras frentes: compilação integral SM86 e 23/23 testes, sem falhas, em 400,78 s. A revisão corrigiu apenas o contrato de produto/quantização do controle escalar `tc32control`, sem mudar os kernels numéricos; a suíte integrada passou de 148 para 149 verificações. Coletas pequenas adicionais: cinco estratégias Fletcher e quatro HotSpot3D, com referências FP64, estados completos finitos e análise posterior com verificação dos manifestos. [Recibo da revisão](../results/precision-v2-20261109/tests/merge-review-summary.json).
**Publicação:** relatórios, figuras, GIFs, métricas, fontes de análise, logs e proveniência são versionados com `PUBLISHED.sha256`. Estados `.bin`, executáveis e diretórios brutos permanecem preservados no ambiente de coleta. Os arquivos arquivados mantêm seus bytes originais; a atualização do README da investigação apenas distingue o registro histórico da implementação posterior.
**Controle de escopo:** os commits desta implementação não incorporam as alterações pendentes de apresentação ou portabilidade do PCAD. O commit da documentação usa índice isolado para preservar o trabalho e o estágio das outras frentes. O PR registra a integração da história já existente da branch e destes commits à `main`; nenhuma atualização do remoto PCAD foi solicitada.

### DEC-036 — Revisão e versionamento de todas as alterações pendentes
**Status:** AUTORIZADO PELO USUÁRIO em 09/11/2026 (“revise tudo e comite tudo”), incluindo os arquivos de apresentação e portabilidade do PCAD que ficaram fora da DEC-035. Conventional Commits em inglês, sem coautoria; todas as alterações visíveis em Changes entram em commits por assunto.
**Revisão PCAD:** valores por nó/GPU/arquitetura, plataforma Grace, verificação prévia, execução por commit, controles equivalentes CPPC, parada pelo prazo, cópia somente no fim e construção da imagem por arquitetura. A revisão detectou que falhas de `sync` podiam não impedir uma marca de cópia completa e que a comparação por tamanho/data não detectava conteúdo corrompido; a cópia agora verifica checksums e retorna erro de sincronização, com testes de regressão. Os processos dos testes de prazo fecham os pipes ao terminar.
**[VALIDADO localmente]:** `tests/runner/test_node_portability.py`: **50/50 testes** no Python do sistema e no shell Nix; `bash -n` e ShellCheck em nível warning nos oito scripts shell alterados; avaliação de `.#packages.aarch64-linux.container.drvPath`. Nenhum controle real de hardware foi aplicado durante esses testes. A avaliação da derivação ARM não equivale à construção ou execução da imagem em Grace.
**Revisão da apresentação:** o notebook tem 33 células com os mesmos fontes, saídas atualizadas e nenhum erro de execução gravado. Os dois scripts R geraram nove e cinco figuras no ambiente Nix; foram incluídos patchwork, ggrepel e Liberation Sans no ambiente de análise, e UTF-8 nos scripts para evitar a falha com os nomes de colunas acentuados. Os geradores Python executaram localmente; o vigente contém **15 slides principais e quatro comparações intercaladas**, todos os blocos de texto dentro da página. As quatro famílias de GIFs foram geradas de checkpoints reais numa amostragem curta. `tests/analysis/test_comparison_gifs.py`: **4/4 testes**, incluindo formatos/subnormais, não finitos, sincronização e parâmetros inválidos. A leitura numérica da macro do pico DRAM também foi conferida.
**Rastreabilidade:** [instruções dos geradores](../analysis/README-etapa2-apresentacao.md), DEC-033 e `environment/README.md`. Logs da revisão em `results/tmp/remaining-changes-review/`. O pré-relatório e os geradores mantêm os dados históricos da RTX 4090 separados da implementação posterior de precisão v2 na RTX 3070. Esta revisão não refez os experimentos de GPU nem editou o Google Slides remoto.
**[PENDENTE]:** validação dos fluxos PCAD em tupi1/Grace e construção/execução da imagem aarch64, conforme DEC-033; nova conferência visual da apresentação remota após eventual aplicação das requisições. Sintaxe, testes locais e geração offline não substituem essas validações de ambiente.

### DEC-037 — Fatorial principal reduzido para 15 réplicas
**Status:** DECISÃO DO USUÁRIO em 09/11/2026 (“reduza para 15 replicas”), revisando as 20 réplicas do planejamento anterior da Etapa 1/DEC-031 para a próxima campanha completa. Não altera os registros dos experimentos já realizados nem o smoke.
**Objetivo e método:** reduzir o número de repetições da campanha principal mantendo as 892 combinações de aplicação, estratégia e carga, os fatores/níveis, a semente 20261110 e a aleatorização em blocos completos. O total passa de 17.840 para **13.380 execuções por nó**: 42 × 14 × 15 = 8.820 no HotSpot3D; 38 × 8 × 15 = 4.560 no Fletcher. A acurácia continua marcada nas 892 combinações da primeira réplica. O smoke permanece com duas réplicas e 60 execuções.
**Implementação:** padrão do gerador `precision_factorial.R` atualizado; CSV e metadados regenerados por código, inclusive o hash do gerador nos metadados do smoke. O aviso de duração da verificação prévia passa a estimativa de aproximadamente 12,5 h de desempenho, baseada em 45–50 min por réplica do piloto tupi5, mais acurácia; não é uma nova medição ou garantia de duração. O gerador anterior de slides lê o total e as réplicas dos metadados para evitar números de planejamento desatualizados.
**Risco e interpretação:** menos réplicas podem aumentar a incerteza dos tempos. Os intervalos e conclusões devem usar o n efetivamente coletado; não se mantém uma alegação de precisão estatística baseada em 20 execuções. A redução atende ao pedido do usuário e não é apresentada como exigência oficial da disciplina.
**[VALIDADO]:** 13.380 linhas, 15 blocos completos de 892 combinações e 892 marcações de acurácia; ordem dos tratamentos idêntica à dos primeiros 15 blocos do desenho anterior; CSV do smoke idêntico byte a byte; hashes do gerador e dos CSVs consistentes nos metadados. Os 50 testes de portabilidade passaram; aviso de duração, geração da especificação de slides, sintaxe shell e `git diff --check` também foram conferidos. Os arquivos anteriores foram preservados em `results/tmp/factorial-15-replicates/` antes da regeneração. Dados brutos e resultados históricos permanecem intactos.

### DEC-038 — Experimento único com catálogo ativo e CUDA Graphs fixo em OFF
**Status:** DECISÃO DO USUÁRIO em 09/11/2026: uma única campanha, estratégias antigas e novas ainda válidas, cargas já definidas e 15 réplicas. A instrução posterior “não quero variar o CUDA graphs escolha a opcao melhor entre on e off” substitui a escolha anterior de cruzar ON/OFF.
**Decisão técnica:** **CUDA Graphs OFF em todos os tratamentos**, constante do ambiente de execução, sem ser fator experimental. Os pilotos locais de precisão v2 não demonstram redução consistente do total quando se inclui a construção do graph; menor região GPU não implica menor custo total. Isso justifica OFF como configuração comum para esta campanha, sem afirmar que seja sempre mais rápido ou que a comparação tenha sido medida na tupi5. Evidências: [tabelas e interpretação dos pilotos](../results/precision-v2-20261109/relatorio-implementacao.md) e os CSVs de tempos vinculados nesse relatório.
**Escopo do desenho:** registro explícito em `experiments/strategies.json`, com 64 estratégias ativas por aplicação. O operador inconsistente Fletcher `bf16legacy` é excluído do experimento principal e continua disponível para reproduzir a falha; `bf16diff` permanece como controle da política de FMA. Estratégias com erro elevado, controles de armazenamento e limitações de hardware continuam identificados, sem seleção por bom resultado. Mantidas as 14 cargas HotSpot3D e oito Fletcher: **1.408 tratamentos × 15 réplicas = 21.120 execuções de desempenho** (13.440 HotSpot3D + 7.680 Fletcher). A ordem é aleatória dentro de cada bloco completo; as sementes de SR são independentes entre réplicas e explícitas no desenho.
**Smoke:** 128 estratégias ativas, duas réplicas e domínios pequenos próprios, totalizando 256 execuções; marcado exclusivamente como validação da automação. Os resultados do smoke não integram a análise científica.
**[VALIDADO — desenho/configuração]:** ambos os CSVs regenerados pelo código R; contagens, blocos completos, cobertura das estratégias, constante OFF e hashes conferidos. Os 256 comandos do smoke não incluem `--cuda-graph`. O executor recusa linhas ON e metadados ON; o gerador recusa a opção `--graphs`. Essas verificações não executaram medições na GPU.
**[PENDENTE — execução]:** concluir a integração e a validação da coleta única, incluindo referências, campos, diagnósticos e perfilamento, antes de publicar e executar a campanha. A duração histórica estimada na DEC-037 não vale para o catálogo ampliado. Preparação e execução remotas dependem de acesso SSH ao PCAD; a tentativa desta sessão foi recusada por autenticação de chave pública. Nenhum diretório remoto foi removido nem experimento remoto iniciado nesta alteração.

### DEC-039 — Experimento único pelo fluxo do sbatch e cópia do PCAD a partir do GitHub
**Status:** pedido do usuário em 09/11/2026: verificar e versionar as alterações do experimento único (DEC-038), integrá-las à `main` por rebase & merge, recriar a cópia do PCAD a partir do GitHub e preparar a execução na tupi5 (job 835860, do usuário), sempre direto no nó, sem trabalho no frontend.
**[VALIDADO — sem GPU] Verificação das alterações da DEC-038:**
- **Desenhos:** os dois, regenerados pelo R, são idênticos byte a byte aos versionados; os metadados só diferem em `created_utc`.
- **Contagens:**
  - 21.120 linhas = 15 blocos completos de 1.408 tratamentos (896 HotSpot3D + 512 Fletcher);
  - 64 estratégias por aplicação, iguais às ativas no registro, e 14 e 8 cargas;
  - `cuda_graph = 0` em todas as linhas;
  - uma semente SR por réplica, distinta entre réplicas;
  - 6.952 marcações de acurácia (réplica 1 e todas as sementes SR);
  - hashes do gerador, do registro e do CSV conferidos.
- **Comandos:** `run_experiment.py --dry-run`, com binários falsos, gera 256 e 21.120 comandos, nenhum com `--cuda-graph`, cada um com a semente da sua réplica.
- **Testes:** os de `tests/runner` e `tests/analysis` passam (58, com os novos desta decisão).
- **Imagem:** a do PCAD (nixpkgs-6f06d20) tem o mesmo nvcc 12.9.86 dos builds locais do código novo; desde ela, o `flake.nix` só ganhou pacotes de análise.

**Lacuna encontrada e corrigida:** o fluxo do sbatch (`factorial.sbatch` → `pcad_session.sh` → `campaign.sbatch`) ainda chamava `run_campaign.py` e `accuracy_stage.py`. Por ele, o desenho unificado rodaria sem a semente de cada réplica (as 15 réplicas SR repetiriam a semente 0) e sem as fases de evidência. Agora:
- **Escolha do executor:** vem do desenho (`common.py design-runner`). O unificado (`unified_stencil_experiment/1`) roda em `run_experiment.py`, e `run_campaign.py` o recusa.
- **Acurácia:** no desenho unificado, `factorial.sbatch` não chama `accuracy_stage.py`, porque as fases de acurácia estão na própria campanha. O executor é conferido de novo na cópia de trabalho, que pode ser de um commit anterior (`STENCIL_COMMIT`).
- **Fim do job:** o contêiner recebe o fim do job (`STENCIL_JOB_END_EPOCH`), e o executor não começa uma fase que não termine antes dele.
- **Situação:** `STATUS.txt` conta `domain_unsupported` como resultado e resume `validation.csv` e `profiles.csv`.
- **Duração:** a verificação prévia deixou de citar 12,5 h, estimativa do catálogo antigo. A duração do desenho unificado ainda não foi medida; só as execuções de desempenho, no ritmo antigo, levariam cerca de 20 h.

**PCAD:**
- **Clone:** a cópia do repositório agora é um clone do GitHub, feito na tupi5, que alcança o GitHub com a chave própria do PCAD (`~/.ssh/github_pcad`).
- **Remoções:** antes de apagar o repositório bare `~/repos` e a cópia antiga, conferiu-se que nada neles faltava no GitHub. O `feat/precision-sweep` do bare (16b2b4c) tem a mesma árvore do 0ebfa5c, e os outros ramos estão no GitHub.
- **Dados do Rodinia:** foram levados para o clone novo; o `verify_sources.sh` conferiu todos como íntegros.
- **Remoto local:** o remoto `pcad` da máquina local foi removido.
- **Log:** o log da execução vai para o scratch do nó, para nada ir ao `/home` durante a medição.

**Ordem das fases (DECISÃO DO USUÁRIO em 09/11/2026):**
- **Problema:** no `run_experiment.py` recebido, a validação e o perfil de cada tratamento rodavam imediatamente antes da execução cronometrada dele. Em toda a réplica 1, e nas estratégias SR em todas as réplicas, a medição vinha logo depois de uma execução completa com gravação e comparação de estados.
- **Risco:** um possível viés térmico e de E/S justamente nesses grupos. A trava de clock atenua, mas não elimina; a plataforma não espera uma temperatura de partida (`max_start_temp_c` vazio).
- **Escolha do usuário: separar por bloco.**
  - Em cada réplica, primeiro vem a passada de evidências das linhas do bloco: validação e perfil, com os recibos em cache por tratamento determinístico e por semente SR.
  - Depois vêm as execuções cronometradas, na ordem aleatória do desenho.
  - A execução cronometrada usa a evidência do bloco e não valida de novo; uma validação que falhou não é repetida logo antes da medição.
- **Testes:** `tests/runner/test_unified_runner.py` cobre a ordem por bloco, o reuso da evidência e uma parada durante a passada de evidências, que não deixa medição começar.

**[VALIDADO — tupi5, automação] Smoke de 09/11, commit f926334, com a ordem anterior das fases:**
- **Execução:** sessão com código 0; 23 de 23 testes do CTest.
- **Linhas:** 256 de 256 `ok`, nenhuma falha, contaminação ou clock fora da trava de 2535 MHz; 2 réplicas completas.
- **Evidências:**
  - 164 validações `ok`; o critério de erro reprovou as estratégias de poucos bits, o que é resultado, não falha;
  - 128 perfis `ncu_unavailable`, porque o Nsight Compute não está na imagem.
- **Cópia final:** completa e conferida, mas levou 294 s para 401 MB em 8.165 arquivos. O custo é por arquivo, cerca de 33 ms cada, porque o `/home` é NFS exportado com `sync` sobre HDD.
- **Risco para o conjunto completo:** cerca de 260 mil arquivos levariam mais de 2 h de cópia no fim do job, que não cabem na margem antes do fim. Corrigido a seguir.

**Cópia final num arquivo único (decisão técnica; mantém a decisão do usuário de copiar só no fim, DEC-033):**
- **Como funciona:** `copy_raw.sh final` monta no scratch um tar dos mesmos arquivos de antes (texto e amostras de campo, sem estados binários nem vídeos, com os links `states` preservados). Depois:
  - copia esse arquivo único para `raw.tar.new`, com `sync`;
  - confere o SHA-256 relido pelo cliente NFS, que pode vir do cache dele (quem garante o disco do frontend é o `sync`);
  - só então o troca por `raw.tar`, com `raw.tar.sha256` ao lado.

  A cópia anterior fica intacta se a nova falhar.
- **Tempo mínimo:** para a cópia começar, o job precisa ter pelo menos 15 min pela frente, e não mais 5 (`STENCIL_FINAL_COPY_MIN_S`), pelo tamanho esperado da campanha completa.
- **Restauração:** quando o scratch perdeu a campanha, ela vem do `raw.tar`, conferido pelo SHA-256; a pasta `raw/` das cópias anteriores continua aceita.
- **Pasta de cópias de outro nó:** a verificação prévia bloqueia uma pasta que já tem a cópia final de outro nó, que seria substituída. Isso só acontece com um `STENCIL_BACKUP` comum aos dois.
- **Testes:**
  - conteúdo e links do tar;
  - SHA-256 conferível com `sha256sum -c`;
  - uma cópia corrompida no destino, que deixa a anterior intacta;
  - `sync` dos dados e da marca com falha;
  - arquivo ilegível na origem;
  - pasta de outro nó.

**[VALIDADO — tupi5, automação] Smoke de 09/11, commit 9e3ee36, com a ordem por bloco:**
- **Execução:** sessão com código 0; 23 de 23 testes.
- **Linhas:** 256 de 256 `ok`, nenhuma falha, contaminação ou clock fora da trava.
- **Evidências:** 164 validações `ok`; 128 perfis `ncu_unavailable`.
- **Ordem das fases, pelos horários de início:**
  1. 128 validações;
  2. as 128 medições da réplica 1;
  3. as 36 validações SR da réplica 2;
  4. as 128 medições da réplica 2.

  No smoke anterior, validação e medição se alternavam uma a uma.

**[VALIDADO — tupi5] Cópia num arquivo único, sobre os dados reais desse smoke** (`STENCIL_COPY_ONLY`, commit 457552a):
- **Tempo:** 42 s para 8.414 arquivos e 390 MiB, com o SHA-256 conferido.
- **Conteúdo:** o extraído é idêntico, arquivo por arquivo, ao da cópia antiga do mesmo smoke.
- **Mudanças desde o smoke:** entre 9e3ee36 e 457552a, só a cópia, a verificação prévia, os testes e a documentação. O caminho da medição é o validado pelo smoke.

**Execução completa:**
- **Início:** na tupi5, na noite de 09/11, no commit que contém esta entrada, pela mesma automação (job 835860, até 19:35 de 10/11).
- **Duração:** não medida.
- **Parada e retomada:** a campanha para antes do fim do job e continua com o mesmo comando, no mesmo commit, numa próxima alocação da tupi5. Depois de um `git pull` no PCAD, só continua com `STENCIL_COMMIT`.

**Fase 2 da execução completa refeita (DECISÃO DO USUÁRIO em 09/11/2026: parar, corrigir e refazer só o que falhou):**
- **Falha:** às 22:02, os passos fixos falharam nas 4 cargas. O `unified_evidence.py` passava `--rounding-seed` e as 64 estratégias ao `accuracy_evolution.py`, que não aceitava nenhum dos dois. Essa fase só existe no conjunto full, e o smoke a pula. A fase 1 terminou com 22 de 22 cargas ok.
- **Correção** (818b52e e e12d12e):
  - o `accuracy_evolution.py` aceita o catálogo inteiro e a semente;
  - registra o resultado de cada estratégia em `strategies.csv`;
  - segue depois de um domínio não suportado ou de uma falha;
  - não roda mais a referência FP64 de novo como candidata. Esse foi o erro da primeira tentativa corrigida, agora reproduzido por um teste.
- **Reexecução:**
  - a campanha parou pelo arquivo de parada às 22:09, com cópia final de 361 MiB;
  - de 22:17 a 22:40, o `rerun_evidence.py` refez a fase dentro dela, com os binários congelados e o código de e12d12e;
  - resultado: 4 recibos ok, 63 de 63 estratégias em cada carga, com a procedência em `evidence_reruns.json`;
  - as tentativas que falharam continuam registradas: as a1, a a2 da c120 (falhou) e a a2 da c248 (interrompida).
- **Retomada:** às 22:44, com `STENCIL_COMMIT=58f44a5`. A cópia de trabalho e o código das medições seguem no commit da campanha.

**Estados grandes ficam no nó (DECISÃO DO USUÁRIO em 09/11/2026):**
- **Volume:** a fase 2 guarda o estado final completo de cada estratégia (`--keep-final`): 54 GB na c504, 6,4 GB na c248, 0,7 GB na c120 e cerca de 0,8 GB na 512×512×8. Com eles, a cópia teria cerca de 68 GB.
- **Medição:** da tupi5 até o `/home`, cerca de 11 MB/s, na gravação e na leitura diretas de 2 GB aleatórios. A releitura rápida do SHA-256 vinha do cache do cliente NFS.
- **Regra:** os arquivos de `fields/` acima de 256 MiB (`STENCIL_COPY_MAX_FIELD_MIB`) ficam no scratch da tupi5. Eles são listados com o SHA-256 em `LEFT_ON_NODE.sha256`, que vai dentro do `raw.tar` e ao lado dele. São reproduzíveis bit a bit.

**[PENDENTE]:**
- acompanhar a execução completa (resultados sem validação não entram no Git);
- trazer os estados grandes do scratch da tupi5 para o computador do usuário ou para o `/home`, com nada medindo. O scratch é apagado após 30 dias sem acesso.
- tupi1 e grace no mesmo commit; na grace, a imagem aarch64.

### DEC-040 — Tensor Cores mais rápidos, com os mesmos resultados, e coleta fragmentada em jobs de até 4 h
**Status:** pedido do usuário em 10/11/2026: com a tupi1 como nó de testes, sem tocar nas execuções da tupi5 e da grace1, (1) investigar, corrigir e validar as estratégias de Tensor Cores; (2) revisar a infraestrutura experimental; (3) dividir a coleta em jobs `sbatch` de até 4 h na QoS `short`, mantendo a execução completa. Implementado e validado na tupi1; **sem commit** até o pedido do usuário.

**[VALIDADO — PCAD, 10/11/2026] QoS `short`, conferida no cluster** (`sacctmgr -P show qos` no frontend, `scontrol show assoc_mgr flags=qos` na tupi1 e `sbatch --test-only` na tupi1):

| QoS | Prioridade | MaxWall | Jobs rodando por usuário | Jobs submetidos por usuário | Flags |
|---|---|---|---|---|---|
| short | 10000 | 04:00:00 | 10 | 25 | DenyOnLimit |
| normal | 100 | 1-00:00:00 | 5 | 10 | DenyOnLimit |
| medium | 500 | 12:00:00 | 8 | 15 | DenyOnLimit |

- O usuário (conta `gppd`) pode usar `large,long,medium,normal,short`, sem QoS padrão.
- `sbatch --test-only --qos=short --time=04:00:00` foi aceito para a tupi2 e a grace2. Com `--time=04:00:01`, foi recusado (`QOSMaxWallDurationPerJobLimit`). Nenhum job foi criado.
- Partições tupi e grace: nó inteiro por job (`OverSubscribe=EXCLUSIVE`), `--time` obrigatório (padrão de 10 min), `JobRequeue=1`. O `sacctmgr` não responde nos nós; o `shards.py` lê os mesmos limites pelo `scontrol`.

**[VALIDADO — dados da tupi5] Acurácia das estratégias de Tensor Cores: nenhum erro de implementação.** Nas validações do bloco 1 (58f44a5), os erros acompanham o formato de armazenamento, não o cálculo:
- no Fletcher, `tc16` e `bfp16tc16` ficam no nível do `fp16s` (L2 relativo de 8,1e-3 e 7,8e-3 na c248), e `tcbf16` no do `bf16s` (6,6e-2 e 6,7e-2);
- no HotSpot3D, `tc16`, `tcbf16` e `tce4m3` têm os mesmos erros de `fp16d`, `bf16d` e `fp8e4m3d` nas cargas c120 a c536;
- `tcbf16x9` fica no nível do FP32, e `tci8fp64`, `dp4afp64` e `tci8crt` no do FP64 (L2 relativo de 1e-14 a 3e-14).

As reprovações no critério de acurácia são, portanto, do formato de 16 ou 8 bits, como nas estratégias de armazenamento correspondentes.

**[VALIDADO — tupi1] Kernels de Tensor Cores: causas da lentidão e correções.** Medido na tupi5 (58f44a5): o `tc32control`, que é a disposição em ladrilhos sem MMA, já era 7 a 9 vezes mais lento que o `fp32`. O custo vinha da organização do kernel, não dos Tensor Cores:
- **Poucos warps.** O ladrilho de 8³ com halo usa 77,8 KB de memória compartilhada (98 KB nas estratégias inteiras): um bloco por SM, e os blocos de 128 threads deixavam só 4 warps por SM. Agora são 512 threads no Fletcher em ponto flutuante e 256 nas estratégias inteiras. O `tci8crt` usa 196 registradores por thread, e 512 threads não caberiam. Cada par de warps processa grupos de 16 linhas, qualquer que seja o tamanho do bloco.
- **Operandos refeitos a cada MMA.** Os fragmentos dos pesos eram recalculados para cada grupo de linhas; agora são montados uma vez por varredura.
  - No `tcbf16x9`, os três componentes BF16 de cada valor eram refeitos em cada um dos 9 produtos.
  - No `tci8crt`, cada valor era requantizado para cada um dos 11 primos, com resto de 64 bits por um primo em variável. Agora a quantização é feita uma vez, cada resíduo sai de uma redução de 32 bits, e a reconstrução (Garner) usa tabelas calculadas pelo compilador.
- **Trabalho escalar ocioso.** Um lane de cada quatro relia a linha inteira para achar o expoente; agora os quatro lanes reduzem por `shuffle` os valores que já têm. A metade nula do operando k32 não é mais montada, e o `dp4a` pula os blocos de colunas nulas.
- **`ldexpf`** foi trocado pelo produto por uma potência de 2 exata, com o mesmo resultado bit a bit, inclusive em subnormais. Fora da faixa normal, o `ldexpf` continua sendo usado.
- **Lançamento conferido:** a calculadora de ocupação do CUDA confere se o bloco cabe no SM antes de qualquer passo. Se não couber, a saída é o código 5 (`resource_unavailable`).

O método numérico é o mesmo: os mesmos operandos, produtos, ordem de soma, correções e arredondamentos.

**Validação dos kernels:**
- **Estados finais idênticos bit a bit** aos da implementação anterior, na mesma sessão da tupi1:
  - nas 12 estratégias de Tensor Cores do Fletcher e no `fp32`, em modo de validação (c184, 100 passos, campos p e q) e de medição (c120, 500 passos);
  - nas 8 do HotSpot3D (c184, 200 passos; c248, 300 passos).
- **CTest: 24 de 24** na tupi1 (CUDA 12.9, sm_89). Testes novos:
  - `test_tensor_scale`: `scale_pow2` contra `ldexpf` em 67 milhões de pares, de expoentes -160 a 160, com todos os campos de expoente, subnormais incluídos;
  - fragmentos por linha contra os por elemento, nos quatro formatos;
  - expansão e CRT na forma local contra as funções anteriores, bit a bit.
- **Tempos de kernel na tupi1:** implementação anterior e nova alternadas na mesma sessão, 5 repetições (c376: 3), clock SM em 2535 MHz em todas as execuções, variação abaixo de 0,1%; `fp32` e `fp64` sem mudança (1,00x).

  | Estratégia | Fletcher c120, 500 passos | HotSpot3D c248, 300 passos |
  |---|---|---|
  | `tc32control` | 1,374 → 0,827 s (1,66x) | — |
  | `tc16` | 1,742 → 0,638 s (2,73x) | 0,0639 → 0,0489 s (1,31x) |
  | `tcbf16` | 1,760 → 0,635 s (2,77x) | 0,0658 → 0,0490 s (1,34x) |
  | `tce4m3` | 1,943 → 0,706 s (2,75x) | 0,0592 → 0,0489 s (1,21x) |
  | `tce5m2` | 1,939 → 0,701 s (2,77x) | 0,0685 → 0,0509 s (1,35x) |
  | `tcbf16x9` | 8,143 → 1,188 s (6,85x) | 0,1349 → 0,0694 s (1,94x) |
  | `bfp16tc16` | 1,867 → 0,664 s (2,81x) | — |
  | `bfp8tc16` | 1,880 → 0,668 s (2,81x) | — |
  | `bfp8tce4m3` | 2,072 → 0,785 s (2,64x) | — |
  | `tci8fp64` (50 passos no Fletcher) | 2,513 → 0,832 s (3,02x) | 0,8095 → 0,2207 s (3,67x) |
  | `dp4afp64` (50 passos no Fletcher) | 2,698 → 0,950 s (2,84x) | 0,8283 → 0,2243 s (3,69x) |
  | `tci8crt` (50 passos no Fletcher) | 13,718 → 1,315 s (10,43x) | 3,2992 → 0,3448 s (9,57x) |

  Referências: `fp32` do Fletcher em 0,241 s, `fp64` (50 passos) em 0,229 s; `fp32` do HotSpot3D em 0,0619 s. No HotSpot3D, `tc16` e `tce4m3` passam a ser mais rápidos que o `fp32` nesta carga; no Fletcher, o `tc16` ainda é 2,6 vezes mais lento que o `fp32` (antes, 7,2 vezes).

  Fletcher c376 (3 repetições alternadas; 100 passos, e 10 nas estratégias inteiras): `tc32control` 1,72x, `tc16` 2,59x, `tce4m3` 2,69x, `tcbf16x9` 5,77x, `bfp8tc16` 2,66x, `tci8fp64` 3,03x, `dp4afp64` 2,86x, `tci8crt` 10,51x; `fp32` e `fp64` 1,00x.

  Em todas as 344 execuções da rodada (34 combinações de estratégia e carga), o estado final de cada combinação teve um único SHA-256, o mesmo na implementação anterior e na nova.
- **Projeção para a coleta** (tempos de kernel da tupi5 divididos pelos fatores medidos; o resto de cada execução sem mudança):
  - a passada de validação do bloco 1 passa de 9,2 h para cerca de 4,6 h;
  - o `tci8crt` do Fletcher deixa de estourar o tempo limite de 1.800 s. Na c536, o kernel estimado passa de cerca de 6.650 s para cerca de 630 s;
  - num nó como a tupi5, com jobs de 4 h (192 min úteis), a coleta inteira levaria cerca de 38 jobs e 119 h de etapas. Dividida em três nós (réplicas 1-5, 6-10, 11-15), seriam cerca de 14 jobs por nó. Cada campanha faz a sua própria passada de validação completa no primeiro bloco dela, porque as evidências são por nó.

  São estimativas (`shards.py plan` com custos projetados), não medições.

**Consequência para a coleta:** kernels novos são um commit novo e, pela DEC-033, uma campanha nova. Os dados de 58f44a5 (tupi5 e grace1) medem os kernels anteriores. Continuar essas campanhas ou recomeçar no novo commit é decisão do usuário. **[PENDENTE]**
- Com os kernels anteriores, a grace1 (1275 MHz) é cerca de duas vezes mais lenta que a tupi5. Em 10/11, às 13:35, o `dp4afp64` do Fletcher na c504 já tinha estourado o tempo limite de 1.800 s na validação.
- Outros estouros são esperados nas estratégias inteiras de Tensor Cores a partir da c376.

**[IMPLEMENTADO — testes locais] Revisão da infraestrutura**, com o fluxo completo preservado:
- **Margem da parada:** o executor não para mais a 1500 s + 1800 s do fim do job (55 min, um quarto de um job de 4 h). A reserva antes da próxima etapa é a duração dela: a da validação do mesmo tratamento na campanha ou a de `--costs`, × 1,5 + 60 s, até o tempo limite da execução. A margem do job (`STENCIL_STOP_MARGIN_S`) vai até o contêiner.
- **Repetições:** uma segunda tentativa de uma linha contaminada ou fora da trava também precisa caber no job.
- **Fases de preparo:** uma fase que falha duas vezes (limites temporais, passos fixos) não se repete a cada sessão. A falha deixa o código de saída da sessão em 1, e o `rerun_evidence.py` a refaz depois da correção.
- **Cópia final:** só começa se couber no tempo do job pelo tamanho do que vai (8 MiB/s, com folga). A margem da parada cresce com a cópia do que já existe.
- **Scripts do fim da execução** (vigia do prazo, cópia final): vêm da cópia de trabalho, no commit da execução. Um `git pull` no `/home` durante uma execução de dias não troca mais o código que ela ainda vai chamar; o próprio `factorial.sbatch` é lido inteiro antes de começar.
- **Retomada:** usa a trava registrada pela campanha (com recusa de outra) e pode pular a suíte de testes, já feita com os mesmos binários congelados (`--skip-tests`).
- **`STATUS.txt`:** contaminadas e clock fora da trava contam só a última tentativa de cada linha; as tentativas refeitas aparecem à parte.
- **`runs.csv`:** cada medição registra a sessão (`session`), o job (`slurm_job_id`) e a etapa-limite (`run_until`).
- **Saída de um job em lote:** fica no disco do nó, com cópia na área de cópias no fim (`STENCIL_LOCAL_LOG`).
- **Restauração:** se o disco do nó perdeu a campanha, os dados voltam de `raw.tar` e das partes, cada arquivo conferido pelo SHA-256.
- **Perfis de kernel:**
  - **Filtro:** o do HotSpot3D (`kernel_profile.py`) só reconhecia `hotspot_opt1_kernel` e `hotspot_mixed_kernel`. Com o Nsight Compute presente, as estratégias de incremento, temporais, Ozaki e de Tensor Cores sairiam `no_launches_profiled`. Agora todo kernel de passo de tempo é reconhecido, e um teste confere o filtro contra os `__global__` das fontes.
  - **Nsight Compute:** os perfis da tupi5 saem todos `ncu_unavailable` porque a imagem não traz o Nsight Compute. A tupi1 o tem no host (`/usr/local/cuda-12.3`, `12.4`, `13.1`), com os contadores liberados a usuários (`RmProfilingAdminOnly: 0`). `STENCIL_NCU_HOST=<pasta do CUDA do nó>` o monta no contêiner só para leitura. A opção fica desligada por padrão, porque os perfis alongam a passada de evidência.
- **`rerun_evidence.py`:** refaz uma fase de preparo mesmo depois do limite de tentativas automáticas.

**[IMPLEMENTADO — testes locais] Coleta fragmentada** (`experiments/runner/slurm/shard.sbatch` e `shards.py`):
- **Substituída em parte pela DEC-044 (11/11/2026):** o trabalho de cada job passou a ser decidido antes, no plano (distribuição prévia em CSV, alinhada aos blocos), e cada job pede o máximo por job da QoS. O trecho pelo tempo que resta, descrito abaixo, vale para as cadeias anteriores à DEC-044.
- **Sequência:** a coleta de um nó é uma sequência fixa de etapas, a mesma da execução completa: as fases antes dos blocos e, em cada bloco de réplica, a passada de evidência e depois as medições, na ordem sorteada.
- **Trecho de cada job:** um trecho contíguo dessa sequência, decidido no início do job (`shards.py limit`, passado como `run_experiment.py --until`): as etapas pendentes, a partir da primeira, até a última que cabe no tempo que resta ao job.
  - Os custos são as durações já medidas naquele nó e naquela campanha, com a trava dele; o arquivo de custos só vale para o que ainda não foi medido.
  - O trecho fica registrado no livro da cadeia (`shards.json`), na sessão da campanha e em cada medição (`run_until`).
  - Primeira versão descartada (antes de rodar no cluster): um plano fixo de fragmentos, com custos de outro nó. Na grace1 a 1275 MHz, cada etapa leva cerca do dobro do tempo que leva na tupi5, e a cadeia acumularia atraso; com custos superestimados, desperdiçaria tempo de job.
- **Estimativa** (`shards.py costs` e `plan`): quantos jobs a coleta leva, simulando o mesmo cálculo job a job com os custos de uma campanha já medida (pasta da campanha ou área de cópia, `raw.tar` e `parts/`). Padrões: 30 min de abertura no primeiro job (build, suíte de testes, diagnóstico, trava), 7 min nos seguintes, 20 min de fechamento, 90% do tempo útil.
- **Cadeia por nó** (`submit`): `--qos=short --time=04:00:00 -w <nó>`, dependências `afterany` (a campanha fica no disco local do nó). Os limites da QoS são conferidos a cada submissão, e uma folga fica abaixo do limite de jobs submetidos. Cadeias de nós diferentes (por exemplo, réplicas 1 a 8 numa tupi e 9 a 15 noutra, com `--replicates`) rodam em paralelo, e o nó continua sendo fator.
- **Automação:** cada job repõe a fila ao começar e ao terminar (`submit --continue`) e registra o progresso lido da campanha (`record`).
- **Parada automática:** a cadeia para sozinha quando a campanha termina, depois de dois jobs sem progresso (fila cancelada; `resume` a libera) ou no máximo de jobs (o dobro da estimativa, mais 5; `resume --more-jobs` amplia).
- **Ambiente:** cada job recebe o ambiente de quem submete sem `SLURM_*`, `STENCIL_*` e a pasta temporária do job anterior.
- **Cópia:** incremental, em `parts/part-NNNN.tar`: só o que mudou desde a última parte conferida, pelo mesmo caminho da cópia final (tar local, `sync`, SHA-256 relido). Uma parte que falha vai inteira na seguinte. Se o disco do nó perder a campanha, ela volta das partes.
- **Consolidação** (`consolidate`): reconstrói a campanha de cada nó, confere cada parte e o `MANIFEST.sha256`, informa os blocos completos e parciais e junta `runs_all.csv` e `validation_all.csv` com a coluna do nó. Nada é sobrescrito.
- **Metodologia:** o desenho, a ordem sorteada, as sementes, os binários, a trava, o aquecimento de cada sessão e os critérios são os mesmos da execução completa. A diferença é que um bloco pode atravessar vários jobs. As sessões caem em pontos da ordem sorteada do bloco e ficam registradas em cada medição, para entrar na análise como fator de perturbação.
- **Reservas de tempo do executor:**
  - a referência FP64, o aquecimento e os limites temporais (a referência com dt, dt/2 e dt/4: 7 vezes a duração dela) usam a duração conhecida, não o tempo limite de 30 min por execução;
  - uma fase de preparo sem trabalho pendente não reserva nada. Antes, a reserva dos passos fixos era avaliada sempre e, sem tempo, criava o arquivo de parada, e a sessão terminava sem trabalhar.

**[VALIDADO — tupi1, 10/11/2026] Cadeia de jobs emulada dentro do `salloc` 835881** (conjunto smoke, `shard.sbatch` sem `sbatch`, livro com profundidade 0, sessões limitadas por `STENCIL_TIME_LIMIT_S` a 50 min na primeira e 30 min nas seguintes):
- **Sessões:**
  1. compilou, passou na suíte de testes (24 de 24), fez o preparo e decidiu ir até `timed:126` (custos do arquivo). Parou exatamente ali, com 126 medições e 128 validações;
  2. decidiu, com as durações medidas na campanha, ir até `timed:230`. Reaplicou a trava registrada (2535 MHz), não repetiu a suíte de testes e aumentou a margem da parada pelo tamanho da cópia;
  3. fez as 26 medições restantes. A campanha foi detectada completa, e a cadeia encerrada.
- **Cópia:** três partes conferidas (311, 80 e 9 MiB).
- **Situação final:** 256 de 256 medições ok, 164 validações ok, nenhuma contaminada, nenhuma fora da trava.
- **Consolidação:** reconstruiu a campanha a partir das partes. Pelo `MANIFEST.sha256`, 8.308 arquivos conferidos e nenhum divergente; dois arquivos ficaram no nó por regra (estados binários).
- **Mesmos resultados da execução completa:** nas 164 linhas com estado final registrado, o SHA-256 é idêntico ao do smoke da manhã, que rodou a execução completa no commit 58f44a5 (kernels anteriores, sem trava). Isso vale para todas as estratégias, incluídas as 12 de Tensor Cores.
- **Tentativas anteriores:** três delas acharam os três defeitos listados acima, todos corrigidos e cobertos por testes. Nelas, a parada por TERM restaurou os controles sem deixar processos, e uma cadeia sem progresso parou sozinha depois de duas sessões vazias.
- **Build final** (o da cópia de trabalho desse teste, com a suíte de testes aprovada): estados finais idênticos bit a bit aos da implementação anterior em 17 combinações (Fletcher e HotSpot3D; validação c184 e medição c120), com os mesmos tempos da rodada de 5 repetições.

**[VALIDADO — tupi1] Perfis com o Nsight Compute do nó** (2025.4, montado no contêiner; um passo de tempo do Fletcher c120 por estratégia; não são medições de desempenho):

| Estratégia | Tempo por passo, antes → depois | Warps ativos | Pipe de Tensor Cores (HMMA/IMMA) | Pipe de FP64 | ALU |
|---|---|---|---|---|---|
| `fp32` | 0,48 ms → 0,48 ms | 17% | — | — | 7% |
| `tc16` | 3,54 → 1,36 ms | 8% → 33% | 0,3% → 0,7% | — | 12% → 24% |
| `tcbf16x9` | 14,7 → 2,5 ms | 8% → 33% | 0,6% → 3,4% | — | 14% → 23% |
| `tci8fp64` | 49,6 → 16,3 ms | 8% → 17% | 0,6% → 1,9% | 17% → 51% | 26% → 16% |
| `tci8crt` | 273,6 → 26,0 ms | 8% → 17% | 0,1% → 0,8% | 3% → 32% | 11% → 23% |

- Nesse stencil, os Tensor Cores ficam quase ociosos: o custo está no trabalho escalar em volta das MMAs (endereços, conversões, memória compartilhada).
- Nas estratégias inteiras, o limite passou a ser o pipe de FP64 da reconstrução e do epílogo, que o método faz em FP64. Na RTX 4090, ele tem 1/64 da vazão de FP32. Por isso essas estratégias não alcançam o FP64 nativo nessa placa.

**Testes:** 101 em `tests/runner`, sem GPU nem Slurm:
- sequência por `--until` igual à da execução completa, cortada em qualquer etapa;
- trecho de cada job pelo tempo que resta, com custos medidos ou do arquivo, e estimativa da cadeia;
- reserva de tempo;
- cadeia com programas de mentira no lugar de `sbatch`, `squeue`, `sacctmgr` e `scancel`;
- limites lidos da saída real do `scontrol`;
- partes incrementais com falha e retomada;
- restauração;
- consolidação de dois nós.

**Recomeço do bloco 1 no novo commit (DECISÃO DO USUÁRIO em 10/11/2026, cerca de 14:55):** "Recomeça agora na grace1 e tupi5 o bloco 1 e continua investigando na tupi1 e buscando melhorar".
- **Commits:** as mudanças acima foram para a `main` (166a1f7, ecca7da, 4a4abd8 e 5e4cb1e).
- **Campanhas de 58f44a5:** paradas entre duas linhas às 14:56, com os dados guardados e retomáveis com `STENCIL_COMMIT=58f44a5`.
  - tupi5: 649 medições do bloco 1, 2 por tempo limite (`tci8crt` c376 e c504).
  - grace1: 318 validações do bloco 1, 1 por tempo limite (`dp4afp64` c504); cópia final de 5 GB às 14:59.
- **Campanhas novas, no commit 5e4cb1e:** às 15:02 na tupi5 (trava de 2535 MHz) e às 15:03 na grace1 (`STENCIL_CLOCK_MHZ=1275`).
  - Rodam a partir de clones no disco de cada nó (`/scratch/phcrigon/src-5e4cb1e` e `/ssd/phcrigon/src-5e4cb1e`), porque a cópia final da campanha antiga da tupi5 ainda usava os scripts do clone do `/home`.
  - As novas fazem o preparo e o bloco 1 até o fim dos jobs atuais. Depois continuam em cadeias de jobs de 4 h.

**[PENDENTE]:**
- nova rodada de otimização dos kernels na tupi1: concluída e com commit em `854df4a` (ver DEC-041);
- cortes do desenho, à luz dos novos tempos (decisão do usuário): substituídos pelo desenho v2 da DEC-041;
- perfis de kernel nas campanhas com o Nsight Compute do nó (`STENCIL_NCU_HOST`), que alongam a passada de evidência (decisão do usuário);
- na grace1, a fase 2 (passos fixos) falhou como na tupi5, pelo mesmo motivo (commit 58f44a5). Ela pode ser refeita com o `rerun_evidence.py` depois da parada das 23:43, sem interromper a campanha (decisão do usuário).

### DEC-041 — Desenho v2: cargas do HotSpot3D no formato do Rodinia, 5.000 passos, só a fase de desempenho e correções da auditoria
**Status:** DECISÃO DO USUÁRIO em 10/11/2026 (“Estou de acordo! Pode iniciar a implementação!”), sobre a proposta de correção apresentada no chat. Implementação na branch `perf/tensor-round2`, validada localmente, com smoke e jobs de teste na tupi1. As campanhas de `5e4cb1e` na tupi5 e na grace1 **continuam sem alteração**; o desenho v2 é uma campanha nova, com início a decidir.
**Origem:** relatórios de 10/11 “Auditoria do fatorial stencil” (diagnóstico da L40S) e “Engenharia experimental do projeto stencil” (32 achados, plano em quatro etapas), publicados como artefatos privados.

**Kernels:** a rodada 2 de otimização entrou em `854df4a`: estados finais idênticos bit a bit ao `5e4cb1e`, CTest 24/24 na tupi1; Fletcher 1,15 a 2,26 vezes mais rápido nas estratégias de Tensor Core e inteiras, HotSpot3D c248 de 0,98 a 1,15 vez (o `tci8crt` ficou 2% mais lento); FP32 e FP64 sem mudança.

**Desenho v2 (`unified_stencil_experiment/2`):**
- HotSpot3D: 8 cargas com o formato de chip do Rodinia, todas com **5.000 passos**: 512×512×8 e 1024×1024×{4, 8, 16, 32, 64, 128, 256}. O passo de tempo original vale em todas (o esquema explícito fica estável até cerca de 1.300 elementos no plano), então todas simulam o mesmo tempo, 0,73 ms. Entrada sintética, semente 1. O tamanho cresce por camadas, e a transição do regime de cache para o de memória fica dentro da faixa.
- Fletcher: as 8 cargas cúbicas c120–c536, com 500 passos, sem mudança.
- 1.024 tratamentos por bloco, 15 blocos, 15.360 medições por nó; acurácia no bloco 1 e em todas as linhas SR.

**Fases:** a campanha passa a ser referências FP64 e desempenho aleatorizado. Limites temporais, passos fixos e passada de evidências saem da campanha; o código fica, ligado por opção. Os limites temporais rodam como experimento avulso. O perfil de kernels, as amostras de campo com diagnósticos e a entrada real do Rodinia viram investigação dirigida, com seleção pelos critérios do `docs/09` e controles sorteados.

**Medição:** duração mínima de 2 s, por repetição interna da simulação (estado inicial recarregado fora da região medida). Checksum do estado final em toda medição (proposto na GPU; calculado no host sobre a cópia que a medição já faz, com aprovação do usuário; ver Implementação). Linhas de acurácia gravam p e q no Fletcher e, depois da região medida, rodam uma simulação extra com amostras do campo a cada 1/10 dos passos, para a evolução do erro. Energia pelo contador da NVML nas fronteiras da região.

**Validade e falhas:** uma regra única (`valid`, `invalid_reasons`) para o executor, a consolidação e a análise. Falha do instrumento (clock, contaminação) repete até 3 vezes na sessão; falha do tratamento (tempo-limite, erro) vira final, censurada, depois de 2 tentativas; memória insuficiente e domínio não suportado são resultados, não falhas. Sentinela fixa no início e no fim de cada sessão, fora do desenho.

**Critério do Fletcher:** passa a ser o do comparador original, `max_abs_error_rel_running_plane_max ≤ 0,1` nos campos p e q (o anterior usava o máximo global da referência, mais permissivo). HotSpot3D mantém `max_abs_error ≤ 0,001 K`.

**Réplicas e análise:** 15 blocos; a regra de precisão do `docs/09` (piloto de 3 blocos, meta de 0,5% na meia-largura) é avaliada no bloco 3. Plano de análise fixado em `docs/09-plano-de-analise.md` e `analysis/factorial/plan.json`.

**Diretórios:** campanhas novas em `results/raw/<commit>-<experimento>-<nó>-<UTC>`; derivados em `results/processed/<mesmo id>` (um para um) ou `results/processed/<commit da análise>-<análise>-<UTC>` com `inputs.json`, quando a análise junta vários dados brutos. Os dados brutos são imutáveis depois do fim da campanha. Dados antigos em `data/` e `results/` ficam onde estão. Os catálogos de carga passam de `workloads/` para `experiments/workloads/`, junto com o restante da configuração experimental.

**Implementação (10/11, branch `perf/tensor-round2`, commits locais, sem push):**
- `a5dd310` plano e DEC-041; `bd84b42` executor (regra única de validade, teto de tentativas, gravação segura, critério do Fletcher, consolidação pela união das colunas); `e46a6c6` desenho v2 e catálogos em `experiments/workloads/`.
- `d059d48` binários: `--min-region-s` repete a simulação inteira do mesmo estado inicial (restaurado fora dos eventos) até a soma dos tempos de kernel chegar ao mínimo; `kernel_region_s` continua sendo a primeira repetição e `kernel_time_per_sim_s` é a mediana; `time_total_s` continua descrevendo uma simulação. Contador de energia lido nas fronteiras do bloco de repetições e potência instantânea em cada amostra. `--post-sample-every` roda, depois da região medida e do NVML, a simulação extra das amostras, no mesmo processo (reaproveita modelo e alocações; num processo separado, o modelo do Fletcher c536 seria reconstruído a cada linha de acurácia, horas a mais por nó). JSON gravado com fsync e renomeação; `stencil_compare` com métricas `null` quando nada é comparado.
- **Desvio da proposta, aprovado pelo usuário em 10/11 (“Pode manter!”):** o checksum do estado final é calculado no host, sobre a cópia que a medição já faz (HotSpot3D: o D2H da região; Fletcher: a cópia do estado final, depois da região), e não por um kernel na GPU: o resultado é o mesmo (os mesmos bits), sem trabalho extra na GPU entre as medições (preferência registrada do usuário por medições sem trabalho intercalado).
- `9a99a65` executor v2: repetições em toda medição, opções de amostragem nas linhas de acurácia (a cada 1/10 dos passos; stride ⌈maior dimensão/32⌉, iguais na referência FP64), `evolution.csv` por linha e coluna `acc_checksum_match`.
- `fb65c65` sonda de clock (achados C1 e C2): todas as estratégias ativas nas cargas do desenho, regiões de 5 s pela repetição interna, janela pela estabilização do clock e verificação curta estratificada em cada job de trava fixa.
- `cebe8c2` e `46734e5` orquestração: layout `results/raw/<commit7>-<experimento>-<nó>-<UTC>` (retomada pela pasta mais recente do mesmo commit, experimento e nó), `results/processed/<commit7>-consolidation-<UTC>` com `inputs.json`; orquestração extraída do commit da cadeia (achado P3) com SHA-256 por job; imagem com SHA-256 obrigatório, ID registrado e conferido na retomada, construtora fixada por digest (P2); sinais do Slurm tratados desde o início, registro no livro também quando o Slurm encerra o job, contêineres parados por rótulo, trava da sessão em caminho fixo, aviso opcional pelo ntfy (`NTFY_TOPIC` do ambiente; R6); trava de 1275 MHz da L40S gravada na plataforma da grace, verificada sob carga no primeiro job (P3).
- `533c5e9`, `7eab98a`, `ab0eacb` análise (P9, `analysis/factorial/`, feita por um subagente e revisada) e `1a1bfad` ajustes da revisão: contrato de colunas alinhado ao que o executor grava (campo da amostra, `tag` das sentinelas, colunas novas), sentinelas com a mesma regra de validade, saída padrão em `results/processed/<commit7>-factorial-analysis-<UTC>`. Escolhas da análise a registrar: unidade = (nó, aplicação, estratégia, carga, bloco), primeira tentativa válida por `start_utc`; linhas válidas que violam um invariante de tempo saem das análises de tempo e ficam listadas; modelo de médias por célula por nó e aplicação, com bloco e sessão, recuando para só bloco e depois `gls` (registrado); bootstrap percentil de blocos na escala log como verificação de robustez; contrastes do §1 confirmatórios e BH só na família exploratória; H3 com corte na mediana de células; H4 com τ-b de Kendall; erro da fronteira de Pareto pela métrica de aceitação (o pior de p e q no Fletcher); regra de réplicas no pior caso da variância de sessão.
- `868c9c6` investigação dirigida (P8): `investigation_design.py` a partir de `lista_investigacao.csv` da análise, `run_investigation.py` (perfil, campos com diagnósticos, evolução, limites temporais) e `investigation.sbatch`.
- Testes locais: 150 do executor, 11 da análise (R 4.1.2 do sistema e R 4.5.3 do ambiente Nix), `test_stencil_compare` 18/18 na CPU; compilação de HotSpot3D, comparador e cinco variantes do Fletcher no shell Nix.

**Validação na tupi1 (10/11, job 835881, clone limpo do commit em `/scratch/phcrigon/v2-repo`):**
- Build completo no contêiner sem erros; CTest 24/25 em `1a1bfad`. A falha era do teste novo: com região mínima fixa de 0,05 s, o Fletcher FP64 (0,060 s por simulação na RTX 4090) faz uma repetição só, o que está correto. O teste passou a pedir pelo menos três simulações (`c312486`) e passa: 97 verificações, entre elas estados finais idênticos bit a bit com e sem repetições (HotSpot3D fp32, fp64, fp16dsr, fp32t4, tc16; Fletcher fp32, fp64, fp16ssr, q16sr, bfp8tc16), também com grafo CUDA, checksum igual ao do modo validate e amostras da simulação depois da região idênticas às do modo validate (p e q no Fletcher).
- Cadeia emulada do smoke v2 (sessões pelo `shard.sbatch`, sem `sbatch`): a sessão 1 passou pela verificação prévia, extraiu a orquestração do commit (SHA-256 por job), criou as pastas no layout novo, refez build e suíte e parou na verificação curta da trava, como projetado (DIFF-43); controles restaurados e job registrado no livro.

**Trava calibrada por nó (DIFF-43; decisão do usuário em 10/11):** a trava deixa de ser fixa por modelo de GPU. O primeiro job de
cada campanha, num nó sem trava em cache para a mesma configuração, faz um teste de estresse rápido (todas as estratégias ativas
uma vez nas cargas de maior potência, regiões de 2 s, cerca de 10 min), escolhe a trava (maior clock aceito abaixo do menor
sustentado menos 30 MHz), a verifica sob carga com aquecimento de 30 s nos pares que limitaram ou chegaram perto do limite e nos
kernels Tensor Core e DP4A, desce degraus de 15 MHz se precisar e grava a trava verificada em `~/stencil-locks` (chave: nó, GPU,
driver, limite de potência, código dos kernels, imagem, catálogo e receita). No mesmo nó e na mesma configuração, os jobs só
reaplicam a trava e fazem a verificação curta; sem trava verificada, a sessão para sem medir. Uma trava por estratégia foi
descartada (confundiria o clock com a estratégia). As placas RTX 4090 da tupi1 e da tupi5 têm limites de potência diferentes
(450 W e 500 W), outro motivo para a calibração por nó. A validação num job da tupi5 (836061, submetido às 21:23) foi cancelada:
a tupi5 e as demais 4090 livres estão drenadas para atualização de BIOS, e a tupi1 não aplica travas abaixo de 2535 MHz. Por
decisão do usuário, a calibração roda no primeiro job da campanha v2 na tupi5, como parte do fluxo normal.

**[PENDENTE]:**
- calibração da trava da tupi5 no primeiro job da campanha v2, depois da atualização de BIOS (pela sessão, automática);
- smoke da automação com a trava calibrada (retomada, TERM, partes, consolidação e análise), num nó que aceite a trava;
- experimentos de caracterização (abaixo), depois da trava validada (decisão do usuário: “temos que ter padrão”);
- experimentos de validação na tupi1: energia em carga constante (M1), efeito do observador (NVML ligada × desligada, M4) e visibilidade da checagem de concorrência (R8);
- início da campanha v2 nos nós de medição (decisão do usuário).

### DEC-042: correções da validação do smoke v2 na tupi1, cache da trava pelas cargas da calibração e estado do PCAD em 11/11
**Status:** DECISÃO DO USUÁRIO em 11/11/2026: a branch `fix/lock-check-design-workloads` (5 commits sobre a `main` em `8289052`, publicada do Ubuntu) é a fonte de verdade para continuar; as propostas 1 a 5 da revisão de 11/11 foram aprovadas ("pode fazer as propostas 1 até 5").

**Correções da validação na tupi1 (10/11, noite, job 835881).** Pelas mensagens dos commits; os registros da validação ficaram no scratch da tupi1 e não foram conferidos nesta revisão:
- `f615d05`: a calibração e as verificações da trava usam as cargas do desenho em execução (`calibration_workloads`): as padrão, quando estão no desenho (o completo as tem), e, senão, a maior de cada aplicação nele. Pedido do usuário: o teste de estresse com "os exemplos que vamos executar".
- `1b822be`: teto de 1 milhão de repetições nas execuções da sonda (DIFF-44).
- `6737106`: aquecimento e sentinelas que não cabem no job ficam de fora sem pedir a parada da sessão (DIFF-45).
- `a5f4f95`: a consolidação só junta as campanhas do executor (DIFF-46).
- `8de4561`: a pasta do arquivo de parada é criada pelo sbatch, pelo executor e pelo vigia do prazo (DIFF-47).

**Cache da trava pelas cargas da calibração (DIFF-48, `e6cab44`).** Achado na revisão de 11/11, por leitura do código:
- **Problema:** depois de `f615d05`, um smoke rodado primeiro num nó calibra a trava nas malhas de 24³ e a grava com a mesma chave que a campanha completa consulta, porque a chave (`lock_cache_fields`) não tinha as cargas. A campanha completa aplicaria essa trava só com a verificação curta, sem os 30 s de aquecimento da calibração, e o registro diria "mesma configuração". A receita ainda citava as cargas padrão.
- **Correção:** as cargas da calibração (`calibration_workloads`, agora em `common.py`) entram na chave, e uma chave sem elas não usa o cache; `lock-get` e `lock-put` recebem o `--design` da sessão (`pcad_session.sh`); a receita passa a "calibração v2" e deixa de citar cargas fixas.
- **Testes:** a trava gravada pelo smoke não é encontrada pela campanha completa nem sem desenho, pela linha de comando com um `nvidia-smi` falso; `get` e `put` sem as cargas não gravam nem leem. `test_clock_probe`: 11 de 11 no Mac, com 100% das linhas das funções do cache (módulo `trace` da biblioteca padrão). As outras suítes de `tests/runner` têm no Mac as mesmas falhas de antes da mudança, todas do macOS (DEC-043).

**Estado do PCAD em 11/11/2026** (consultas de leitura a partir do Mac, às 11:20 e às 11:36; nenhum job criado):
- **Jobs:** nenhum do usuário. 835860 (tupi5), 835856 (grace1) e 835881 (tupi1) terminaram por limite de tempo; 836061 (validação v2) foi cancelado pelo usuário antes de começar.
- **Nós:** tupi3, tupi4 e tupi6 em DOWN+DRAIN e tupi5 em IDLE+DRAIN, para atualização de BIOS (motivos P0016 a P0021; a tupi5 não foi reiniciada desde 19/10). tupi1, tupi2, grace1 e grace2 com jobs de outros usuários. Início estimado de um job de 4 h (`sbatch --test-only`): tupi2 às 18:34 e grace1 às 21:51.
- **Clone, imagens e cache:** o clone do PCAD está em `b9d1290` (`main`, sem alterações), atrás do GitHub; as imagens `nixpkgs-6f06d20` (x86_64 e aarch64) correspondem ao `flake.lock`; os dados do Rodinia estão presentes; `~/stencil-locks` ainda não existe.
- **Campanha `5e4cb1e` da grace1 sem cópia final:** não há `raw.tar` nem `COPIA_FINAL.txt` em `~/stencil-factorial-full/5e4cb1e/grace1`, e o `STATUS.txt` parou em 10/11 às 15:03:57. Os dados estão só em `grace1:/ssd/phcrigon/stencil-factorial-full-5e4cb1e`; a causa não foi determinada (o log do job ficou no nó). Pela leitura do `factorial.sbatch` atual, `STENCIL_COMMIT=5e4cb1e STENCIL_COPY_ONLY=1` extrai a orquestração daquele commit e usa o layout `data/raw` e o `/ssd` da grace1. Não se sabe se o PCAD mantém o `/ssd/<usuário>` entre jobs.
- **tupi5:** as cópias de `58f44a5` (34.109 MiB) e de `5e4cb1e` (16.699 MiB) estão completas; 52 GiB de estados de campo de cada uma ficaram no nó (`LEFT_ON_NODE.sha256`), reproduzíveis bit a bit.
- **BIOS:** o inventário registra a VBIOS da GPU (`collect_env.sh`), mas não a BIOS do sistema, e a chave do cache da trava também não. Uma campanha que atravesse a atualização num mesmo nó misturaria as duas plataformas sem marca.
- **Atualização de BIOS das poti e da tupi3 a tupi6 (aviso do suporte do PCAD na lista hpc-users-l, 11/11/2026):** BIOS Gigabyte Z790 UD AX para F18 e microcódigo efetivo de 0x132 para 0x137 em poti1 a poti5 e tupi3 a tupi6, por causa da instabilidade conhecida dos Raptor Lake ("Vmin Shift"). Perfil Intel Default Settings (PL1 = PL2 = 253 W; IccMax, load line e CEP nos valores Intel), turbo e C-states nos padrões da BIOS e Secure Boot desligado, como antes; SO, kernel, driver NVIDIA (590.44.01) e governor sem mudança. Segundo o suporte, o microcódigo altera a curva tensão/frequência, e energia e desempenho não são comparáveis antes e depois. tupi1 e tupi2 (Xeon) e os nós grace não foram afetados. Com jobs de 8 threads, as tupi ficam em 60 a 70 W e 55 °C, sem limitação térmica (já era assim). **Consequência:** as campanhas da tupi5 de `58f44a5` e `5e4cb1e` foram medidas antes da atualização (pelo aviso, com o microcódigo 0x132); o que for medido nela depois, com o 0x137, não se junta a elas.

**Integração (proposta 2):** a branch vai para a `main` por avanço direto (`git merge --ff-only`), que mantém os SHAs gravados pelas campanhas; o "Rebase and merge" do GitHub criaria SHAs novos. A `main` passa a ser a referência das execuções.

**[PENDENTE]:**
- cópia avulsa dos dados de `5e4cb1e` da grace1 e smoke v2 com a trava calibrada, num job `short` na grace1 (proposta 3), com o clone do PCAD atualizado no próprio nó;
- ~~registrar a BIOS do sistema e o microcódigo no inventário e na chave do cache da trava~~: não será feito (DECISÃO DO USUÁRIO em 11/11/2026, depois do aviso do suporte: "não precisa registrar BIOS e microcódigo");
- teste de regressão próprio para o teto de repetições da sonda (`1b822be`);
- calibração da trava da tupi5 depois da BIOS e as demais pendências da DEC-041.

### DEC-043: desenvolvimento alternado entre o Ubuntu e um Mac
**Status:** pedido do usuário em 11/11/2026: alternar entre o Mac (presencialmente) e o desktop Ubuntu (em casa), com continuidade, consistência e reprodutibilidade. Diagnóstico feito no Mac, só com leituras; ajustes aprovados com as propostas 1 a 5 (DEC-042).

**[VALIDADO, 11/11] Mac:**
- **Plataforma:** macOS 26.5.1, Apple Silicon (arm64), sem GPU NVIDIA; zsh e locale pt_BR.UTF-8; Git 2.50.1 com a identidade do projeto e sem hooks.
- **Presentes:** OpenSSH 10.2; openrsync (protocolo 29, com `--partial` e `--progress`, sem `--append-verify`); `sha256sum -c`; bsdtar; Python 3.9.6; CMake 4.3; gh 2.90; jq; cliente Docker 28.1, com o daemon parado.
- **Ausentes:** CUDA, Nix, R, pandoc, Podman, tmux e `timeout`; numpy, matplotlib e Pillow. O `/usr/bin/env bash` é o bash 3.2, e `sed`, `date`, `wc` e `tar` são os do BSD.

**O que roda no Mac:**
- edição, Git e documentação;
- orquestração do PCAD por SSH: consultas e submissão no frontend, nós por `ProxyJump`;
- cópia e conferência de dados (`rsync`, `sha256sum -c`, `tar -xf`);
- em `tests/runner`, passam test_accuracy_evolution, test_clock_probe, test_layout, test_rowstate, test_shards_v2, test_unified_runner, test_v2_measurement e test_v2_runner.

**O que fica no Linux (Ubuntu ou contêiner no nó):** compilação, CTest e medições; e os testes que dependem do Linux: test_investigation (`os.sched_getaffinity`), test_node_portability (`date -d` do GNU em `job_time_left.sh`, `wc` do BSD) e test_shards (o `tar` do macOS grava arquivos `._*`). **Atualização (11/11, tarde):** os três passam no Mac dentro de `nix develop`, test_investigation depois da DIFF-50.

**Acesso ao PCAD pelo Mac:** o `~/.ssh/config` do Mac tem `Host gppd gppd-hpc gppd-hpc.inf.ufrgs.br` (usuário do PCAD) e `Host tupi? grace? poti?` com `ProxyJump gppd`, como em `environment/README.md` §1.1. Os comandos deste repositório (`ssh -J gppd-hpc <nó>`) valem iguais nas duas máquinas; a cópia anterior do arquivo ficou em `~/.ssh/config.bak-20261111`.

**Rotina de alternância:** ao começar, `git pull --ff-only`; ao terminar, commit e `push`; nada sem commit numa máquina só. O clone do PCAD só recebe `pull` ou avanço direto, feito de um nó.

**Fora do Git e ausentes no Mac:** `report/etapa2/` (as fontes do pré-relatório não estão em nenhum ramo), `data/raw/`, `data/tupi5/`, `dist/`, os PDFs de `references/aulas/` (fora do Git por licença) e os dados 512 do Rodinia (só usados nos nós, presentes no PCAD).

**[PENDENTE]:**
- Fase 2 no Mac: instalar o Nix (exige a senha de administrador) e acrescentar ao `flake.nix` um shell só de análise para `aarch64-darwin`, sem CUDA e com o mesmo nixpkgs fixado; os resultados oficiais continuam renderizados numa só plataforma. **Resolvido em 11/11 (abaixo).**
- no Ubuntu: versionar as fontes do pré-relatório, se for o caso, e copiar os PDFs das aulas; os dados das campanhas vêm do `/home` do PCAD (`raw.tar` com SHA-256). **Fora por ora (DECISÃO DO USUÁRIO em 11/11/2026):** a Etapa 2 já foi apresentada; o relatório final da Etapa 3, mais completo, terá um gerador novo.

**Decisões do usuário em 11/11/2026 (tarde):**
- **Uso do Mac:** o Mac não roda experimentos (não tem GPU NVIDIA). Ele orquestra as alocações e submissões do PCAD, e todo experimento roda nos nós de computação quando houver um disponível. Testes de código e de scripts que não executam o experimento podem rodar no Mac para validar mudanças.
- **`.DS_Store`:** ignorado no Mac pelo ignore global do Git (`~/.config/git/ignore`), e não pelo `.gitignore` do repositório: só o Finder do macOS o cria, e o Ubuntu nunca o gera.

**[VALIDADO, 11/11] Fase 2 no Mac:**
- **Nix:** 2.35.6, pelo instalador oficial, multiusuário, com volume APFS em `/nix`; instalado e validado pelo usuário. Flakes habilitados em `~/.config/nix/nix.conf`.
- **`flake.nix`:** shell `default` para `aarch64-darwin` (`mkAnalysisShell`). Tem os mesmos pacotes de R e as mesmas fontes do shell Linux (agora em `mkREnv` e `mkFonts`), pandoc, Python, Git e os utilitários do GNU com o bash 5, porque os scripts e os testes foram escritos para os nós Linux. Sem CUDA; mesma revisão do nixpkgs (`flake.lock` inalterado).
- **Linux inalterado:** os drvPath dos shells `default` e `node` e da imagem `container`, em x86_64 e aarch64, são os mesmos antes e depois da mudança (6 de 6). Nada muda no Ubuntu nem na imagem do PCAD.
- **Montagem no Mac:** 320 caminhos do cache.nixos.org (880 MiB) e 24 derivações compiladas localmente (pacotes de R sem binário para macOS nesta revisão), em 2 min 8 s.
- **Verificado no shell:** R 4.5.3 (14 de 14 pacotes, com `nlme`), pandoc 3.7.0.2, fontes TeX Gyre Heros e Termes e Latin Modern, Python 3.13.17, bash 5.3, `date -d`, `timeout`, `tar` e `wc` do GNU.
- **Testes no shell:** `tests/analysis/test_factorial_analysis.py` 7 de 7, depois da correção do teste (e) (DIFF-49); em `tests/runner`, todos passam, menos `test_investigation` (`os.sched_getaffinity` não existe no macOS). `test_node_portability` (60) e `test_shards` (25), que fora do shell falham pelos utilitários do BSD, passam. Depois da DIFF-50, os 169 testes de `tests/runner` e os 7 da análise passam no shell.

**Dry-run sem afinidade de CPU (DECISÃO DO USUÁRIO em 11/11/2026: "descobrir as CPUs só quando algo for de fato executar", sem mudar o Linux, a tupi e a grace; DIFF-50):**
- **Mudança:** em `run_campaign.py` (base de `run_experiment.py` e `rerun_evidence.py`) e em `run_investigation.py`, as CPUs de medição deixaram o construtor e viraram uma propriedade calculada no primeiro uso (`functools.cached_property`).
- **Linux inalterado:** a propriedade chama `resolve_cpus` com os mesmos argumentos, uma vez por execução. A fixação só acontece nos processos filhos (`preexec_fn`), então a afinidade do executor não muda e o valor é o mesmo de antes. Os usos reais (metadados e log em `prepare()`, cada `run_process`, as fases de evidência) acessam a propriedade antes de iniciar qualquer processo.
- **Por que não descobrir em `prepare()`:** o `rerun_evidence.py` roda as fases de evidência sem `prepare()`; ali, um valor preenchido só em `prepare()` faria as execuções saírem sem fixação de CPU, sem aviso.
- **Testes:** os `--dry-run` de `run_experiment.py` (smoke, 256 linhas), `run_campaign.py` (piloto v2, 12 linhas) e `run_investigation.py` (4 linhas) rodam com `resolve_cpus` trocada por uma função que falha se chamada. Nas duas classes, o primeiro acesso a `.cpus` chama `resolve_cpus` uma vez, com `("auto", "0")`, e guarda o valor. Sem a correção, esses testes falham (2 falhas e 1 erro em cada arquivo); com ela, passam no Python do sistema do macOS (sem `os.sched_getaffinity`) e no shell Nix. Os dry-runs reais também rodam no Mac.
- **R do Homebrew:** fora do shell, o Mac tem também um R 4.6.2 do Homebrew (instalado em 11/11 às 13:14), sem os pacotes da análise. Fora do shell, o teste da análise o encontra e falha no `setUpClass`. A análise usa o R do shell Nix.

### DEC-044: distribuição prévia do trabalho da cadeia de jobs, ao máximo da QoS
**Status:** DECISÃO DO USUÁRIO em 11/11/2026, sobre a proposta apresentada no chat ("Está aprovado a proposta para voce implementar, implemente direto na main"), com os cinco pontos aprovados: revisão depois do bloco 1, regra das partes, correções menores no mesmo pacote, registro das saídas antecipadas e queda proposital no smoke. Implementado com testes locais (Mac, shell Nix); validado no PCAD em 11/11 (smoke em cadeia na tupi2, sem a queda proposital, DIFF-56) e em 12/11 com a queda proposital na grace2 e na tupi5 (a poti1 parou na verificação prévia, DIFF-57).

**Pedidos do usuário (11/11/2026):**
- **Duração dos jobs:** "o menor valor de tempo de alocação deve ser o que é o qos short do PCAD", sempre "com o máximo para ainda se enquadrar em qos short", conferido no cluster a cada vez, "pois pode mudar". A prioridade do PCAD não depende do tempo pedido (pesos de idade, fairshare, partição e QoS; sem fator de tamanho), e um job que termina antes libera o nó.
- **Trabalho de cada job decidido antes:** "ao fazer a distribuição de um trabalho em N jobs, esteja já feita a divisão do trabalho que cada um deles vai executar", sem seguir executando enquanto houver tempo, num CSV criado automaticamente.
- **Sobras no mesmo nó:** o trabalho que um job não termina (atraso, queda do nó) fica com a cadeia do mesmo nó, para não misturar nós em comparações que devem ser justas.
- **`--replicates`:** "pode manter ela como uma opção possivel mas nao deve ser default", só com a opção explícita, e sem ela "nunca vai fazer isso".

**O que muda (em relação à DEC-040):**
- **Duração dos jobs:** o máximo por job da QoS, lido no cluster (`sacctmgr`; nos nós, `scontrol show assoc_mgr`) no `plan` e a cada submissão. Se o máximo cair abaixo do usado no plano, a cadeia é interrompida e pede um plano novo; se subir, os jobs pedem o novo máximo. Sem resposta do cluster, só com `--assume-limits`. O `--job-time` saiu do `plan`.
- **Distribuição prévia:** o `plan` grava `<plano>-distribuicao.csv` (uma linha por job: bloco, parte, primeira e última etapa, execuções e tempo estimado) e `<plano>-distribuicao-linhas.csv` (a linha de cada execução), com os SHA-256 no plano. O `submit` confere o esquema, o desenho e os arquivos antes de copiar ou submeter qualquer coisa, também no `--dry-run`, que não grava nada. A área da cadeia guarda as cópias (`costs.csv`, `distribuicao-v1.csv`, `distribuicao-linhas-v1.csv`), e `distribuicao.csv` mostra o estado atual de cada linha.
- **Regra das partes:** as linhas seguem os blocos. Cada bloco vai num job ou, se não couber no tempo útil, todos os blocos do 2 em diante são divididos no mesmo número k de partes de tempo estimado igual. O k é o menor que faz cada parte caber; uma execução maior que o tempo útil fica sozinha. O bloco 1 tem k próprio, porque divide o primeiro job com o preparo; se o preparo deixar menos da metade do tempo útil, ele vai sozinho na linha 1.
- **Preparo:** no desenho v2, a soma das referências FP64 de cada carga pelos custos; 5.400 s só no v1 ou com as fases de preparo dele; `--setup-s` continua (DIFF-53).
- **Execução:** cada job executa exatamente a sua linha (`shards.py limit` devolve o `--until` dela) e nada além. A ordem sorteada não muda. As sessões caem nos limites de bloco ou de parte, os mesmos em todos os blocos depois do primeiro, e não em pontos que variam com o tempo que sobra: um bloqueio planejado, como pede o modelo da docs/09 (`(1|bloco:sessão)`).
- **Sobras:** se um job não termina a sua linha (tempo, queda do nó, erro), o próximo job da mesma cadeia, no mesmo nó, executa só o que falta. A sobra é uma linha nova (`kind=leftover`, `of_line`), com o motivo: o registrado no fim do job ou, sem registro, a queda. As linhas seguintes não mudam, e o trabalho de um nó nunca vai para outro.
- **Revisão depois do bloco 1:** concluído o bloco 1, as linhas ainda não iniciadas são redistribuídas uma única vez, pela mesma regra, com as durações medidas no nó (`distribuicao-v2.csv` e `distribuicao-linhas-v2.csv`); `plan --no-revision` a desliga. Isso responde à objeção da DEC-040 a um plano fixo, feito com custos de outro nó (na grace1, cerca do dobro do tempo da tupi5): um atraso no bloco 1 vira sobra no mesmo nó, e o resto da coleta usa as durações do próprio nó.
- **`--replicates`:** continua possível, só no `plan` e só com a opção; nunca é o padrão. O plano, a submissão e o status avisam que o nó fica confundido com os blocos. Fora de uma cadeia, uma `STENCIL_REPLICATES` no ambiente faz o `factorial.sbatch` parar antes de qualquer alteração.
- **Saídas antecipadas:** um job da cadeia que para antes da sessão (verificação prévia com bloqueio, imagem, commit) fica no livro com o motivo (`record --early-exit`), e a linha dele fica parcial. Ele conta como job sem progresso; dois seguidos interrompem a cadeia e cancelam a fila (DIFF-52).
- **Correções menores, no mesmo pacote:** trava POSIX do livro e `status` só de leitura (DIFF-51), custos no layout `results/raw` (DIFF-54) e consultas sem as ferramentas do Slurm (DIFF-55).

**O que não muda:** o desenho, a ordem sorteada, as sementes, os binários, a trava, o aquecimento de cada sessão, os critérios de validade e a execução completa (`factorial.sbatch` submetido direto). Cada medição continua registrando a sessão, o job e a etapa-limite (`run_until`).

**[VALIDADO, 11/11, Mac] Testes locais, sem GPU nem Slurm:**
- **Suítes:** no shell Nix, os 210 testes de `tests/runner` passam (`test_shards` 65, `test_node_portability` 61). Fora do shell, as falhas são as mesmas de antes da mudança, todas do macOS (DEC-043).
- **Cobertura:** as funções novas ou alteradas de `shards.py` têm 503 de 503 linhas executadas pelos testes (módulo `trace` da biblioteca padrão; as linhas executadas em subprocessos não contam).
- **O que os testes conferem:** a distribuição (um bloco por linha, partes iguais com o mesmo k, bloco 1 com o preparo, preparo sozinho, cada etapa uma vez na ordem sorteada); o máximo da QoS no plano e a cada submissão, com a cadeia interrompida se ele cair; cada job executando a sua linha; a sobra no job seguinte, com as linhas seguintes iguais; a revisão única depois do bloco 1; as saídas antecipadas, também pelo `factorial.sbatch`; o `submit` pela linha de comando (cópias conferidas, `--dry-run` sem gravar, plano alterado recusado antes de qualquer cópia, `--continue`); o `status` sem gravar nada; a trava POSIX com um segundo processo.
- **Plano do smoke** (simulado no Mac com `--assume-limits 04:00:00,10,25` e os custos do smoke de `d643611` na grace1): 2 linhas, uma por bloco, `timed:1` a `timed:128` (698 s estimados, com 11 s de preparo) e `timed:129` a `timed:256` (687 s). No PCAD, o plano é refeito com a QoS lida no cluster.

**[VALIDADO, PCAD, 11/11/2026] Smoke em cadeia na tupi2, sem a queda proposital** (commit `e756aa0`; acompanhamento pelo Ubuntu, com consultas só de leitura no frontend; registros copiados para fora do repositório, em `~/stencil-validacao/e756aa0/tupi2` no Ubuntu):
- **Preparo (836195, 18:34:08 a 18:34:13, COMPLETED):** avançou o clone do PCAD para `e756aa0` no próprio nó e fez o plano com a QoS lida no cluster (short, 04:00:00 por job, por `scontrol assoc_mgr`): 2 linhas, `timed:1` a `timed:128` com o preparo (698 s estimados) e `timed:129` a `timed:256` (687 s). O `--dry-run` mostrou os 3 `sbatch` com `--time=04:00:00` e não gravou o livro. Cadeia submetida: 836199, 836200 (depois do 836199) e 836201 (depois do 836200).
- **Job 1 (836199, 18:34:16 a 19:12:25, COMPLETED, código 0):** executou a linha 1 inteira, 128 medições. Calibrou a trava da tupi2: menor clock SM sustentado de 2835 MHz e trava de 2805 MHz confirmada na primeira tentativa (23 execuções a 2805 MHz constantes; a trava de memória foi recusada, e a memória ficou com o governor), gravada no cache do smoke.
- **Job 2 (836200, 19:12:25 a 19:19:20, COMPLETED, código 0):** ao começar, repôs a fila (836202) e fez a revisão única depois do bloco 1, que, sem a queda, coube a ele e não ao job 3: versão 2, linha 2 "replaced" e linha 3 nova para o bloco 2, com `distribuicao-v2.csv` e `distribuicao-linhas-v2.csv`. Aplicou a trava da primeira sessão (2805 MHz, com a verificação curta sob carga nos kernels Tensor Core e DP4A e nas cargas de maior potência: 19 execuções constantes) e executou a linha 3, 128 medições. No fim, o livro marcou "CAMPANHA COMPLETA", e a própria cadeia cancelou 836201 e 836202 às 19:19:20, ainda pendentes por dependência; nenhum job ficou na fila.
- **Contagens:** 256 de 256 medições ok, nenhuma falha, 2 de 2 réplicas completas, nenhuma contaminada, nenhuma fora da trava e nenhuma tentativa refeita.
- **Partes:** `part-0001.tar` (116.756.480 bytes) e `part-0002.tar` (23.234.560 bytes, 1.112 arquivos), cada uma com o seu SHA-256. Com a pasta da cadeia copiada para o Ubuntu, o `consolidate` local (no `e756aa0`) terminou com código 0 e sem problemas: 256 linhas válidas em 256 tentativas, blocos 1 e 2 completos, nenhum parcial, e o MANIFEST com 2.944 arquivos conferidos, nenhum ausente e nenhum divergente.
- **CPUs na tupi2:** a verificação prévia escolheu as CPUs 14 e 15 para a medição e 0 a 5 e 8 a 13 de fundo (`auto`); na tupi1, a medição usava as CPUs 12 e 13.
- **Testes no Ubuntu (`e756aa0`):** `tests/runner` 210 de 210 (Python 3.10.12, pytest 6.2.5) e os 7 testes da análise no `nix develop --offline` (R 4.5.3; com `unittest`, porque o shell do Nix não tem pytest).
- **Não executado:** a queda proposital (`scancel` no meio do job 1). O vigia não conseguiu ler o disco da tupi2 (DIFF-56) e saiu sem cancelar nada quando o job 1 terminou. A sobra depois de uma queda (linha parcial, motivo no livro e job seguinte só com o que falta) continua validada apenas pelos testes locais.

**[VALIDADO, PCAD, 12/11/2026] Queda proposital e sobra, na grace2 e na tupi5** (commit `c2709124`, que depois de `e756aa0` só muda a documentação; DECISÃO DO USUÁRIO em 11/11/2026: repetir a queda em três nós ao mesmo tempo, poti1, grace2 e tupi5, porque "no pior dos casos se algum desses falhar temos dados e evidências para deixar mais geral e robusto nosso sistema"). Um job de preparo por nó, com o avanço do clone idempotente (o primeiro avançou; os outros o encontraram no commit) e um pacote do Git no `/home` como reserva, que não foi preciso. O vigia, no Ubuntu, leu a pasta de trabalho na saída do job 1 e as CPUs de fundo na verificação prévia dele, em vez de supor os caminhos e as CPUs da tupi. Registros copiados para `~/stencil-validacao/c270912/` no Ubuntu.
- **grace2 (preparo 836225 às 00:11:44; cadeia 836249, 836250 e 836251):** o job 1 calibrou a L40S em 2490 MHz e foi cancelado pelo vigia às 00:31:30, com 18 medições da linha 1. Ele registrou o fim com o código 143 dentro dos 30 s do Slurm; a linha 1 ficou "partial", com o motivo "linha não concluída no job 836249 (código 143)", e um job a mais entrou na fila. O job 2 executou a sobra (linha 3, `of_line` 1, exatamente as 110 medições que faltavam), com a trava da primeira sessão aplicada direto; o job 3 fez a revisão única depois do bloco 1 (versão 2: linha 2 "replaced" e linha 4 nova) e executou o bloco 2. "CAMPANHA COMPLETA", 256 de 256 medições válidas, nenhuma contaminada e nenhuma fora da trava; a própria cadeia cancelou 836258 e 836259. Uma tentativa refeita: a linha 211 (Fletcher, `i32q24`, réplica 2, no job 3) saiu inválida na primeira tentativa por `no_samples` (nenhuma amostra da NVML numa região de 12 ms) e válida na segunda. `consolidate` local: código 0, sem problemas, 256 linhas válidas em 257 tentativas, MANIFEST com 3.015 arquivos conferidos, nenhum ausente e nenhum divergente.
- **tupi5 (preparo 836226 às 01:02:15; cadeia 836263, 836264 e 836265):** o job 1 calibrou a RTX 4090 em 2775 MHz, já com a BIOS e o microcódigo novos, e foi cancelado às 01:22:34, com 24 medições. Mesmo caminho da grace2: código 143 registrado, linha 1 "partial", sobra de 104 medições feita pelo job 2, revisão única e bloco 2 pelo job 3, "CAMPANHA COMPLETA", 256 de 256 válidas em 256 tentativas, nenhuma contaminada e nenhuma fora da trava; a cadeia cancelou 836277 e 836279. `consolidate` local: código 0, sem problemas, MANIFEST com 3.010 arquivos conferidos, nenhum ausente e nenhum divergente.
- **poti1 (preparo 836224 às 22:20:11):** o preparo funcionou (avançou o clone para `c2709124` a partir da poti1), mas os jobs 1 e 2 pararam na verificação prévia pelo controle do turbo (DIFF-57). A cadeia registrou as duas saídas antecipadas com o motivo, interrompeu-se e cancelou os jobs 3 e 4, sem medir nada nem alterar o nó: o caminho das saídas antecipadas (DIFF-52) validado no cluster.
- **Fim do job 1 depois do TERM:** o log da sessão do job 1 ficou no disco de cada nó e não chegou ao `/home`, então as mensagens de restauração dos controles e de parada dos contêineres não foram lidas. Evidência indireta, nos dois nós: na partida do job 2 a GPU estava em repouso (225 MHz na grace2, 210 MHz na tupi5), e nenhuma medição posterior saiu contaminada.

**Pendências resolvidas em 16/11 (DEC-047):** as poti ficam fora da campanha completa (DIFF-57), e os planos dela foram
feitos com custos estimados por tipo de GPU.

### DEC-045: validação das estratégias na grace2 e na tupi6 (10 execuções por estratégia, vídeos e histogramas)
**Status:** DECISÃO DO USUÁRIO em 12/11/2026, sobre a proposta apresentada no chat. Pedido: "Agora vamos usar a tupis e graces para validar todas as nossas estratégias [...] vai rodar 10x cada estratégia que temos implementada e gerar aquele video da imagem da dif e da progagação de erros que já geramos um vez, além disso também vai gerar um gráfico de tempo de execução de cada uma, histograma do tempo de execução de cada repetição para ver se não há binomialidade em nenhuma estrategia". Nós: "Pode fazer na tupi5 e na grace2 para já validar a execução em duas GPUs!"; depois da submissão, a tupi5 estava ocupada até 13/11 por volta das 10 h, e a tupi6, com o mesmo hardware, era a primeira tupi a liberar (estimativa do Slurm: 17h06 de 12/11): "faz com a tupi6 entao!". Os tamanhos são os propostos (sem objeção do usuário). Implementado e testado localmente; coletado e analisado em 12/11 (resultado abaixo).

**Objetivo:** conferir, por medição nas duas GPUs (L40S na grace2, RTX 4090 na tupi6), se cada estratégia ativa funciona e como se comporta (erro contra o FP64, determinismo, tempo e forma da distribuição do tempo), e listar o que corrigir ou melhorar antes da campanha completa. Não é medição científica (`measurement_use` = `strategy_validation`): os dados não entram na análise do fatorial.

**Desenho** (`Rscript experiments/design/precision_factorial.R --set validation`, `experiments/design/precision_factorial_validation.csv`):
- as 64 estratégias ativas de cada aplicação (`experiments/strategies.json`), numa carga por aplicação: HotSpot3D `hs3d-512x512x8-s5000` (o chip do Rodinia, 5.000 passos) e Fletcher `fl-tti-c248-a16-t0.5` (248³, 500 passos; a onda inteira cabe no quadro, a malha dos GIFs do Fletcher de 09/11);
- 10 blocos completos em sequência, com a ordem sorteada dentro de cada um (semente 20261110): 1.280 medições por nó; acurácia na réplica 1 e em toda semente SR (452 linhas), com as mesmas sementes de arredondamento do desenho completo;
- as regras de medição do desenho v2 (DEC-041): região mínima de 2 s, checksum do estado final, regra única de validade, sentinela `hs3d-512x512x8-s5000` em FP32 e trava calibrada no primeiro job de cada nó, nas cargas deste desenho (chave própria no cache da trava).

**Amostras para os vídeos:** as linhas de acurácia amostram o campo 25 vezes (a cada 4% dos passos: 20 passos no Fletcher, 200 no HotSpot3D), como a referência FP64. Nas linhas da réplica 1, as amostras ficam em `fields/`, que a cópia final leva, com os mesmos SHA-256 de antes; nas demais, só os hashes, como no desenho v2. Estimativa: de 6 a 7 GB por nó.

**Coleta:** cadeia da DEC-044, um nó por cadeia, com o conjunto `validation` (lido dos metadados do desenho) e um cache de trava separado (`STENCIL_LOCK_CACHE=~/stencil-locks-validation`). Plano, conferência e submissão num job de preparo no próprio nó, como na validação da cadeia (nada roda no frontend). Sem custos medidos destas cargas, o plano usa 10 s por medição. Pela regra da DEC-044, que nunca junta dois blocos num job, são 10 jobs por nó, cada um com um bloco de cerca de 30 a 40 min; a revisão depois do bloco 1 usa as durações medidas. Na validação da cadeia, o job seguinte começou segundos depois do anterior, e uma retomada levou de 1 a 2 min.

**Análise (Fase 2):** `analysis/strategy_validation.py`, sobre a consolidação das cadeias, grava a tentativa válida de cada linha (`execucoes.csv`), os tempos de cada repetição interna (`repeticoes.csv`, do `kernel_region_repetitions_s` de cada `result.json`), a evolução do erro (`evolucao.csv`), o resumo por nó e estratégia (`estrategias.csv`), os achados (`achados.csv`: corrigir, inspecionar ou registrar), os vídeos e uma página (`index.html`); chama `analysis/strategy_validation_figures.R` (tempo por estratégia, histogramas das execuções e das repetições internas, evolução do erro, com o `theme_article.R`).
- Vídeos no formato dos GIFs de 09/11 (`analysis/precision_v2.py`): FP64, estratégia e |diferença|, com as escalas da referência, as mesmas em todas as estratégias do nó, e não finitos em magenta. No Fletcher, p e q no plano xz pela fonte; no HotSpot3D, o plano xy da camada do meio (o xz do chip tem 8 pontos de altura).
- Determinismo: uma estratégia determinística deve dar o mesmo checksum nas 10 execuções; uma SR, um checksum por semente.
- Bimodalidade, como sinal para inspeção e não como teste: o maior salto entre tempos vizinhos, com pelo menos max(2, n/10) tempos de cada lado, separa dois grupos; a suspeita vem com pelo menos 4 desvios-padrão de dentro dos grupos e 0,5% da mediana (limites fixados antes dos dados). O coeficiente de Sarle sai como informação: com 10 pontos, dois grupos perfeitamente separados de 5 dão 0,566, quase no limite usual de 5/9. Numa simulação com dados sintéticos, a regra deu cerca de 1% de falsos positivos com 10 tempos normais, nenhum com 300, e detectou todos os pares de grupos de 5 separados por 3%.
- A parte em Python precisa de numpy, matplotlib e Pillow, que o shell Nix não tem (como os GIFs de 09/11): roda com o Python do sistema. A parte em R roda nos dois ambientes.

**Mudanças no código:** conjunto `validation` no gerador do desenho, no `factorial.sbatch` e na verificação prévia; `shards.py submit` passa a ler o conjunto dos metadados do desenho (pelo nome do arquivo, um desenho novo seria tomado por `full`, e os jobs da cadeia rodariam o desenho da campanha completa); `run_experiment.py` e `unified_evidence.py` guardam as amostras quando o desenho pede (`field_samples.retain` = `first_replicate`). Os desenhos `full` e `smoke` regenerados saem idênticos byte a byte aos versionados.

**Testes (Ubuntu, 12/11):** `tests/runner` 223 de 223 e `tests/analysis` 26 de 26 (Python 3.10.12, R 4.1.2 do sistema); os gráficos também com o R 4.5.3 do shell Nix. Cobertura das linhas novas ou alteradas: 100% no executor, no `shards.py` e na verificação prévia; 99% em `analysis/strategy_validation.py`.

**Coleta [VALIDADO], 12/11:** preparos 836337 (grace2) e 836351 (tupi6; o da tupi5, 836338, foi cancelado na fila sem
ter começado), com os scripts `~/stencil-jobs/validation-cc3ece1-<nó>-start.sbatch` no `/home` do PCAD.
- grace2 (L40S): 10 jobs, de 836368 a 836441, das 12h41 às 18h39; o primeiro levou 65 min (referências FP64 e trava) e
  os outros, de 32 a 33 min. Trava em 1.980 MHz (menor clock sustentado: 2.010 MHz).
- tupi6 (RTX 4090): 10 jobs, de 836376 a 836435, das 13h06 às 17h12; o primeiro levou 55 min e os outros, cerca de
  21 min. Trava em 2.565 MHz (menor clock sustentado: 2.595 MHz).
- Nos dois nós: 1.280 de 1.280 medições ok, nenhuma contaminada, nenhuma com o clock fora da trava. Cada cadeia
  cancelou sozinha os seus dois jobs de reserva ao fechar a campanha (836437 e 836439 na tupi6; 836442 e 836443 na
  grace2).
- Uma tentativa refeita, na grace2: a medição 980 (HotSpot3D `fp16d`, réplica 8) caiu só na regra `mem_clock`, porque o
  NVML leu 9.000 e 9.001 MHz na mesma região. O tempo foi o mesmo da segunda tentativa (0,038417 e 0,038403 s), e, na
  primeira, as leituras do NVML foram lentas (1,89 ms por amostra, contra 45 µs na segunda).

**Cópia e consolidação [VALIDADO]:** a cópia pelo frontend foi barrada pelo controle de permissões e depois autorizada
pelo usuário. Ela foi feita com rsync de 6,70 GB (grace2) e 6,66 GB (tupi6), com nice 19 e ionice ociosa no PCAD, para
`~/stencil-validacao/cc3ece1/` no Ubuntu. A consolidação (`results/processed/cc3ece1-validation-consolidation-20261112T221426Z`)
saiu com código 0: SHA-256 de todas as partes conferido, 1.280 linhas válidas em 1.281 tentativas na grace2 e 1.280 em
1.280 na tupi6, MANIFEST com 15.992 e 15.987 arquivos conferidos, nenhum ausente e nenhum divergente.

**Resultado da análise (`results/processed/cc3ece1-strategy-validation-20261112T223000Z`, não versionado):** 2.560
execuções, 256 combinações de nó, aplicação e estratégia, 267 achados e 384 vídeos.
- Funcionamento [VALIDADO]: as 64 estratégias de cada aplicação têm 10 de 10 execuções válidas nos dois nós. O checksum
  final é o mesmo na grace2 e na tupi6 nas 1.280 combinações de aplicação, estratégia e réplica. As determinísticas dão
  um checksum nas 10 execuções, e as SR, um por semente. Nenhuma saída tem valor não finito, e a evolução do erro está
  completa em todas.
- Tempo: o coeficiente de variação fica em até 0,45% nas 256 combinações. Dois grupos de tempos só em três estratégias de
  armazenamento FP8 do HotSpot3D na tupi6 (`fp8e4m3s`, `fp8e5m2s` e `fp8e4m3dsr`, com grupos separados por 0,55% a 0,71%
  da mediana) e nas repetições internas do `fp8e5m2s`.
- Mais lentas que o FP64 (46 das 256), nos dois nós:
  - emulações: `emufp4`, `emufp6`, `emue4m3`, `emue5m2`, `oz64` (HotSpot3D), `tci8fp64`, `dp4afp64` e `tci8crt`, de 1,1 a
    4,7 vezes o FP64;
  - fusão temporal no HotSpot3D: `fp32t2`, `fp32t4`, `fp32dt2` e `fp32dt4`, de 1,28 a 1,97 vez o FP64 e de 6,4 a 9,7
    vezes a versão sem fusão (`fp32` ou `fp32d`) na mesma GPU;
  - ponto fixo no HotSpot3D: `i16q12` e `i16q12sr` com 1,34 vez o FP64, e `i32q24` com 1,10. No Fletcher, os mesmos
    formatos ficam entre 0,55 e 0,73 vez o FP64;
  - `fp64diff` no Fletcher, com 1,27 vez o FP64.
- Critério de aceitação (`rowstate.ACCEPTANCE`): passam 8 estratégias do HotSpot3D e 12 do Fletcher, as mesmas nos dois
  nós.
  - HotSpot3D: `fp64`, `oz64`, `q32d`, `tcbf16x9`, `fp32dsr` (nas 10 sementes), `tci8fp64`, `dp4afp64` e `tci8crt`.
  - Fletcher: `fp64`, `dw32`, `fp64diff`, `fp32`, `fp32nd`, `fp32diff`, `bfp16tc16`, `tc32control`, `tcbf16x9`,
    `tci8fp64`, `dp4afp64` e `tci8crt`.
- SR no HotSpot3D: o erro L2 relativo cai com o SR nos 14 pares de estratégias com e sem SR (mediana das sementes, na
  tupi6), e o erro absoluto máximo também (nas SR, a mediana das 10 sementes). Exemplos do erro máximo: `fp16d` 6,92 K e
  `fp16dsr` 0,064 K; `fp8e4m3d` 96,2 K e `fp8e4m3dsr` 4,52 K; `q8d` 95,3 K e `q8dsr` 6,88 K; `fp32d` 0,0055 K e `fp32dsr`
  0,00019 K. No plano dos vídeos, no passo 4.800 (tupi6, réplica 1), a diferença mediana é de 0,75 K no `fp16d` e de
  0,0034 K no `fp16dsr`.
- SR no Fletcher: o erro L2 relativo sobe com o SR nos 14 pares de estratégias com e sem SR (o pior entre p e q, mediana
  das sementes, na tupi6). Exemplos do erro de p, na réplica 1: `q8` 26,9 e `q8sr` 576; `fp8e4m3z` 1,94 e
  `fp8e4m3zsr` 79; `q16` 0,68 e `q16sr` 2,5; `i16q12` 0,69 e `i16q12sr` 2,5; `fp16s` 0,0078 e `fp16ssr` 0,011. No vídeo do
  `fp8e4m3zsr`, o ruído cobre o domínio inteiro, inclusive fora da frente de onda. [HIPÓTESE] O SR desloca valores
  pequenos onde a referência é quase nula, e o esquema TTI propaga e acumula esse ruído.
- Campos do Fletcher no plano xz, no passo 500 (tupi6, réplica 1):
  - o `fp4e2m1z` termina nulo, com 0 de 61.504 pontos não nulos;
  - o `emufp4` tem um único ponto não nulo, de valor 2, contra o máximo de 0,0117 da referência;
  - o `fp5e2m2z` e o `q4sr` chegam a 12 e a 8, de 700 a 1.000 vezes o máximo da referência.
- O critério do Fletcher, o do comparador original (`src/common/stencil_compare.cpp`), acumula o máximo de |referência| a
  partir de 1e-15 ao longo dos planos z. Nos primeiros planos, que a onda ainda não alcançou, qualquer diferença vira uma
  razão enorme: nas variantes SR, a mediana por estratégia chega a 1,4e13.

**Correções na análise, depois da primeira rodada (Fase 2, sem efeito nas tabelas):**
- `strategy_name` (`analysis/theme_article.R`) tirava o sufixo `sr` de identificadores sem nome padronizado. Nas
  figuras, `i16q12sr` caía junto com `i16q12` (painel com n = 20, e a evolução em dente de serra), e `fp16ndsr` caía
  junto com `fp16nd`. A função passa a devolver o identificador inteiro, e um teste confere que nenhum rótulo se repete
  dentro de uma aplicação.
- Na evolução do erro, o eixo rotula no máximo seis potências de dez; com uma por década, os rótulos se sobrepunham.
- Nos vídeos, a barra de cor simétrica do Fletcher marca o zero e até quatro potências de dez de cada lado, todas acima do
  trecho linear; as marcas de dentro dele se sobrepunham ao zero.
- O resumo da linha de comando dizia "estratégias por nó" para as combinações de nó, aplicação e estratégia.
- A análise foi refeita sobre a mesma consolidação: as cinco tabelas saíram idênticas byte a byte às da primeira
  rodada, que foi apagada. Testes: `tests/analysis` 29 de 29, com cobertura de 99% em `analysis/strategy_validation.py`.

**Investigação dos achados (13/11, pedido do usuário: "Pode investigar todos esses pontos!"):** leitura do código,
compilação para sm_89 só na CPU (nvcc 12.9 do shell Nix: relatório do ptxas e PTX; sem nvdisasm local, sem SASS) e
análise das amostras da consolidação. Nada rodou na GPU, e nenhuma estratégia foi alterada. Os pontos 3 e 4 foram
investigados por um subagente; conferi as linhas citadas e os números principais.
1. **Fusão temporal no HotSpot3D: correta, mas inadequada a esta malha [VALIDADO].**
   - Numérica: `fp32dt2` e `fp32dt4` têm o mesmo checksum que `fp32d`. `fp32t2` e `fp32t4` têm um checksum só, diferente
     do de `fp32` pela ordem das operações, com o mesmo erro máximo (0,0262 K).
   - Recursos (ptxas): 168 registradores por thread com 2 passos e 254 com 4, sem spill. A memória compartilhada é de
     64.000 B e 85.184 B por bloco. Com 256 threads por bloco, cabe um bloco por SM, isto é, 8 de 48 warps.
   - Trabalho redundante: o bloco é um cubo de 16³ (14³ com 4 passos) com halo nas três direções, mas a malha tem 8
     planos em z. Cada lançamento atualiza 2,4 vezes (2 passos) e 3,3 vezes (4 passos) o número de pontos úteis.
   - Sem tráfego a economizar: o `fp32` sem fusão já trabalha no L2. São 24 MB por passo (entrada, saída e potência) em
     7,9 µs na RTX 4090, ou 3,0 TB/s, três vezes a banda da DRAM; o L2 tem 72 MB na RTX 4090 e 96 MB na L40S.
   - Propostas: registrar que a fusão não serve a malhas que cabem no L2 nem a nz menor que o bloco. Se a família
     importar, refazê-la em 2,5D (bloco em xy, coluna z inteira), com menos registradores (a potência lida da memória,
     não num vetor de 32 a 42 registradores), e medi-la numa malha maior que o L2.
2. **Ponto fixo no HotSpot3D: custo esperado do desenho [VALIDADO].**
   - Cada ponto faz 8 multiplicações com produto em int64 e arredondamento ao par mais próximo com desvios condicionais
     (`rounded_shift`), e 16 somas e diferenças, todas com saturação: é a regra declarada em `fixed_point.hpp:2`.
   - PTX: `i32q24` com 766 instruções e `i16q12` com 931 (sobretudo lógica inteira e comparações), contra 305 no `fp32` e
     315 no `fp64`.
   - O FP64 do HotSpot3D custa só de 4,8 a 5,4 vezes o FP32, porque o stencil de 7 pontos tem poucas operações por
     ponto. No Fletcher, o FP64 custa cerca de 10 vezes o FP32, e o ponto fixo fica abaixo do FP64.
   - Propostas: registrar. Como opção, arredondamento sem desvios, ou um arredondamento por ponto sobre a soma em int64;
     este muda a numérica e exige decisão.
3. **SR no Fletcher: numérica esperada, não defeito [VALIDADO o código; mecanismo com confiança média a alta].**
   - Só o armazenamento do leapfrog é estocástico (`kernel_propagate.hpp:55-67`), com um sorteio por ponto e passo; q
     usa `mix32(r)`. A inserção da fonte arredonda ao mais próximo (`kernel_insert_source.hpp`).
   - Testes do codec com os sorteios do kernel: sem viés, SR(0) = 0, sem correlação entre vizinhos, passos e campos
     (|ρ| ≤ 0,0015).
   - Mecanismo: o SR elimina a zona morta do arredondamento ao mais próximo. Um valor minúsculo vira o menor passo do
     formato com probabilidade |y|/passo. Na tupi6, a frente do ruído avança cerca de 1 célula por passo, e a frente
     física cerca de 0,22. Nada amortece esse ruído: a análise de von Neumann do operador TTI dá dt²·λ entre 0 e 1,43,
     dentro da faixa neutra de 0 a 4, sem instabilidade linear.
   - Crescimento: no `q16sr`, a energia do erro cresce cerca de t^1,8 entre os passos 200 e 500. Nos formatos de 2 ou 3
     bits de mantissa cresce mais rápido: o `fp8e4m3zsr` multiplica por 12,6 nesse intervalo, e o `fp8e4m3z`, por 2,0.
   - No HotSpot3D, que é difusivo, o ruído é amortecido e o problema é a estagnação, que o SR corrige.
   - Propostas: registrar. Como experimento opcional, a média das 10 sementes contra o FP64. Decidir se a inserção da
     fonte também usa SR; isso muda o contrato numérico.
4. **Campos do Fletcher: limites dos formatos com a escala estática [VALIDADO].**
   - Escala estática (`lowbit_field.hpp:20-29`): amplitude de projeto 8. O menor passo, em unidades físicas, é de 1,0 no
     E2M1, 0,5 no E2M2, 6,1e-5 no E4M3 e 1,143 no `q4`. O máximo de p no FP64 é 0,88 no passo 80 e 0,0117 no 500.
   - `fp4e2m1z`: tudo abaixo de 0,5 vai a zero. Só o ponto da fonte fica não nulo, e os vizinhos recebem cerca de 0,14
     dele, que somem. Nenhuma escala estática resolve.
   - `emufp4`: os quatro coeficientes adimensionais do meio (0,085, 0,058, 0,069 e 0,011; `cuda_driver.cpp:162-167`)
     viram 0 em E2M1, e o lado direito é nulo. Só o ponto da fonte evolui; a emulação reproduz as 25 amostras (−2, 4, 2,
     1,5 e depois 2). É uma política degenerada.
   - Os máximos 8, 12 e 14 são saturação (`lowbit_field.hpp:63` e `lowbit_float.hpp:128`). No `fp5e2m2z`
     [HIPÓTESE], incrementos abaixo de 0,25 são descartados, e o leapfrog deriva até saturar.
   - Propostas: marcar como `domain_unsupported` a política em que um coeficiente não nulo vira 0. Rodar `fp4e2m1z`,
     `fp5e2m2z` e `q4sr` com os contadores `zeroed` e `clipped`. Testar a escala por bloco (`block_scaled_field.hpp`) no
     FP4 e no FP5.
5. **Critério do Fletcher: compara a borda absorvente [VALIDADO o porte; a origem do 1,0 é inferência forte].**
   - O porte reproduz o `compare_fp.py` original: máximo acumulado de |referência| por plano z a partir de 1e-15
     (`stencil_compare.cpp:249-257`).
   - O estado comparado tem 288³ pontos (23.887.872): os 248³ do domínio mais 20 células por lado, as 16 da camada
     absorvente e 4 de halo.
   - No volume amostrado do domínio (31³, a cada 8 pontos), o pior valor do `fp16nd` é 0,06, abaixo do limite. No estado
     completo é exatamente 1. Nos primeiros planos da borda, a referência tem valores que o formato não representa; o
     candidato dá 0 ali, e a razão vale 1. O `q32`, com erro L2 de 4e-5, reprova assim. Com SR, o ruído na borda leva
     a razão a até 1,4e13.
   - Propostas: avaliar o critério só no domínio físico, ou com um piso relativo ao máximo global, mantendo o original
     como registro; ou manter o original, como está decidido.
6. **Regra `mem_clock`: leitura do NVML, não mudança de clock [VALIDADO].** Só 1 das 2.561 tentativas teve mínimo
   diferente do máximo (9.000 e 9.001 MHz), lido por `nvmlDeviceGetClockInfo` (`nvml_sampler.cpp:128`). Uma troca de
   estado de energia muda o clock de memória em centenas de MHz. Proposta: tolerância de até 0,5% em
   `rowstate.validity`.
7. **Dois grupos de tempo das FP8 na tupi6: estado por processo [VALIDADO o padrão; causa é HIPÓTESE].**
   - As 64 repetições internas de cada execução ficam num grupo só, com amplitude de 0,06% a 0,35%. O grupo não acompanha
     temperatura, réplica, job nem a estratégia anterior.
   - [HIPÓTESE] O endereço físico dos buffers, sorteado a cada processo, muda o mapeamento no L2 e na DRAM.
   - Consequência: a unidade de réplica deve ser a execução, como já é. Diferenças abaixo de cerca de 1% entre
     estratégias pedem cuidado.

**[PENDENTE]:** nada desta validação. As propostas dos pontos 1 a 7 foram decididas em 13/11 (DEC-046); as correções da
análise estão no commit 7ae9707, e este registro, no commit de documentação do mesmo dia.

### DEC-046: regras de aceitação e validade depois da validação das estratégias
**Status:** DECISÃO DO USUÁRIO em 13/11/2026: "Pode seguir as recomendações!", sobre as recomendações da investigação
da DEC-045. Implementado e testado localmente, com compilação para sm_89 só na CPU; nada rodou na GPU. Validação no
PCAD [PENDENTE].

**1. Critério de aceitação do Fletcher no domínio físico.**
- `stencil_compare --interior-border B` aplica o mesmo critério do `compare_fp.py` (máximo acumulado de |referência| por
  plano z, a partir de 1e-15) só nos pontos sem halo e camada absorvente. Grava `max_abs_error_rel_running_plane_max_interior`,
  `interior_border` e `n_compared_interior`. O critério sobre a malha inteira continua gravado, como registro.
- O Fletcher grava `interior_border` = bord + absorb no descritor do estado (`final_state.json`). `compare_states` passa a
  opção quando o descritor do candidato a tem e recusa bordas diferentes entre referência e candidato.
- `rowstate.ACCEPTANCE` usa a nova chave no Fletcher. Também mudaram:
  - as colunas `acc_*_interior` de `runs.csv` (`run_campaign.py`) e `error_limits.py`;
  - a análise da validação, que volta ao critério antigo nos dados anteriores;
  - o plano da análise do fatorial (`plan.json`, com nota no status), o contrato de colunas, a simulação e os rótulos;
  - o catálogo (`analysis/strategy_catalog.py` e a linha correspondente de `docs/07`), `docs/09` e
    `experiments/schemas/README.md`.
- Os dados já coletados não guardam o estado final, então o novo critério vale a partir da próxima coleta. [HIPÓTESE
  até medir] Estratégias que só reprovavam pela borda, com valor exatamente 1 (`q32`, `fp16nd` e outras), passam a ser
  julgadas pela onda.

**2. Tolerância do clock de memória.** `rowstate.MEM_CLOCK_TOLERANCE` = 0,005: `mem_clock` invalida só uma variação maior
que 0,5% do maior valor lido na região. Isso não muda o nome nem o papel da regra (`docs/09`, seção 3).

**3. Política degenerada do Fletcher.**
- `lostDomainCoefficient` (`model_setup.hpp`) roda no driver CUDA depois da conversão do modelo e antes de alocar na
  GPU. Sai com código 6 (`domain_unsupported`) quando um coeficiente do meio, não nulo no domínio físico, vira 0 no
  formato do modelo.
- Na carga `fl-tti-c248-a16`, os coeficientes do domínio são constantes: `ch1d*` de 0,146 a 0,841, e os `v2*`
  adimensionais de 0,0108 a 0,0852. A regra marca o `emufp4` (E2M1: `ch1dxx` e os `v2*` viram 0) e também o `emufp6`
  (E3M2: `v2sz` = 0,0108 vira 0, e o operador perde o termo de cisalhamento). Os outros formatos não perdem coeficiente
  do domínio.
- A borda fica de fora: as velocidades aleatórias da camada absorvente descem a ~1e-14, e há zeros exatos. Aplicada à
  malha inteira, a regra marcaria até `fp16nd` e `i32q24`.
- A adimensionalização foi para `nondimensionalize()`, sem mudar o resultado.
- `tests/correctness/test_precision_v2.py` (GPU) passa a esperar o código 6 do `emufp4` e do `emufp6` no Fletcher.
- Na análise da validação, um resultado declarado (`domain_unsupported`, `resource_unavailable`) vira o achado
  "resultado declarado pela estratégia" (registrar), não "sem execução válida" (corrigir), como manda o `docs/09`, seção 4.

**4. Registros, sem mudança de código:**
- a fusão temporal do HotSpot3D não serve a malhas que cabem no L2 nem a nz menor que o bloco;
- o custo do ponto fixo no HotSpot3D e o efeito do SR no Fletcher são esperados;
- os dois grupos de tempo das FP8 na tupi6 são um estado por processo, e a unidade de réplica segue sendo a execução.

**Testes (Ubuntu, 13/11):**
- `test_stencil_compare`: 23 de 23, 5 novas;
- `fletcher_model_check`: 7 de 7, novo, com g++ e com ctest;
- `tests/runner`: 228 de 228, 5 novos, com 100% das linhas novas de `common.py` e `rowstate.py` cobertas;
- `tests/analysis`: 32 de 32, 3 novos, com cobertura de 99% em `strategy_validation.py`;
- `test_precision_v2.py` precisa de GPU: só a sintaxe foi conferida;
- compilação para sm_89 (nvcc 12.9 do shell Nix) de `stencil_compare`, `fletcher_model_check` e de 11 variantes do
  Fletcher: fp32, fp64, fp16nd, bf16nd, bf16, i32q24, emufp4, emufp6, emue4m3, tc16 e dw32.

**Commits (13/11, pedido do usuário: "Das pendencias, pode fazer o commit e também o 1 do job curto!"):**
- d0c6822 (tolerância do `mem_clock`), 88d37db (comparador), 3ae413b (descritor e executor), a232f67 (análises),
  3cc2d29 (política degenerada), c873bee (resultados declarados na análise da validação) e aa5341c (conjunto
  `acceptance`, abaixo); antes deles, 7ae9707, com as correções da análise da DEC-045.
- Cada commit passou, numa cópia de trabalho própria, nas suítes que toca: `tests/analysis` (29, 30 e 32 testes),
  `tests/runner` (224, 228 e 235), `test_stencil_compare` (23 de 23) e `fletcher_model_check` (7 de 7).
- Cobertura das linhas alteradas em C++ (gcov): 28 de 29 em `stencil_compare.cpp` (fica de fora o valor nulo de quando
  nenhum ponto interno é comparado) e 23 de 23 em `model_setup.hpp`.

**Conferência na GPU: conjunto `acceptance` (aa5341c; `environment/README.md`, seção 4.9).**
- Só o Fletcher, na carga da validação, numa réplica: a referência FP64, o critério do domínio físico em `fp32`,
  `fp16nd` e `q32` e a recusa do `emufp4` e do `emufp6`, com as regras de medição e de amostragem da validação.
- O desenho tem 6 linhas, todas de acurácia, e roda num job só, sem cadeia: `factorial.sbatch` com
  `STENCIL_SET=acceptance`. Os desenhos full, smoke e validation saem do gerador idênticos aos versionados.

**Resultado da conferência [VALIDADO] (job 837807 na tupi4, RTX 4090, commit b4c0439, 13/11):**
- O usuário autorizou o job em 13/11. Esperava-se: código 6 (`domain_unsupported`) no `emufp4` e no `emufp6`;
  `interior_border` = 20 no descritor do estado; nas outras, `acc_criterion_metric` =
  `max_abs_error_rel_running_plane_max_interior`; nas determinísticas, o mesmo checksum final e o mesmo critério da
  malha inteira da DEC-045, o que também confere a mudança da adimensionalização para `nondimensionalize()`.
- Job COMPLETED (código 0), das 22:19 às 22:48. A verificação prévia não teve bloqueios, e a trava foi calibrada na
  sessão em 2610 MHz.
- A cópia final ficou completa: `raw.tar` de 279 MiB, com o SHA-256 conferido depois da cópia para o Ubuntu.
- Consolidação em `results/processed/b4c0439-acceptance-consolidation-20261114T031401Z`: código 0, 6 linhas válidas em
  6 tentativas, MANIFEST com 424 arquivos conferidos e nenhuma divergência.
- `emufp4` e `emufp6` saíram com `domain_unsupported`, código 6, e estas mensagens:
  - `emufp4`: "o coeficiente ch1dxx do meio, não nulo no domínio físico, vira 0 em logical-e2m1";
  - `emufp6`: "o coeficiente v2sz do meio, não nulo no domínio físico, vira 0 em logical-e3m2".
- `interior_border` = 20 em todos os descritores de estado (`final_state.json` e `final_state_q.json`, das quatro
  linhas executadas e da referência). O critério interno compara 15.252.992 pontos (248³, o domínio físico); a malha
  inteira tem 23.887.872 (288³).
- Nas quatro executadas, `acc_criterion_metric` = `max_abs_error_rel_running_plane_max_interior` (limite 0,1), e todas
  passam:

| Estratégia | Checksum final | Malha inteira, p e q | Domínio físico, p | Domínio físico, q |
|---|---|---|---:|---:|
| `fp64` | `2e592d7797d561c7` | 0 e 0 | 0 | 0 |
| `fp32` | `9ca365070cc98163` | 6,887e-5 e 6,565e-5 | 6,887e-5 | 6,565e-5 |
| `q32` | `d1ca320f61a1f940` | 1 e 1 | 5,669e-4 | 1,276e-3 |
| `fp16nd` | `aa7e88c18b530769` | 1 e 1 | 6,519e-2 | 6,697e-2 |

- Checksums finais, erro L2 relativo (p e q) e critério da malha inteira são idênticos aos da DEC-045 (tupi6; os
  checksums da DEC-045 já eram iguais nas duas GPUs). A passagem para `nondimensionalize()` não mudou nenhum bit dos
  resultados.
- Como previsto, `fp16nd` e `q32` passam a ser aceitas; na DEC-045, o critério da malha inteira delas dava exatamente 1.
- Clock constante nas quatro executadas: SM em 2610 MHz e memória em 10251 MHz, sem motivo de limitação. Nenhuma linha
  contaminada, nenhuma tentativa refeita.

**Desvios da conferência (sem efeito nos resultados acima; nada foi refeito):**
1. **Sentinela sem executar.**
   - O conjunto `acceptance` herdou a sentinela da validação (HotSpot3D, `hs3d-512x512x8-s5000`, `fp32`), e o teste do
     conjunto exigia essa igualdade. Mas o desenho só tem Fletcher.
   - O executor copia para `binaries/` só os binários das linhas do desenho, a referência FP64 de cada aplicação e o
     comparador, e passa a rodar dessa cópia (`run_experiment.py`, `prepare`).
   - Sem o `hotspot3d` na cópia, o lançamento falhou com OSError no início e no fim: `código None` no log e `failed` em
     `sentinels_all.csv`.
   - A sessão ficou sem a medida de deriva, que a conferência não usa.
   - Defeito latente do executor: qualquer seleção de linhas sem a aplicação da sentinela falha do mesmo jeito, e o
     motivo de um lançamento que falha não fica gravado.
2. **`STATUS.txt` com "clock fora da trava 2".**
   - São as duas recusas, que terminam antes da primeira amostra do NVML (`sm_clock_as_expected` falso por falta de
     amostra).
   - Elas não contam como falha nem foram refeitas; só a contagem engana.

**Correções dos desvios (16/11, decisão do usuário: "Pode seguir os proximos passos tal qual o recomendado!"):**
- ac83f22, `fix(design)`: a sentinela do conjunto `acceptance` passa a ser o `fp32` do Fletcher na carga do desenho
  (`fl-tti-c248-a16-t0.5`). Só o metadado muda; os quatro desenhos saem do gerador idênticos byte a byte.
- d441b84, `fix(runner)`:
  - o binário da sentinela entra nos binários da campanha: é conferido contra os testados, congelado em `binaries/` e
    medido de lá, como os das linhas; se faltar, a campanha para antes de medir;
  - quando o executor não consegue lançar um programa, `failure_detail` grava `launch_error: <erro do sistema>` em
    `runs.csv` e em `sentinels.csv`, e o log da sentinela mostra o motivo (`experiments/schemas/README.md`).
- 66e354a, `fix(slurm)`: o `STATUS.txt` conta como fora da trava só o veredito da regra de validade (`sm_clock` em
  `invalid_reasons`), que julga o clock apenas de execuções ok com amostras do NVML.
- Testes (Ubuntu, 16/11):
  - `tests/runner`: 244 de 244, 9 novos (`test_sentinel.py`, `test_factorial_status.py` e um caso em
    `test_rowstate.py`); cada commit passou na sua cópia de trabalho (235, 242 e 244);
  - `tests/analysis`: 32 de 32;
  - sem as correções, os testes novos falham;
  - cobertura das linhas Python alteradas: 17 de 17 (coverage.py); a linha alterada do `factorial.sbatch` roda nos dois
    testes de `test_factorial_status.py`, que tiram o programa do próprio arquivo.
- Nada disso pede refazer a conferência: a sentinela e a contagem do `STATUS.txt` não entram nos resultados dela.

**[PENDENTE]:** na primeira sessão de coleta com estes commits, conferir a sentinela com código 0 no log e a contagem do
`STATUS.txt`.

### DEC-047: campanha completa na tupi6 e na grace2 (commit d285fc3)
**Status:** DECISÃO DO USUÁRIO em 16/11/2026: "Pode seguir os proximos passos tal qual o recomendado!" (correções da
DEC-046 e planos da campanha completa), "Perfeito, aprovado, pode submeter na grace e na tupi!" e, sobre o intervalo do
planejador, "Siga a recomendação!". Preparos submetidos em 16/11 às 11:55; coleta [PENDENTE].

**Decisões:**
- **Nós:** a tupi6 (RTX 4090) e a grace2 (L40S), os mesmos da DEC-045 e os de início estimado mais cedo pelo
  `sbatch --test-only` em 16/11 (13:42 e 16:58). Cada nó roda o desenho completo na sua cadeia (DEC-033: o nó é fator).
- **Poti fora (DIFF-57):** além do `no_turbo` sem permissão de escrita, a RTX 4070 tem 12 GB, e a maior carga do Fletcher
  (c536) precisa de cerca de 20,6 GB nas estratégias da família FP64 (`mem_app_device_bytes` da DEC-045, escalado pelas
  células), que sairiam como `resource_unavailable`. A RTX 4090 e a L40S já dão dois modelos de GPU.
- **Commit:** d285fc3, com as regras da DEC-046 e as correções da conferência.
- **Intervalo do planejador mantido em 5 s:**
  - `step_cost_function` (`shards.py`) soma 5 s por execução para o trabalho do executor entre uma execução e a
    seguinte; não é pausa nem entra na medição;
  - na DEC-045, esse intervalo foi de 0,55 s nas linhas sem acurácia (quase só a pausa de 0,5 s da plataforma) e de
    1,6 a 6,3 s nas de acurácia do Fletcher c248, porque a comparação dos estados roda entre as execuções e cresce com a
    malha;
  - o bloco 1 do desenho completo é todo de acurácia, então um valor fixo menor subestimaria esse bloco; com 5 s, os
    blocos 2 a 15 ficam superestimados, o que só gera mais jobs, mais curtos;
  - a correção, com custos separados para linhas com e sem acurácia, fica para campanhas futuras.

**Planos e custos:**
- Desenho completo: 15.360 execuções por nó (64 estratégias e 8 cargas por aplicação, 15 réplicas), 5.056 de acurácia.
- Custos por tipo de GPU, a partir das medianas da DEC-045 por estratégia nas duas cargas medidas, extrapoladas para as
  outras 14 cargas pelo número de atualizações de células. Dois fatores vêm das 649 execuções cronometradas do 58f44a5
  na tupi5, como razões entre cargas medidas com os mesmos kernels:
  - o tempo por atualização do Fletcher em cada tamanho, relativo à c248 (de 0,80 a 1,19);
  - a perda do HotSpot3D fora da cache L2, de 0,74 a 0,99 nas estratégias pesadas (pelo menos 1,5 vez o custo do `fp32`)
    e de 0,86 a 3,4 nas leves (mediana 1,2).
- O custo de cada tratamento é a média das suas 15 linhas, com a simulação extra e o estado gravado nas de acurácia.
- Estimativa (plano local, com a QoS short lida em 16/11: 4 h por job, 10 jobs, 25 submetidos):
  - RTX 4090: 31 jobs e 89 h (bloco 1 em 3 jobs, com as referências FP64; os outros em 2);
  - L40S: 45 jobs e 97 h (3 jobs por bloco); com as cargas maiores, a trava pode sair abaixo dos 1980 MHz da DEC-045, e
    a coleta fica mais longa;
  - a revisão depois do bloco 1 (DEC-044) troca as estimativas pelas durações medidas no nó.
- Arquivos:
  - no PCAD, `~/stencil-plans-full/` (`custos-full-rtx4090.csv`, `custos-full-l40s.csv`, o modelo `costs_model.py` e
    `costs-report.json`) e os preparos `~/stencil-jobs/full-d285fc3-<nó>-start.sbatch`, com o pacote `d285fc3.bundle`
    de reserva;
  - no Ubuntu, a mesma proveniência em `~/stencil-validacao/full-plan-d285fc3/`, com o log do 58f44a5 usado.
- Preparo de cada nó, como na DEC-045: avança o clone a partir do nó, faz o plano com a QoS lida no cluster, confere com
  `submit --dry-run` e submete a cadeia (3 jobs encadeados; cada job repõe a fila).

**Submissão (16/11, 11:55):** preparos 838162 (tupi6) e 838163 (grace2), os dois COMPLETED, com o plano feito no nó e a
cadeia submetida:
- tupi6: preparo às 12:04 (31 linhas, 89,3 h estimadas); cadeia 838166, 838167 e 838168, com o job 1 medindo desde 12:04;
- grace2: preparo às 15:04 (45 linhas, 3 por bloco); cadeia 838218, 838219 e 838220, com o job 1 medindo desde 15:05.

**[PENDENTE]:**
- a coleta das duas cadeias;
- na primeira sessão de cada nó, a sentinela com código 0 e a contagem do `STATUS.txt` (DEC-046);
- a correção do intervalo do planejador, para campanhas futuras.

### DEC-048: versões novas dos kernels de Tensor Core do Fletcher, com os mesmos bits e menos tempo
**Status:** DECISÃO DO USUÁRIO em 16/11/2026: "Sim pode fazer isso de acordo com o que achas recomendado!" (versões novas
para os conflitos de banco e os warps por SM, com as antigas intactas; perfis de cada iteração na tupi1 ou na tupi3;
desenvolvimento num branch fora do `main`) e, à noite, "pode seguir as recomendaçoes!" (conferência local na RTX 3070 e o
passo seguinte, porque o ganho da versão 2 foi pequeno). Código no branch local `perf/tensor-v2`: a9fd437 (versão 2) e
680fcfa (versões 3 a 5), sem push; depois, be0ebfe, ab77c31, 15f5f3a e e7aab48 (seções abaixo). As versões novas
ficam fora do catálogo e da campanha até decisão do usuário [PENDENTE].

**Origem [VALIDADO]:** o perfil do ncu da versão 1 na tupi3 (job 838193, 16/11; `~/stencil-validacao/profile-tc-d285fc3/`).
Na c248, o `tc16` levava 8,1 ms por passo, contra 2,5 ms do `fp32`, com a memória quase ociosa (DRAM ocupada 15% do
tempo) e 111 instruções de warp por ponto, contra 34. A emissão ficava em 26% do pico, à espera de barreiras, da memória
global, de dependências e de desvios. A visão por instrução, exportada no Ubuntu dos relatórios da tupi3 com o ncu
2024.3 (`~/stencil-validacao/tensor-v2/ncu-v1-source/`), mostrou quatro desperdícios:
- 24% das instruções executadas estavam na rotina lenta da divisão do compilador. O dividendo zero reprova o teste rápido
  (FCHK), e o campo de ondas é zero na maior parte da malha, então quase toda divisão pelo momento, no fim de cada
  varredura, ia para o caminho lento;
- cerca de um terço das amostras de espera estava nas leituras dos coeficientes, a cada termo, e no fim do kernel;
- 9% das amostras estavam na carga do ladrilho, que fazia uma leitura por volta de laço;
- nas três varreduras curtas, só metade dos warps tinha linhas.

**Versões:** todas dão p e q finais idênticos, byte a byte, aos do `tc16`; o `tci8fp64v2` dá os do `tci8fp64`.

| Estratégia | O que muda em relação à anterior | Barreiras por bloco |
|---|---|---|
| `tc16v2` e `tci8fp64v2` | planos de p e q separados e preenchidos contra conflitos de banco (modelo exato dos acessos); acumuladores em registradores; saída das varreduras alternada em dois buffers | 9 |
| `tc16v3` | a divisão deixa o zero de fora (0/m é o próprio dividendo para m > 0); coeficientes, modelo e campo anterior do ponto lidos antes do ladrilho; carga do ladrilho desenrolada | 9 |
| `tc16v4` | varreduras independentes na mesma fase, repartidas entre todos os warps (as três segundas derivadas; depois, as duas sobre o primeiro temporário); terceiro buffer de saída (4 KB) | 6 |
| `tc16v5` | as varreduras largas só com as linhas que os termos cruzados leem: 192 de 256 ao longo de x, 128 de 256 ao longo de y | 6 |

As chaves novas da varredura vêm desligadas por padrão, e o código de máquina do `tc16v2` e do `tci8fp64v2` no 680fcfa é
idêntico ao do a9fd437 (`cuobjdump`, sm_89). Duas formas de escrever o corte de linhas mudavam a alocação de registradores
da versão 2 e foram descartadas.

**Conferências [VALIDADO na RTX 3070 local, sm_86, com o código do 680fcfa]:**
- igualdade byte a byte com o `tc16` na malha do `test_precision_v2` (24x20x18, blocos parciais nos três eixos) e na c248
  em 16 passos, para as versões 2 a 5; igualdade do `tci8fp64v2` com o `tci8fp64` nas mesmas cargas (com o a9fd437);
- compute-sanitizer limpo (memcheck, initcheck, racecheck e synccheck) para `tc16v2` a `tc16v5` e `tci8fp64v2`;
- teste de ISA com 29 verificações (MMA certa, só o kernel da versão pedida no PTX, nenhuma conta em FP64 nas de 16 bits);
- o projeto inteiro compila para sm_89.
Os testes `test_precision_v2*` completos rodaram com as versões 3 a 5 na RTX 4090 (job 838294, abaixo).

**Tempo indicativo [não é medição]:** RTX 3070 local, que também desenha a tela, sem trava de relógio; c248 em 100 passos;
tempo de kernel por simulação, mediana de 3 réplicas em ordem sorteada, todas na mesma sessão
(`~/stencil-validacao/tensor-v2/local-rtx3070/local-out-v5/`):

| Estratégia | Mediana | Em relação ao `tc16` | Em relação ao `fp32` |
|---|---|---|---|
| `fp32` | 0,769 s | | 1,00 |
| `tc16` | 2,603 s | 1,00 | 3,38 |
| `tc16v2` | 2,268 s | 1,15 vez mais rápido | 2,95 |
| `tc16v3` | 1,445 s | 1,80 | 1,88 |
| `tc16v4` | 1,244 s | 2,09 | 1,62 |
| `tc16v5` | 1,204 s | 2,16 | 1,57 |

Na primeira sessão (só a9fd437), o `tci8fp64v2` levou 14,5 s; o `tci8fp64`, 18,2 s; o `fp64` nativo, 7,55 s. Na versão 3,
a carga desenrolada sozinha tirou 18% (1,76 s para 1,44 s); a divisão sem o zero e as leituras adiantadas, juntas, 23%
(2,27 s para 1,76 s).

**Leitura [PROPOSTA]:** o kernel de 16 bits é limitado pela latência dentro do chip e pelas instruções em volta das MMAs,
não pelas unidades de Tensor Core nem pela memória. Cada desperdício tirado rendeu tempo sem mudar nenhum bit, mas a
versão 5 ainda leva 1,57 vez o tempo do `fp32` na RTX 3070. O que resta de maior: um só bloco por SM (91 KB de memória
compartilhada), com as barreiras e a carga do ladrilho sem sobreposição. Como o estado do `tc16` já é FP16, um ladrilho de
entrada em FP16 seria exato, e com um temporário compacto caberiam 2 blocos por SM. No kernel inteiro (`tci8fp64`), o
custo está nas operações inteiras da expansão em int8 e no código de 17 mil instruções, que não cabe no cache de
instruções (esperas `no_instruction`).

**Versão 2 na RTX 4090 [VALIDADO]:** job 838256 (tupi1, a9fd437; 16/11, das 21:06 às 21:18, COMPLETED). Os três testes
`test_precision_v2*` passaram, com o sanitizer; na c248 em 16 passos, p e q do `tc16v2` e do `tci8fp64v2` são iguais aos
das versões 1 (SHA-256). Os perfis (`~/stencil-validacao/tensor-v2/tupi1-838256-extraido/`, analisados com
`scripts/analyze_nsys.py` e `analyze_ncu.py`):

| Estratégia | nsys, 100 passos | Em relação ao `fp32` | ncu, 1 passo (relógio base) | Versão 2 / versão 1 (ncu) |
|---|---|---|---|---|
| `fp32` | 2,375 ms | 1,00 | 2,364 ms | |
| `tc16` | 7,346 ms | 3,09 | 7,307 ms | |
| `tc16v2` | 6,362 ms | 2,68 | 6,348 ms | 0,87 |
| `tci8fp64` | 52,84 ms | 22,2 | 42,33 ms | |
| `tci8fp64v2` | 42,63 ms | 17,9 | 33,79 ms | 0,80 |

- Os ganhos repetem os da RTX 3070 (1,15 e 1,25 vez), e a RTX 3070 serve de prévia das razões entre versões.
- Conflitos de banco: as frentes de onda por instrução de memória compartilhada caem de 4,26 para 1,84 no `tc16v2` e de
  5,79 para 3,35 no `tci8fp64v2`.
- As instruções executadas por ponto não caem no `tc16v2` (111): a divisão no caminho lento continua ali, e é o que a
  versão 3 tira.
- O `tci8fp64v2` dobra a ocupação (de 16,6% para 32,5% dos warps), mas a maior espera passa a ser a barreira (4,0 ciclos
  por instrução): o bloco tem 512 threads para 216 pontos.
- Referência da emulação: o `fp64` nativo levou 23,6 ms por passo no nsys da tupi3 (job 838193); o `tci8fp64v2` ainda
  leva 1,8 vez esse tempo.

**Versões 3 a 5 na RTX 4090 [VALIDADO]:** job 838294 (tupi1, 680fcfa; submetido em 16/11 às 21:28, rodou das 21:45 às
21:57, COMPLETED). Os três testes `test_precision_v2*` passaram com as versões 3 a 5 (igualdade byte a byte na malha do
teste, ISA, sanitizer); na c248 em 16 passos, p e q das versões 2 a 5 são iguais aos do `tc16` (SHA-256). Os perfis estão
em `~/stencil-validacao/tensor-v2/tupi1-838294-extraido/`, com a visão por instrução e a contagem por opcode:

| Estratégia | nsys, 100 passos | Em relação ao `fp32` | ncu, 1 passo | Instruções de warp por ponto | DRAM ocupada |
|---|---|---|---|---|---|
| `fp32` | 2,375 ms | 1,00 | 2,364 ms | 34 | 62% |
| `tc16` | 7,349 ms | 3,09 | 7,311 ms | 111 | 16% |
| `tc16v2` | 6,361 ms | 2,68 | 6,341 ms | 111 | 19% |
| `tc16v3` | 4,197 ms | 1,77 | 4,148 ms | 70 | 29% |
| `tc16v4` | 3,544 ms | 1,49 | 3,487 ms | 66 | 34% |
| `tc16v5` | 3,439 ms | 1,45 | 3,396 ms | 60 | 35% |

O `tc16v5` é 2,14 vezes mais rápido que o `tc16` (a RTX 3070 indicou 2,16) e ainda leva 1,45 vez o tempo do `fp32`.

**Onde o `tc16v5` perde tempo [VALIDADO]** (ncu, amostras de espera por trecho entre barreiras,
`scripts/sass_phases.py`):
- 28,6% na leitura do ponto e na carga do ladrilho, com a fila de leituras globais saturada (`lg_throttle`, 47% do
  trecho): são 19 leituras seguidas por thread, e com um bloco por SM nada cobre essa espera;
- 27,3% na fase das três segundas derivadas, 37% dela em `branch_resolving`: o desvio que pula o zero diverge quando parte
  das linhas é zero;
- a rotina lenta da divisão não executa mais (0% das instruções).

**Divisão sem desvio [VALIDADO na CPU; PROPOSTA para o kernel]:** o momento das duas ordens é a constante 0,999755859375
(1 − 2⁻¹², `0x3f7ff000`). Teste exaustivo dos 2³² valores de `float` (`~/stencil-validacao/tensor-v2/scripts/divall.c`,
gcc 14 com `fmaf`): `copysignf(fmaf(zh, x, zl·x), x)`, com `zh = 0x3f800801` e `zl = 0xb37fefff`, dá os mesmos bits que
`x/m` para todo `x` finito com |x| ≥ 2⁻¹⁰⁰ e para os dois zeros. Diferem só os |x| < 2⁻¹⁰⁰ não nulos e os infinitos, que
um teste de faixa mandaria para a divisão IEEE; no `tc16`, cujo estado é FP16, esses valores não aparecem.

**Opções 1 a 3 (17/11) [DECISÃO DO USUÁRIO]:** "validar tudo isso em uma tupi ou grace" e, perguntado, "Implementar 1 a 3
(Recomendado)": implementar as três propostas como versões novas e validar cada uma no PCAD, sem a GPU local. Todas dão p e
q iguais byte a byte aos das versões 1; cada commit conserva o código de máquina das versões anteriores (`cuobjdump`,
sm_89, contra os SASS de referência em `~/stencil-validacao/tensor-v2/sass-ref680/`).

| Commit | Estratégia | Mudança |
|---|---|---|
| 710fc20 | `tc16v6` | opção 1: o quociente pelo momento sem divisão nem desvio (par de recíprocos de Brisebarre, Muller e Raina; teste exaustivo dos 2³² valores no CTest, `test_precision_v2_moment_division`) e a carga do ladrilho em leituras de 16 bytes |
| be0ebfe | `tci8fp64v3` | opção 3: as mudanças das versões 3 a 5 do `tc16` no kernel inteiro (leituras adiantadas, carga desenrolada, fases fundidas com 6 barreiras, só as linhas largas lidas; ladrilho 14 x 199 com três buffers) e um bloco por SM no `__launch_bounds__` |
| be0ebfe | `tc16v7` | a versão 6 com um bloco por SM no `__launch_bounds__` |
| ab77c31 | `tc16v8` | opção 2: a versão 5 com dois blocos por SM (ladrilho de entrada em FP16, exato porque o estado do `tc16` é FP16; temporário compacto; 47.872 bytes por bloco; passos do modelo `bank_model_v8.py`; 64 registradores) |

Achado de compilação [VALIDADO]: sem o mínimo de blocos por SM no `__launch_bounds__`, o ptxas do CUDA 12.9 mira dois blocos
de 512 threads e limita os kernels a 64 registradores, com derramamento na memória local, mesmo quando a memória
compartilhada já limita o SM a um bloco (todas as versões de 2 a 6). Com um bloco por SM: 80 registradores no `tc16v7` e
109 no `tci8fp64v3`, sem derramamento.

Validação na RTX 4090 da tupi1 [VALIDADO]: jobs 838370 (710fc20) e 838373 (be0ebfe), COMPLETED: os testes
`test_precision_v2*` (agora quatro, com o da divisão) passaram, e na c248 em 16 passos p e q das versões novas são iguais
aos das versões 1 (SHA-256). Perfis em `~/stencil-validacao/tensor-v2/tupi1-838370-extraido/` e `tupi1-838373-extraido/`:

| Estratégia | nsys, 100 passos | ncu, passo 11 (relógio base) | Registradores |
|---|---|---|---|
| `fp32` | 2,374 ms | 2,382 ms | 126 |
| `tc16v5` | 3,416 ms | 3,391 ms | 64 |
| `tc16v6` | 3,814 ms | 3,723 ms | 64 |
| `tc16v7` | 3,705 ms | 3,680 ms | 80 |
| `fp64` | 24,651 ms | 24,637 ms | 127 |
| `tci8fp64` | 52,841 ms | 42,325 ms | 70 |
| `tci8fp64v2` | 42,624 ms | 33,793 ms | 64 |
| `tci8fp64v3` | 30,706 ms | 24,486 ms | 109 |

- A versão 6 ficou 10 a 12% mais lenta que a 5: com o campo quase todo zero nessas cargas, o desvio da 5 pula a divisão na
  maior parte dos pontos, e o par de recíprocos sempre calcula; as leituras de 16 bytes deixaram a carga do ladrilho mais
  lenta (mais espera de memória, `long_scoreboard`), apesar de metade das instruções. A versão 8 parte das escolhas da 5.
- Sem o derramamento, a versão 7 ganhou 1 a 3% sobre a 6.
- O `tci8fp64v3` é 1,4 vez mais rápido que o `tci8fp64v2` e 1,7 vez mais rápido que o `tci8fp64`. No passo perfilado, com
  relógio base, empata com o FP64 nativo (24,49 contra 24,64 ms); na média de 100 passos, leva 1,25 vez o tempo dele. A
  diferença entre nsys e ncu só aparece nos kernels inteiros [PENDENTE: medir em 500 passos].
- Onde o `tci8fp64v3` ainda espera: barreiras nas fases em que as tarefas não fecham voltas inteiras dos 16 warps, o cache
  de instruções na fase das três segundas derivadas (21% de `no_instruction`) e o fim do kernel em FP64 (11,5%).

Versão 8 na RTX 4090 [VALIDADO]: job 838375 (tupi1, ab77c31; 17/11, das 10:54 às 11:07, COMPLETED). Os quatro testes
passaram, e na c248 p e q do `tc16v8` são iguais aos do `tc16`. Perfis em `~/stencil-validacao/tensor-v2/tupi1-838375-extraido/`,
agora na carga inteira (nsys em 500 passos) e no passo 301 (ncu), com o campo já espalhado:

| Estratégia | nsys, 500 passos | Em relação ao `fp32` | ncu, passo 301 | Ocupação real | Blocos por SM | DRAM ocupada |
|---|---|---|---|---|---|---|
| `fp32` | 2,373 ms | 1,00 | 2,371 ms | 29,6% | 5 | 62,0% |
| `tc16` | 7,166 ms | 3,02 | 7,123 ms | 32,9% | 1 | 16,8% |
| `tc16v5` | 3,459 ms | 1,46 | 3,393 ms | 33,2% | 1 | 35,3% |
| `tc16v7` | 3,722 ms | 1,57 | 3,705 ms | 33,0% | 1 | 32,3% |
| `tc16v8` | 2,415 ms | 1,02 | 2,394 ms | 65,7% | 2 | 50,1% |

- Com dois blocos por SM, o kernel de Tensor Core de 16 bits empata com o FP32 escalar na carga de produção (1,02 vez o
  tempo) e é 2,97 vezes mais rápido que o `tc16`; a emissão sobe de 31% para 46% do pico. As esperas que restam são a
  barreira (3,0 ciclos por instrução) e a fila da memória compartilhada (`mio_throttle`, 2,3).
- Nos kernels de 16 bits, a média de 500 passos fica a até 2,5% da de 100 passos: pouca dependência dos dados.

**Próximos passos (17/11) [DECISÃO DO USUÁRIO]:** "Pode fazer os proximos passos!". Commit 15f5f3a (local), com os mesmos
bits das versões 1 e o código de máquina das anteriores intacto:
- `tc16v9`: a versão 8 com os coeficientes, o modelo e o campo anterior lidos onde são usados. No perfil da 8, os 11
  valores lidos antes do ladrilho não cabiam nos 64 registradores, e o derramamento respondia por 22% das esperas da
  fila de memória; agora a pilha tem 8 bytes (eram 56);
- `tc16v10`: a 9 com a carga do ladrilho em pares de pontos (metade das gravações de FP16 na memória compartilhada);
- `tci8fp64v4`: a versão 3 do kernel inteiro com um temporário compacto para cada varredura larga (só x em [4, 10)): as
  duas varreduras largas numa fase e as três derivadas sobre os temporários em outra, 4 barreiras (eram 6), e o ladrilho
  de volta ao preenchimento 15 x 210 (89.216 bytes por bloco; 110 registradores, sem derramamento).

Validação na RTX 4090 da tupi2 [VALIDADO]: job 838392 (15f5f3a; 17/11, das 12:22 às 12:41, COMPLETED). Os quatro testes
passaram, e na c248 p e q de `tc16v9`, `tc16v10` e `tci8fp64v4` são iguais aos das versões 1. Perfis em
`~/stencil-validacao/tensor-v2/tupi2-838392-extraido/`, com a carga inteira (nsys em 500 passos) e o passo 301 (ncu). A
RTX 4090 da tupi2 é um pouco mais rápida que a da tupi1 nos mesmos kernels (o `fp32` levou 2,268 contra 2,373 ms), e as
comparações valem dentro de cada job:

| Estratégia | nsys, 500 passos | Em relação ao `fp32` | Em relação ao `fp64` | Instruções por ponto (passo 301) |
|---|---|---|---|---|
| `fp32` | 2,268 ms | 1,00 | | 34 |
| `tc16` | 6,594 ms | 2,91 | | 109 |
| `tc16v8` | 2,275 ms | 1,00 | | 65 |
| `tc16v9` | 2,577 ms | 1,14 | | 64 |
| `tc16v10` | 2,651 ms | 1,17 | | 61 |
| `fp64` | 22,114 ms | | 1,00 | 36 |
| `tci8fp64` | 50,746 ms | | 2,29 | 999 |
| `tci8fp64v3` | 29,429 ms | | 1,33 | 770 |
| `tci8fp64v4` | 27,612 ms | | 1,25 | 747 |

- O `tc16v8` continua o melhor kernel de 16 bits: empata com o `fp32` também nesta tupi. As versões 9 e 10 ficaram mais
  lentas: ler os coeficientes onde são usados expôs mais espera de memória (`long_scoreboard`) do que o derramamento que
  evitava, e a carga em pares repetiu o que a versão 6 já mostrara, as leituras globais mais largas voltam mais tarde
  neste padrão de acesso.
- O `tci8fp64v4` é 1,07 vez mais rápido que o `tci8fp64v3` e 1,84 vez mais rápido que o `tci8fp64`, e leva 1,25 vez o
  tempo do FP64 nativo na carga inteira.
- O custo do kernel inteiro cresce com o campo: no passo 301, o `tci8fp64` executa 999 instruções por ponto, contra 667
  no passo 11 (perfil da tupi3); o FP64 nativo executa 36 em qualquer passo. Por isso o empate do `tci8fp64v3` com o FP64
  no passo 11 não se mantém na média da carga.

Job 838393 na grace1 (L40S) [PENDENTE]: início estimado em 18/11 às 02:39, depois do job de outro usuário; todas as
versões novas contra as versões 1 e os perfis. A grace2 é da campanha e não entra.

**Versão 5 do kernel inteiro (17/11) [DECISÃO DO USUÁRIO]:** "Pode otimizar a parte da emulação que cresce com o
campo?".
- Diagnóstico [VALIDADO]: o SASS dos perfis da tupi1 (passo 11, job 838373) e da tupi2 (passo 301, job 838392) é o mesmo
  do binário local de mesmo commit, e um cubin local com `-lineinfo` (o mesmo SASS) liga cada instrução medida a uma
  linha do código. Do passo 11 ao 301, o `tci8fp64v3` passa de 529 a 770 instruções por ponto, e o crescimento vem só de
  duas funções de `integer_tensor.cuh`: `quotient_rn`, de 13,7 para 198,8 (a divisão longa, em 8 passos de 16 bits, de
  cada saída não nula), e `quantize56`, de 58,0 para 114,3 (deslocamento e arredondamento, dois caminhos que divergem no
  warp). O resto fica constante; o maior trecho constante é a extração dos dígitos de 7 bits (205 instruções por ponto).
- Implementação, commit e7aab48 (local, sem push): `src/common/integer_rounding.hpp`, em C++ comum ao host e à GPU.
  `try_scaled_quotient` arredonda m a 53 bits com deslocamentos de 32 bits e divide pela parte ímpar do divisor (105 ou
  315) com o número mágico de Granlund e Montgomery; com divisor ímpar e o dividendo com ao menos 10 zeros no fim, o
  quociente nunca empata, e o arredondamento é floor(x + 1/2). `try_quantize56` arredonda ao par por (M + 2^(s-1) - 1 +
  bit s) >> s, num caminho só. Fora do domínio em que a conta vale, as duas devolvem false, e vale a função da versão 1.
  O `tci8fp64v5` é o `tci8fp64v4` com essas duas funções (chave `Fast` em `expansion_line` e `sweep_integer`).
- Conferido localmente, sem GPU [VALIDADO]: o teste novo `test_precision_v2_integer_rounding` (no host: 4,98 milhões de
  quantizações, 33,9 milhões de quocientes, as bordas do domínio e o número mágico, contra as expressões de referência)
  passa, com 100% das linhas e dos desvios do cabeçalho cobertos (gcov) e os cinco defeitos plantados de propósito
  detectados; `test_precision_v2_isa` passa com a v5. O SASS dos 80 binários anteriores (todas as estratégias do
  Fletcher e o HotSpot3D) ficou idêntico. A v5 usa 110 registradores, sem derramamento, e tem 10.944 instruções de SASS
  (a v4, 16.840). Por saída não nula, o quociente leva 51 instruções sem desvio (eram cerca de 160); a quantização,
  cerca de 31 por valor, com ou sem campo (a versão 1: cerca de 26 com zeros e cerca de 50 com o campo cheio).
- Validação na GPU [VALIDADO]: job 838424 (e7aab48; tupi4, RTX 4090; 17/11, das 15:24 às 15:33, COMPLETED), submetido às
  14:49 com a autorização do usuário ("pode submeter"), depois de a primeira tentativa ter sido bloqueada pelo controle
  de permissões da sessão. Os seis testes passaram: `test_precision_v2`, o sanitizer, o de ISA, o da divisão pelo
  momento, o teste novo no host e o `test_integer_tensor`, que compara na GPU as funções novas com as da versão 1. Na
  c248, p e q do `tci8fp64v5` são iguais aos do `tci8fp64`. Resultados em
  `~/stencil-validacao/tensor-v2/tupi4-838424-extraido/` (cópia em 17/11, depois do "Sim, pode fazer o recomendado!" do
  usuário). Na mesma sessão:

| Estratégia | nsys, 500 passos | Em relação ao `fp64` | ncu, passo 301 | Instruções por ponto (passo 11 / 301) |
|---|---|---|---|---|
| `fp64` | 23,594 ms | 1,00 | 27,963 ms | 36 (passo 301) |
| `tci8fp64v4` | 29,325 ms | 1,24 | 34,725 ms | 506 / 747 |
| `tci8fp64v5` | 22,765 ms | 0,96 | 26,615 ms | 526 / 581 |

- Leitura do job 838424:
  - Na carga inteira, a versão 5 é 1,29 vez mais rápida que a 4 e 3,5% mais rápida que o FP64 nativo: é a primeira
    emulação que passa o FP64 nativo nesta GPU. Na tupi4, o FP64 nativo levou 23,594 ms, contra 22,114 ms na tupi2 (job
    838392): as comparações valem dentro de cada job.
  - Por trecho (cubin local do e7aab48 com `-lineinfo`, o mesmo SASS do perfil): a quantização nova fica em 78,0
    instruções por ponto nos dois passos (a da v4 ia de 58,0 a 113,5); o quociente novo vai de 2,6 a 54,5 (o da v4, de
    13,6 a 199,0), mais 7,5 dos invólucros. O que ainda cresce do passo 11 ao 301 (55 instruções por ponto, eram 241) é
    o quociente das saídas não nulas. O maior trecho, constante, segue sendo a extração dos dígitos de 7 bits (204,7).
  - O kernel segue limitado pela emissão de instruções inteiras (ALU a 52% do pico, emissão a 42%, 9,1 ciclos por
    instrução), sem conflito novo na memória compartilhada.
  - Ressalva: perfis de uma sessão (n = 1), não medida do desenho experimental. A palavra dupla em FP32 (`dw32`) era
    mais rápida na validação da DEC-045 (0,647 do tempo do FP64 na tupi6), mas não foi medida nesta sessão.

**[PENDENTE]:**
- a decisão do usuário sobre as versões novas (catálogo, experimento, merge no `main`);
- o job 838393 na grace1 (L40S), com as versões até a 4 do kernel inteiro (a 5 não está nele);
- próximos passos possíveis: no kernel inteiro, a extração dos dígitos de 7 bits (o maior trecho, 205 instruções por
  ponto) e a divisão das tarefas entre os warps (18 tarefas para 16 warps em cada fase curta; a espera em barreira é
  cerca de um quarto das amostras); no `tc16v8`, menos instruções de memória compartilhada e menos esperas em barreira.

### DEC-049: catálogo para a caracterização sistemática de precisão

**Status:** DECISÃO DO USUÁRIO em 17/11/2026, com a aprovação das fases R0–R8 e da revisão de nomenclatura. R0
[VALIDADO]: a tag anotada `catalog-v1` aponta para `e7aab48`, base da branch `research/precision-characterization`.
O `experiments/strategies.json` nessa tag tem SHA-256
`cd0963da8cdf03cb49302974a0c1e288c0cd17834f2504ad447f62c4f55d41d0`, com 64 entradas do HotSpot3D, 65 do Fletcher
e 128 ativas no total. A tag também fixa o código das versões de kernel da DEC-048.

**Objetivo:** caracterizar mecanismos de custo e erro da precisão reduzida, mista e emulada nas duas aplicações. O
modelo preditivo completo fica para o trabalho posterior. O catálogo deve distinguir as políticas numéricas dos
kernels que as implementam e permitir reproduzir as medições da DEC-045, da DEC-047 e as anteriores.

**Decisão:** usar identificadores canônicos descritivos, rótulos para apresentação e coordenadas estruturadas para
estado, coeficientes, cálculo, acumulação, arredondamento, escala, formulação e unidade. Identificar a versão do kernel
à parte e manter um mapeamento contextualizado por aplicação e versão de catálogo. Consolidar equivalências
determinísticas com evidência bit a bit e preservar o identificador, o commit e a implementação de cada execução
histórica. Reavaliar a cobertura do catálogo ativo com as métricas da DEC-050 antes de excluir estratégias por
inadequação. Preservar dados brutos, testes, figuras e negativos.

**Critério de aceitação de R2:** leitura dos CSVs, manifests e estados históricos com a identidade original, seleção
canônica verificável no runner e nos consumidores de figuras, e rastreabilidade até o binário. As consolidações
exigem testes de equivalência onde houver troca de implementação. O inventário da auditoria orienta essa revisão.

**R2, migração [VALIDADO localmente]:** `experiments/strategy-catalog.json` associa as 129 entradas
históricas e as 13 versões da DEC-048 a 121 identidades por aplicação (120 ativas no desenho canônico).
`docs/10-catalogo-de-estrategias.md` registra a convenção. `--catalog-v2` acrescenta os identificadores, rótulos
e versões. A preparação da campanha confere o hash da revisão e congela o catálogo com o desenho, incluindo
o vínculo com o binário. Testes do runner conferiram o comando, a cópia e a rejeição de divergência na retomada.
Os quatro desenhos anteriores foram regenerados com CSV idêntico e o smoke canônico local foi gerado com
240 linhas e `fp16-tensor` selecionando `tc16v8`. Conferência de rótulos em R executada para dados
históricos e canônicos. Regressão de `tests/runner` e `tests/analysis` após a preparação de R4 passou em
334 de 334 testes.
Os checksums arquivados confirmam os grupos de equivalência registrados em `docs/10` nas 20 combinações
de nó e réplica observadas para cada grupo comparado. O FP32 absoluto e sua versão de fusão temporal
apresentam checksums diferentes nessas combinações. Seleção científica e smoke de R2 no PCAD [PENDENTE].

**Escopo experimental:** CUDA 12.9 e ambiente reproduzível vigente. Priorizar Tupi e Grace do PCAD, com operações de
leitura no frontend e build, teste e medição em alocação de computação. Preservar os jobs da DEC-047. A100 e H200 fazem
parte do desenho futuro de quatro GPUs, com acesso e validação específicos [PENDENTE]. As fases locais e o piloto
no PCAD podem progredir. C1 exige verificar a equivalência da formulação leapfrog, a camada absorvente e a referência
FP64 antes de uso no artigo. ZFP fica fora desta etapa.

**R4, preparação [VALIDADO localmente]:** `compute_preflight.py` e os perfis A100/H200 verificam alocação,
compatibilidade declarada, arquitetura do build e CUDA 12.9. Os testes usam recibos controlados de Slurm,
OAR e máquina dedicada. Smoke e checagem entre as quatro GPUs, microbenchmarks e validação de energia
seguem [PENDENTE]. R5–R8 dependem das coletas, das estratégias e das validações anteriores.

### DEC-050: adequação numérica por campo e erro de discretização

**Status:** DECISÃO DO USUÁRIO em 17/11/2026, na mesma aprovação de R0–R8. Métricas, coleta e análise de R1
implementadas. A obtenção das estimativas para as cargas e a validação experimental seguem [PENDENTE].
Os critérios registrados nas campanhas anteriores continuam associados às suas versões de protocolo.

**Motivo:** na DEC-045, o máximo acumulado por plano pode transformar o desaparecimento de amplitudes pequenas do
Fletcher em erro relativo igual a 1, mesmo em estratégias com L2 global baixo. No Rodinia, `PRECISION = 0.001`
participa do cálculo do passo de tempo (ver `third_party/rodinia_3.1/cuda/hotspot3D/3D.cu`). A tolerância de adequação
térmica precisa de derivação própria.

**Decisão:** avaliar o erro de campo em norma L2 e estimar a escala de erro de discretização com referências FP64.
Para o Fletcher, usar o domínio físico e avaliar p e q. Para o HotSpot3D, usar o campo térmico completo e relatar o
erro máximo em K como diagnóstico. Usar a mesma região, unidade, instante e contrato numérico no numerador e no
denominador de κ. O limiar inicial é κ ≤ 0,1 (DEC-024, orçamento de 10% do erro de discretização). Registrar as
estimativas temporal e espacial separadamente, com malhas e passos refinados que representem o mesmo problema físico.
A inferência requer uma faixa de convergência mensurável. Indicar adequação indeterminada quando faltar evidência e
registrar valores não finitos separadamente. Tratar sismogramas, balanço térmico, energia discreta, estagnação, viés,
variância e espectros como diagnósticos com o respectivo suporte de amostragem.

**Critério de aceitação de R1:** testes da métrica e da extrapolação com cobertura de pelo menos 95% do código novo
de cálculo, evidência de convergência por carga e campo para estimativas utilizadas, e reavaliação auditável de
`cc3ece1` onde os dados permitirem. Registrar as lacunas de estados ou de refinamento que exijam nova coleta.

**R1, cálculo e reanálise [VALIDADO localmente]:**
- O comparador passou em 26 de 26 verificações no host e as 16 linhas executáveis alteradas foram cobertas
  (gcov). A coleta e a análise de refinamento passaram em 41 testes, com 307 de 310 instruções Python
  cobertas (99%). Os testes de refinamento verificam respostas conhecidas, ausência de convergência,
  cancelamento, pareamento por hash e registro de falhas.
- A reanálise de `cc3ece1` processou as 2.561 tentativas de `runs_all.csv` (SHA-256
  `173c5f94a1ca7377130fef498ebb43460deb57023ff62b353ac9929736902407`). Nas tentativas com acurácia, as
  904 avaliações de p e q do Fletcher carecem da métrica interior e as 452 de temperatura do HotSpot3D
  carecem de refinamento espacial pareado. Resultado indeterminado nessas avaliações. O acervo conferido
  guarda hashes sem os estados finais completos. A saída local está em `results/tmp/cc3ece1-adequacy-r1/`.
- **[PENDENTE] PCAD.** O job `838455` iniciou em tupi3 em 17/11 com o código `44175d7` e terminou
  em `FAILED` (saída `1:0`). O build CUDA 12.9 e as 26 verificações do comparador passaram. A coleta
  parou ao gravar `execution.json` do primeiro nível temporal Fletcher porque o comando contém um
  `PosixPath` e o serializador JSON não o aceita. A cópia parcial conferida e o log estão registrados
  no [diário do experimento](../research-logbook/experiments/EXP-20261117-01-refinamento-dec050.md).
  Para retomar, corrigir a serialização, testar com um comando real em diretório temporário e repetir
  a série temporal FP64 e o piloto térmico em uma nova alocação. A ausência de escalas espaciais
  para as cargas sintéticas e para a fonte e a borda do Fletcher impede classificar essas cargas por κ.
  Os diagnósticos físicos dependem da coleta de seus observáveis. R3 permanece aberto, incluindo os testes
  de C1 e a validação dos candidatos em nós alocados.

### DEC-051 — ReproHPC extraction and migration validation

**Decision, 2026-11-17.** Develop the standalone infrastructure in the existing private ReproHPC repository and integrate it on `feat/reprohpc-implement`, based on `9fdd95d`. Use a pinned wheel and worker. Preserve native stencil calculations and the protocol of already submitted campaigns. PCAD validation is authorized for separate Tupi/Grace allocations. Grid'5000 field validation and public distribution await future authorization.

**[VALIDADO] Local integration and scheduler admission.** The initial PCAD pilot used the adapter at `experiments/reprohpc/run.py` in its frozen revision. A full-plan preview preserved all 15,360 native rows. Slurm accepted one exclusive migration smoke in each family. Jobs 838476 and 838477 reached compute nodes but failed before CUDA due to parsing a colon in a Slurm field name. The parser regression passed locally with scheduler output captured at PCAD. Jobs 838482 (Tupi) and 838481 (Grace) are the corrected submissions.

**[VALIDADO] Control integration and local archive contract.** The stencil adapter passes a versioned control policy to ReproHPC and uses its control receipt in the native container. The generic executor checks requested scratch capacity before building. The artifact tests verify that internal relative aliases are recorded with their canonical data and that aliases to excluded data fail publication.

**Nix and experiment-directory follow-up, 2026-11-17.** The user requested the established flake workflow and an experiment-owned directory. The controller and worker are pinned through `flake.lock`, with the existing `nixpkgs` revision shared by both repositories. `experiments/stencil-precision/` owns the frozen factorial designs, native workload, control settings, platform profiles and analysis. The previous paths link to those assets for existing tools. The standalone CLI resolves the experiment directory, stages declared files and resumes from the saved configuration. Historical submissions retain their frozen command and identity. [Previous experiment guide](https://github.com/pedrorigon/gpu-stencil-precision-analysis/blob/c216ebc/experiments/stencil-precision/README.md)

**[VALIDADO] Research template and shared control backends, 2026-11-17.** ReproHPC provides a Nix template with a preregistered pilot, workload, receipt-based analysis and logbook. A study initialized from the template completed four local pairs with eight verified trials and produced submission previews for Tupi, Grace and Grid'5000. Site profiles supply defaults. The study owns its workload and control policy. The package and worker both include the Bash backends; local tests exercise the PCAD commands with mocked hardware tools. The stencil clock calibration and paired PCAD graphics/VRAM locking still need migration work. This revision awaits review before push. [Implementation and tests](reprohpc-integration.md)

**[PENDENTE] Hardware validation.** The protocol requires two complete blocks of four treatments per family and verification of required controls. Job 838489 recovered the Grace archive from job 838485. The governor was verified and restored. The native runner accepted eight measurements, and the outer worker rejected all eight for `exclusive_gpu`. A new Grace smoke with the current worker is needed to check the revised Slurm cgroup detection. Tupi validation and R0–R8 continuation remain pending. [Implementation and tests](reprohpc-integration.md) · [Experimental record](../research-logbook/experiments/EXP-20261117-02-reprohpc-migration.md)


### DEC-052 — Flag-driven PCAD execution and row checkpoints

**Decision, 2026-11-18.** The research controller takes the site, node, controls, execution mode, treatment factors, seed, replicates and workload script from flags. ReproHPC owns the PCAD inventory, host controls, calibration and persistent row progress. Stencil CUDA settings and numerical validity remain in the workload. The old designs and metadata are archived byte for byte, and the scheduler protocol is preserved in the source revision that generated the original results. New treatment order and seeds form a separate collection protocol. [Execution contract](reprohpc-integration.md) · [Archived designs](../research-logbook/artifacts/designs/README.md)

**[VALIDADO] Local contract, 2026-11-18.** The published ReproHPC revision owns Nix image packaging, archive checksums and staging, Git source checkout, Podman runtime identity, PCAD controls, calibration and row checkpoints. An independent starter completed four verified pairs. The Stencil controller suite passed 185 tests and four subtests. The ten archived treatment CSVs and companion metadata are byte-for-byte identical to their originals.

**[PENDENTE] Field verification.** Jobs 838510 (Tupi) and 838509 (Grace) were accepted into `short`. At the recorded check they were waiting for resources. PCAD evidence from this revision remains pending. [Job records and test protocol](../research-logbook/experiments/EXP-20261118-01-reprohpc-runtime.md)

### DEC-053 ReproHPC follow-up on PCAD

**Decision, 2026-11-18.** Preserve the two-second kernel timing criterion. Record a larger simulation cap for small workloads, and compute the accumulated duration in constant time per simulation. Restore the ACPI CPUFreq path using the exposed ordinary state below the boost marker. Keep native eligibility and the outer ReproHPC checkpoint separate at the artifact boundary. [Follow-up protocol](../research-logbook/experiments/EXP-20261118-02-reprohpc-field-followup.md)

**[VALIDADO] Prior terminal evidence.** Slurm recorded failed jobs 838510 and 838509. Tupi stopped at CPUFreq validation. Grace verified graphics calibration with a graphics-only lock and then rejected a short native kernel region. The verified archives contain zero completed rows. [Earlier job receipts](../research-logbook/experiments/EXP-20261118-01-reprohpc-runtime.md#terminal-evidence)

### DEC-054 Live PCAD short limits and deterministic CUDA builds

**Decision, 2026-11-18.** Query the live PCAD `short` QoS `MaxWall` and use its value as both Slurm time options for new runs. Freeze those settings and recheck admission for continuation. Release the allocation after publishing the final receipt. Seed NVCC per translation unit to compare independently staged CUDA executables on resume. [Field follow-up](../research-logbook/experiments/EXP-20261118-02-reprohpc-field-followup.md#updated-submission-and-build-policy)

### DEC-055 Publish prepared files with the checkpoint

**Decision, 2026-11-18.** The NVCC seed did not make PCAD builds byte-identical. Use the framework's opt-in prepared-artifact contract to restore the original compiled files from verified publication. The stencil selects the binaries and its design and build evidence. The framework owns transport, serialization and restoration. Keep the original plan, worker, executable, image and calibration gates. [Execution contract](reprohpc-integration.md#plan-factors-and-recover-rows)

**[VALIDADO] Field checkpoint and scheduler policy.** Tupi job 838549 received the live short QoS limit as both time options, published two eligible rows and ten verified prepared files, then released the node after 5 min 31 s. Local tests recovered prepared executables after scratch loss. [Receipts and job history](../research-logbook/experiments/EXP-20261118-02-reprohpc-field-followup.md#published-preparation-snapshots)

**[VALIDADO] Field continuation.** Job 838553 restored the ten prepared files, reverified the 2505 MHz graphics clock and accepted rows 3 and 4. The two verified Tupi receipts consolidate into the four planned rows in order. The second allocation ended in 1 min 16 s. [Continuation evidence](../research-logbook/experiments/EXP-20261118-02-reprohpc-field-followup.md#published-preparation-snapshots)

**[VALIDADO] Earlier Grace run.** The self-contained job 838550 completed with both live short limits and four verified rows. Its archive was imported on the workstation without removing the source. [Import evidence](../research-logbook/experiments/EXP-20261118-03-reprohpc-publication.md#code-and-evidence)

### DEC-056 Live PCAD quota checks for campaign sessions

**Decision, 2026-11-18.** Keep campaign fragmentation and row order independent of the scheduler quota. Read `MaxJobsPU` and `MaxSubmitPU` for the selected PCAD QoS before submitting each session. Count the user's jobs across partitions. Slurm enforces the running limit when assigning allocations. A full submission quota defers the next session without consuming an attempt. The controller records the observation for preview, status and submission evidence. [Execution contract](reprohpc-integration.md#run-a-pcad-pilot)

**[VALIDADO] Live policy and local recovery.** At 10:09 BRT on 18 November, read-only PCAD previews with the published controller read 10 running and 25 submitted jobs as the limits for `short`, and 8 and 15 for `medium`. The `short` quota had two running jobs and seven submitted across Tupi and Grace. All 128 framework tests passed on Linux, covering 124 of 126 changed executable Python lines. Regression tests exercised a full quota, a limit change between sessions and a competing submission. [ReproHPC CI](https://github.com/pedrorigon/reprohpc/actions/runs/44310628883)


### DEC-057 Verified PCAD output and workstation diagnostics

**Decision, 2026-11-18.** Publish verified session directories under the PCAD project. Ingest them on the workstation with the frozen stencil extractor and ReproHPC's generic tabulation and base R diagnostics. Use the initial 50% uncertain-volume floor, 20% time floor, 300 s publication cap and 1800 s unpublished-work cap. Require field qualification and verified independent custody for the new official cohort. Preserve historical outputs and their classifications. [Integrated workflow and qualification plan](reprohpc-integration.md#publication-limits-and-official-results)

**[VALIDADO] Local pipeline and Grace storage.** The independent study produced the expected pairs and diagnostic PDFs. Grace job 838591 provided real build, calibration, control and verified publication evidence. The worker rejected its idle collector, and the new pin includes the correction and regression test. [Validation record](../research-logbook/experiments/EXP-20261118-03-reprohpc-publication.md)

**[VALIDADO] Tupi end to end.** Job 838595 completed all four planned rows on tupi4 and published a verified receipt. The workstation produced the native input and four R diagnostic PDFs after correcting sparse-group histogram binning. [Tupi measurements and artifact paths](../research-logbook/experiments/EXP-20261118-03-reprohpc-publication.md#tupi-end-to-end-result)

**[PENDENTE] Grace and qualification.** The Slurm accounting query on 24/11 confirmed job 838596 was cancelled before allocation on 18/11 at 17:45:52 BRT. Qualification of the shared-storage reserve and hardware continuation with the new receipt format remain open. [Grace and receipt paths](../research-logbook/experiments/EXP-20261118-03-reprohpc-publication.md#pcad-pilot-and-correction) · [Phase 2 smoke](../research-logbook/experiments/EXP-20261124-01-reprohpc-phase2-smoke.md)

### DEC-058: arquitetura do ReproHPC aprovada depois da auditoria (D1 a D13) e fase 0

**Decisão, 18/11/2026.** Depois da auditoria somente leitura (achados P01 a P30), o usuário aprovou:

- D1: experimentos declarativos e versionados em `experiments/<id>/experiment.json`. D2: JSON com JSON Schema.
- D3: campanhas científicas usam um gerador R cujo CSV o ReproHPC importa; o planejador interno fica para smokes.
- D4: brutos em `experiments-raw-output/<experimento>/<nó>/<execução>/`; processados em `experiments-results/<experimento>/<nó>/<execução>/<análise>/`.
- D5: processados versionados no Git só a partir dos novos experimentos. O piloto `pcad-publication-smoke` continua local.
- D6: ReproHPC como submódulo Git em `external/reprohpc`, para o código aparecer no estudo. Privado agora, aberto depois sob GPL-2.0-only, a licença do kernel Linux.
- D7: trilha mínima antes da coorte científica, o restante depois. D8: manter a parada na primeira linha inválida, porque retentar desfaz a aleatorização do projeto experimental.
- D9: pontos de commit dentro da alocação. D10: referências FP64 continuam dentro de cada ensaio de acurácia.
- D11: cadência de telemetria decidida depois de um experimento A/B de sobrecarga.
- D12: Grid'5000 implementado agora (Kadeploy com pós-instalação, adaptado do script de um colega), sem teste de campo; testes de campo só no PCAD.
- D13: integrar `feat/reprohpc-implement` em `main` por fast-forward depois da fase 0, com a coorte DEC-047 separada do protocolo novo. **Executado em 18/11/2026**, depois do aceite da fase 0: `main` do estudo avançou de `9fdd95d` para `0b91f52` e a do ReproHPC de `50c5e93` para `756a217`, ambos por fast-forward; os SHAs das execuções continuam válidos.

**Fase 0 no ReproHPC (`feat/architecture-v2`, `c9d8852` a `9c80a00`).** O marcador `.started` passa a `published`, com o hash do recibo. O scratch do nó é liberado depois da publicação verificada (`scratch_retention`). Sessões publicadas ficam somente leitura. Arquivos encenados são conferidos contra `--revision`. `reprohpc.api` é a interface pública. Licença GPL-2.0-only.

**Fase 0 no consumidor.** Submódulo `external/reprohpc`; o flake usa `path:./external/reprohpc` com `inputs.self.submodules = true`, o que exige Nix 2.27 ou mais novo (o Mac tem 2.35.6; a versão do Ubuntu ainda não foi conferida). `REPROHPC_REVISION` vem do submódulo, só quando o checkout está limpo e igual ao gitlink. Os imports do ReproHPC passam por `reprohpc.api`. O `.gitignore` segue a D5.

**[VALIDADO] Testes locais no Mac (aarch64-darwin).** ReproHPC: 166 testes passam e 1 é pulado (afinidade de CPU só existe no Linux); cobertura de ramos de `staging.py` e `api.py` em 100% e de `storage.py` em 96%. Consumidor: 195 testes e 4 subtestes passam com o submódulo.

**[VALIDADO] CI Linux do ReproHPC.** A execução 44367981489 passou nos testes com Python 3.10 e 3.13 e no `nix flake check`. [ReproHPC CI](https://github.com/pedrorigon/reprohpc/actions/runs/44367981489)

**[VALIDADO] Aceite da fase 0 no PCAD, 18/11/2026 ([EXP-20261118-04](../research-logbook/experiments/EXP-20261118-04-reprohpc-phase0-acceptance.md)).** Os jobs 838710 e 838717 rodaram o `publication-smoke` declarativo no `tupi4` e terminaram em `COMPLETED 0:0`. Os marcadores registram `published`, com o hash do recibo, e scratch `released`. O projeto só importa `reprohpc.api`, e um script encenado modificado faz o plano falhar. Os controles de CPU do PCAD, reescritos no trabalho do Grid'5000, foram verificados e restaurados.

### DEC-059: experimentos versionados, aplicações, métricas e design importado (fase 1)

**Decisão, 18/11/2026 (D1 a D5 da DEC-058).** O estudo segue a árvore aprovada: `applications/<aplicação>/application.json` com os catálogos de workloads, `applications/shared/stencil/` com o template, o dispatcher e o runner nativo, `catalogs/` com as estratégias, `metrics/` com o catálogo de métricas, o coletor e o extrator, `sites/io/` com as taxas de publicação do PCAD e `experiments/<id>/experiment.json` (`reprohpc.experiment/2`). Os caminhos antigos em `workloads/` deixam de existir; o protocolo histórico continua em `c216ebc`.

- O ReproHPC (`2b42e1a` a `aff883f`) valida os documentos por JSON Schema, confere cada nível contra o catálogo da aplicação, importa o CSV de um gerador (`import-csv/1`) e confere se o gerador o reproduz. `reprohpc experiment` valida, compila para os mesmos flags do `reprohpc run`, executa e roda as análises declaradas em `experiments-results/<experimento>/<nó>/<execução>/<análise>/`.
- A regra "full exige 15 réplicas" saiu do dispatcher e do runner nativo: o número de réplicas pertence ao design do experimento.
- O extrator emite todas as métricas do catálogo; cada experimento mantém as que declara.
- Os geradores exatos dos dez designs arquivados foram restaurados em `experiments/_archive/generators/`, identificados pelo `generator_sha256` de cada `.meta.json`.
- Experimentos: `publication-smoke` (operacional), `telemetry-overhead` (rascunho, A/B da D11) e `precision-reduced-v3` (rascunho científico com gerador R). Um rascunho só executa com `--allow-draft`.

**[VALIDADO] Local (Mac).** O `publication-smoke` declarativo gera o mesmo plano, byte a byte, do piloto do EXP-20261118-02 (SHA-256 `64e56289`). O gerador R reproduz o CSV commitado. ReproHPC: 232 testes passam e 1 é pulado; os módulos novos têm 100% de cobertura de ramos. Consumidor: 206 testes e 4 subtestes passam depois da reorganização.

**[CORRIGIDO] Template.** A reorganização deixou `run.sh` chamando o nome antigo do dispatcher; um teste novo amarra o template aos arquivos encenados do manifesto.

### DEC-060: ensaios sem cópias redundantes sob o ReproHPC (trilha mínima, D7)

**Decisão, 18/11/2026.** Quando o worker do ReproHPC é dono da sessão (`controls.reprohpc_record` na plataforma), o runner nativo não copia `inputs/`, `binaries/` nem `sources.tar.gz` em cada ensaio. Ele registra `inputs_sha256`, `binary_sha256` e `strategy_registry_sha256` em `campaign.json`. Os binários seguem publicados uma vez por sessão como artefatos preparados, e a revisão da fonte vem da procedência do ReproHPC. As referências FP64 continuam dentro de cada ensaio de acurácia (D10). O modo autônomo, para os protocolos históricos, mantém as cópias.

**Motivação.** No piloto do tupi4, as cópias somavam de 1,1 a 9,9 MiB por ensaio (achado P14); em 15.360 linhas por nó, isso daria dezenas de GiB redundantes.

**[VALIDADO] Local.** Um teste novo confirma a ausência das cópias e a presença dos hashes no modo delegado; o modo autônomo continua coberto pelos testes de retomada. Consumidor: 209 testes e 4 subtestes passam. **[PENDENTE]** Medir o volume por ensaio no próximo smoke do PCAD.

### DEC-061: pontos de commit dentro da alocação (D9)

**Decisão, 18/11/2026.** O worker publica checkpoints verificados entre ensaios, em `sessions/<sessão>/checkpoint-NNNN/`, quando passa `commit_every_s` e há linhas novas aceitas. Cada checkpoint é um snapshot completo; os arquivos inalterados vêm do commit anterior por hardlink e são conferidos por inode, e um índice local evita recalcular hashes de arquivos que não mudaram. A publicação final da sessão parte do último checkpoint. `published_attempts` devolve a publicação mais recente de cada sessão, então retomada, recuperação, ingestão e consolidação seguem iguais. Cada commit reinicia a janela de trabalho não publicado, e o teto de 1800 s deixa de encerrar a sessão (achado P20).

- PCAD: `sites/io/pcad-home.json` faz commit a cada 900 s; `sites/io/pcad-home-smoke.json`, usado pelo `publication-smoke`, a cada 20 s.
- Um checkpoint que falha interrompe a coleta e guarda o diagnóstico em `report.checkpoints`. A pausa entre ensaios muda o histórico térmico do ensaio seguinte; as análises encontram cada commit em `report.checkpoints`.

**[VALIDADO] Local (ReproHPC `9cdae38`).** Os testes cobrem snapshots com hardlinks, retomada depois do último checkpoint de uma sessão interrompida, recuperação que substitui o checkpoint, falha de checkpoint, reaproveitamento de hash e cópia quando o hardlink falha. 238 testes passam e 1 é pulado. **[VALIDADO] PCAD, job 838717 ([EXP-20261118-04](../research-logbook/experiments/EXP-20261118-04-reprohpc-phase0-acceptance.md)).** O smoke publicou três checkpoints antes da tentativa final, todos verificados. Os commits depois do primeiro copiaram de 1,7 a 2,2 MB e reaproveitaram de 118 a 233 arquivos por hardlink; no `/home` do PCAD, um mesmo arquivo de ensaio tem um inode com quatro links. Na primeira tentativa (job 838710) não houve checkpoint, porque o intervalo do perfil de smoke era maior que a medição (DIFF-59).

### DEC-062: Grid'5000 com OAR e Kadeploy, sem teste de campo (D12)

**Decisão, 18/11/2026.** O ReproHPC passa a suportar o Grid'5000 com OAR e Kadeploy. O fluxo adapta a pós-instalação de um colega (Cristiano): reserva `-t deploy`, `kadeploy3` e provisionamento como root por SSH. Os testes de campo continuam só no PCAD até haver autorização.

- **Jobs OAR em lote.** O experimento comprimido, e o worker com `--embed-worker`, vão para `~/.reprohpc/jobs/<run>/` no home compartilhado, com SHA-256 conferido no destino. O comando do job só confere os hashes, então o limite de 10.000 bytes do OAR deixa de ser atingido (achado P25: 10.388 caracteres só nos scripts do stencil). `--signal-before-s` vira `--checkpoint`: o OAR manda SIGUSR2 só ao PID do comando, que repassa SIGUSR1 ao worker. O `exit_code` do OAR é um wait status e passa a ser lido como `exit:signal`, então uma cadeia continua depois da saída 75.
- **Backend `grid5000`.** Cada escrita roda como root um helper com allowlist (`host-control.sh`, que substitui `linux-nvidia.sh`): via `sudo-g5k` no ambiente padrão, só em nó inteiro e com reimplantação do nó depois do job, ou via `sudo -n /usr/local/sbin/reprohpc-control` no nó implantado. O worker segue como usuário comum. A política `grid5000` pede governor `performance`, frequência nominal, boost desligado e pinning; escritas de clock e potência de GPU ficam fora até o site confirmar.
- **Kadeploy.** Depois do `kadeploy3`, o ReproHPC instala o helper com checksum e uma regra sudo limitada a ele, conferida por `visudo`, roda o script do projeto e só então grava o recibo. O recibo vincula a definição do experimento sem o carimbo de execução. `reprohpc experiment deploy` faz isso a partir do diretório do experimento, e `experiment run --mode allocation --allocation-receipt` executa no nó implantado.
- **Diferenças em relação ao script do colega.** O nó vem do job OAR verificado (o script fixava `larochette-2` e implantava `larochette-6`). A chave de host continua conferida (o script usava `StrictHostKeyChecking=no`). Nenhuma regra `NOPASSWD: ALL`. Podman com NVIDIA Container Toolkit e CDI substitui o Apptainer, porque é o runtime que o ReproHPC verifica.
- **No estudo.** `sites/grid5000/provision-debian13.sh` e o experimento rascunho [grid5000-smoke](../validations/grid5000-smoke/README.md), com alvo `chuc` (A100), imagem `debian13-big` e os tratamentos do `publication-smoke`.

**[VALIDADO] Local (ReproHPC `4fd5c80`, CI Linux e Nix verde).** 303 testes passam e 1 é pulado; todas as linhas novas e alteradas estão cobertas. Os testes cobrem: staging e recusa de transferência corrompida; repasse do sinal de checkpoint, num shell real; decodificação do exit status; escritas via `sudo-g5k` e via helper instalado, inclusive helper ausente, alterado ou gravável; a allowlist do helper; a sequência de escritas do PCAD preservada na refatoração; provisionamento que para na primeira falha; recibo retido quando o provisionamento falha; e o fluxo `experiment deploy` seguido de `experiment run` no nó implantado. No estudo, 217 testes e 4 subtestes passam, incluindo a validação do `grid5000-smoke` e o plano de deployment dele num job deploy simulado.

**[PENDENTE]**
- Validação de campo no Grid'5000, pelo checklist de `external/reprohpc/docs/clusters.md`: formato real do `exit_code` em `oarstat -J`, entrega do SIGUSR2, `sudo-g5k` em lote, chaves de host dos nós implantados, acesso ao repositório da NVIDIA, Podman rootless com CDI e armazenamento local, `sm_80` no build e a imagem no home de Lille.
- Fixar a impressão digital da chave do repositório da NVIDIA depois da primeira execução verificada.
- Confirmação do site para escritas de clock e potência de GPU no `chuc`.

A situação da fase 2 está registrada na [DEC-064](#dec-064--políticas-de-site-e-capacidades-dos-schedulers).

### DEC-063: experimento de sobrecarga da telemetria registrado (D11)

**Decisão, 18/11/2026.** O usuário delegou à análise as escolhas abertas do A/B da telemetria. O protocolo está registrado em [EXP-20261118-05](../research-logbook/experiments/EXP-20261118-05-telemetry-overhead.md), antes de qualquer medição:

- **Margem de ±1%** nas razões amostrado/sem amostragem do tempo de kernels por simulação: um quinto do SESOI de 5% da docs/09, para que um viés da instrumentação não crie nem esconda um efeito relevante. Além da razão global, o contraste FP32/FP64 de cada aplicação mede o viés que entraria nas comparações de estratégias.
- **Base empírica.** Réplicas das quatro configurações no `tupi6` (campanha `d285fc3`) mostram núcleo estreito (desvio robusto de 0,015% a 0,086%) e excursões raras de até +2,4%. Com esse ruído, 10 blocos dão meias-larguras de ±0,18% a ±0,69%; com ruído três vezes maior, o contraste do HotSpot3D pode passar de 1%.
- **Regra de parada.** Estágio 1 com os blocos 1 a 10 em sessões A, B, B, A; intervalos de bootstrap de blocos de 94% (duas olhadas, α nominal de 0,03). Tudo dentro de ±1% mantém 0,5 s; sobrecarga material passa a 1,0 s ou escala ao usuário; inconclusivo estende uma vez aos blocos 11 a 20 (B, A, A, B), e um estágio 2 inconclusivo adota 1,0 s.

**[VALIDADO] Resultado, 19/11/2026 ([EXP-20261118-05](../research-logbook/experiments/EXP-20261118-05-telemetry-overhead.md)).** A tentativa 3 rodou no `tupi5`, por emenda registrada antes dos dados: o `tupi4` foi tomado por outro job durante uma falha de SSH em segundo plano, e a primeira A1 do `tupi5` caiu com um erro transitório do interpretador antes de medir. Nos 40 pares, sem exclusões, a razão global do tempo de kernels por simulação foi 0,99942 (IC de 94%: 0,99906 a 0,99980); os contrastes FP32/FP64 ficaram em 0,99972 (Fletcher) e 0,99898 (HotSpot3D), todos dentro de ±1%. **Decisão: a coorte mantém a telemetria a 0,5 s; não há estágio 2.** Desfechos secundários, descritivos: energia da região 1% menor no braço amostrado, e o contraste do Fletcher em `time_total_s` (1,018; IC até 1,043) pede revisão antes de usar o tempo total como métrica confirmatória.

### DEC-064 — Políticas de site e capacidades dos schedulers

**Integração, 24/11/2026.** O estudo fixa `471093e` em `external/reprohpc`. A interface dos schedulers expõe o transporte do worker, o aviso de walltime, as consultas por QoS e o suporte a alocações de implantação. As políticas de site decidem quando aplicar o `MaxWall` e a cota do PCAD e verificam os limites de antecedência, fila e horário do Grid'5000. A restrição Bronze considera a fila efetiva, inclusive a fila padrão do perfil. Os comandos `discover` e `validate` informam as capacidades do adaptador e a política de site junto das observações. A aceitação vem do scheduler e a alocação é verificada no worker. [Refatoração do ReproHPC](https://github.com/pedrorigon/reprohpc/commit/dac2deb220b463dc0b0a942390ec641d6a48cdc4) · [Revisão fixada](https://github.com/pedrorigon/reprohpc/commit/471093ef8461e6035b5440e442b7a83d3e1febca)

**[VALIDADO] Compatibilidade.** A revisão `471093e` passou 314 testes no ReproHPC, o `nix flake check` em x86_64-linux e 155 testes do runner do estudo. Durante a refatoração, o controller Nix do estudo passou 235 testes e quatro subtestes do runner e da análise. Os nove alvos dos quatro experimentos produziram os mesmos hashes de configuração e CSVs idênticos ao comparar o pin novo com `ccf32396` usando uma thread de compactação nos dois casos. O CI do ReproHPC também passou. [GitHub Actions](https://github.com/pedrorigon/reprohpc/actions/runs/45456518693)

**[VALIDADO] Bundles e recibos.** Na configuração padrão do Git, 12 gerações locais do mesmo intervalo produziram dez hashes. Com uma thread, as 12 gerações produziram o mesmo SHA-256. O recibo de implantação v2 vincula a definição à revisão Git declarada. O worker verifica essa revisão ao preparar o código e registra o hash do bundle efetivamente usado. O teste integrado simulou a implantação e a execução com dois bundles diferentes do mesmo commit. A retomada reutilizou o bundle congelado. Recibos v1 continuam a exigir os bytes originais.

**[VALIDADO] Preparação na estação de trabalho.** O controller fixado verificou a cópia dos três checkpoints e do recibo final do smoke histórico `838717` e reproduziu quatro CSVs da análise arquivada. O gerador R também reproduziu o CSV do rascunho `precision-reduced-v3` byte a byte. Foram verificados 15 blocos completos de 18 tratamentos, 270 linhas por alvo em Tupi e Grace, com FP64 por aplicação e carga em cada bloco. O protocolo permanece em rascunho, com níveis, contrastes e regras de aceitação a fechar no pré-registro. A evidência da checagem do desenho está em `results/tmp/reprohpc-phase2-20261124/design-audit/`. [Ensaio de análise](../research-logbook/experiments/EXP-20261124-01-reprohpc-phase2-smoke.md#ensaio-de-verificação-e-análise-na-estação-de-trabalho)

**[PENDENTE] Validação em campo.** Em 24/11, o acesso ao PCAD funcionou com o alias `gppd` e o agente SSH da sessão gráfica. O Slurm aceitou o smoke da fase 2 como job `840398` na Grace e `840399` na `tupi3`. A fila registrou ambos como pendentes, sem horário de início previsto. A `tupi3` foi escolhida pelo menor horário de término entre as alocações Tupi em curso. As duas execuções usam o mesmo plano operacional de quatro linhas. O Grid'5000 segue o checklist e as condições da DEC-062. [Registro do smoke](../research-logbook/experiments/EXP-20261124-01-reprohpc-phase2-smoke.md)

**Decisão de 24/11/2026.** Consolidar as revisões do estudo e do ReproHPC em `main` para a retomada em outra estação. O estudo fixa o ReproHPC em `471093ef8461e6035b5440e442b7a83d3e1febca`, e `catalog-v1` identifica a base de R0. O diário identifica cada smoke pelos SHAs e recibos da execução.

### DEC-065 — Integridade de campanhas no ReproHPC (roadmap P0.1, P0.2, código do P0.3 e P1.8)

**Implementação, 24/11/2026.** Depois da auditoria arquitetural somente leitura de 24/11 (achados F01 a F23, apresentada no chat), o usuário autorizou começar a implementação do roadmap e, em seguida, o commit e a publicação. O ReproHPC recebeu o commit `3996cc3` no branch `fix/campaign-integrity` (publicado no GitHub, a partir de `471093e`). O estudo fixa esse commit em `external/reprohpc`, no branch `feat/campaign-integrity`, e o `docs/reprohpc-integration.md` descreve o comportamento novo.

- **Aceitação monotônica (F02).** Uma publicação verificada sela as linhas que contém. Antes de cada checkpoint, o worker repete as verificações de fim de sessão (entradas, CSV do plano, binários preparados e artefatos aceitos). Uma falha posterior na mesma sessão revoga só as linhas depois do último checkpoint e as lista em `revoked_rows`. Uma sessão sem publicação final bloqueia a retomada até ser recuperada no nó dela ou fechada com `--close-stranded`, que aceita só os checkpoints verificados e registra o fechamento (`closed_sessions` no relatório novo e `closed` no marcador). Um `recover` depois de uma sessão posterior publica `evidence-SESSÃO/`, que nunca carrega linhas aceitas; o mesmo vale quando a evidência de linhas seladas mudou no scratch. A ordem entre `recover` e `resume` deixa de poder duplicar ou retirar linhas aceitas.
- **Posicionamento fixo (F01).** O padrão passa a ser `placement: pinned`: o controlador lê no escalonador o nó do primeiro job alocado e fixa as ressubmissões nele (`--nodelist` no Slurm, `host IN` no OAR), e o worker recusa, antes de escrever qualquer arquivo, uma sessão de execução já iniciada em outro nó. `--placement any` mantém o comportamento anterior, de uma execução por nó.
- **Blocos atômicos (F03).** `design.blocks: atomic` (opcional; o padrão `splittable` mantém o comportamento atual) só aceita as linhas de uma réplica quando a mesma sessão conclui o bloco inteiro. Com perfil de publicação, a sessão só começa um bloco se a previsão dele inteiro couber na alocação; senão termina na fronteira (`block_boundary`, retomável). Os relatórios listam `split_blocks` e `partial_block`.
- **Isolamento do controlador (F04, parte de código).** Depois da preparação e antes da calibração, o worker se fixa nas CPUs da alocação fora dos núcleos da carga e das irmãs SMT. `nvidia-smi`, Podman e conmon herdam esse conjunto, e o relatório registra `controller_placement`. O protocolo de overhead direto × ReproHPC continua por fazer.
- **Proveniência de análises (F09) e contrato (F10).** O `analysis.json` (schema 2) registra o comando declarado e argumentos relativos à raiz do projeto, sem caminhos da estação. O contrato passa a descrever a ordem real: controles aplicados antes da preparação, coberta por teste.
- **Limite do worker embutido.** O worker já ocupava 151.772 dos 160.000 caracteres permitidos em base64 e passou a 160.228. O limite sobe para 512.000, abaixo do teto padrão de 4 MB para scripts do Slurm.

**Mudanças de operação.** Depois de um SIGTERM, SIGKILL ou queda de nó, `run --resume` falha até haver `recover` ou `--close-stranded`. Uma execução fixada espera pelo nó dela. No modo inline, uma tentativa que não termina fica no ledger com estado `error`.

**Decisão de protocolo (usuário, 24/11/2026).** O rascunho científico `precision-reduced-v3` passa a se chamar `precision-tradeoff`, sem sufixo de versão no nome, e adota `design.blocks: atomic`. Cada réplica é um bloco completo dos 18 tratamentos com semente pareada, e os contrastes de estratégia comparam tratamentos dentro do bloco, então um bloco dividido entre sessões misturaria alocações e históricos térmicos diferentes. A análise de diagnóstico desse experimento passa a se chamar `diagnostics`; os experimentos já executados mantêm `diagnostics-v1`, o nome dos seus resultados versionados. Níveis, semente, réplicas e o CSV gerado não mudaram.

**[VALIDADO] Local (Ubuntu x86_64, sem Nix, R nem GPU).** ReproHPC: 345 testes passam e 3 são pulados (dependem de R), em Python 3.12 e 3.10; na linha de base de `471093e` eram 311 e 3. Os testes novos cobrem 12 intercalações de morte (graciosa ou abrupta, em três pontos) com `recover` antes ou depois da retomada, evidência alterada antes e depois da selagem, layout legado, fixação de nó no worker e no controlador, blocos atômicos e isolamento do worker. Os nove alvos dos quatro experimentos produzem os mesmos hashes de configuração com `471093e` e com o branch. Estudo: 154 testes do runner e 4 subtestes passam, 1 pulado.

**[VALIDADO] Ensaio local após a publicação de `3996cc3`.** A sessão registrada no histórico do Claude Code interrompeu o worker com SIGKILL depois do segundo checkpoint. A retomada exigiu uma decisão. `--close-stranded` preservou as linhas 1–2 e a sessão seguinte aceitou 3–6. O `recover` tardio publicou `evidence-0001` sem linhas aceitas. O relatório e a afinidade observada confirmaram o isolamento do worker em relação à carga e às irmãs SMT na estação.

**[VALIDADO] Reprodução do desenho com R.** Na retomada do trabalho, `reprohpc experiment design experiments/precision-tradeoff` executou o gerador com R 4.3.3 e jsonlite 1.8.8 em um ambiente temporário. O CSV gerado e o versionado coincidem byte a byte, com SHA-256 `2f8ce58c06cc0b3edb974d35c4f606edfa6ff9776786af3655148529870ff07c`.

**[PENDENTE]**
- A consulta ao CI do ReproHPC para `3996cc3` retornou 404. A integração das mudanças em `main` está registrada na DEC-067.
- Validação de campo de `--close-stranded`, recuperação tardia, fixação de nó e `controller_placement`. A consulta ao Slurm encontrou todos os nós Tupi e Grace alocados e os smokes anteriores `840398` e `840399` pendentes.
- Comparação de overhead entre execução direta e execução pelo ReproHPC.

### DEC-066 — Pontos de extensão do ReproHPC (P0.4)

**Implementação e publicação, 24/11/2026.** O ReproHPC publicou `0263282434f3a78d30c01ccddba21edf3c04264b` em `refactor/extension-points`, a partir de `3996cc3`. O estudo fixa essa revisão em `external/reprohpc` no branch `feat/campaign-integrity`. As regras de admissão, execução e controle de PCAD e Grid’5000 são fornecidas por adaptadores dentro do ReproHPC. O provedor NVIDIA concentra inventário, controles, telemetria, calibração e configuração de dispositivos na carga. Os pontos de extensão de site, escalonador, privilégio e dispositivo aceitam pacotes Python instalados. A seleção dos adaptadores embutidos continua compatível com as configurações congeladas e a API do consumidor. O exemplo do template agora inclui o aquecimento já previsto no protocolo do piloto (F22). [Arquitetura e contratos de extensão](../external/reprohpc/docs/architecture.md#installed-extensions)

**Objetivo, hipótese e critério de aceite.** Desacoplar políticas específicas do núcleo. A hipótese é que a seleção pelos adaptadores preserva o comportamento dos alvos existentes. O risco principal é uma divergência na configuração, na verificação de controles ou no empacotamento do worker. O aceite local exige hashes iguais aos de `3996cc3`, testes de regressão e a execução de um site fictício pelo controlador e pelo zipapp.

**[VALIDADO] Local.** Os hashes de configuração e plano dos nove alvos coincidem com `3996cc3`. O ReproHPC passou 350 testes em cada versão do Python, 3.10 e 3.12, incluindo R, um pacote de extensão fictício e a verificação de que o núcleo não embute regras específicas de site ou fabricante. O runner do estudo passou 155 testes e 4 subtestes. O wheel gerou um zipapp que validou alvos PCAD e Grid’5000. O mesmo zipapp repetiu o ensaio local de interrupção, retomada e recuperação, confirmou a aceitação única das seis linhas, a publicação tardia de evidência e o isolamento de CPU com SMT.

**Validação posterior.** O `nix flake check` local e a integração em `main` estão registrados na DEC-067. **[PENDENTE]** Resultado do CI remoto e validação de campo. O ensaio local exercitou execução e recuperação em CPU. A verificação nos clusters e a medição de overhead seguem as condições da DEC-062 e da DEC-065.

### DEC-067 — Consolidação do P0.4 em main

**[VALIDADO] Nix local, 24/11/2026.** `nix flake check --print-build-logs` passou em Linux x86_64 sobre uma cópia do commit `0263282` do ReproHPC com Nix 2.35.6 em um ambiente temporário isolado. A checagem abrangeu pacote, worker e controlador com o Nixpkgs fixado.

**Integração.** Foram usados os resultados locais da suíte Python e do flake após a API do GitHub retornar HTTP 404 para o CI. Os dois avanços foram fast-forward. `main` do ReproHPC passou a `0263282434f3a78d30c01ccddba21edf3c04264b`, seguido por `main` do estudo em `5d30c4d6aed32fcf272b7ae00cc13fb15b582905`. As referências remotas e locais foram conferidas, e o gitlink do estudo aponta para o commit integrado do ReproHPC. **[PENDENTE]** Confirmação do resultado do GitHub Actions.

### DEC-068 — Compilação direta do experimento congelado (P1.1)

**Implementação e publicação, 24/11/2026.** O ReproHPC publicou `00a69e7449088ed2aeccb19141b9b9a40716bebb` em `refactor/canonical-experiment`. O estudo fixa esse commit em `external/reprohpc` no branch `feat/canonical-experiment`. Cada alvo é compilado diretamente para o objeto `Experiment` usado pelo worker. O mesmo contrato de opções de execução serve às duas entradas da CLI. O parser principal interpreta `reprohpc experiment run` uma vez e `experiment command` continua exibindo os flags equivalentes. As especificações versionadas, os planos arquivados e as campanhas congeladas mantêm seus formatos.

**Objetivo, hipótese e aceite.** Remover a reinterpretação de argumentos da compilação declarativa. O risco principal é mudar a precedência de perfis, controles, coleta ou opções de execução. Comparar configuração e plano com `0263282`, inclusive nos alvos que usam CSV, calibração e Git bundle, e exercitar a passagem do recibo de deploy no comando real.

**[VALIDADO] Compatibilidade local.** Os nove alvos do estudo têm os mesmos hashes de configuração e plano da revisão integrada. As nove prévias de comando coincidem após normalizar o diretório temporário do bundle. O teste de execução observa uma única construção do parser e preserva o recibo de deploy e as opções do controlador.

**[VALIDADO] Suítes finais.** O ReproHPC passou 350 testes em cada uma das versões Python 3.10, 3.12 e 3.13. Em 3.13, a suíte rodou dentro de `nix flake check`, que também aprovou o pacote, o worker e o controlador em Linux x86_64. O runner do estudo passou 155 testes e 4 subtestes, incluindo a reprodução do CSV com R.

**[VALIDADO] Integração em `main`.** Em 24/11/2026, os commits testados foram integrados por fast-forward. As referências remotas confirmaram `00a69e7` no ReproHPC e `8652f3f` no estudo com o mesmo pin. **[PENDENTE]** Confirmação do GitHub Actions. A consulta ao commit publicado retornou HTTP 404.

### DEC-069 — Preparação da validação de overhead e pré-registro

**[PROPOSTA]** O desenho da auditoria para medir overhead direto × ReproHPC foi registrado com braços, bloqueio por alocação, evidência de equivalência dos controles, desfechos e margens. O primeiro piloto estima a duração do preparo, da coleta e da publicação para fechar o plano dentro dos limites das alocações. [Protocolo proposto](reprohpc-scientific-audit.md#proposta-direct-execution-and-reprohpc-overhead)

**[ETAPA 1]** O slide 13 da proposta vigente registra 20 execuções independentes por configuração. A DEC-037 documenta a escolha posterior de 15 réplicas para a campanha principal. O rascunho `precision-tradeoff` mantém 15 blocos completos de 18 tratamentos. O pré-registro deve explicitar a redução e a unidade de replicação efetiva por nó e sessão. [Proposta vigente](../references/oficiais/etapa-1-atualizada.pdf) · [Plano de análise](09-plano-de-analise.md#7-réplicas)

**[PENDENTE]** Smokes de retomada, recuperação tardia, fixação de nó e isolamento do controlador em Tupi e Grace. Os dois jobs anteriores estavam pendentes e todos os nós das duas famílias estavam alocados na consulta ao Slurm. A primeira alocação adequada também permite iniciar o piloto de overhead. O pré-registro científico segue em rascunho enquanto ficam pendentes a validação dos controles, a definição da unidade experimental e a revisão final dos contrastes e critérios de aceitação.

### DEC-070 — Validação consolidada no PCAD após P2 e P3

**Decisão do usuário, 24/11/2026.** Concluir a implementação até P3 e verificar as mudanças localmente. Em seguida, usar dois jobs de validação operacional da mesma revisão no PCAD. Escolher a Tupi e a Grace elegíveis com as liberações mais próximas na consulta ao Slurm imediatamente anterior à submissão.

**[VALIDADO] Fila anterior.** Os jobs `840398` (Grace) e `840399` (`tupi3`), ambos com ReproHPC `471093e`, foram cancelados enquanto estavam pendentes. O `sacct` confirmou `CANCELLED` e `None assigned` para ambos. [Registro da submissão](../research-logbook/experiments/EXP-20261124-01-reprohpc-phase2-smoke.md)

**[PENDENTE] Aceite operacional.** Congelar o plano, o worker e os artefatos por arquitetura. Preservar logs, falhas, inventário, leituras de controle e recibos. Conferir dentro das alocações as condições de contorno e as saídas, os controles efetivos, a publicação e a recuperação. Os dois jobs também podem produzir evidência piloto para o desenho de overhead da DEC-069. Os critérios de campo do Grid’5000 e de outros provedores seguem o acesso e os recursos exigidos por cada etapa. [Roadmap](reprohpc-scientific-audit.md#implementation-and-validation-roadmap)

### DEC-071 — Implementação consolidada de P1.2 a P3 no ReproHPC

**[VALIDADO] Implementação e verificação local, 24/11/2026.** O ReproHPC `8a35de0` (`main`) conclui o trabalho que o Codex deixou sem commit e completa as lacunas encontradas na revisão. Entram perfis de implantação com impressão científica e `doctor` (P1.2), desfechos tipados, retentativas operacionais e inventário de sessões (P1.3), e journal de controles com auditoria de baseline e `restore` (P1.4). Também entram frequência efetiva de CPU, eventos por ensaio e afinidade no contêiner (P1.5), despacho por aplicação (P1.6) e cadeias de dependência do Slurm (P1.7). Em P2 entram Apptainer e contêiner persistente, ranks multi-nó com agentes por nó, provedores `nvidia-nvml` e `amd`, telemetria de host `rapl` e `perf`, leases, wheel com revisão e dados de site datados. Em P3 entram campanhas com emendas e exportação RO-Crate, PROV e HTML. A revisão completou a ligação de `device_provider` e `host_telemetry` ao experimento congelado e manteve o `--pwd` do contêiner persistente igual ao da execução avulsa. Na suíte do ReproHPC, os 360 testes anteriores e os 39 novos passaram em Python 3.12.3 e 3.10.21, com 3 ignorados. Os novos cobrem Apptainer, multi-nó, campanhas, provedores e telemetria de host. [Revisão do framework](../external/reprohpc/CHANGELOG.md) · [Contrato](../external/reprohpc/docs/contract.md#operations-recovery-and-provenance)

**[VALIDADO] Estudo.** Os nove alvos dos quatro experimentos compilam iguais aos do `00a69e7`, inclusive os planos. A exceção são os metadados do inventário PCAD datado nos oito alvos PCAD. `tests/runner` passou com 154 testes e 1 ignorado. Em `tests/analysis`, passaram 47 e 8 foram ignorados por falta do R; dois módulos que exigem numpy não foram coletados nesta estação. O wheel construído do commit limpo, instalado em ambiente novo, reporta a revisão `8a35de0` sem variáveis de ambiente.

**[VALIDADO] Provedor AMD na estação local.** A estação tem duas Radeon RX 6700 XT com ROCm 7.2.4 e amd-smi 26.2.2. As duas placas reportam o mesmo UUID (`asic_serial` nulo). O provedor passou a identificá-las pelo endereço PCI e guarda o valor reportado. Uma sessão nativa com `ROCR_VISIBLE_DEVICES=1` aceitou dois ensaios de 3 s com 6 amostras cada, todas `UNTHROTTLED`, e publicou o recibo. Na mesma estação, RAPL e `perf` ficaram registrados como indisponíveis: `energy_uj` só é legível pelo root e `perf_event_paranoid` vale 4. [Registro](../research-logbook/experiments/EXP-20261124-02-reprohpc-consolidated-validation.md)

**[VALIDADO] Inventário do PCAD, 25/11/2026 01h51 UTC.** `sinfo -N` e `scontrol show partition` no frontend confirmaram `tupi[1-6]` com RTX 4090, `grace[1-2]` com L40S e `poti[1-5]` com RTX 4070. As três partições são exclusivas e têm limite de 24 h. A lista empacotada da Poti (`poti`, `poti1`) estava errada e foi corrigida. O inventário agora registra fonte e horário, que entram na descoberta e nos metadados congelados. O nó `sirius` tem uma RX 7900 XT. Fica como candidato a uma validação AMD futura, que não foi solicitada.

**[VALIDADO] Seleção do nó por execução, ReproHPC `efb6d4b`.** A pergunta do usuário sobre dividir uma coleta longa em sessões `short` no mesmo nó expôs uma lacuna. Com o posicionamento fixo padrão, `--chain` já mantinha as sessões seguintes no nó da primeira. Esse comportamento é coberto pelos testes de posicionamento, e o worker recusa outro nó antes de gravar. Porém o `experiment run` não escolhia o nó, e a cadeia de dependências do Slurm exige um nó explícito. `--node HOST` passou a compilar como o `node` declarado no alvo e é recusado quando o protocolo já fixa outro nó. A suíte passou com 402 testes em Python 3.12 e 3.10. Os jobs `840484` e `840485` executam o `8a35de0`. O `efb6d4b` muda só a compilação feita pelo controller, não a execução de uma configuração congelada.

**Decisão operacional do agente, dentro da autorização da DEC-070.** Os alvos `tupi` e `grace` do `publication-smoke` passam a amostrar a telemetria NVIDIA por NVML e a registrar energia RAPL como evidência observacional. O plano segue igual ao de quatro linhas (CSV `64e56289`). Assim os dois jobs também validam o P2.3 nos dispositivos NVIDIA aplicáveis. A amostragem por `nvidia-smi` continua coberta pelas execuções anteriores e pelos testes. Uma falha de carga da NVML encerra a sessão na descoberta, antes de qualquer escrita de controle.

**[VALIDADO] Cancelamento a pedido do usuário.** Os jobs `840484` (Tupi) e `840485` (Grace) foram submetidos em 25/11 às 02h03 UTC e cancelados às 02h26 UTC, ainda pendentes e sem nó atribuído. A validação de campo deve usar a revisão final, depois de concluída a implementação da proposta. **[PENDENTE]** A nova submissão, com um job por família. A validação de campo de cadeias de dependência, Apptainer com custo medido, ranks multi-nó, leases entre hosts e `perf` em nó com permissão ainda exige recursos ou autorizações próprios. Também seguem pendentes o Grid’5000 (P1.9), o piloto de overhead (DEC-069) e o pré-registro de `precision-tradeoff`. Da proposta da auditoria ainda faltam `reprohpc init` e `reprohpc fetch`, o contêiner persistente no Podman e o tratamento da variação da trava calibrada entre execuções (F21). Faltam também os escalonadores opcionais PBS e Flux. O runner nativo já delega os controles ao ReproHPC (política `record`) e usa `reprohpc.contrib.nvidia`. A validade dentro da região continua no estudo; a verificação dessa evidência pelo núcleo, prevista na arquitetura-alvo, não foi implementada. No estudo, os experimentos ainda trazem os caminhos de implantação e os manifestos copiados de Fletcher e HotSpot3D. Nenhum alvo fixa o interpretador do worker nem ativa desfechos tipados. Seguem sem resposta três perguntas da auditoria: se a D8 vale com desfechos tipados, se o PCAD admite dependências entre jobs e se o Nix continua obrigatório para consumidores externos. [Roadmap](reprohpc-scientific-audit.md#implementation-and-validation-roadmap)

### DEC-072 — Decisões finais da implementação e escopo da validação

**Decisões do usuário, 24 e 25/11/2026.** As respostas às pendências da proposta da auditoria fixam o protocolo do estudo e o escopo desta fase:
- **Desfechos (1 e 2).** A DEC-041 passa a valer pelo ReproHPC, conforme o guia de integração. Linhas censuradas e falhas finais são coletadas e extraídas com o status final.
- **Trava calibrada (3).** A trava não muda entre execuções de um mesmo experimento, por comparabilidade. O experimento reaproveita a primeira trava verificada para cada modelo de GPU, e uma trava nova exige outro grupo de calibração. A trava entra nas tabelas como covariável.
- **Trava residual (4).** Uma trava de GPU deixada por outro usuário, sem controle de GPU no experimento, fica como limitação documentada: o `nvidia-smi` não a expõe.
- **Implantação (5).** Os caminhos operacionais vão para perfis versionados por site. O `telemetry-overhead`, registrado, fica intocado.
- **Despacho (6).** Fletcher e HotSpot3D seguem com despacho compartilhado. Elas compartilham o build, os testes e os artefatos preparados no checkout. O despacho por aplicação continua disponível e testado no ReproHPC.
- **Python do worker (7).** O worker passa a usar o CPython 3.12.16 da python-build-standalone 20261124, fixado pelo SHA-256 do arquivo e do binário.
- **Escopo (8 a 10).** O experimento de overhead direto × ReproHPC é implementado agora, e o piloto roda depois da validação. PBS e Flux ficam fora do escopo, e o núcleo não verifica a evidência intrarregião do estudo.
- **Distribuição (11 e 12).** A tag `v0.3.0` vai na revisão final validada, e o repositório segue privado. O Nix é obrigatório no estudo; o ReproHPC continua instalável por wheel, com o Nix como referência.
- **Validação (13 a 15).** O `publication-smoke` vai a campo: na Tupi como cadeia de duas sessões no mesmo nó, na Grace como um job. Os itens que exigem dois nós, dois hosts ou outra alocação ficam validados localmente. O Grid’5000 vem depois da validação completa no PCAD.

**[VALIDADO] Implementação local.** O ReproHPC no ramo `feat/protocol-completion` acrescenta ao `8a35de0`:
- linhas tipadas com evidência completa e histórico de tentativas por linha (`REPROHPC_TRIAL_HISTORY`);
- o registro da trava por experimento e o intérprete fixado por arquivo;
- `fetch`, `init`, `experiment status` e `--node`;
- contêiner persistente no Podman, evidência de limite de potência e identidade de rank pelo adaptador;
- o flake com os dois arquivos do Python fixados e o `rsync`.

No estudo entraram a regra da DEC-041 no dispatcher e no runner nativo, a consolidação dos desfechos tipados, os perfis de implantação e as identidades fixadas. A suíte do framework passou em Python 3.12 e sob o CPython 3.12.16 fixado. O build pelo Nix rodou a suíte inteira na sandbox. A carga de GPU do experimento de overhead compila com o CUDA 12.9 do flake para `sm_89`, e um bloco D × R0 com as classes de CPU rodou nesta estação. [Experimento de overhead](../experiments/controller-overhead/README.md)

**[PENDENTE]** Os dois jobs finais da DEC-070 e o piloto de overhead. Também seguem pendentes o pré-registro de `precision-tradeoff` e o Grid’5000. Validação de campo do multi-nó, dos leases entre hosts, do `restore`, do `perf`, do AMD em cluster e do custo do Apptainer, que ficaram validados localmente nesta fase.

### DEC-073 — Modelo e bootstrap para blocos atômicos aninhados em sessões

**[APROVADO pelo usuário em 25/11/2026.]** Com blocos atômicos (`precision-tradeoff`, DEC-065), o bloco fica dentro da sessão, e a fórmula do plano fixado degenera em `(1 | bloco)`. Uma interação estratégia × sessão, comum aos blocos da sessão, estreita os intervalos se for ignorada. A correção da auditoria, `(1 | sessão/bloco)`, não resolve, porque interceptos se cancelam nos contrastes dentro do bloco. Proposta: modelo com sessão, interação sessão × célula e bloco aninhado, contrastes com os gl da interação, bootstrap por sessão e regra de réplicas em sessões × blocos por sessão. [Emenda proposta, com especificação e evidência](09-emenda-blocos-atomicos.md)

**[VALIDADO] Implementação e simulação.** `analysis/factorial/R/model.R` e `bootstrap.R` aplicam a emenda só quando os dados têm blocos aninhados em sessões; as estruturas da campanha v2 seguem com o modelo anterior, e as 80 verificações da análise continuaram passando. Cobertura do IC de 95% do contraste: 94,5% a 95,5% (400 conjuntos por arranjo) contra 73% a 90% do modelo anterior; o teste `factorial_session_coverage.R` entrou na suíte. O plano fixado (`docs/09`, `plan.json`) não mudou.

**[VALIDADO] Aprovação aplicada.** O `docs/09` remete à emenda no §1, no §5 e no §7. O §1 passou a ler o ponto de operação na trava registrada de cada nó, em vez de tupi5 e grace1 da DEC-041, e o pré-registro adota o modelo (D3).

### DEC-074 — Implementação do roteiro da auditoria metodológica de 25/11

**Contexto.** Em 25/11/2026 o usuário pediu uma auditoria somente leitura dos dois repositórios contra o padrão metodológico das aulas (apresentada no chat) e, em seguida, autorizou implementar o roteiro P0 a P3, consultando-o antes de decisões científicas. A implementação ficou sem commit até a autorização da DEC-075; os commits estão no ramo `feat/methodology-audit` dos dois repositórios.

**[VALIDADO] ReproHPC** (suíte de 429 para 474 testes, em Python 3.13 e 3.10.21; a mesma suíte passou no build do pacote no sandbox do Nix):
- **Proveniência do desenho (P0.7).** Todo arquivo de definição é conferido contra a revisão registrada: experimento, manifestos, catálogos, CSV, gerador, perfil de E/S, pré-registro e bases de alvo. Antes, eram lidos da árvore de trabalho com o rótulo do `HEAD`. Também: `replicates` conferido em desenhos CSV, `order` e `measurements` recusados neles, blocos numerados sem lacunas, `experiment design` com status 1 quando o gerador não reproduz, protocolo registrado exigindo pré-registro com SHA-256 gravado, e `experiment command` sem flags enganosas para desenhos CSV.
- **Tabelas (P1.1 a P1.3, P1.9).** Colunas `attempt_id`, `treatment_id` e `gpu_uuid`; `reconciliation.csv` com o estado de cada linha planejada; `reason` para valores inválidos ou ausentes (as categorias da §13.4 mais `non_finite`); índice com sessões e jobs; `trials_sha256`; dicionário `schemas/tables-1.json`, com teste que falha quando aparece coluna não documentada.
- **Análises (P1.6).** `analysis.json` schema 3 com o SHA-256 das saídas e a plataforma; `environment` declarado; `--require-clean`.
- **Desenho e uso (P2.1, P2.2, P2.4, P2.5, P2.7, P3.3).** Exclusões documentadas; `plan --estimate` com `--from-run`; bases de alvo `extends`; regras de blocos atômicos (perfil exigido, vivacidade no limite real da QoS, `deferred_blocks`); ambiente herdado no modo nativo; template Nix no esquema 2 com teste de ponta a ponta; guia de experimentos CPU, CUDA e MPI; reuso de SSH documentado; `worker_cpu_s` nos relatórios.

**[VALIDADO] Estudo** (runner de 174 para 182 testes; análise de 80 para 84; `nix build .#checks.x86_64-linux.study` passou com 259 testes e 7 pulados por motivo declarado, seis por falta do histórico Git no sandbox e um por falta de compilador C, além da reprodução do gerador de desenho):
- Modelo para blocos atômicos (DEC-073, proposta) e regra de sessões.
- Bootstrap hierárquico em todas as análises de overhead: a versão anterior declarava "dentro de ±1%" um efeito com ±2% entre alocações.
- O extrator dá o motivo de cada valor ausente e separa acurácia não finita (resultado) de não medida.
- `environment` declarado na análise `factorial-input`.
- Bases de alvo compartilhadas, com os 5 alvos resolvidos idênticos aos de antes.
- Dicionário de dados ao lado do contrato fixado.
- `checks` no flake.
- Asserções explícitas das tentativas nativas e da sensibilidade `todas_validas`, que já existiam (correção da auditoria).

**[VALIDADO] Documentação.** EXP-20261125-01 (submissões de 25/11), rascunho EXP-20261125-02 (pré-registro), índice do caderno completado, Quarto com os registros `.md` (renderização não testada: sem Quarto na estação), `docs/campanhas.md`, `docs/checklist-figuras.md`, `docs/uso-de-ia.md`, `docs/08` alinhado ao critério que a análise usa, READMEs atualizados e `references/aulas/README.md`.

**Correções da própria auditoria.** A correção proposta para o C3 não bastaria (só interceptos). O "sem cópia final" é da campanha `5e4cb1e` na grace1, não da `d285fc3`. As tentativas nativas e a sensibilidade já estavam nas tabelas da análise fatorial. O fator chamado `node` já era recusado na configuração.

**[PENDENTE] Decisões do usuário.**
1. DEC-073.
2. D1 a D8 do pré-registro: hipóteses confirmatórias, critério de adequação, aprovação do modelo, réplicas pelo piloto, cargas, regra de atípicos, frequência da CPU e referência FP64. **Correção (DEC-075):** a D8 partiu de uma afirmação errada. A acurácia, e com ela a referência, só ocorre no bloco 1 e nas estratégias SR, porque o despacho gera a coluna `accuracy`.
3. Política de custódia: conflito DEC-015 × DEC-058.
4. P2.3 (colunas estruturais) adiado por falta de uso; P3.4 (controles AMD) condicionado a haver demanda.
5. Divisão em commits, versão do ReproHPC e tag.

**[PENDENTE] Bloqueado por acesso.**
- P0.1, resolução das submissões; P0.2, validação de campo da revisão final, que precisa de nova submissão depois do commit; P0.3, cópias verificadas; P0.6, piloto R5; P1.4, piloto de overhead e qualificação de E/S; P2.10.
- P2.9 exige validação da camada nativa em GPU NVIDIA.
- P3.1 exige Grid'5000, MPI e leases em campo; P3.2 exige campanha registrada e DOI.

### DEC-075 — Respostas do usuário ao roteiro implementado (25/11/2026)

**Decisões do usuário:**

1. **DEC-073 aprovada.**
2. **D1 a D8 do pré-registro do `precision-tradeoff` aprovadas,** com a opção recomendada onde havia opções:
   - **D1:** P9-Q1 como estimativa; P9-H2b e P9-H3 confirmatórias, a P9-H3 só no HotSpot3D; P9-H4 e E1-H5 descritivas.
   - **D2:** a DEC-046 é o critério confirmatório, e o κ é descritivo.
   - **D3:** a emenda.
   - **D4:** as réplicas pelo piloto R5.
   - **D5:** cargas confirmadas, com o volume de dados calculado (no Fletcher, as duas cargas ficam na DRAM em todas as precisões).
   - **D6:** 3,5 MAD para marcar atípicos, Tukey descritivo.
   - **D7:** frequência da CPU observada e declarada.
   - **D8:** acurácia no bloco 1 e nas SR, que já é o comportamento do despacho, e sensibilidade sem o bloco 1.

   [Pré-registro](../research-logbook/experiments/EXP-20261125-02-precision-tradeoff-prereg.md)
3. **Custódia:** brutos ficam fora do Git comum, o que substitui a DEC-015. Os resultados derivados continuam em Git comum. A política aprovada de Git LFS está na DEC-076. [Custódia](campanhas.md)
4. **P2.3 (colunas estruturais) e P3.4 (controles AMD) adiados.** A validação de campo é feita uma vez, ao fim da implementação, numa única alocação da família (Tupi ou Grace) com liberação prevista mais próxima, em vez de uma alocação por funcionalidade. [Plano](../research-logbook/experiments/EXP-20261125-01-reprohpc-field-validation.md)
5. **Commits, versão e tag.**
   - **[VALIDADO]** O ReproHPC passa a 0.4.0, com versão nova pelas mudanças de esquema e pelas validações mais estritas.
   - **[VALIDADO]** Commits em inglês no formato Conventional Commits, sem coautor, num ramo `feat/methodology-audit` em cada repositório, que é a prática do ReproHPC.
   - O momento de publicação de `v0.4.0` foi atualizado na DEC-076. A versão 0.3.0 encerrou sem tag e sem aceite de campo.

**Correção.** Na DEC-074 e no rascunho do pré-registro afirmei que todas as 270 linhas recalculavam a referência FP64. Está errado. `dispatch.materialize_design` define `accuracy = (bloco 1) ou SR`, e o teste `test_materialization_preserves_cli_order_and_seeds` cobre isso. Só as linhas do bloco 1 medem acurácia, cada uma com a referência da sua carga. A opção D8(b) já era o comportamento.

### DEC-076 — Validação integrada, custódia LFS e piloto de réplicas

**[DECIDIDO, usuário em 25/11/2026]** A validação técnica é feita em uma única campanha integrada, após autorização explícita. A mesma autorização cobre a preparação do piloto R5 e a publicação da tag da revisão do ReproHPC que inclui a correção da CI. Git LFS recebe apenas brutos de execuções científicas encerradas e verificadas. [Protocolo de campo](../research-logbook/experiments/EXP-20261125-01-reprohpc-field-validation.md)

- **[VALIDADO] CI e versão.** O job Nix de `d2821d6` falhou no piloto do template com afinidade obrigatória. Em duas CPUs lógicas, excluir a CPU 0 deixava uma candidata para duas exigidas pelo padrão. A revisão `42c09aa` mantém o tamanho exigido para pedidos explícitos e permite até dois núcleos preferidos quando a quantidade é automática. O teste anteriormente falho e as duas variantes de regressão passaram com duas CPUs em Python 3.10 e 3.13. Os três jobs do GitHub Actions passaram em `42c09aa`. A tag anotada `v0.4.0` aponta para essa revisão. [Job anterior](https://github.com/pedrorigon/reprohpc/actions/runs/45661222608/job/139371272364) · [Revisão corrigida](https://github.com/pedrorigon/reprohpc/commit/42c09aaddbb15b3b7809ca150cfd2860c21edac7)
- **Custódia.** As definições técnicas e os derivados preservados passaram para `validations/` e `validations-results/`. Os brutos das validações ficam em `validations-raw-output/`, e os logs continuam fora do Git. O arquivador verifica conteúdo, revisões, encerramento e pré-registro e usa um teto de 9 GB decimais com margem de 1 GB. A publicação depende de evidência recente de um limite superior do armazenamento de toda a conta. O relatório acumulado da API é insuficiente para estabelecer esse limite. [Validações](../validations/README.md) · [Custódia](campanhas.md)
- **R5.** O piloto exploratório inicial tem seis blocos de 18 tratamentos e até dois blocos por alocação, com o mesmo protocolo de medição e o mesmo nó ao longo da execução. A semente `20261202` identifica o piloto. As três alocações e a regra de sessões do D4 dimensionam o desenho confirmatório; J, K e a semente confirmatória dependem dos dados. [Protocolo R5](../experiments/precision-replication-pilot/README.md) · [D4](../research-logbook/experiments/EXP-20261125-02-precision-tradeoff-prereg.md#4-unidade-experimental-desenho-e-réplicas)
- **[PENDENTE] Campo.** Os jobs antigos na Tupi encerraram com zero linhas aceitas. A tentativa Grace não apareceu no Slurm. O smoke nativo de 18 linhas e o smoke de publicação foram preparados para a alocação integrada. O controle de clock do nó elegível precisa ser verificado antes de aceitar qualquer linha. [Evidência e critérios](../research-logbook/experiments/EXP-20261125-01-reprohpc-field-validation.md)

**[VALIDADO] Preparação local.** Passaram 72 testes dirigidos do estudo e a reprodução dos três desenhos CSV. A regra de sessões ajustou a interação prevista em oito conjuntos sintéticos de três sessões com dois blocos. Uma execução CPU temporária produziu recibo real, dois arquivamentos locais com o mesmo SHA-256 e recusa de envio sem evidência de cota. A validação do LFS usou Git local.

## 4. Propostas operacionais ainda não aprovadas
- Começar HotSpot3D FP32/FP64 em uma GPU disponível, usar dois workloads válidos, três replicações somente para piloto (12 execuções). **Não substitui 20 da proposta**.
- R/tidyverse para gerador de DoE e R Markdown para análise; ferramentas exemplificativas coerentes com aulas, não impostas pelo professor.
- Separar fase de coleta e análise em diretórios específicos quando a implementação começar; a estrutura técnica ainda será decidida.

## 5. Modelo para adicionar uma decisão
```markdown
### DEC-012 — Título
Status: PENDENTE | PROPOSTO | VALIDADO | SUBSTITUÍDO
Data e responsável pela decisão:
Contexto / fonte (PDF, aula, issue, código):
Hipótese ou necessidade:
Alternativas e consequências:
Decisão e justificativa:
Critério de aceitação:
Teste realizado e logs/evidências:
Impacto na Etapa 1, rubrica e artigos:
```

## 6. Dificuldades e soluções — ledger (inicialmente vazio)
Nenhum experimento foi realizado na geração deste pacote. **Não listar dificuldades fictícias para preencher DIFF.** Quando surgirem, registrar: ID, data, descrição, evidência da falha, diagnóstico, hipóteses descartadas, solução (ou pendência), teste de regressão e consequência metodológica.

| ID | Data | Dificuldade (evidência) | Diagnóstico | Solução / estado | Teste |
|---|---|---|---|---|---|
| DIFF-01 | 30/10 | HotSpot3D original devolve o estado n−1 | troca de ponteiros + cópia de `tOut_d` (DEC-003) | corrigido na versão adaptada | `test_rodinia_buffer_swap` |
| DIFF-02 | 30/10 | "Accuracy" do original alterna entre ~0,13 (n ímpar) e ~1e-5 (n par) | a referência CPU interna também troca ponteiros e devolve T_n ou T_{n−1} conforme a paridade | não usar a verificação interna do original como evidência | idem |
| DIFF-03 | 30/10 | Makefile do Rodinia não compila fora da máquina original e usa `-g -G` | caminho pessoal no include; build de depuração | comando nvcc explícito no CMake (flags originais e otimizado) | build CMake |
| DIFF-04 | 30/10 | `awk` calculou mínimos/máximos inteiros dos dados (320 e 339) | locale pt_BR (vírgula decimal) | `LC_ALL=C` fixado no runner e nos testes | coleta refeita |
| DIFF-05 | 30/10 | PCAD bloqueia `gcc`/`nvcc` no login; nós `grace` são aarch64 | política do cluster; GCC contrai FMA por padrão em aarch64 | build e testes dentro do job; builds por plataforma; `-ffp-contract=off` no host | `campaign.sbatch` (não executado) |
| DIFF-06 | 31/10 | tempos ~2× maiores em parte das execuções de teste | outro processo de computação na mesma GPU (DEC-012) | detecção, marcação e reexecução de tentativas contaminadas | teste de fumaça do runner |
| DIFF-07 | 30/10 | disco cheio (ENOSPC) durante a suíte de testes | partição raiz praticamente cheia; estados 512×512×8 dos testes | apagados só artefatos gerados na sessão; testes e runner econômicos (DEC-016) | suíte refeita: 21 MB |
| DIFF-08 | 31/10 | `git clone git@github.com:pedrorigon/fletcher-mixed-precision.git`: "Repository not found" | repositório privado; a chave SSH autentica, mas não tem acesso a ele; o `gh` (HTTPS, escopo `repo`) tem | clone com `gh repo clone`; cópia conferida com os blobs do commit | manifesto SHA-256 |
| DIFF-09 | 31/10 | render do R Markdown falhou (pandoc: `jquery.min.js`/`highlight.js` inexistentes) | pacote `rmarkdown` 2.6 da biblioteca do usuário copiado do layout Debian, com 12 links simbólicos relativos quebrados | contornado com `theme = NULL`; depois, a pedido do usuário, `rmarkdown` 2.6 reinstalado do CRAN na biblioteca do usuário (backup da instalação anterior) | 0 links quebrados; render padrão |
| DIFF-10 | 31/10 | clock NVML de 540 a 1980 MHz entre execuções equivalentes; utilização de 9% durante 287 ms de kernels | leituras do driver atualizadas com período maior que a amostragem (trechos idênticos de até 400 ms) | clock/utilização NVML não usados para execuções curtas; memória por `cudaMemGetInfo` (DEC-008) | seção NVML da análise |
| DIFF-11 | 31/10 | passos isolados de 0,3–1,4 ms (até ~20× a mediana), 150–295 por segundo | sem concorrência de computação; compatível com preempção pelo ambiente gráfico (hipótese) | diagnóstico `interference_check.py`; medições formais em nó sem monitor (DEC-012) | 2 campanhas de diagnóstico |
| DIFF-12 | 31/10 | speedup do workload curto (2,40) maior que o do longo (2,17) | passo FP64 cai de 159,7 para 140,3 µs após ~160–230 ms de carga (clock); FP32 constante | aquecimento por tempo + workloads longos (DEC-020) | razão 0,993–1,000 com aquecimento |
| DIFF-13 | 31/10 | afinidade automática escolheu as CPUs 9 e 11, não 10 e 11 | a máscara de afinidade herdada da sessão é `0-3,5-9,11` | a escolha respeita a máscara; registrada em `affinity.txt` do inventário | runner v2 |
| DIFF-14 | 31/10 | eixo log com rótulos 10^−4,52; segunda fonte (DejaVu) no PDF | quebras automáticas fora das potências de 10; plotmath usa fonte de símbolos | quebras em potências de 10 com marcas menores; `cairoSymbolFont` com a fonte do texto | `pdffonts`: só TeX Gyre Heros |
| DIFF-15 | 31/10 | diferença entre dt e dt/2 no Fletcher sem sentido (amplitudes 4× diferentes) | fonte somada sem o fator dt² (força s/dt²) | estado mais fino dividido por 4; fator ótimo medido 4,003 (DEC-024) | `error_limits.py` em fumaça |
| DIFF-16 | 31/10 | Apptainer: "eval: `foo(` must be followed by `)`" e saída silenciosa com código 1 | o interpretador do Apptainer avalia o ambiente do hospedeiro; o setup do stdenv tenta gravar `env-vars` na raiz só leitura do SIF | `--cleanenv`; variáveis da derivação num arquivo com aspas de shell; `noDumpEnvVars=1` | 11/11 suítes na imagem |
| DIFF-17 | 31/10 | `nvidia-smi` "não encontrado" na imagem; `hostname` ausente | PATH montado só com o Nix; binário do hospedeiro exige `/lib64/ld-linux-x86-64.so.2` | diretórios do runtime no fim do PATH; carregador da imagem no caminho padrão; `hostname` no shell | `nvidia-smi -L` na imagem |
| DIFF-18 | 31/10 | critério de `compare_fp.py` reprova FP16 (1,06) com L2 relativo 1,7e-3 | máximo acumulado por plano: planos à frente da onda, com valores quase nulos, dominam | critério relatado ao lado da versão global; decisão do critério principal pendente (DEC-024) | `test_stencil_compare` (critério por plano) |
| DIFF-19 | 07/11 | Nsight Compute: `ERR_NVGPUCTRPERM`, mesmo só com métricas de lançamento | driver com `RmProfilingAdminOnly: 1` (contadores só para administradores) | falha registrada pela ferramenta; execução depende de habilitar o acesso (DEC-027) | `kernel_profile.py` em fumaça |
| DIFF-20 | 07/11 | modo instrumentado do Fletcher sem as cópias periódicas do original, com comentário "mesmo laço" | auditoria da movimentação de dados: o original copia a cada 0,01 s mesmo com `WRITE_DATA=0` | comentário corrigido; `--snapshot-copies` reproduz o original (DEC-019) | `test_fletcher_modes` |
| DIFF-21 | 07/11 | sonda de clock sugeriu trava impossível (clock "sustentado" de 300 e 255 MHz) | a NVML repetiu a leitura da GPU ociosa por toda uma região de 0,46 s (atraso já visto na DIFF-10) | limites da região gravados em `result.json` (`nvml.region_start_s/end_s`); a sonda usa só as amostras após o primeiro segundo e regiões ≥ 2 s; execuções curtas com limitação de potência ainda limitam a trava | sonda com os workloads reais: 1845 MHz sugeridos |
| DIFF-22 | 08/11 | Fletcher FP64 em 344³: "out of memory" no aquecimento (a referência, sem aquecimento, rodou) | o aquecimento alocava mais dois campos de onda (+1,8 GB em FP64) além dos 6,6 GB da execução, acima dos 8 GB da RTX 3070 | aquecimento sobre os próprios campos, zerados de novo ao fim (sem alocação extra; estado final idêntico bit a bit) | `test_fletcher_modes`; 344³ FP64 com aquecimento: pico NVML 7,46 GB |
| DIFF-23 | 08/11 | HotSpot3D E5M2 em 1024×1024×32 a 1755-1770 MHz com trava de 1800 MHz | limite de potência (220 W): o FP8 emulado com operações inteiras no sm_86 consome mais que FP64 e FP32, as únicas cargas da sonda | sonda com todas as estratégias dos maiores workloads e regiões longas (HotSpot3D com 4x os passos) | runner sinalizou a execução (`sm_clock_as_expected = False`) |
| DIFF-24 | 08/11 | 2ª sessão isolada sem dados: suíte falhou (`test_hotspot3d_cpu_bitwise`) e o fim deixou a afinidade padrão das interrupções em 033 | duas sessões simultâneas (tty3 e tty1) no mesmo build; a 2ª salvou como original o estado alterado pela 1ª; o gdm, ao voltar, encerrou o login do tty1 (`Conflicts=getty@tty1`) | trava de sessão; recusa estado não restaurado e o console do gerenciador de vídeo; `systemctl stop display-manager.service` em vez de `isolate` (que iniciava runner de CI e anacron); `chvt` de volta; vídeo religado por último; registro imune a SIGHUP | trava, console e sinais do registro testados à parte; `--dry-run` |
| DIFF-25 | 08/11 | `precision_tradeoff.Rmd` parou na integridade com o piloto, e acentos viraram `<U+00E1>` nas tabelas | a verificação comparava com as 600 linhas do desenho, ignorando `--select`; o R roda em locale C no shell do Nix | linhas esperadas pela seleção de cada sessão, com "executadas / desenho" na proveniência; `LC_CTYPE` em C.UTF-8 no início da análise | relatório do piloto: 11/11 verificações, sem `<U+` no HTML |
| DIFF-26 | 08/11 | `podman load` no tupi5: "payload does not match any of the supported image formats" (docker-archive: "invalid tar header") | o Podman 4.3.1 do PCAD não lê este `.tar.gz` diretamente; o mesmo tar sem compressão carrega | `gzip -dcf <arquivo> \| podman load` em `campaign.sbatch` e `pcad_session.sh` | carga pela entrada padrão no tupi5 e `nvidia-smi` no contêiner |
| DIFF-27 | 08/11 | afinidade automática escolheu as CPUs 30 e 31 no tupi5, e o contêiner registraria um `hostname` aleatório | i9-14900KF híbrido: as últimas CPUs são núcleos de eficiência; o Podman gera um nome para o contêiner | `resolve_cpus` prefere a PMU `cpu_core` do kernel (13 e 15 no tupi5); `--hostname` do nó no contêiner | `resolve-cpus` no nó e no contêiner; sem mudança na máquina local |
| DIFF-28 | 08/11 | trava de clock falhou nas três tentativas no tupi5 (`gpu_control 10501 2760`, código 2); a campanha seguiu sem trava | o `gpu_control` recusa memória acima de 4000 MHz ("sanity range"), embora a própria ajuda liste 10501 MHz; só a trava gráfica funciona na RTX 4090 | `pcad_session.sh` tenta o par e cai para a trava só gráfica, como `isolated_session.sh` | `gpu_control 2760` aceito no nó; verificação sob carga da sessão |
| DIFF-29 | 08/11 | pico teórico de banda superestimado em ~2,5-3%; memória sob computação abaixo do máximo, mesmo com a trava pedida em 7001 MHz | sob computação a GPU fica em P2: 6801 MHz na RTX 3070 e 10251 MHz na RTX 4090 (máximos de 7001 e 10501), constantes em todas as amostras dos dois pilotos | análise usa o clock observado na região medida e verifica que ele é constante (12ª verificação de integridade) | relatórios dos dois pilotos: 12/12 |
| DIFF-30 | 08/11 | `rsync --exclude data` apagou os dados do Rodinia da cópia de desenvolvimento no nó | o padrão sem âncora casa com `third_party/rodinia_3.1/data` | `--exclude /data`, ancorado; dados recopiados. Nenhum dado de campanha afetado | `verify_sources.sh` no nó |
| DIFF-31 | 08/11 | `bf16d` com NaN no teste | o fator da escala levava o incremento para fora da faixa útil do BF16 | fator limitado a 2^14 (`fp_range`) | `test_hotspot3d_extended` |
| DIFF-32 | 08/11 | `dw32` com erro relativo de 1e-6, cerca de 0,1× o do FP32, em vez de ~1e-13 | a contração de FMA do compilador perde o termo exato do TwoProd quando um fator é literal: no dispositivo, erro máximo do produto de 5,7e-8 com a contração e 7e-15 com `-fmad=false`, com a constante em parâmetro ou em tabela. Constantes e operações do host estavam corretas | `fletcher_dw32` compila com `-fmad=false`, registrado em `build.fmad`; L2 relativo de 3,8e-14 (FP32: 1,0e-5) | `test_fletcher_extended`; sondas de diagnóstico |
| DIFF-33 | 08/11 | `q32` com L2 relativo de 0,044 contra 1,1e-5 esperado | com `kFieldAmplitude` = 4, q chega a 3,72 na fonte e a soma da fonte satura | amplitude 8; L2 de 1,06e-5, no nível do FP32 | `test_fletcher_extended` |
| DIFF-34 | 08/11 | a verificação "sem instrução FP64" do `oz64` e do `dw32` era pulada em silêncio | a imagem não traz o `nvdisasm`, e o teste só verificava se `cuobjdump -sass` funcionasse | os testes compilam o mesmo fonte com `nvcc -ptx` e leem a função de entrada: 0 instruções FP64 nos dois | `test_hotspot3d_extended`, `test_fletcher_extended` |
| DIFF-35 | 08/11 | três linhas da C1 (`run_order` 56, 82 e 130) estavam em andamento quando pausei o executor para testes | o padrão do `pgrep` da pausa não via o processo `hotspot3d` | as três têm `nvml_compute_procs_max_in_region` = 1 e `contaminated` = False: sem outro processo na GPU na região medida; `runner_wall_s` delas fica inflado, e não é métrica. A pausa agora também consulta os processos de computação da GPU | `operator_pauses.log`; conferir essas linhas contra as outras replicações na análise |
| DIFF-36 | 08/11 | desenho previa que o FP64 do HotSpot3D coubesse em 1016³ | `expected_fit` usa a memória total (24564 MiB), e antes da alocação há 23688 MiB livres; 1016³ em FP64 pede 24004 MiB | o corte da DEC-030 usa 984³, a maior malha em que o FP64 cabe de fato. Sem o corte, a linha só seria recusada com código 5, sem efeito nos dados | `mem_cuda_free_before_alloc_bytes` em `runs.csv` |
| DIFF-37 | 09/11 | Fletcher BF16 248³ atinge amplitude 4224, contra aproximadamente 0,01168 da referência | pesos BF16 de D2 somam +0,006195068359375; operador não anula constantes | forma por diferenças; `bf16legacy` preserva a ablação. Explosão eliminada, mas BF16 continua fora da tolerância | campanha `precision-v2-fletcher-248-visual-20261109`, campos completos p/q |
| DIFF-38 | 09/11 | faixa FP8 absoluta do HotSpot não incluía o resfriamento do campo | escala baseada somente na condição inicial; separadamente, incrementos menores que ULP causam estagnação | região invariante corrigida. Estagnação permanece como limitação numérica, sem ocultá-la com cálculo mais largo | campanha `precision-v2-hotspot-validation-20261109`; ausência de clipping não implica acurácia |
| DIFF-39 | 09/11 | SR perde probabilidades com deslocamento > 31; diferença Q32d pode transbordar int32 | conversão inteira truncada e subtração sem largura suficiente | limiar SR em grade de 32 bits, subnormais tratados; diferença Q32d em int64 | oráculo independente, testes GPU e ensemble de 20 sementes |
| DIFF-40 | 09/11 | diagnóstico adicionado ao kernel FP32 muda a contração de FMA e quebra a regressão Rodinia | código gerado depende da presença da instrumentação | especialização compilada do kernel com/sem diagnóstico | `test_rodinia_buffer_swap`: 50/50 verificações após a correção |
| DIFF-41 | 09/11 | teste independente detecta dígito +128 no caminho inteiro tensorial | normalização com folga insuficiente para dígitos INT8 balanceados | expoente com duas unidades de folga e quantização a partir do significando | `test_integer_tensor`: 5.504 verificações; validação completa p/q e temperatura |
| DIFF-42 | 09/11 | contrato de `tc32control` descrevia produto/quantização como MMA | metadados herdados da família tensorial, apesar de o controle executar operações escalares FP32 | contrato corrigido sem mudar os kernels; registros históricos preservados | asserção específica em `test_precision_v2`, agora com 149 verificações |
| DIFF-43 | 10/11 | verificação curta da trava (sonda nova, DEC-041) na tupi1: a trava de 2535 MHz não se sustenta nos 8 kernels Tensor Core e DP4A do HotSpot3D em 1024×1024×32 (potência média de 1 s de 450 a 464 W, instantânea até 488 W, no limite padrão de 450 W; clock SM de 2145 a 2490 MHz); no Fletcher c376 os 13 kernels mantêm 2535 MHz (202 a 242 W) | a trava foi escolhida pela sonda antiga (DEC-031: estratégias históricas e cargas antigas), antes dos kernels da rodada 2 (DEC-040), mais rápidos; o limite da placa vai de 150 a 495 W | sessão parada antes de medir, como projetado; nova trava comum da RTX 4090 pela sonda completa, a decidir pelo usuário | `clock_verify_quick/probe.csv` da sessão `c312486-session-tupi1-20261110T233319Z`, no scratch da tupi1 |
| DIFF-44 | 10/11 | validação do smoke v2 na tupi1: a maior parte das execuções da verificação da trava ficou de fora como curta | nas malhas de 24³, uma simulação leva décimos de milissegundo, e o teto padrão do binário (10.000 repetições) acabava antes da região de 5 s | teto de 1 milhão de repetições na sonda (`1b822be`; DEC-042) | sem teste próprio (pendente) |
| DIFF-45 | 10/11 | validação do smoke v2 na tupi1: uma sessão retomada, mais curta, terminou sem medir nenhuma linha | a sentinela de início reservava o tempo-limite inteiro de uma execução (1.800 s), e a falta de tempo criava o arquivo de parada | aquecimento e sentinelas reservam a duração conhecida e, se não cabem, ficam de fora sem pedir a parada (`6737106`) | `test_v2_measurement` |
| DIFF-46 | 10/11 | validação na tupi1: a consolidação falhou | no layout `results/raw`, o diagnóstico de interferência e as sondas também gravam `campaign.json`, sem `design_file` | só pastas cujo `campaign.json` cita um desenho são consolidadas; as outras são listadas (`a5f4f95`) | `test_shards_v2` |
| DIFF-47 | 10/11 | validação na tupi1: `FileNotFoundError` ao pedir a parada; o vigia do prazo e o TERM também não conseguiam parar | `STOP=data/STOP`, e uma cópia de trabalho nova não tem `data/` desde o layout `results/` (só `STENCIL_COSTS` a criava) | o sbatch cria a pasta, e os três que gravam o arquivo também; nenhum falha em silêncio (`8de4561`) | `test_node_portability`, `test_v2_measurement` |
| DIFF-48 | 11/11 | revisão do código, sem execução: a trava calibrada num smoke seria reaproveitada pela campanha completa no mesmo nó | depois de `f615d05`, a calibração usa as cargas do desenho, mas a chave do cache da trava não as tinha | cargas da calibração na chave e `--design` em `lock-get` e `lock-put` (`e6cab44`; DEC-042) | `test_clock_probe` |
| DIFF-49 | 11/11 | no shell Nix do Mac, o teste (e) de `test_factorial_analysis.py` recebeu "dimens\<c3\>\<b5\>es" em vez de "dimensões" | o trecho R do teste chama as funções da análise sem `fix_locale()`; no locale C do shell, o R do macOS escapa os bytes não ASCII ao converter para UTF-8. A análise chama `fix_locale()` em `pipeline.R` | o trecho do teste chama `fix_locale()`, como a análise (DEC-043) | `test_factorial_analysis`: 7 de 7 no Mac |
| DIFF-50 | 11/11 | no Mac, o `--dry-run` de `run_investigation.py`, `run_experiment.py` e `run_campaign.py` termina em `AttributeError: module 'os' has no attribute 'sched_getaffinity'` | os construtores descobriam as CPUs de medição (`resolve_cpus`, que lê a afinidade do processo), mesmo num dry-run, que não executa nada; o macOS não tem essa função | as CPUs viraram propriedade calculada no primeiro uso, antes de qualquer execução; nos nós, o mesmo valor (DEC-043) | `test_investigation`, `test_v2_runner` |
| DIFF-51 | 11/11 | revisão da cadeia, por leitura do código: o livro da cadeia (`shards.json`, no `/home`) era travado com `flock`, e o `status`, rodado no frontend, o regravava | o `/home` é servido por NFS pelo frontend: lá, um `flock` local e o de um nó (que o cliente NFS emula com uma trava POSIX) não se excluem, e um `status` podia gravar por cima do registro de um job | trava POSIX (`lockf`), e o `status` só lê (DEC-044) | `test_shards`: um segundo processo espera a trava; o `status` não muda o livro nem pede a trava |
| DIFF-52 | 11/11 | revisão da cadeia: um job que parava antes da sessão (verificação prévia com bloqueio, imagem ausente, commit inexistente) não deixava registro no livro, e a cadeia se esgotava sem dizer por quê | o `die` do `factorial.sbatch` sai antes de o registro do fim (`finish`) ser armado, e a fila só é reposta depois da verificação prévia | o `die` registra a saída antecipada com o motivo (`record --early-exit`); a linha fica parcial, e dois jobs seguidos sem progresso interrompem a cadeia (DEC-044) | `test_shards`: o `factorial.sbatch` com um commit inexistente deixa `early_exit` e o motivo no livro |
| DIFF-53 | 11/11 | revisão da cadeia: o preparo do desenho v2 era estimado em 5.400 s, como no v1 | o padrão de `--setup-s` era o valor medido na tupi5 para as fases de preparo do v1 (limites temporais e passos fixos), que o v2 não tem; no v2, o preparo são as referências FP64 | no v2, a soma das referências FP64 de cada carga pelos custos (DEC-044) | `test_shards` |
| DIFF-54 | 11/11 | revisão da cadeia: `shards.py costs` não achava as campanhas numa pasta do layout `results/raw` (DEC-041) | a busca exigia pastas com o nome antigo (`factorial_*`); no layout novo, o identificador começa pelo commit | campanhas reconhecidas pelo `campaign.json` com o desenho, como na consolidação (DIFF-46) | `test_shards`: custos lidos de um `results/raw` com uma sessão ao lado |
| DIFF-55 | 11/11 | revisão da cadeia: sem `sacctmgr` ou `scontrol` no PATH (fora do cluster, como no Mac), as consultas da cadeia terminavam em `FileNotFoundError` | `subprocess.run` levanta a exceção antes de existir um código de saída | consulta vazia; nos comandos obrigatórios, uma mensagem com o nome do programa (DEC-044) | `test_shards` |
| DIFF-56 | 11/11 | validação da DEC-044 na tupi2: o vigia da queda proposital, rodando no Ubuntu, não conseguiu ler o disco da tupi2 (`Host key verification failed`), e o job 1 terminou a linha 1 sem a queda | o Ubuntu nunca tinha acessado a tupi2, e o SSH sem interação (`BatchMode`) recusa uma chave desconhecida. As chaves que a tupi2 apresenta hoje (ED25519 `SHA256:zi0JpCTI4dKe+Scj/DmSXAJ2q8SiVwznzrcc5gl0gl8`) diferem das registradas no `~/.ssh/known_hosts` do frontend numa conexão anterior (ED25519 `SHA256:ip63Vbvviof5VpIlTLKnK8jbDlSC33Wa8nnKHDDjl9s`); as da tupi1 coincidem nos três registros. Provável reinstalação da tupi2, não confirmada. O vigia também supunha as CPUs de medição da tupi1 (12 e 13), e a tupi2 usou 14 e 15 | chave resolvida em 11/11: o usuário aceitou a chave nova no frontend (as antigas removidas com `ssh-keygen -R`), e ela foi aceita no Ubuntu com a mesma impressão digital, conferida. A causa segue não confirmada: o aviso do suporte de 11/11 diz que tupi1 e tupi2 não foram afetados pela atualização de BIOS. Num novo teste, o vigia lê as CPUs de fundo no `preflight_<nó>_<job>.txt` da cadeia | nenhum (vigia fora do repositório) |
| DIFF-57 | 12/11 | queda proposital da DEC-044 na poti1: os jobs 1 e 2 da cadeia pararam na verificação prévia, com "BLOQUEIO boost: /sys/devices/system/cpu/intel_pstate/no_turbo existe, mas sem permissão de escrita" | na poti1 (i7-14700KF) o kernel usa o driver `intel_pstate`, cujo `no_turbo` o usuário não pode gravar; na tupi2 e na tupi5 o driver é o `acpi-cpufreq`, com `/sys/devices/system/cpu/cpufreq/boost` gravável, e na grace2 o `cppc_cpufreq`, também gravável. Não vem da atualização de BIOS (a tupi5, atualizada, passou) | a verificação prévia barrou antes de qualquer alteração, como deve; a cadeia registrou as duas saídas antecipadas, interrompeu-se e cancelou o resto da fila (DIFF-52 validado no cluster). Decisão do usuário em 16/11 (DEC-047): as poti ficam fora da campanha completa | nenhum (ambiente do nó) |
| DIFF-58 | 18/11 | smoke 838710 no `tupi4`: o `publication-smoke` declarativo rodou sem calibrar o clock da GPU | a especificação da fase 1 reproduziu o plano do piloto EXP-20261118-02, mas não declarou `calibrate_clock`, que o piloto usava em FP32 | `calibrate_clock` com filtro FP32 restaurado (`96183b2`); o README do rascunho científico lembra a trava da DEC-041 | job 838717: trava de gráficos em 2625 MHz verificada sob carga |
| DIFF-59 | 18/11 | smoke 838710: nenhum checkpoint publicado | o relógio dos commits começa na medição; com ensaios de 5,5 s, a última verificação chega a uns 16,5 s, abaixo dos 20 s do perfil | perfil do smoke com commit a cada 5 s (`96183b2`) | job 838717: três checkpoints verificados |

## 7. Como manter este arquivo
- Toda decisão importante deve ser assinada/aprovada por humano.
- Atualizar estado quando mudar; não apagar histórico. Referenciar commits e dados reais.
- Se uma decisão contrariar algo declarado na Etapa 1, explicar a mudança e sua motivação científica.
