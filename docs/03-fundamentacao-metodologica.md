# 03 — Fundamentação metodológica das 13 aulas

> **Origem:** materiais compartilhados durante o projeto da disciplina, professor Lucas Mello Schnorr (UFRGS); PDFs locais em [`../references/aulas/`](../references/aulas/). Os links externos são parte dos materiais enviados pelo usuário.  
> **Natureza:** síntese fiel de aulas e **aplicações inferidas para este trabalho** explicitamente separadas; **não** se presume que todo exemplo ou ferramenta seja uma obrigação formal da disciplina.  
> **Leitura prioritária:** [`01-requisitos-e-avaliacao.md`](01-requisitos-e-avaliacao.md) para exigências e [`02-proposta-cientifica.md`](02-proposta-cientifica.md) para o escopo real.

## Mapa geral das aulas
| Aula | Tema | Qual risco do nosso trabalho ajuda a prevenir? |
|---|---|---|
| 1 | Inaugural e visão geral | Comparação sem objetivo, média/razões enganosas |
| 2 | Erros comuns e passos sistemáticos | Objetivo enviesado, métrica ou workload errado |
| 3 | Seleção de técnicas | Escolha de técnica por hábito, ausência de validação |
| 4 | Seleção de métricas | Tempo/throughput/utilização mal definidos ou parciais |
| 5 | SMPE e epistemologia | Hipótese não testável, falta de fundamento científico |
| 6 | Pesquisa reproduzível | Experimentos impossíveis de reconstruir |
| 7 | Design Experimental | OFAT, interação omitida, pseudorreplicação |
| 8 | Workload | Cargas artificiais não representativas |
| 9 | Measurement | Instrumentação invasiva, resolução inadequada |
| 10 | Boas práticas HPC — duas fases | Variabilidade descontrolada, dados sem proveniência |
| 11 | Programação literária | Scripts e decisões separados das explicações |
| 12 | Data Science in a Box | Manipulação manual, tabelas mal estruturadas |
| 13 | Arte de apresentação de dados | Gráficos visualmente enganosos ou sem incerteza |

---

## Aula 1 — Inaugural e Visão Geral
**Fontes:** [`aula01-apresentacao.pdf`](../references/aulas/aula-01/aula01-apresentacao.pdf) e [`aula01-visao-geral.pdf`](../references/aulas/aula-01/aula01-visao-geral.pdf); Raj Jain, *The Art of Computer Systems Performance Analysis*, capítulo 1.

**Conteúdo das aulas:** analisar desempenho para obter maior desempenho com menor custo, escolhendo métricas adequadas ao serviço e à carga. Três abordagens centrais: **medição, simulação, modelagem analítica**. Entender a variabilidade, planejar experimentos e comparar alternativas sem apresentar seletivamente cargas ou resultados.

**Exemplo “Jogo da Razão”:** sistemas A e B com throughput (20,10) e (10,20) em dois workloads; médias aritméticas absolutas iguais a 15, mas média aritmética de razões em ambas as normalizações resulta 1,25. Mostra que agregações podem levar a aparentes vencedores contraditórios.

**[APLICAÇÃO AO TRABALHO]:** speedup contra FP64 deve comparar **mesma GPU/aplicação/workload**, indicar agregador e evitar média aritmética ingênua de razões entre workloads. Se resultados entre arquiteturas forem combinados, apresentar estratos e justificar a agregação. A curva de throughput teórico na Etapa 1 é motivação, não medição dos stencils.

## Aula 2 — Erros comuns e abordagem sistemática
**Fonte:** [`aula02-erros-comuns.pdf`](../references/aulas/aula-02/aula02-erros-comuns.pdf); Raj Jain, capítulo 2.

**Sete erros apresentados:** (1) falta de objetivos; (2) objetivos tendenciosos; (3) abordagem não sistemática; (4) analisar sem compreender o problema; (5) métricas erradas; (6) workload não representativo; (7) técnica escolhida por familiaridade.

**Cinco passos explicitamente ensinados:**
1. Definir objetivos e limites do sistema;
2. Listar serviços e possíveis resultados desejáveis/indesejáveis;
3. Selecionar métricas;
4. Listar parâmetros do sistema e de entrada que afetam desempenho;
5. Selecionar fatores e níveis de interesse conforme impacto e custo.

O professor usa desenho fracionário de triagem (*screening*) com Plackett–Burman seguido por estudo fatorial detalhado de fatores escolhidos; técnicas estatísticas são aprofundadas em aulas posteriores.

**[APLICAÇÃO]:** registrar fronteira do escopo (kernel versus aplicação completa), definir eventos de falha numérica, tratar precisão/arquitetura/grid como fatores, escolher métricas de tempo e acurácia representativas e não escolher só benchmarks com ganho favorável.

## Aula 3 — Selecionando técnica de avaliação
**Fonte:** [`aula03-selecao.pdf`](../references/aulas/aula-03/aula03-selecao.pdf); Raj Jain, capítulo 3.

Sete critérios comparativos de modelagem analítica / simulação / medição: **fase do ciclo de vida, tempo, ferramentas, precisão, avaliação de trade-offs, custo, poder de convencimento**. Tendências didáticas: modelagem rápida/barata; simulação flexível; medição depende de sistema/protótipo, pode ser mais cara, tem credibilidade percebida elevada. **A exatidão da medição não é garantida**, nem garante a conclusão.

**Validação:** desconfiar de resultados de qualquer técnica até validar por outra quando possível. Técnicas podem se combinar (por exemplo, modelo analítico delimita intervalo e simulação investiga em detalhe). Intuição especializada serve para detectar incoerência, não prova.

**[APLICAÇÃO]:** medição é justificável com GPUs reais; usar estimativa analítica de footprint/tráfego e resultados de referência independentes para **sanidade**, sem substituir medições. Registrar diferenças entre precisão do cronômetro e correção da interpretação científica.

## Aula 4 — Selecionando métricas de performance
**Fonte:** [`aula04-selecao-metricas.pdf`](../references/aulas/aula-04/aula04-selecao-metricas.pdf); Raj Jain, capítulo 3, §§3.2–3.4; complemento <https://iperf.fr/>.

**Três resultados de um serviço:** executado corretamente (responsividade, produtividade, utilização), incorretamente (confiabilidade) ou não executado (disponibilidade). Seleção exige **baixa variabilidade quando pertinente, não redundância e completude**. Comparar média com dispersão; diferenciar métricas individuais de globais.

Tempo de resposta pode ir da submissão à primeira resposta ou ao término, exigindo definição; *reaction time*, *turnaround time* e *stretch factor* aparecem como exemplos. Throughput aumenta com carga até saturação/possível colapso; distinguir capacidade nominal, de joelho e utilizável, eficiência = capacidade utilizável/nominal. Utilização é contexto-dependente. Métricas HB (maior melhor), LB (menor melhor), NB (alvo intermediário); “uso de GPU alto” não equivale necessariamente a eficiência de kernel.

**[APLICAÇÃO]:** definir janelas de **tempo total, kernels, cópias**, amostras/s, memória e erro. Não usar `GPU utilization` NVML como SM occupancy; erro numérico é componente de **corretude/qualidade da saída** que deve acompanhar métricas de performance.

## Aula 5 — SMPE Track Overview e epistemologia
**Fontes:** [`lecture_SMPE_overview.pdf`](../references/aulas/aula-05/lecture_SMPE_overview.pdf) e [`lecture_epistemology.pdf`](../references/aulas/aula-05/lecture_epistemology.pdf).

Integra reprodutibilidade computacional, desenho experimental, inferência estatística (IC, p-valor, regressão), dados/versionamento, visualização, ética/metaciência. Casos de falha: parâmetros perdidos, scripts inexistentes, dependências incompatíveis, código indisponível, gráficos irrecuperáveis. **Manifesto de práticas** é recomendação, não requisito adicional formal da Etapa 2.

Na epistemologia: **Claude Bernard** (observação–hipótese–verificação e indutivismo), **Popper** (falseabilidade, tentativa de refutação; confirmação não é prova absoluta), **Kuhn** (paradigmas, anomalias e mudança), **Merton** (universalismo, comunalismo, desinteresse, ceticismo organizado), **Lakatos** (programas de pesquisa progressivos/degenerativos). Ciência da Computação combina teoria, aplicação e experimentação. Modelagem/abstração precede a execução.

**[APLICAÇÃO]:** hipóteses devem ser refutáveis: “FP16 é sempre mais rápido” não pode ser assumida; selecionar workloads que possam contrariá-la. Não suprimir falhas ou resultados negativos. Preservar cadeia pergunta → dados → análise → figuras → publicação e declarar assistência por IA.

## Aula 6 — SMPE: Reproducible Research
**Fonte:** [`lecture_reproducible_research.pdf`](../references/aulas/aula-06/lecture_reproducible_research.pdf); material externo enviado: <https://nvd.nist.gov/vuln/detail/CVE-2022-38392>.

Crise de reprodutibilidade: vieses e incentivos, seleção de resultados, erros de planilha, falta de dados/scripts, ambientes transitórios, bugs e comportamento inesperado. Caso de ressonância acústica em determinados HDs de 5400 rpm pela música *Rhythm Nation*: fatores físicos externos podem afetar sistemas; não generalizar a todos os discos.

Computação paralela: exemplos TELEMAC2D `gouttedo` e Malpasset ilustram divergências numéricas entre execuções sequenciais e com múltiplos processos. A causa não deve ser deduzida apenas das figuras: examinar **modelo → algoritmo → implementação → execução**. Ponto flutuante, aleatoriedade, biblioteca e ordem de operações podem importar.

Ferramentas e práticas: notebooks Jupyter, Org-mode, VisTrails (proveniência), Sumatra (metadados), Git, registros de `quem/o quê/quando/como/por quê`, containers e gerenciadores (Spack, Nix/Guix, Singularity, ReproZip), preservação em Git/Zenodo/Software Heritage, avaliação de artefatos.

**[APLICAÇÃO]:** manter hashes, dados de saída e checkpoints por variante; não exigir igualdade bit a bit entre precisões distintas. Documentar dependências e alterações de ambiente, causas de divergência e evidências de validação. Conservar logs de experimentos falhos.

## Aula 7 — Design Experimental (DoE)
**Fontes:** [`aula09-exp-design.pdf`](../references/aulas/aula-07/aula09-exp-design.pdf) e [`5_design_of_experiments.pdf`](../references/aulas/aula-07/5_design_of_experiments.pdf); Raj Jain capítulo 16 (material introdutório).

Objetivo do DoE: **máxima informação com menos execuções**. Termos: variável resposta, fator, nível, fator primário/secundário, replicação, interação (efeito de A depende do nível B). Seis erros: ignorar erro experimental, não controlar parâmetros, não isolar efeitos, abusar de OFAT, ignorar interações, executar combinações demais.

Princípios: **replicação** estima dispersão e **aleatorização** reduz confusão com a ordem; pseudorreplicação ocorre quando medições dependentes são consideradas independentes (por exemplo, aquecimento gradual), inflando precisão/p-valores. Diferenciar dados observacionais de experimentos com manipulação/controle de fatores.

Modelos introdutórios: `Y = a + bX + ε`; com dois fatores `Y = a + b₁X₁ + b₂X₂ + b₁₂X₁X₂ + ε`. DoE completo `2^p`, níveis codificados `−1/+1`; desenhos fracionários `2^(p−k)` com alias/confundimento; Plackett–Burman para triagem de efeitos principais. O exemplo 3×3×4×3×3 níveis × 5 repetições = 1620 observações ilustra custo. ANOVA pressupõe desenho adequado, independência e atenção a homoscedasticidade/normalidade.

**[APLICAÇÃO]:** gerar desenho **por código** com fatores, níveis, semente, replicação e ordem; controlar grid e clock, investigar interações `precision×workload` e `precision×GPU`. Fazer piloto de viabilidade e escolher ampliação antes de bateria grande. **Não é permitido afirmar que três execuções já representam IC confiável.**

## Aula 8 — Workload
**Fonte:** [`aula10-workload-pt-br.pdf`](../references/aulas/aula-08/aula10-workload-pt-br.pdf); Raj Jain capítulos 4–6 (trechos da aula).

Carga real pode ser representativa mas pouco controlável; carga sintética pode ser repetível, desde que reproduza características relevantes. Cinco famílias apresentadas: instruções individuais; misturas de instruções (Gibson Mix); kernels; programas sintéticos (stress-ng); benchmarks de aplicações (LINPACK/HPL, SPEC CPU2017). Nenhum benchmark é universal.

Quatro critérios: serviços exercitados, nível de abstração, representatividade e atualidade. Caracterização: observar carga real, identificar características-chave e desenvolver modelo repetível; preferir características da **entrada** (tamanho da mensagem, requisições, grids) a efeitos observados (tempo/CPU). Componentes agrupados de forma homogênea.

Sete técnicas: tendência central; variância/dispersão/CV; histogramas univariados; histogramas multiparâmetros; PCA; modelos de Markov; clustering. Alta variabilidade torna média insuficiente.

**Indicação explícita para o TF no slide 23:** workloads devem permitir **experimentos controlados/repetíveis** e **representar cargas reais sem dados sensíveis ou volumosos**. Programas sintéticos e benchmarks são tipos possíveis, não imposição de ferramenta.

**[APLICAÇÃO]:** definir grids e timesteps parametrizados, entradas reproduzíveis com hash e justificativa de representatividade; estabelecer `points_updated` corretos por aplicação; não confundir trabalho realizado em um ponto do Fletcher com um ponto do HotSpot3D.

## Aula 9 — Measurement
**Fontes:** [`aula11-medicao.pdf`](../references/aulas/aula-09/aula11-medicao.pdf), [`aula11-medicao-pt-br.pdf`](../references/aulas/aula-09/aula11-medicao-pt-br.pdf), [`aula12-instrumenta.pdf`](../references/aulas/aula-09/aula12-instrumenta.pdf); Raj Jain capítulos 7–8.

Vocabulário: evento, trace, overhead/efeito de sonda, domínio, taxa de eventos sustentada/rajada, resolução e largura de entrada. Tipos de monitor: software/hardware/firmware/híbrido; orientado a eventos (contagem, temporização, trace) versus temporizador (sampling); online versus batch.

Monitoração de software é flexível mas intrusiva, exige buffer apropriado e tratamento de overflow/eventos perdidos. Exemplo didático: 100 instruções/evento a 1 MIPS = 0,1 ms/evento; para overhead ≤1%, evento médio não mais frequente que 10 ms (~100/s). Hardware e PAPI monitoram ciclos, miss de cache, desvios, FLOPs, mas dados variam por arquitetura. Evitar tratar números históricos de resolução como limites atuais.

Sistemas distribuídos: observação/coleta/análise/apresentação/interpretação/console/gerência; sondagem passiva/ativa, eventos de instrumentação, relógios e causalidade. Instrumentação de programas: unidade (função, módulo, instrução), técnica (tracing vs sampling), momento (fonte/compilação/link/tempo de execução), saída (profile vs trace). `self-time` versus tempo inclusivo.

**[APLICAÇÃO]:** sincronizar CUDA apropriadamente, usar eventos/perfilamento para durações de GPU, medir H2D/D2H, registrar resolução da NVML, efeito de sonda de perfis e os limites de inferência de `GPU utilization` versus ocupação dos SMs.

## Aula 10 — Good Practices for HPC Experiments: Two-Phase Methodology
**Fontes:** [`2020_ERAD_RS_Controle.pdf`](../references/aulas/aula-10/2020_ERAD_RS_Controle.pdf), [`2020_ERAD_RS_Controle_slides.pdf`](../references/aulas/aula-10/2020_ERAD_RS_Controle_slides.pdf) e <https://exp-hpc.gitlab.io/> (minicurso ERAD/RS 2020, V. Garcia Pinto, L. L. Nesi, L. M. Schnorr).

**Fase 1 — Controle e Coleta:** definir projeto experimental, replicações e aleatorização; executar por scripts/matriz CSV; controlar e registrar parâmetros HW/SW e dados brutos. Variações relevantes: afinidade, NUMA, governor, frequência, Turbo Boost, Hyper-Threading, rede; **controles não são universais**, avaliar implicações e permissão no cluster. Registro por execução: `lstopo/hwloc`, `cpufreq-info`, `lspci`, `ip`, `ompi-info`, `ldd`, `env`, hashes etc. Gerência de dependências com Spack e ambiente via Kadeploy3/Singularity/CharlieCloud (no material); Nix é escolha da Etapa 1.

Exemplo didático Chameleon/StarPU: Cholesky, matriz 4800/9600, schedulers random/dmdas, 3 replicações = 12 execuções aleatorizadas, `fac.design` R → CSV → Shell → dados. **Não extrapolar ganhos sem as medidas.**

**Fase 2 — Análise:** processamento após coleta, por programação literária (Org-mode/Babel, R/tidyverse/ggplot), estatísticas, gráficos e interpretação; novos resultados podem justificar nova campanha. Checklist visual: unidades, escalas, incerteza, legibilidade e referência no texto. Companion científico: caderno, código, dados brutos, dados processados. Termos ACM no material de 2020: repetibilidade (mesma equipe/ambiente), replicabilidade (equipe diferente/mesma configuração), reprodutibilidade (equipe diferente/configuração diferente), com possível variação terminológica entre comunidades.

**[APLICAÇÃO]:** manter **scripts de execução** independentes dos **scripts de análise**, capturar configuração GPU/CPU por campanha e por execução, preservar origem de todas as figuras, e não alterar clocks em máquina compartilhada sem autorização.

## Aula 11 — Programação literária
**Fonte:** [`lecture_literate_programming.pdf`](../references/aulas/aula-11/lecture_literate_programming.pdf).

Relato científico **IMRAD**: Introduction (por que/hipótese), Methods (como/ambiente), Results (o que se observou), Discussion (significado/limitações). Recomenda *abstract* para relatórios longos, mas formato da Etapa 3 vem do enunciado oficial.

**Step 0 — caderno:** registrar hipóteses, tentativas inclusive falhas, interpretações, tarefas, decisões, comandos de reprodução, timestamps, links a dados brutos. Notas frequentes, revisão diária/semanal são hábitos recomendados, não prazos obrigatórios.

**Step 1 — compartilhar código/dados:** versão hospedada quando possível; atenção a privacidade e datasets grandes; CSV, dados brutos/metadados, análises e testes estatísticos **por código**, não manipulações manuais.

**Step 2 — literate programming (Knuth):** intercalar prosa, código executável e resultados em Org-mode/Emacs, R Markdown/knitr ou Jupyter, mantendo razão e execução próximas. Atalhos de Emacs são demonstração, não exigência de ferramenta.

**[APLICAÇÃO]:** elaborar diário `notebooks/laboratorio.*` no futuro e notebook/relatório executável `analysis/etapa2.Rmd` (ou tecnologia equivalente), indicando argumentos, leituras, gráficos e interpretação humana; não confundir “notebook com código” com reflexão científica suficiente.

## Aula 12 — DSINABOX: Data Science in a Box (unidades iniciais)
**Fontes fornecidas:** <https://datasciencebox.org/02-hello-world> e <https://datasciencebox.org/02-exploring-data>. **Não houve PDFs próprios anexados para a aula 12.** No curso externo, são unidades *Hello World* e *Exploring Data*; a referência a “Aula 0, 1 e 2” é a organização atribuída pelo usuário, não uma terceira página fornecida.

Fundamentos: R, RStudio, tidyverse, R Markdown e Git/GitHub; documento reproduzível não deve depender de estado oculto da sessão. EDA: tipos numéricos/categóricos; visualização uni/bi/multivariada; gramática ggplot2 (`data`, `aes`, `geom`, facetas). **Tidy data:** coluna = variável, linha = observação, célula = valor. `dplyr` seleção/filtragem/agrupamento/sumarização, pivôs, joins; importação/recodificação/datas/NA. Comunicação: gráficos claros, escalas coerentes, rótulos, causalidade versus associação, confundimento e paradoxo de Simpson. Web scraping, funções e laços são materiais complementares. Exercícios como `hello R`, hotéis, plástico, pinguins e *Sad Plots* pertencem ao curso externo e não foram declarados obrigatórios na UFRGS.

**[APLICAÇÃO]:** cada execução experimental ocupa linha(s) identificáveis com fatores, metadados e métricas; transformação por `dplyr` em código, sem edição manual; gráficos `ggplot2` com dimensões/precisões explícitas e figuras reconstruíveis.

## Aula 13 — A arte de apresentação dos dados
**Fontes:** [`aula19-viz.pdf`](../references/aulas/aula-13/aula19-viz.pdf), [`Check-list-good-graphics-tableau-en.pdf`](../references/aulas/aula-13/Check-list-good-graphics-tableau-en.pdf), complemento <https://datasciencebox.org/02-exploring-data> (especialmente *Effective Data Visualization*).

Objetivo é comunicar resultados corretamente, sem distorção. Escolha do gráfico conforme variável contínua/discreta/categórica; **mínimo esforço do leitor**, **máximo conteúdo informativo**, **mínimo ornamento**, convenções claras e ambiguidade reduzida. Direto nos eixos: título significativo, unidades, escalas, legendas/rótulos legíveis, texto interpretando a figura. Preferência pessoal do professor por evitar gráficos de pizza; números como “até seis curvas” são heurísticas, não leis.

*Pictorial Games*: eixos truncados e quebras exagerando diferenças; múltiplos eixos Y; “double-whammy”; omissão de incerteza; largura inadequada de bins de histograma. **Ressalva estatística:** sobreposição de ICs isoladamente não é teste definitivo de igualdade/diferença; usar procedimento apropriado para contraste.

**[APLICAÇÃO]:** mostrar distribuição e ICs em tempos, speedup com baseline bem definido, scatter desempenho × erro sem manipular escalas; usar figuras da NVML apenas com explicação de janela de amostragem; indicar faltas de dados e casos inválidos, não mascará-los.

---

## Integração prática: protocolo derivado das aulas [SÍNTESE, NÃO CÓPIA DE UM PROTOCOLO OFICIAL]
1. **Pergunta/hipótese falsificável** (A1, A2, A5): delimitar aplicação, GPU, precisão e workload.
2. **Escolha do método/métricas** (A3, A4): medição, tempos, recursos, erro, validação.
3. **Carga representativa** (A8): entradas controladas e validação da física.
4. **DoE e controle** (A7, A10): matriz gerada por código, fatores e níveis, ordem aleatorizada, replicação, ambiente registrado.
5. **Observação não intrusiva** (A9): janelas e instrumentos calibrados; overhead documentado.
6. **Rastreabilidade** (A5, A6, A10, A11): cada resultado com entrada, código, config, logs e hash.
7. **Análise reproduzível** (A10, A11, A12): partir do bruto, testes e figuras por código, interpretação humana.
8. **Comunicação criteriosa** (A1, A4, A13): relatórios sem seleção oportunista e com limitações e incerteza.

## Condições de alerta ao trabalhar com agentes
- Descarta-se observação com IQR apenas **após** diagnóstico justificado, não como regra automática.
- A medição de tempo não valida a **solução numérica**; validar física e implementação.
- Efeito observado em `FP16` pode significar **armazenamento FP16 e cálculo FP32**; identificar ambos.
- FP64 é referência computacional **não** prova de exatidão matemática/física.
- Testes com 20 execuções do mesmo ambiente podem ser pseudorreplicações se condições derivam temporalmente.
- “Mais rápido” deve incluir **incerteza e carga**; throughput Tensor Core teórico não equivale a stencil escalar.
- Se um método ou ferramenta não foi especificado nos materiais como obrigatório, **não atribuir essa exigência ao professor**.
