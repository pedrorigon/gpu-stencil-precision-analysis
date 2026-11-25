# GPU Stencil Precision Analysis

**Trabalho Final — Análise de Desempenho (INF01146), PPGC/UFRGS**  
**Tema:** Análise de Desempenho e Acurácia de Estratégias de Precisão Numérica em Aplicações Científicas Baseadas em Stencil em GPUs NVIDIA.

## Objetivo
Investigar experimentalmente o efeito de estratégias de precisão numérica sobre **tempo de execução, throughput, transferência, uso de recursos e fidelidade numérica** em duas aplicações científicas de stencil 3D:

- **Fletcher:** propagação de ondas acústicas. Repositório apresentado na Etapa 1: <https://github.com/pedrorigon/fletcher_petrobras>
- **HotSpot3D (Rodinia):** difusão de calor. Repositório: <https://github.com/HPC-FAIR/rodinia_3.1/tree/main/cuda/hotspot3D>

A proposta apresentada considera GPUs NVIDIA L40S, RTX 4090 e H200 (esta conforme disponibilidade), com estratégias FP64, FP32, BF16, FP16, FP8 e FP4 condicional. As combinações **não são presumidas viáveis**; precisam de verificação de hardware, implementação e validez numérica.

## Situação atual
Estado verificado e decisões: [`docs/06-decisoes-e-pendencias.md`](docs/06-decisoes-e-pendencias.md) §1.1; trajetória
experimental no [diário de bordo](research-logbook/README.md); custódia dos dados em [`docs/campanhas.md`](docs/campanhas.md).

Em 25/11/2026: a execução passa pelo ReproHPC (DEC-058, DEC-065, DEC-072). A coorte histórica `d285fc3` (DEC-047) não
é consultada desde 17/11. O experimento científico `precision-tradeoff` está em rascunho e aguarda o pré-registro. A
validação de campo da revisão integrada está pendente (EXP-20261125-01).

Histórico (31/10/2026): HotSpot3D original incorporado e testado; problema de buffers do original confirmado e
corrigido na versão adaptada. Estratégias de precisão implementadas e verificadas (DEC-004): no HotSpot3D, FP64,
FP32, FP16 e BF16 com armazenamento, cálculo e acumulação separados e FP8 E4M3/E5M2 como armazenamento com escala
(todas idênticas bit a bit a uma emulação em CPU); no Fletcher, FP64, FP32, FP16/BF16 nos campos de onda e BF16 em
tudo, com instrumentação no padrão do projeto e validação física (velocidades e simetria). FP4 nativo: inviável nas GPUs
do estudo (DEC-005); em 08/11 entrou como armazenamento em software (DEC-028). Runner para as duas aplicações, limites de erro derivados do modelo e da discretização
(DEC-024) e análise speedup × erro (`analysis/precision_tradeoff.Rmd`). Ambiente fixado com Nix e imagem OCI para
o PCAD (DEC-018), com resultados idênticos bit a bit entre sistema, Nix e contêiner; controles de hardware com os
mecanismos do PCAD (DEC-021). Dados exploratórios descartados (DEC-022): as medições formais ainda serão feitas,
com árvore limpa (DEC-026), preferencialmente nos nós do PCAD.

Em 08/11/2026: campanha do estudo principal na RTX 4090 (dados aguardando validação), 42 estratégias no HotSpot3D e 38 no Fletcher, com
formatos de 4 a 8 bits em software, ponto fixo, arredondamento estocástico e FP64 emulado (Ozaki e pares de FP32; DEC-028), varredura de
malhas cúbicas até encher a GPU, e vídeos e histogramas por estratégia (DEC-029). Lista completa em
[`docs/07-catalogo-estrategias-metricas.md`](docs/07-catalogo-estrategias-metricas.md).
O catálogo canônico e a seleção das versões dos kernels são descritos em
[`docs/10-catalogo-de-estrategias.md`](docs/10-catalogo-de-estrategias.md).

## Run a new experiment

ReproHPC lives in the `external/reprohpc` Git submodule (DEC-058), so its source is part of each revision of this
study. Clone with `git clone --recurse-submodules`, or run `git submodule update --init` in an existing clone. The
flake builds the controller from that submodule and needs Nix 2.27 or newer.

Use the pinned ReproHPC controller with `nix develop .#controller`. Each experiment is a versioned directory under
[`experiments/`](experiments/README.md) (`reprohpc.experiment/2`): applications and levels, design, metrics, targets
and analyses. ReproHPC freezes the plan from the committed revision and manages scheduler submission, hardware
verification, clock calibration, row-by-row recovery and verified publication. `nix flake check` runs the GPU-free
test suites and checks that every generated design is reproduced by its generator.
[Executable PCAD example and analysis](docs/reprohpc-integration.md)

## Estrutura do código e da coleta
| Caminho | Conteúdo |
|---|---|
| [`third_party/`](third_party/) | Código original **intocado** (Rodinia 3.1, subconjunto HotSpot3D; Fletcher `fletcher-default`), manifestos SHA-256 e verificação |
| [`src/hotspot3d/`](src/hotspot3d/) | HotSpot3D adaptado e editável: kernel original por template e kernel misto (armazenamento, cálculo, acumulação), correção DEC-003, instrumentação |
| [`src/fletcher/`](src/fletcher/) | Fletcher editável (cópia de `fletcher-default`): políticas de precisão e modo instrumentado; regressão Fp32 contra a cópia intocada |
| [`src/common/`](src/common/) | Código compartilhado: tempos, NVML, JSON, descoberta do dispositivo, formatos de 8 e 16 bits (`minifloat.hpp`), `stencil_compare` (métricas de acurácia) |
| [`tests/`](tests/) | Corretude (CPU bit a bit, casos analíticos, balanço, física do Fletcher, sanitizer), regressão dos originais, métricas e formatos |
| [`flake.nix`](flake.nix), `flake.lock` | Ambiente de software fixado (Nix): CUDA, compiladores, Python, R, pandoc, fontes; shell `node` e imagem OCI para os nós de cálculo |
| [`toolchain/`](toolchain/) | Reproducible CUDA build and OCI image |
| [`applications/`](applications/README.md) | Application manifests and workload catalogs; `shared/stencil/` holds the execution template, dispatcher and native instrumentation |
| [`catalogs/`](catalogs/), [`metrics/`](metrics/catalog.json), [`sites/`](sites/) | Strategy catalogs, metric catalog with collector and extractor; PCAD publication rates, shared target bases (`sites/targets/`) and deployment profiles |
| [`experiments/`](experiments/README.md) | Versioned experiments (`reprohpc.experiment/2`), their designs and the archived historical generators |
| [`validations/`](validations/README.md) | Infrastructure tests, operational protocols and links to their evidence |
| [`external/reprohpc/`](external/reprohpc/README.md) | ReproHPC framework as a Git submodule (GPL-2.0-only) |
| `experiments-raw-output/`, `experiments-results/` | Local raw scientific evidence and versioned derived results |
| `validations-raw-output/`, `validations-results/` | Local validation evidence and selected derived results |
| `raw-archive/` | Git LFS archives of completed registered scientific executions. [Custody policy](docs/campanhas.md) |
| [`analysis/`](analysis/) | Factorial analysis, validation and visualization |
| `results/raw/<id>/` | Dados brutos de cada execução, imutáveis depois que ela termina; `<id>` = `<commit7>-<experimento>-<nó>-<UTC>` (DEC-041) |
| `results/processed/<id>/` | O que a análise produz a partir deles, com `inputs.json` (origens e SHA-256); uma análise de vários nós tem identificador próprio |
| `data/raw/`, `results/` (antigos) | Campanhas e saídas anteriores ao DEC-041. Brutos nunca entram no Git comum (DEC-075, que substitui a DEC-015); local, cópias e arquivamento em [`docs/campanhas.md`](docs/campanhas.md) |

[CUDA toolchain](toolchain/README.md) · [Current execution and archived protocol](docs/reprohpc-integration.md)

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
| [`docs/09-plano-de-analise.md`](docs/09-plano-de-analise.md) | Plano de análise pré-registrado do fatorial v2 (DEC-041) |
| [`docs/11-plano-execucao-pesquisa.md`](docs/11-plano-execucao-pesquisa.md) | Execução da pesquisa R0–R8, decisões, validação e retomada |
| [`docs/reprohpc-integration.md`](docs/reprohpc-integration.md) | ReproHPC integration, scientific audit and validation |
| [`research-logbook/`](research-logbook/README.md) | Diário cronológico, pré-registros e análise reproduzível |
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
