# 04 — Plano de desenvolvimento da Etapa 2 (Parcial)

> **Estado:** [PROPOSTA] — planejamento revisável, **não** registro de trabalho técnico concluído.  
> **Requisitos oficiais:** [`01-requisitos-e-avaliacao.md`](01-requisitos-e-avaliacao.md). **Escopo prometido na Etapa 1:** [`02-proposta-cientifica.md`](02-proposta-cientifica.md).  
> **Objetivo real da Etapa 2:** demonstrar **progresso efetivo, resultados preliminares, validação das escolhas e aplicação documentada das aulas**; não entregar só a infraestrutura vazia.

## 1. Estratégia geral
**Não** implementar todas as estratégias/formats/GPUs antes de produzir o primeiro ciclo validado. Priorizar HotSpot3D (código mais compacto), uma GPU disponível, FP32 original e FP64 adaptado; ampliar depois para FP16/BF16, Fletcher, outras GPUs e, se viável, FP8/FP4. Isso é **sequenciamento proposto**, não redução do objetivo final sem justificativa.

**Fluxo de evidências:**
1. Conservar fonte e condição de compilação →
2. validar saída e referência numérica →
3. definir instrumentos/janelas →
4. gerar DoE em código →
5. controlar/coletar →
6. processar dado bruto →
7. visualizar/interpretar →
8. comunicar limitações e registrar IA.

## 2. Marcos com critérios de aceitação

### M0 — Contexto e especificação científica
**Entradas:** enunciado, slides atualizados, PDFs/links das 13 aulas.

**Tarefas:** confirmar objetivos, compromissos da Etapa 1, pesos, questões abertas e hierarquia de fontes; produzir documentação inicial.

**Evidências/aceite:** `AGENTS.md`, `CLAUDE.md`, `README.md`, `docs/01`–`docs/06` coerentes; PDFs originais identificados. **A geração do ZIP não é evidência de experimentação.**

### M1 — Auditoria dos códigos base e dos workloads
**Objetivo:** estabelecer **baseline FP32 confiável** de HotSpot3D e Fletcher.

**Ações propostas:**
- Registrar URLs, hashes/commits exatos, arquivos e licenças, sem editar fonte original em silêncio.
- Identificar variantes CUDA, temporização existente, inicializações, buffers, sincronização, condições de contorno e formatos dos dados.
- Build limpo em um ambiente realmente disponível; registrar comandos, flags, compilador/CUDA/driver e stdout/stderr.
- Testar casos pequenos, um e dois timesteps, tamanhos divisíveis e não divisíveis pelos blocos; examinar comportamentos em bordas.
- Comparar onde possível com implementação CPU independente e com propriedades físicas/numéricas esperadas.
- Investigar **hipótese de troca incorreta de buffers no HotSpot3D**; confirmar em execução antes de classificar como bug.

**Aceite:** pelo menos uma variante que executa com parâmetros, produz estado final correto nos testes definidos e permite salvar grid e metadados. Se testes falharem, registrar DIFF e não usar saída como referência.

### M2 — Referência FP64 e matriz de estratégias
**Objetivo:** comparação numérica válida para a **mesma** equação e entradas.

**Ações:**
- Especificar `storage`, `compute`, `accumulate`, tipo de coeficientes, arredondamentos, ordem de operações e seleção de flags (incluindo FMA/fast-math, quando influente).
- Implementar/adaptar FP64 **nativo**, quando disponível; se emulação for usada, classificar separadamente e explicar custo/validação.
- Verificar equivalência de grids, parâmetros, timesteps, coeficientes, contornos, estado final e checkpoints.
- Validar valores finitos e propriedades físicas aplicáveis; comparar com CPU/solução de teste independente quando viável.

**Aceite:** FP64 passa nos testes de referência pré-definidos, com relatório de diferenças e limites documentados. “Compila” não satisfaz.

### M3 — Instrumentação, ambiente e metadados
**Objetivo:** implementar medição com significado operacional claro.

**Ações:**
- Definir `T_total`, `T_kernel_sum`, tempo decorrido GPU, H2D/D2H e operações assíncronas; registrar sincronizações e possibilidade de sobreposição.
- Medir via host monotônico e eventos CUDA onde apropriado; implementar coleta NVML de memória/utilização e ambiente, com taxa de amostragem e efeito de sonda registrados.
- Registrar baseline de memória, outras cargas concorrentes, temperatura, clocks, governor, limites de energia e afinidade; fixar controles **quando autorizados**.
- Produzir uma coleta sem monitor e outra com monitor para avaliar impacto da instrumentação quando necessário.
- Preservar status, erros CUDA, resultados, timestamps, hash das entradas e commit.

**Aceite:** medições com unidades, janela, fonte e metadados auditáveis; testes comparativos identificam problemas grosseiros de instrumentação.

### M4 — Projeto experimental e execução piloto
**Objetivo:** demonstrar DoE **gerado por código** e viabilidade do experimento.

**[PROPOSTA] Piloto:** uma GPU NVIDIA realmente disponível × HotSpot3D × duas precisões (FP64, FP32) × dois grids (tamanhos ilustrativos `128×128×32` e `256×256×64`, se válidos) × três replicações = **12 execuções** aleatorizadas. Parâmetros físicos fixos e `100` timesteps apenas como candidato, sujeito a ajuste por custo, estabilidade e tempo mínimo mensurável.

**Ações:**
- Gerar desenho por R/Python, com `seed`, versão de script, matriz completa e ordem aleatorizada.
- Executar sem decisões manuais entre configurações; warm-up não contabilizado, condição documentada.
- Preservar **inclusive as execuções falhas** e identificar o motivo.
- Examinar tempos na ordem de execução, temperatura/clocks, independência e dispersão.
- Decidir fundamentadamente se manter 20 replicações planejadas, quais grids e como ampliar.

**Aceite:** matriz reproduzível + arquivos individuais de dados/logs + script executável que os produziu + primeiro diagnóstico escrito; a quantidade de execuções piloto não satisfaz o plano final de 20 repetições.

### M5 — Análise e validação estatística
**Objetivo:** produzir **resultados preliminares honestos**.

**Ações:**
- Validar e importar dados brutos sem edições manuais.
- Registrar execuções inválidas/missing; detectar outliers por IQR **sem excluir por padrão**.
- Calcular agregados, dispersão, ICs quando amostra/pressupostos permitirem e comparações coerentes (pareadas ou independentes conforme o desenho).
- Calcular erro L2, máximo, ULP (com política definida), evolução por checkpoints e não finitos.
- Produzir tabelas/figuras por código e interpretar tendências, trade-offs, limitações e resultados contraditórios.

**Aceite:** documento literário reproduzível, a partir de dados brutos, que gera pelo menos parte dos gráficos/tabelas e **discute** por que as observações sustentam (ou não) as conclusões.

### M6 — Comunicação e entrega da Etapa 2
**Objetivo:** entregar evidências claras para todos os critérios da rubrica.

**Ações:**
- Descrever ambiente/hardware/software e escopo medido.
- Mostrar desenho experimental, controles, primeiro conjunto de resultados, variabilidade, erros, dificuldades e correções verificadas.
- Demonstrar fluxo reprodutível e um documento de programação literária/ciência de dados.
- Declarar agentes usados, autonomia, dados, validação humana e partes assistidas por IA.
- Construir `.tgz` **da integralidade do diretório versionado necessário** e verificar extração e comandos documentados; nunca incluir segredos.

**Aceite:** slides e `.tgz` contêm evidências reais de DESC/RESULTS/DIFF/REPRO/DOE/LITERAL/BOAS/DSBOX, além de qualidade de apresentação. O julgamento final da rubrica é do professor.

## 3. Matriz de critérios e artefatos verificáveis
| Critério | Artefatos potenciais | Demonstração nos slides |
|---|---|---|
| DESC | `environment/*`, manifesto, `nvidia-smi`/NVML, `nvcc`/driver/build, hostname, clocks | Tabela legível do ambiente + protocolo de controle |
| RESULTS | dados brutos, tabela, CSV processado, gráficos + análise humana | Tempo total/kernel/cópia ou speedup e erro preliminar |
| DIFF | caderno com erro → hipótese → teste → decisão | Problema real, como foi diagnosticado e situação atual |
| REPRO | scripts, commits, hashes, entradas, logs, outputs e instruções | Mostrar pipeline e artefatos reproduzíveis |
| DOE | gerador de matriz `design.R` ou equivalente, seed e tratamentos | Fatores, níveis, combinação, replicação, aleatorização |
| LITERAL | `analysis/etapa2.Rmd` ou notebook equivalente com prosa/código/resultados | Trecho executável e explicação do raciocínio |
| BOAS | logs clocks/temperaturas, warm-up, isolamento/afinidade, análise de ordem | Quais variáveis foram controladas ou não puderam ser |
| DSBOX | tidy data, scripts `dplyr`/`ggplot2` ou equivalente | Pipeline brutos → transformação → análise/figura |
| PRES | slides claros e referenciados | narrativa, gráficos com unidades e incerteza |
| OPIN | escolhas verificadas, revisão crítica e progresso | objetivos alcançados e perguntas ainda abertas |

## 4. Exemplo do gerador de DoE [PROPOSTA, NÃO EXECUTADO]
O seguinte é um **esboço**, não um arquivo que já exista fora deste documento:

```r
library(dplyr)
library(tidyr)
library(tibble)
library(readr)
set.seed(20261030)
workloads <- tibble(
  workload = c("small", "medium"),
  nx = c(128L, 256L), ny = c(128L, 256L), nz = c(32L, 64L),
  timesteps = c(100L, 100L)
)
design <- crossing(workloads, precision = c("FP64", "FP32"), replicate = 1:3) |>
  mutate(application = "hotspot3d", experiment_id = sprintf("pilot-%03d", row_number())) |>
  slice_sample(prop = 1) |>
  mutate(run_order = row_number(), .before = 1)
write_csv(design, "experiments/pilot_design.csv")
```

Se o gerador for implementado, registrar commit, semente e hash do CSV produzido. Fazer as execuções na **ordem do arquivo**, não em ordem arbitrária de listagem do sistema.

## 5. Boas práticas para cargas, GPUs e precisão
- **Workloads:** selecionar workloads pequenos para corretude e maiores para medir desempenho; tamanhos devem representar comportamento relevante, não favorecer precocemente uma alternativa.
- **Validade de grid:** verificar divisibilidade por bloco, tratamento de células excedentes, halos, contornos e output do último timestep.
- **Precisão:** diferenciar mudança de tipo de armazenamento de alteração de algoritmo ou redução de número de operações; documentar qualquer mudança.
- **Multi-GPU entre arquiteturas:** comparar dentro de uma GPU antes de agregações interplataforma; modelos/gerações não têm desempenho FP64 comparável por suposição.
- **NVML:** período de amostragem e memória não são contagem exata de trabalho do kernel; monitor amostrado pode perder pico transitório.
- **Ressalva FP8/FP4:** suporte de formato, suporte a Tensor Cores e adequação ao kernel são dimensões distintas; não declarar FP4 implementável só por conversão de memória.

## 6. Prioridades e saída mínima aceitável tecnicamente
**Prioridade máxima:** (1) corretude FP32/FP64; (2) instrumentação confiável; (3) DoE e coleta por código; (4) primeiros resultados reais e interpretados; (5) documentação e slides.

**Não é suficiente:** ter apenas pastas com TODOs; demonstrar números fabricados/simulados como medidos; ter figura sem dado original; omitir falhas; afirmar speedup com saídas numericamente inválidas.

## 7. Estado de execução
> **Estado atualizado (31/10/2026): ver [`06-decisoes-e-pendencias.md`](06-decisoes-e-pendencias.md) §1.1**, incluindo
> o mapeamento entre esta numeração de marcos e a usada na solicitação de implementação (DEC-013). Os itens
> abaixo descrevem o estado na criação do pacote documental e são mantidos como histórico.

- `M0`: **documentação inicial produzida neste pacote**, ainda **pendente de aprovação humana**.
- `M1`–`M6`: **não realizados por este pacote**. Não marcar concluídos sem comandos, logs e arquivos verificáveis.
- Nenhuma GPU foi reservada, código compilado ou medição executada na preparação deste ZIP.

Acompanhar decisões e progresso em [`06-decisoes-e-pendencias.md`](06-decisoes-e-pendencias.md), não duplicar status divergente em vários arquivos.
