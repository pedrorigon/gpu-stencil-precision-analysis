# GPU Stencil Precision Analysis

**Trabalho Final — Análise de Desempenho (INF01146), PPGC/UFRGS**  
**Tema:** Análise de Desempenho e Acurácia de Estratégias de Precisão Numérica em Aplicações Científicas Baseadas em Stencil em GPUs NVIDIA.

## Objetivo
Investigar experimentalmente o efeito de estratégias de precisão numérica sobre **tempo de execução, throughput, transferência, uso de recursos e fidelidade numérica** em duas aplicações científicas de stencil 3D:

- **Fletcher:** propagação de ondas acústicas. Repositório apresentado na Etapa 1: <https://github.com/pedrorigon/fletcher_petrobras>
- **HotSpot3D (Rodinia):** difusão de calor. Repositório: <https://github.com/HPC-FAIR/rodinia_3.1/tree/main/cuda/hotspot3D>

A proposta apresentada considera GPUs NVIDIA L40S, RTX 4090 e H200 (esta conforme disponibilidade), com estratégias FP64, FP32, BF16, FP16, FP8 e FP4 condicional. As combinações **não são presumidas viáveis**; precisam de verificação de hardware, implementação e validez numérica.

## Situação atual
Estado verificado e decisões: [`docs/06-decisoes-e-pendencias.md`](docs/06-decisoes-e-pendencias.md) §1.1.
Em resumo (31/10/2026): HotSpot3D original incorporado e testado; problema de buffers do original confirmado e
corrigido na versão adaptada; FP32 e FP64 nativos validados por testes automáticos; runner, desenho em R e
análise em R executados em dois pilotos locais. O segundo usa o protocolo que corrige o regime de clock
(aquecimento por tempo e regiões longas, DEC-020), afinidade de CPU e registro dos controles de hardware
(DEC-021). Ambiente fixado com Nix (`flake.nix`, DEC-018), com resultados idênticos bit a bit aos do toolchain do
sistema. Fletcher (`fletcher-default`) incorporado e testado na política Fp32, ainda sem a instrumentação do
projeto. Medições formais: nos nós do PCAD.

## Estrutura do código e da coleta
| Caminho | Conteúdo |
|---|---|
| [`third_party/`](third_party/) | Código original **intocado** (Rodinia 3.1, subconjunto HotSpot3D; Fletcher `fletcher-default`), manifestos SHA-256 e verificação |
| [`src/hotspot3d/`](src/hotspot3d/) | HotSpot3D adaptado e editável: precisão por template, correção DEC-003, instrumentação |
| [`src/fletcher/`](src/fletcher/) | Fletcher editável (cópia de `fletcher-default`): generalização da política de precisão; regressão Fp32 contra a cópia intocada |
| [`src/common/`](src/common/) | Código compartilhado: tempos, NVML, JSON, descoberta do dispositivo, `stencil_compare` (métricas de acurácia) |
| [`tests/`](tests/) | Corretude (CPU bit a bit, casos analíticos, balanço, sanitizer), regressão do original, métricas |
| [`flake.nix`](flake.nix), `flake.lock` | Ambiente de software fixado (Nix): CUDA, compiladores, Python, R, pandoc, fontes |
| [`environment/`](environment/) | Build portátil, inventário do ambiente, controles de hardware (`hpc_controls.sh`), descrição dos ambientes e Slurm de descoberta |
| [`workloads/`](workloads/) | Catálogo de workloads (dados, não código) |
| [`experiments/`](experiments/) | Desenho em R, runner, configurações de plataforma, Slurm, dicionário de dados |
| [`analysis/`](analysis/) | Fase 2: R Markdown a partir dos dados brutos; estilo das figuras de artigo (`theme_article.R`) |
| [`data/raw/`](data/raw/) | Dados brutos das campanhas (texto versionado; binários fora do Git, só SHA-256; DEC-015) |
| `results/` | Saídas da Fase 2 por campanha: tabelas e figuras (PDF/PNG) versionadas; HTML regenerável fora do Git |

Reprodução (build, testes, desenho, campanha local ou no PCAD): [`environment/README.md`](environment/README.md) §4.

## Arquivos de referência
| Documento | Função |
|---|---|
| [`AGENTS.md`](AGENTS.md) | Regras duráveis de atuação dos agentes |
| [`CLAUDE.md`](CLAUDE.md) | Entrada de contexto para Claude Code |
| [`docs/01-requisitos-e-avaliacao.md`](docs/01-requisitos-e-avaliacao.md) | Requisitos oficiais, rubricas, entrega |
| [`docs/02-proposta-cientifica.md`](docs/02-proposta-cientifica.md) | Proposta científica atualizada da Etapa 1 |
| [`docs/03-fundamentacao-metodologica.md`](docs/03-fundamentacao-metodologica.md) | Conhecimento das 13 aulas e aplicação ao estudo |
| [`docs/04-plano-etapa-2.md`](docs/04-plano-etapa-2.md) | Marcos, dependências, critérios de aceite |
| [`docs/05-metricas-e-validacao.md`](docs/05-metricas-e-validacao.md) | Métricas, instrumentação e validação |
| [`docs/06-decisoes-e-pendencias.md`](docs/06-decisoes-e-pendencias.md) | Estado factual, decisões e questões abertas |
| [`references/oficiais/`](references/oficiais/) | Enunciado e slides **atualizados** da Etapa 1 |
| [`references/aulas/`](references/aulas/) | PDFs originalmente compartilhados das aulas |

Os **links sem PDF** foram indexados no documento de fundamentação metodológica.

## Como começar em Codex ou Claude Code
1. Abrir terminal **na raiz do repositório** para os agentes carregarem suas instruções.
2. Solicitar: “Leia `AGENTS.md`, `docs/01` a `docs/06`, conforme necessário; explique o estado atual e proponha apenas a auditoria do baseline, sem presumir testes executados.”
3. Confirmar manualmente hipóteses/decisões e manter registros em `docs/06`.
4. Realizar implementação e medições em marcos incrementais, produzindo evidências antes da apresentação.

## Metodologia do trabalho
Adotar os princípios da disciplina: objetivos e métricas representativos; medição validada; DoE com replicação/aleatorização; controle de plataforma; workload reproduzível; **metodologia HPC em duas fases** (controle/coleta; análise programática posterior); caderno de laboratório e gráficos informativos. Ver `docs/03` e `docs/04`.

## Fontes oficiais e integridade
A descrição oficial define uma **entrega `.tgz` do diretório integral versionado**, incluindo o necessário à auditoria. A Etapa 2 vale **20% da nota do Trabalho Final** e possui rubrica própria.

## Escopo deste pacote
O presente ZIP serve para **inicializar o contexto**, não é a entrega da Etapa 2 e não deve ser enviado como evidência de resultados experimentais. Os materiais de aula foram anexados pelo usuário para uso como referência; verificar autorização/licença antes de redistribuí-los publicamente em um repositório GitHub.
